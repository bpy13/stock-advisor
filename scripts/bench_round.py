"""One round of the signals bench: every selected `planned` ledger row through the gates.

  python scripts/bench_round.py --out DIR                          # round 1 (bench_round_job.ps1)
  python scripts/bench_round.py --out DIR --round 2 --asked-by "plan 2026-12-07 round 2, Task 2.1" \
      --ids L0025,L0026,L0027,L0028 --skip-family news             # round 2, price and index rows
  python scripts/bench_round.py --out DIR --round 3 --asked-by "plan 2026-12-07 round 3, Task 1.2" \
      --rerun L0190,L0191 --cap-from RUN_1047/gate2.json            # round 3: new rows and bug-fix reruns
  python scripts/bench_round.py --out DIR --symbols 10 --dry-run   # a quick cut, hold-out rows dropped

Rows: those whose `asked_by` is `--asked-by` (round 1's by default), plus the `--ids` and
`--rerun` rows, less the families in `--skip-family`. A `--rerun` row already holds a result: the
run folder's ledger copy sets it back to `planned` (a bug-fix rerun, no new try), and with
`--cap-from` its false-find cap is its first job's.

Everything goes to DIR, nothing tracked changes (the report task copies the results into the repo):
- `signals.csv`: a copy of the ledger, updated as each row runs (status, gate, result, the
  hold-out opening). A rerun with the same DIR resumes: finished rows stay, a row left
  `running` by a stopped job runs again.
- `<date>-<signal>.md`: the gate reports of every variant and horizon of one signal.
- `gate2.json`: the round's gate-2 t-stats, worked out once before any gate runs.
- `result.md`: one row per ledger row, rewritten after each row.

The round's false-find cap (milestone 3, gate 2): every row's gate-2 t-stat (the rank IC t for
stock signals, the in-minus-out t for time-series signals) is worked out first, and the
Benjamini-Yekutieli rule at 5% runs across them. A row whose t-stat reaches 3 but is not a find
under that rule fails at gate 2 without running the later gates.

Stock signals rank the Hong Kong and US stocks and funds; the indices (`signals.INDEX_SYMBOLS`,
stored with market US or HK) are kept for time-series signals only, which go to
`timeseries.run_timeseries_gates`.

Period floor (round 5 rule, `--min-periods`): a row with fewer non-overlapping periods before
the hold-out is recorded `failed` at gate 2, "too few periods", and is not judged: it gets no
t-stat and stays out of the false-find cap.

Hold-out (round 2 rules): rows run longest horizon first, so a variant's longest horizon gets
the one hold-out opening. A later row of a variant whose hold-out is already open, and which
clears gates 2 to 4, is recorded "passed gate 4, hold-out already opened". A row that fails
gate 4 on the overfitting check alone is recorded "failed gate 4: overfitting check only".
"""

from __future__ import annotations

import argparse
import json
import logging
import shutil
import sys
import time
from datetime import datetime
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from scipy import stats as sps  # noqa: E402

from stock_advisor.bench import gates, ledger, signals, stats, timeseries  # noqa: E402
from stock_advisor.bench.config import (  # noqa: E402
    DATA_DIR,
    GATE_FALSE_FINDS,
    GATE_T_STAT,
    HOLDOUT_START,
    LEDGER_PATH,
)
from stock_advisor.news.settings import DEFAULT_DB_PATH  # noqa: E402

log = logging.getLogger("bench_round")

ROUND_ASKED_BY = "plan 2026-12-05 signals bench, Task 4.1"  # the asked_by of round 1's rows
REPO_STUDY_DIR = "docs/study-results"  # where the report task puts the per-signal files
PBO_CHECK = "overfitting probability across"  # start of the overfitting check's row in both runners


def load_tables(path: Path, n_symbols: int | None, dry_run: bool, news_db: Path) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(stocks, indices): the table for ranked signals and the index rows for time-series ones."""
    table = pd.read_parquet(path)
    table = table[table["market"].isin(signals.STOCK_MARKETS)]
    is_index = table["symbol"].isin(signals.INDEX_SYMBOLS)
    if n_symbols:
        # Half Hong Kong, half US, so gate 4's per-market check has both; the indices stay.
        keep = list(signals.INDEX_SYMBOLS)
        for market in signals.STOCK_MARKETS:
            stocks = table.loc[(table["market"] == market) & ~is_index, "symbol"].unique()
            keep += sorted(stocks)[: n_symbols // 2]
        table = table[table["symbol"].isin(keep)]
    if dry_run:
        # A cut run must not see the hold-out: only the real job may open it, once.
        table = table[pd.to_datetime(table["date"]) < pd.Timestamp(HOLDOUT_START)]
    full = signals.stock_table(table, news_db)
    is_index = full["symbol"].isin(signals.INDEX_SYMBOLS)
    return full[~is_index].reset_index(drop=True), full[is_index].reset_index(drop=True)


def select_rows(ledger_path: Path, asked_by: str, ids: set[str], skip_families: set[str]) -> list[dict]:
    """The round's rows, longest horizon first (stable), so a variant's hold-out goes to it."""
    rows = [r for r in ledger.read_rows(ledger_path)
            if (r["asked_by"] == asked_by or r["id"] in ids) and r["family"] not in skip_families]
    return sorted(rows, key=lambda r: -gates.horizon_steps(r["horizon"]))


class TooFewPeriods(gates.GateError):
    """Fewer periods than the round's floor: the row fails gate 2 without being judged."""


def check_periods(n: int, min_periods: int) -> None:
    if n < min_periods:
        raise TooFewPeriods(f"too few periods: {n} non-overlapping periods before the hold-out; "
                            f"the round needs {min_periods}")


def gate2_tstat(signal: signals.Signal, variant: str, horizon: str, table: pd.DataFrame,
                min_periods: int = 0) -> float:
    """The same t-stat gate 2 computes (`gates.run_gates` or `timeseries.run_timeseries_gates`),
    without touching the ledger."""
    scores = signal.variants[variant](table, horizon)
    if signal.time_series:
        panel, _ = timeseries.panels(table, scores, horizon)
        _, t, n_in, n_out = timeseries.timing_tstat(panel)
        check_periods(n_in + n_out, min_periods)
        if n_in < 2 or n_out < 2:
            raise gates.GateError(f"the rule is in on {n_in} and out on {n_out} index periods; need 2 of each")
        return float(t)
    insample, _ = gates.split_holdout(table, horizon)
    panel = gates.non_overlapping(gates.make_panel(insample, scores, horizon), horizon)
    ic = stats.rank_ic(panel.score, panel.fwd)
    # Count only periods with a rank IC: the reports count those, and a sparse signal has dates without one.
    check_periods(int((~np.isnan(ic)).sum()), min_periods)
    if int((~np.isnan(ic)).sum()) < 3:
        raise gates.GateError("fewer than 3 periods with a rank IC")
    return float(stats.newey_west_tstat(ic, lag=1)[2])


def prepass(rows: list[dict], stocks: pd.DataFrame, indices: pd.DataFrame, path: Path,
            rerun: set[str] = frozenset(), cap_from: Path | None = None, min_periods: int = 0) -> dict:
    """Gate-2 t-stat of every row and whether it is a find under the round's cap; saved once.
    The saved file is reused only for the same rows: a rerun that selects other rows rebuilds
    it, so no row escapes the false-find cap.

    With ``cap_from`` (the first job's gate2.json), a bug-fix rerun row in ``rerun`` is judged
    across that job's rows, its own new p in place of the old one (round 3 rule); the other
    rows are judged across themselves."""
    if path.exists():
        saved = json.loads(path.read_text(encoding="utf-8"))
        if set(saved) == {r["id"] for r in rows}:
            return saved
        log.warning("%s was built for other rows; rebuilding the gate-2 pre-pass", path)
    out: dict = {}
    for r in rows:
        signal = signals.get(r["signal"])
        try:
            t = gate2_tstat(signal, r["variant"], r["horizon"], indices if signal.time_series else stocks,
                            min_periods=min_periods)
        except TooFewPeriods as exc:
            out[r["id"]] = {"too_few": str(exc)}
            continue
        except gates.GateError as exc:
            out[r["id"]] = {"error": str(exc)}
            continue
        out[r["id"]] = {"t": t, "p": float(sps.norm.sf(t)) if np.isfinite(t) else 1.0}
    first = json.loads(cap_from.read_text(encoding="utf-8")) if cap_from else None
    reruns = {i for i in rerun if i in out and "p" in out[i]} if first else set()
    new = [i for i, v in out.items() if "p" in v and i not in reruns]
    finds = stats.benjamini_yekutieli(np.array([out[i]["p"] for i in new]), GATE_FALSE_FINDS)
    for i, find in zip(new, finds):
        out[i].update(find=bool(find), cap=f"this job's {len(new)} {'new ' if first else ''}rows")
    if reruns:
        missing = reruns - set(first)
        if missing:
            raise SystemExit(f"{cap_from} has no row {sorted(missing)}: not their first job")
        p = {i: v["p"] for i, v in first.items() if "p" in v} | {i: out[i]["p"] for i in reruns}
        ids = list(p)
        finds = dict(zip(ids, stats.benjamini_yekutieli(np.array([p[i] for i in ids]), GATE_FALSE_FINDS)))
        for i in reruns:
            out[i].update(find=bool(finds[i]), cap=f"first job's {len(ids)} rows")
    path.write_text(json.dumps(out, indent=1), encoding="utf-8")
    return out


def append_report(signal_file: Path, report: Path, title: str, round_no: int) -> None:
    text = report.read_text(encoding="utf-8").replace("\n# ", "\n## ")
    if text.startswith("# "):
        text = "#" + text
    if not signal_file.exists():
        signal_file.write_text(f"# Round {round_no} gate reports: {title}\n\n", encoding="utf-8")
    with signal_file.open("a", encoding="utf-8") as handle:
        handle.write(text.rstrip() + "\n\n")


def round_outcome(result: gates.GateResult) -> str | None:
    """The round's own wording for two outcomes the gate runners record plainly, or None."""
    if result.stopped_at == 5 and result.rows[-1].check == "hold-out opening":
        return f"passed gate 4, hold-out already opened ({result.rows[-1].value.split('(')[-1].rstrip(')')})"
    failed = [r for r in result.rows if r.passed is False]
    if result.stopped_at == 4 and len(failed) == 1 and failed[0].check.startswith(PBO_CHECK):
        return f"failed gate 4: overfitting check only ({failed[0].value})"
    return None


def with_outcome(outcome: str, result: str) -> str:
    """The outcome before the gates' result, within 500 characters; the result's start is cut
    so its last (deciding) gate line survives."""
    room = max(1, 500 - len(outcome) - 2)
    rest = result if len(result) <= room else "…" + result[-(room - 1):]
    return f"{outcome}; {rest}"[:500]


def run_row(row: dict, stocks: pd.DataFrame, indices: pd.DataFrame, g2: dict, out: Path, ledger_path: Path,
            now: datetime, round_no: int) -> None:
    signal = signals.get(row["signal"])
    signal_file = out / f"{now.date().isoformat()}-{signal.name}.md"
    repo_path = f"{REPO_STUDY_DIR}/{signal_file.name}"
    info = g2.get(row["id"], {})
    if "error" in info:
        ledger.update_row(row["id"], ledger_path, status="skipped", result=f"cannot run: {info['error']}")
        return
    if "too_few" in info:
        summary = info["too_few"]
    elif info.get("t", -np.inf) >= GATE_T_STAT and not info.get("find"):
        summary = (f"g2 t-stat: t = {info['t']:.2f}, but not a find under the round's "
                   f"false-find cap (Benjamini-Yekutieli {GATE_FALSE_FINDS:.0%}"
                   + (f" across the {info['cap']}" if "cap" in info else "") + ")")
    else:
        summary = ""
    if summary:
        ledger.update_row(row["id"], ledger_path, status="failed", gate_reached="2", result=summary,
                          report_path=repo_path)
        if not signal_file.exists():
            signal_file.write_text(f"# Round {round_no} gate reports: {signal.name}\n\n", encoding="utf-8")
        with signal_file.open("a", encoding="utf-8") as handle:
            handle.write(f"## {signal.name} / {row['variant']} / {row['horizon']} (ledger {row['id']})\n\n"
                         f"**Stopped at gate 2: failed.** {summary}.\n\n")
        return
    run_dir = out / "runs" / row["id"]
    runner, table = (timeseries.run_timeseries_gates, indices) if signal.time_series else (gates.run_gates, stocks)
    try:
        result = runner(signal, row["variant"], row["horizon"], table, ledger_path, run_dir, now=now)
    except gates.GateError as exc:
        ledger.update_row(row["id"], ledger_path, status="skipped", result=f"cannot run: {exc}")
        return
    append_report(signal_file, result.report_path, signal.name, round_no)
    fields = {"report_path": repo_path}
    outcome = round_outcome(result)
    if outcome:
        done = next(x for x in ledger.read_rows(ledger_path) if x["id"] == row["id"])
        fields.update(gate_reached="4", result=with_outcome(outcome, done["result"]))
    ledger.update_row(row["id"], ledger_path, **fields)


def write_result(out: Path, rows: list[dict], ledger_path: Path, g2: dict, meta: dict) -> None:
    lines = [f"# Round {meta['round']}, price, slow and index signals ({meta['date']})", ""]
    if meta["dry_run"]:
        lines += [f"**Dry run:** {meta['symbols']} stocks and {meta['indices']} indices, rows before the "
                  f"hold-out only ({HOLDOUT_START}); not a result.", ""]
    lines += [
        f"Table `{meta['table']}`: {meta['rows']:,} stock rows, {meta['symbols']} symbols (HK and US stocks "
        f"and funds), {meta['first']} to {meta['last']}; {meta['index_rows']:,} index rows "
        f"({meta['indices']} indices, time-series signals only). Hold-out from {HOLDOUT_START}. "
        f"Ledger copy: `signals.csv` in this folder. Rows: asked by `{meta['asked_by']}`"
        + (f", plus {meta['ids']}" if meta["ids"] else "")
        + (f"; families left out: {meta['skip']}" if meta["skip"] else "") + ".", "",
        gates.UNIVERSE_NOTE, "",
        "1-hour tests: none in this run (daily horizons only).", "",
        f"Gate 2 false-find cap: Benjamini-Yekutieli at {GATE_FALSE_FINDS:.0%} across the "
        # Rerun rows judged with their first job's cap are not in this job's count.
        f"{sum('p' in v and not v.get('cap', '').startswith('first') for v in g2.values())} rows with a "
        f"t-stat (one-sided p), time-series rows included"
        + (f"; bug-fix reruns ({meta['rerun']}) are judged across their first job's rows instead "
           f"(`{meta['cap_from']}`), their new p in place of the old"
           if meta["rerun"] and meta["cap_from"] else "") + ".", "",
        "| Ledger | Signal | Variant | Horizon | Status | Gate reached | Gate 2 t | Find | Result |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    now_rows = {r["id"]: r for r in ledger.read_rows(ledger_path)}
    for r in (now_rows[x["id"]] for x in rows):
        info = g2.get(r["id"], {})
        t = f"{info['t']:.2f}" if "t" in info else "n/a"
        find = {True: "yes", False: "no"}.get(info.get("find"), "n/a")
        text = r["result"].replace("|", "/")
        lines.append(f"| {r['id']} | {r['signal']} | {r['variant']} | {r['horizon']} | {r['status']} | "
                     f"{r['gate_reached'] or '-'} | {t} | {find} | {text} |")
    lines += ["", f"Run time so far: {meta['elapsed']:.0f} s.", ""]
    (out / "result.md").write_text("\n".join(lines), encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--out", type=Path, required=True, help="run folder (the job's HKQ_RUN_DIR)")
    parser.add_argument("--table", type=Path, default=DATA_DIR / "table_1d.parquet")
    parser.add_argument("--ledger", type=Path, default=LEDGER_PATH, help="copied, never written")
    parser.add_argument("--news-db", type=Path, default=DEFAULT_DB_PATH)
    parser.add_argument("--round", type=int, default=1, dest="round_no", help="the round's number, for titles")
    parser.add_argument("--asked-by", default=ROUND_ASKED_BY, help="run the rows with this asked_by")
    parser.add_argument("--ids", default="", help="comma-separated ledger ids to run as well")
    parser.add_argument("--skip-family", default="", help="comma-separated families to leave out")
    parser.add_argument("--rerun", default="",
                        help="comma-separated ledger ids holding a result to run again (a bug-fix rerun, no new try)")
    parser.add_argument("--cap-from", type=Path, default=None,
                        help="the first job's gate2.json: the --rerun rows are judged with its false-find cap")
    parser.add_argument("--symbols", type=int, default=None, help="cut to N stocks (half HK, half US)")
    parser.add_argument("--min-periods", type=int, default=0,
                        help="a row with fewer non-overlapping periods fails gate 2 unjudged (round 5: 60)")
    parser.add_argument("--dry-run", action="store_true", help="drop hold-out rows; for a quick check")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    started = time.monotonic()
    args.out.mkdir(parents=True, exist_ok=True)
    ids = {i.strip() for i in args.ids.split(",") if i.strip()}
    skip = {f.strip() for f in args.skip_family.split(",") if f.strip()}
    rerun = {i.strip() for i in args.rerun.split(",") if i.strip()}
    ids |= rerun

    ledger_path = args.out / "signals.csv"
    if not ledger_path.exists():
        shutil.copyfile(args.ledger, ledger_path)
        # Only in the fresh copy, so a resumed job keeps the rerun rows it already finished.
        # The tracked ledger keeps the first result until the report task writes the new one.
        for row_id in sorted(rerun):
            ledger.update_row(row_id, ledger_path, status="planned", gate_reached="", result="")
    for r in select_rows(ledger_path, args.asked_by, ids, skip):
        if r["status"] == "running":  # a stopped job left it half done
            log.info("resume: %s %s/%s/%s runs again", r["id"], r["signal"], r["variant"], r["horizon"])
            ledger.update_row(r["id"], ledger_path, status="planned")

    # One date names every file of the run, also after a resume.
    stamp = args.out / "started_at.txt"
    if not stamp.exists():
        stamp.write_text(datetime.now().astimezone().isoformat(timespec="seconds"), encoding="utf-8")
    now = datetime.fromisoformat(stamp.read_text(encoding="utf-8").strip())

    stocks, indices = load_tables(args.table, args.symbols, args.dry_run, args.news_db)
    dates = pd.to_datetime(stocks["date"])
    meta = {"round": args.round_no, "date": now.date().isoformat(), "dry_run": args.dry_run,
            "table": args.table.name, "rows": len(stocks), "symbols": stocks["symbol"].nunique(),
            "index_rows": len(indices), "indices": indices["symbol"].nunique(),
            "first": dates.min().date(), "last": dates.max().date(), "asked_by": args.asked_by,
            "ids": ", ".join(sorted(ids)), "skip": ", ".join(sorted(skip)),
            "rerun": ", ".join(sorted(rerun)), "cap_from": args.cap_from}
    log.info("table: %s stock rows, %s symbols, %s to %s; %s index rows", meta["rows"], meta["symbols"],
             meta["first"], meta["last"], meta["index_rows"])

    rows = select_rows(ledger_path, args.asked_by, ids, skip)
    log.info("rows: %s (%s planned)", len(rows), sum(r["status"] == "planned" for r in rows))
    g2 = prepass(rows, stocks, indices, args.out / "gate2.json", rerun, args.cap_from, args.min_periods)
    for r in rows:
        if r["status"] != "planned":
            continue
        t0 = time.monotonic()
        run_row(r, stocks, indices, g2, args.out, ledger_path, now, args.round_no)
        done = next(x for x in ledger.read_rows(ledger_path) if x["id"] == r["id"])
        log.info("%s %s/%s/%s: %s at gate %s (%.0f s)", r["id"], r["signal"], r["variant"], r["horizon"],
                 done["status"], done["gate_reached"] or "-", time.monotonic() - t0)
        meta["elapsed"] = time.monotonic() - started
        write_result(args.out, rows, ledger_path, g2, meta)
    meta["elapsed"] = time.monotonic() - started
    write_result(args.out, rows, ledger_path, g2, meta)
    log.info("result: %s", args.out / "result.md")
    return 0


if __name__ == "__main__":
    sys.exit(main())

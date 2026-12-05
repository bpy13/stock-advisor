"""Round 1 of the signals bench (Task 4.2a): every planned round 1 ledger row through the gates.

  python scripts/bench_round.py --out DIR                          # the queue job (bench_round_job.ps1)
  python scripts/bench_round.py --out DIR --symbols 10 --dry-run   # a quick cut, hold-out rows dropped

Everything goes to DIR, nothing tracked changes (Task 4.2b copies the results into the repo):
- `signals.csv`: a copy of the ledger, updated as each row runs (status, gate, result, the
  hold-out opening). A rerun with the same DIR resumes: finished rows stay, a row left
  `running` by a stopped job runs again.
- `<date>-<signal>.md`: the gate reports of every variant and horizon of one signal.
- `gate2.json`: the round's gate-2 t-stats, worked out once before any gate runs.
- `result.md`: one row per ledger row, rewritten after each row.

The round's false-find cap (milestone 3, gate 2): every row's gate-2 t-stat is worked out
first, and the Benjamini-Yekutieli rule at 5% runs across them. A row whose t-stat reaches 3
but is not a find under that rule fails at gate 2 without running the later gates.

Only Hong Kong and US stocks are ranked; index rows (market OTHER) are dropped. A time-series
signal (`cftc_positioning`) is skipped: the gate runner ranks across stocks only.
"""

from __future__ import annotations

import argparse
import json
import logging
import shutil
import sqlite3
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

from stock_advisor.bench import gates, ledger, signals, stats  # noqa: E402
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
STOCK_MARKETS = ("HK", "US")
REPO_STUDY_DIR = "docs/study-results"  # where Task 4.2b puts the per-signal files


def load_table(path: Path, n_symbols: int | None, dry_run: bool, news_db: Path) -> pd.DataFrame:
    table = pd.read_parquet(path)
    table = table[table["market"].isin(STOCK_MARKETS)]
    if n_symbols:
        # Half Hong Kong, half US, so gate 4's per-market check has both.
        keep = []
        for market in STOCK_MARKETS:
            keep += sorted(table.loc[table["market"] == market, "symbol"].unique())[: n_symbols // 2]
        table = table[table["symbol"].isin(keep)]
    if dry_run:
        # A cut run must not see the hold-out: only the real job may open it, once.
        table = table[pd.to_datetime(table["date"]) < pd.Timestamp(HOLDOUT_START)]
    table = table.reset_index(drop=True)
    if news_db.exists():
        conn = sqlite3.connect(f"file:{news_db.as_posix()}?mode=ro", uri=True)
        try:
            events = signals.filing_events(conn)
        finally:
            conn.close()
    else:
        log.warning("no news store at %s: filing_8k scores are all 0", news_db)
        events = pd.DataFrame(columns=["symbol", "public_at", "items"])
    return signals.add_filing_column(table, events)


def round_rows(ledger_path: Path) -> list[dict]:
    return [r for r in ledger.read_rows(ledger_path) if r["asked_by"] == ROUND_ASKED_BY]


def gate2_tstat(signal: signals.Signal, variant: str, horizon: str, table: pd.DataFrame) -> float:
    """The same t-stat gate 2 computes (`gates.run_gates`), without touching the ledger."""
    scores = signal.variants[variant](table, horizon)
    insample, _ = gates.split_holdout(table, horizon)
    panel = gates.non_overlapping(gates.make_panel(insample, scores, horizon), horizon)
    ic = stats.rank_ic(panel.score, panel.fwd)
    if int((~np.isnan(ic)).sum()) < 3:
        raise gates.GateError("fewer than 3 periods with a rank IC")
    return float(stats.newey_west_tstat(ic, lag=1)[2])


def prepass(rows: list[dict], table: pd.DataFrame, path: Path) -> dict:
    """Gate-2 t-stat of every row and whether it is a find under the round's cap; saved once."""
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    out: dict = {}
    for r in rows:
        signal = signals.get(r["signal"])
        if signal.time_series:
            continue
        try:
            t = gate2_tstat(signal, r["variant"], r["horizon"], table)
        except gates.GateError as exc:
            out[r["id"]] = {"error": str(exc)}
            continue
        out[r["id"]] = {"t": t, "p": float(sps.norm.sf(t)) if np.isfinite(t) else 1.0}
    ids = [i for i, v in out.items() if "p" in v]
    finds = stats.benjamini_yekutieli(np.array([out[i]["p"] for i in ids]), GATE_FALSE_FINDS)
    for i, find in zip(ids, finds):
        out[i]["find"] = bool(find)
    path.write_text(json.dumps(out, indent=1), encoding="utf-8")
    return out


def append_report(signal_file: Path, report: Path, title: str) -> None:
    text = report.read_text(encoding="utf-8").replace("\n# ", "\n## ")
    if text.startswith("# "):
        text = "#" + text
    if not signal_file.exists():
        signal_file.write_text(f"# Round 1 gate reports: {title}\n\n", encoding="utf-8")
    with signal_file.open("a", encoding="utf-8") as handle:
        handle.write(text.rstrip() + "\n\n")


def run_row(row: dict, table: pd.DataFrame, g2: dict, out: Path, ledger_path: Path, now: datetime) -> None:
    signal = signals.get(row["signal"])
    signal_file = out / f"{now.date().isoformat()}-{signal.name}.md"
    repo_path = f"{REPO_STUDY_DIR}/{signal_file.name}"
    if signal.time_series:
        ledger.update_row(row["id"], ledger_path, status="skipped",
                          result="time-series signal: the gate runner ranks across stocks only")
        return
    info = g2.get(row["id"], {})
    if "error" in info:
        ledger.update_row(row["id"], ledger_path, status="skipped", result=f"cannot run: {info['error']}")
        return
    if info.get("t", -np.inf) >= GATE_T_STAT and not info.get("find"):
        summary = (f"g2 mean rank IC t-stat: t = {info['t']:.2f}, but not a find under the round's "
                   f"false-find cap (Benjamini-Yekutieli {GATE_FALSE_FINDS:.0%})")
        ledger.update_row(row["id"], ledger_path, status="failed", gate_reached="2", result=summary,
                          report_path=repo_path)
        if not signal_file.exists():
            signal_file.write_text(f"# Round 1 gate reports: {signal.name}\n\n", encoding="utf-8")
        with signal_file.open("a", encoding="utf-8") as handle:
            handle.write(f"## {signal.name} / {row['variant']} / {row['horizon']} (ledger {row['id']})\n\n"
                         f"**Stopped at gate 2: failed.** {summary}.\n\n")
        return
    run_dir = out / "runs" / row["id"]
    try:
        result = gates.run_gates(signal, row["variant"], row["horizon"], table, ledger_path, run_dir,
                                 now=now)
    except gates.GateError as exc:
        ledger.update_row(row["id"], ledger_path, status="skipped", result=f"cannot run: {exc}")
        return
    append_report(signal_file, result.report_path, signal.name)
    ledger.update_row(row["id"], ledger_path, report_path=repo_path)


def write_result(out: Path, ledger_path: Path, g2: dict, meta: dict) -> None:
    lines = [f"# Round 1, price and slow signals ({meta['date']})", ""]
    if meta["dry_run"]:
        lines += [f"**Dry run:** {meta['symbols']} symbols, rows before the hold-out only "
                  f"({HOLDOUT_START}); not a result.", ""]
    lines += [
        f"Table `{meta['table']}`: {meta['rows']:,} rows, {meta['symbols']} symbols (HK and US stocks; "
        f"index rows dropped), {meta['first']} to {meta['last']}. Hold-out from {HOLDOUT_START}. "
        f"Ledger copy: `signals.csv` in this folder.", "",
        gates.UNIVERSE_NOTE, "",
        "1-hour tests: none in this round; no hourly table existed when Task 4.1 wrote the ledger rows.", "",
        f"Gate 2 false-find cap: Benjamini-Yekutieli at {GATE_FALSE_FINDS:.0%} across the "
        f"{sum('p' in v for v in g2.values())} rows with a t-stat (one-sided p).", "",
        "| Ledger | Signal | Variant | Horizon | Status | Gate reached | Gate 2 t | Find | Result |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for r in round_rows(ledger_path):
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
    parser.add_argument("--symbols", type=int, default=None, help="cut to N symbols (half HK, half US)")
    parser.add_argument("--dry-run", action="store_true", help="drop hold-out rows; for a quick check")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    started = time.monotonic()
    args.out.mkdir(parents=True, exist_ok=True)

    ledger_path = args.out / "signals.csv"
    if not ledger_path.exists():
        shutil.copyfile(args.ledger, ledger_path)
    for r in round_rows(ledger_path):
        if r["status"] == "running":  # a stopped job left it half done
            log.info("resume: %s %s/%s/%s runs again", r["id"], r["signal"], r["variant"], r["horizon"])
            ledger.update_row(r["id"], ledger_path, status="planned")

    # One date names every file of the run, also after a resume.
    stamp = args.out / "started_at.txt"
    if not stamp.exists():
        stamp.write_text(datetime.now().astimezone().isoformat(timespec="seconds"), encoding="utf-8")
    now = datetime.fromisoformat(stamp.read_text(encoding="utf-8").strip())

    table = load_table(args.table, args.symbols, args.dry_run, args.news_db)
    dates = pd.to_datetime(table["date"])
    meta = {"date": now.date().isoformat(), "dry_run": args.dry_run, "table": args.table.name,
            "rows": len(table), "symbols": table["symbol"].nunique(),
            "first": dates.min().date(), "last": dates.max().date()}
    log.info("table: %s rows, %s symbols, %s to %s", meta["rows"], meta["symbols"], meta["first"], meta["last"])

    rows = round_rows(ledger_path)
    g2 = prepass(rows, table, args.out / "gate2.json")
    for r in rows:
        if r["status"] != "planned":
            continue
        t0 = time.monotonic()
        run_row(r, table, g2, args.out, ledger_path, now)
        done = next(x for x in ledger.read_rows(ledger_path) if x["id"] == r["id"])
        log.info("%s %s/%s/%s: %s at gate %s (%.0f s)", r["id"], r["signal"], r["variant"], r["horizon"],
                 done["status"], done["gate_reached"] or "-", time.monotonic() - t0)
        meta["elapsed"] = time.monotonic() - started
        write_result(args.out, ledger_path, g2, meta)
    meta["elapsed"] = time.monotonic() - started
    write_result(args.out, ledger_path, g2, meta)
    log.info("result: %s", args.out / "result.md")
    return 0


if __name__ == "__main__":
    sys.exit(main())

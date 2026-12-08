"""What large funds hold of each US watchlist stock, per quarter, from the SEC's Form 13F data sets.

Source: sec.gov/data-research/sec-markets-data/form-13f-data-sets, one zip per filing window
(calendar quarters to 2023, then three-month windows ending Feb, May, Aug and Nov). Each zip holds
every 13F filed in its window: SUBMISSION.tsv (filing date, form, filer CIK, period), COVERPAGE.tsv
(amendment flag and type) and INFOTABLE.tsv (one row per holding, named by CUSIP). The SEC allows
scripted use with a declared User-Agent and at most 10 requests a second ("Accessing EDGAR Data").

13F names securities by CUSIP, not ticker. The CUSIP to ticker match comes from the SEC's
fails-to-deliver files (sec.gov/data-research/sec-markets-data/fails-deliver-data, same terms),
which give CUSIP and symbol side by side twice a month. A CUSIP takes the symbol it had in the
latest file that lists it (`cusip_map`, `assign_cusips`).

Rules (plan 2026-12-08 round 20, Task 1.1):
- A fund is a filer CIK. Two original reports of one fund for one quarter count once: the later
  replaces the earlier from its own filing date.
- An amendment changes the numbers only from its own filing date. A restatement replaces the
  fund's report for that quarter; a "new holdings" amendment adds to it. An amendment or report
  with no holdings rows at all (a cover-page fix) changes nothing.
- Only share rows count (`SH`, no put or call). Rows of one fund for one stock are summed.

`quarter_versions` gives one row per stock, quarter and date the numbers changed (`known_on`):
the count of funds and the shares they held, from the reports filed on or before that date, plus
the quarter's first and median filing date of the funds' first reports holding the stock.
"""

from __future__ import annotations

import json
import logging
import re
import zipfile
from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple

import pandas as pd

log = logging.getLogger(__name__)

DATASET_PAGE = "https://www.sec.gov/data-research/sec-markets-data/form-13f-data-sets"
FTD_PAGE = "https://www.sec.gov/data-research/sec-markets-data/fails-deliver-data"
SEC_HOST = "https://www.sec.gov"
FIRST_PERIOD = pd.Timestamp("2013-03-31")  # the first data set (2013 Q2 filings) reports Q1 2013
CARRY_GAP_DAYS = 365  # an older CUSIP joins a ticker's chain only if it ends this close to the next
CHUNK_ROWS = 1_000_000

REPORT_COLUMNS = ["accession", "cik", "period", "filed", "kind", "entries"]
HOLDING_COLUMNS = ["accession", "symbol", "shares"]
VERSION_COLUMNS = ["symbol", "period", "known_on", "funds", "shares", "first_filed", "median_filed"]


def dataset_links(page_html: str) -> List[str]:
    """Absolute URLs of every 13F data-set zip on the SEC page, oldest window first."""
    paths = sorted(set(re.findall(r'href="(/files/[^"]*form13f\.zip)"', page_html)), key=window_end)
    return [SEC_HOST + p for p in paths]


def window_end(name: str) -> date:
    """Last day of a data set's filing window, from its file name (`2013q2_...` or `01jun2024-31aug2024_...`)."""
    stem = name.rsplit("/", 1)[-1]
    m = re.match(r"(\d{4})q([1-4])_", stem)
    if m:
        year, q = int(m.group(1)), int(m.group(2))
        return (pd.Timestamp(year=year, month=3 * q, day=1) + pd.offsets.MonthEnd(0)).date()
    m = re.match(r"\d{2}[a-z]{3}\d{4}-(\d{2}[a-z]{3}\d{4})_", stem)
    if not m:
        raise ValueError(f"not a 13F data-set name: {stem}")
    return pd.to_datetime(m.group(1), format="%d%b%Y").date()


def ftd_links(page_html: str, first_year: int = 2013) -> List[str]:
    """One fails-to-deliver file per quarter-end month (the first half) from `first_year`, plus the
    newest file: enough to see every CUSIP a large stock has used."""
    found = {}
    for path in set(re.findall(r'href="(/files/[^"]*cnsfails(\d{6})([ab])\.zip)"', page_html)):
        found[path[1] + path[2]] = path[0]
    keys = sorted(k for k in found if int(k[:4]) >= first_year)
    chosen = [k for k in keys if k[4:6] in ("03", "06", "09", "12") and k[6] == "a"]
    if keys and keys[-1] not in chosen:
        chosen.append(keys[-1])
    return [SEC_HOST + found[k] for k in chosen]


class MissingMember(Exception):
    """A data-set archive lacks a file the loader needs."""


def _member(z: zipfile.ZipFile, name: str) -> zipfile.ZipInfo:
    """The member whose base name is `name`, ignoring folders and letter case.

    Some SEC data sets keep their files in a sub-folder (01jun2025-31aug2025: "01JUN2025-31AUG2025_form13f/").
    """
    for info in z.infolist():
        if not info.is_dir() and info.filename.rsplit("/", 1)[-1].lower() == name.lower():
            return info
    raise MissingMember(f"no {name} in the archive")


def read_ftd(path: Path, seen_on: date) -> pd.DataFrame:
    """CUSIP, symbol and description of every row of one fails-to-deliver zip."""
    with zipfile.ZipFile(path) as z:
        with z.open(next(i for i in z.infolist() if not i.is_dir())) as f:
            frame = pd.read_csv(f, sep="|", dtype=str, usecols=[1, 2, 4], encoding="latin-1",
                                on_bad_lines="skip", keep_default_na=False)
    frame.columns = ["cusip", "symbol", "description"]
    frame = frame[(frame.cusip.str.len() == 9) & (frame.symbol != "")]
    frame = frame.assign(cusip=frame.cusip.str.upper(), seen_on=pd.Timestamp(seen_on))
    return frame.drop_duplicates("cusip")


def cusip_map(files: Iterable[pd.DataFrame]) -> pd.DataFrame:
    """One row per CUSIP: the symbol and description of its latest sighting, first and last seen."""
    rows = pd.concat(list(files), ignore_index=True).sort_values("seen_on")
    span = rows.groupby("cusip").seen_on.agg(first_seen="min", last_seen="max")
    latest = rows.drop_duplicates("cusip", keep="last").set_index("cusip")[["symbol", "description"]]
    return latest.join(span).reset_index()


def _norm(symbol: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", symbol.upper())


@dataclass
class Match:
    cusip_symbol: Dict[str, str]  # CUSIP -> watchlist ticker
    unmatched: List[str]  # watchlist tickers with no CUSIP
    dropped: List[Tuple[str, str]]  # (ticker, CUSIP) of an older company that used the ticker
    classes: List[Tuple[str, str]]  # (ticker, CUSIP) of another share class added to the ticker


def assign_cusips(cusips: pd.DataFrame, symbols: Iterable[str]) -> Match:
    """Match watchlist tickers to CUSIPs.

    A ticker gets every CUSIP whose latest symbol is the ticker (punctuation ignored: BRK-B is
    BRK.B), newest first; an older CUSIP is kept only if it was last seen within a year of the next
    one's first sighting, so a company that once used the ticker years ago (old Dell, old SanDisk)
    is dropped. A ticker with a class suffix (BRK-B) also gets the other classes of its company:
    same issuer (first six CUSIP characters), symbol of the root plus one class letter (BRK.A,
    not a preferred 'BRK PR'), when the watchlist holds no
    other ticker of that company.
    """
    symbols = list(symbols)
    by_norm = {_norm(s): s for s in symbols}
    frame = cusips.assign(norm=cusips.symbol.map(_norm))
    out: Dict[str, str] = {}
    unmatched, dropped, classes = [], [], []
    for norm, ticker in by_norm.items():
        own = frame[frame.norm == norm].sort_values("last_seen", ascending=False)
        if own.empty:
            unmatched.append(ticker)
            continue
        floor = None
        for row in own.itertuples():
            if floor is not None and (floor - row.last_seen).days > CARRY_GAP_DAYS:
                dropped.append((ticker, row.cusip))
                continue
            out[row.cusip] = ticker
            floor = row.first_seen if floor is None else min(floor, row.first_seen)
    for ticker in symbols:
        root = re.split(r"[-.]", ticker)[0] if re.search(r"[-.]", ticker) else None
        if not root:
            continue
        issuers = {c[:6] for c, t in out.items() if t == ticker}
        others = frame[frame.cusip.str[:6].isin(issuers) & ~frame.cusip.isin(out)
                       & frame.norm.str.fullmatch(_norm(root) + "[A-Z]") & ~frame.norm.isin(by_norm)]
        for cusip in others.cusip:
            out[cusip] = ticker
            classes.append((ticker, cusip))
    return Match(out, sorted(unmatched), dropped, classes)


def _date(col: pd.Series) -> pd.Series:
    return pd.to_datetime(col, format="%d-%b-%Y", errors="coerce")


def parse_dataset(zip_path: Path, cusip_symbol: Dict[str, str]) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """(reports, holdings) of one data-set zip.

    reports: every 13F-HR and 13F-HR/A filed in the window: accession, cik, period, filed, kind
    ('original', 'restatement', 'new_holdings') and entries (holdings rows of any security).
    holdings: shares per report and watchlist ticker (share rows only, puts and calls left out).
    """
    with zipfile.ZipFile(zip_path) as z:
        sub = pd.read_csv(z.open(_member(z, "SUBMISSION.tsv")), sep="\t", dtype=str, keep_default_na=False)
        cover = pd.read_csv(z.open(_member(z, "COVERPAGE.tsv")), sep="\t", dtype=str, keep_default_na=False,
                            usecols=["ACCESSION_NUMBER", "ISAMENDMENT", "AMENDMENTTYPE"])
        entries: Dict[str, int] = defaultdict(int)
        parts = []
        with z.open(_member(z, "INFOTABLE.tsv")) as f:
            for chunk in pd.read_csv(f, sep="\t", dtype=str, keep_default_na=False, chunksize=CHUNK_ROWS,
                                     usecols=["ACCESSION_NUMBER", "CUSIP", "SSHPRNAMT", "SSHPRNAMTTYPE",
                                              "PUTCALL"], quoting=3):
                for acc, n in chunk.ACCESSION_NUMBER.value_counts().items():
                    entries[acc] += int(n)
                chunk = chunk[(chunk.SSHPRNAMTTYPE.str.upper() == "SH") & (chunk.PUTCALL == "")]
                symbol = chunk.CUSIP.str.upper().map(cusip_symbol)
                keep = chunk[symbol.notna()]
                parts.append(pd.DataFrame({
                    "accession": keep.ACCESSION_NUMBER, "symbol": symbol[symbol.notna()],
                    "shares": pd.to_numeric(keep.SSHPRNAMT, errors="coerce").fillna(0.0)}))
    sub = sub[sub.SUBMISSIONTYPE.isin(["13F-HR", "13F-HR/A"])].merge(
        cover.drop_duplicates("ACCESSION_NUMBER"), on="ACCESSION_NUMBER", how="left").fillna("")
    amended = (sub.SUBMISSIONTYPE == "13F-HR/A") | (sub.ISAMENDMENT.str.upper().isin(["Y", "TRUE", "1"]))
    adds = sub.AMENDMENTTYPE.str.upper().str.contains("NEW")
    kind = pd.Series("original", index=sub.index).mask(amended, "restatement").mask(amended & adds, "new_holdings")
    reports = pd.DataFrame({
        "accession": sub.ACCESSION_NUMBER, "cik": sub.CIK.str.lstrip("0"),
        "period": _date(sub.PERIODOFREPORT), "filed": _date(sub.FILING_DATE), "kind": kind,
        "entries": sub.ACCESSION_NUMBER.map(entries).fillna(0).astype(int)})
    reports = reports.dropna(subset=["period", "filed"]).reset_index(drop=True)
    holdings = (pd.concat(parts, ignore_index=True) if parts
                else pd.DataFrame(columns=HOLDING_COLUMNS))
    holdings = holdings.groupby(["accession", "symbol"], as_index=False).shares.sum()
    return reports[REPORT_COLUMNS], holdings[HOLDING_COLUMNS]


def quarter_versions(reports: pd.DataFrame, holdings: pd.DataFrame,
                     first_period: pd.Timestamp = FIRST_PERIOD) -> pd.DataFrame:
    """One row per stock, quarter and date its numbers changed (see the module docstring)."""
    reports = reports[(reports.period >= first_period) & (reports.entries > 0)]
    reports = reports.drop_duplicates("accession").sort_values(["period", "filed", "accession"])
    # One quarter at a time, so only that quarter's holdings sit in Python dicts.
    period_of = reports.set_index("accession").period
    held_rows = holdings[holdings.accession.isin(period_of.index)]
    held_by_period = held_rows.groupby(held_rows.accession.map(period_of).values, sort=False).indices
    rows = []
    for period, group in reports.groupby("period", sort=True):
        by_acc: Dict[str, Dict[str, float]] = defaultdict(dict)
        part = held_rows.iloc[held_by_period.get(period, [])]
        for acc, sym, sh in zip(part.accession.astype(str), part.symbol.astype(str), part.shares):
            by_acc[acc][sym] = by_acc[acc].get(sym, 0.0) + float(sh)
        state: Dict[str, Tuple[Optional[str], List[str]]] = {}  # cik -> (base report, added reports)
        held: Dict[str, Dict[str, float]] = {}  # cik -> its current holdings
        funds: Dict[str, int] = defaultdict(int)
        shares: Dict[str, float] = defaultdict(float)
        for filed, day in group.groupby("filed", sort=True):
            touched = set()
            for acc, cik, kind in day[["accession", "cik", "kind"]].itertuples(index=False):
                base, added = state.get(cik, (None, []))
                state[cik] = (base, added + [acc]) if kind == "new_holdings" else (acc, [])
                base, added = state[cik]
                new: Dict[str, float] = dict(by_acc.get(base, {})) if base else {}
                for a in added:
                    for sym, sh in by_acc.get(a, {}).items():
                        new[sym] = new.get(sym, 0.0) + sh
                old = held.get(cik, {})
                for sym in set(old) | set(new):
                    funds[sym] += (sym in new) - (sym in old)
                    shares[sym] += new.get(sym, 0.0) - old.get(sym, 0.0)
                    touched.add(sym)
                held[cik] = new
            rows.extend((sym, period, filed, funds[sym], shares[sym]) for sym in sorted(touched))
    out = pd.DataFrame(rows, columns=VERSION_COLUMNS[:5])
    # Same date, several reports: the last row of the day stands; drop rows that changed nothing.
    out = out.drop_duplicates(["symbol", "period", "known_on"], keep="last")
    out = out[out.groupby(["symbol", "period"])[["funds", "shares"]].diff().ne(0).any(axis=1)]
    return out.merge(filing_dates(reports, holdings), on=["symbol", "period"], how="left")[VERSION_COLUMNS] \
        .sort_values(["symbol", "period", "known_on"], ignore_index=True)


def filing_dates(reports: pd.DataFrame, holdings: pd.DataFrame) -> pd.DataFrame:
    """First and median filing date of each fund's first original report holding the stock."""
    first = (reports[reports.kind == "original"].sort_values("filed")
             .drop_duplicates(["cik", "period"])[["accession", "period", "filed"]])
    joined = first.merge(holdings[holdings.shares > 0], on="accession")
    joined = joined.assign(day=joined.filed.values.astype("datetime64[D]").astype("int64"))
    agg = joined.groupby(["symbol", "period"]).agg(first_filed=("filed", "min"), median_day=("day", "median"))
    agg["median_filed"] = pd.to_datetime(agg.median_day.astype("int64"), unit="D")
    return agg.drop(columns="median_day").reset_index()


def stem(url: str) -> str:
    return url.rsplit("/", 1)[-1].removesuffix(".zip")


def load_sets(links: Iterable[str], out_dir: Path, download, cusip_symbol: Dict[str, str]) -> dict:
    """Parse each data set not yet stored into `out_dir/sets/<stem>.{reports,holdings}.parquet`.

    `download(url, path)` writes the zip to `path`; the zip is deleted once read. A stored data
    set is skipped, so a stopped run resumes where it stopped. A set missing a needed file is
    skipped and named in "failed" (one bad set must not end the run). Returns counts for the status file.

    Stored sets keep only the CUSIPs matched when they were parsed (`sets/cusips.json`). A CUSIP
    matched since (a stock added to the watchlist) has no rows in them: it is named in
    "missing_cusips", with a warning, until `sets/` is deleted and reloaded.
    """
    sets = out_dir / "sets"
    sets.mkdir(parents=True, exist_ok=True)
    parsed_with = sets / "cusips.json"
    if not parsed_with.exists():
        parsed_with.write_text(json.dumps(sorted(cusip_symbol)), encoding="utf-8")
    missing = sorted(set(cusip_symbol) - set(json.loads(parsed_with.read_text(encoding="utf-8"))))
    if missing:
        log.warning("stored data sets were parsed without CUSIPs %s; delete %s to reload them", missing, sets)
    done, skipped, failed, peak = [], [], {}, 0
    for url in links:
        name = stem(url)
        rep, hold = sets / f"{name}.reports.parquet", sets / f"{name}.holdings.parquet"
        if rep.exists() and hold.exists():
            skipped.append(name)
            continue
        zip_path = out_dir / f"{name}.zip"
        download(url, zip_path)
        peak = max(peak, zip_path.stat().st_size)
        try:
            reports, holdings = parse_dataset(zip_path, cusip_symbol)
        except MissingMember as e:
            failed[name] = str(e)
            zip_path.unlink()
            log.warning("data set %s skipped: %s", name, e)
            continue
        holdings.to_parquet(hold, index=False)
        reports.to_parquet(rep, index=False)  # written last: its presence marks the set done
        zip_path.unlink()
        done.append(name)
        log.info("data set %s: %d reports, %d holding rows", name, len(reports), len(holdings))
    return {"loaded": done, "skipped": skipped, "failed": failed, "largest_zip_bytes": peak,
            "missing_cusips": missing}


def read_sets(out_dir: Path) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """Every stored data set's reports and holdings, joined."""
    sets = sorted((out_dir / "sets").glob("*.reports.parquet"))
    reports = pd.concat([pd.read_parquet(p) for p in sets], ignore_index=True)
    holdings = pd.concat([pd.read_parquet(str(p).replace(".reports.", ".holdings.")) for p in sets],
                         ignore_index=True)
    # About 20 million rows over all sets: categories keep the strings small.
    return reports, holdings.astype({"accession": "category", "symbol": "category"})

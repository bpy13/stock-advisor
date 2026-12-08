"""Does a drop in customer-review tone lead a brand's sales and share price? (Task R7a, idea 22)

Data, all free:
- **Reviews.** Amazon Reviews 2023 (McAuley lab, UCSD; Hugging Face `McAuley-Lab/Amazon-Reviews-2023`),
  one category at a time. The product file maps each product to its `store` (the brand); the
  review file is then streamed and only the chosen brands' reviews are kept. Nothing raw is
  stored: per brand and month, the review count, mean stars and up to ``SAMPLE_PER_MONTH``
  review texts for tone scoring. The data stops in September 2023. A big category is tens of
  GB, so this runs as a queue job (`ideas.enqueue`), never inside a command the owner waits on.
- **Tone.** A small local text model (DistilBERT fine-tuned on SST-2, through `transformers`)
  scores each sampled text from -1 to +1; star tone is (stars - 3) / 2 as a check.
- **Sales.** Quarterly revenue from SEC EDGAR company facts (XBRL), with the fourth quarter
  taken as the year minus the three quarters when only the year is reported.
- **Prices.** Yahoo daily closes through `market_data` (the brand and SPY).

Test, per brand and calendar quarter q: tone change = tone in q minus its mean over the four
quarters before. Does it predict (1) the change in year-on-year sales growth from q to q+1
(the part of growth not already known) and (2) the brand's return over SPY in q+1? Measured by
rank correlation over all brand-quarters, whole period and both halves, with a permutation
p-value; the fair baseline for returns is last quarter's return (momentum). A picture compares
holding, each quarter, the brands whose tone did not fall against holding all of them.
"""
from __future__ import annotations

import json
import logging
import random
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterable, Optional

import numpy as np
import pandas as pd

from stock_advisor.proven import BENCH_UNTESTED

log = logging.getLogger(__name__)

HF_BASE = "https://huggingface.co/datasets/McAuley-Lab/Amazon-Reviews-2023/resolve/main/raw/"
REVIEWS_URL = HF_BASE + "review_categories/{category}.jsonl"
META_URL = HF_BASE + "meta_categories/meta_{category}.jsonl"
COMPANYFACTS_URL = "https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json"
TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"
TONE_MODEL = "distilbert/distilbert-base-uncased-finetuned-sst-2-english"
DATA_ENDS = "2023-09"
SAMPLE_PER_MONTH = 100
MIN_REVIEWS_PER_QUARTER = 30
REVENUE_TAGS = ("RevenueFromContractWithCustomerExcludingAssessedTax", "Revenues",
                "SalesRevenueNet", "SalesRevenueGoodsNet")
CATEGORY_RE = re.compile(r"^[A-Za-z_]+$")
_STORE_RE = re.compile(r'"store":\s*"((?:[^"\\]|\\.)*)"')
_PARENT_RE = re.compile(r'"parent_asin":\s*"([^"]+)"')


@dataclass
class Brand:
    name: str
    ticker: str
    stores: list
    category: str


# ---- reviews --------------------------------------------------------------------------------------


def _lines(url: str, session=None) -> Iterable[str]:
    import requests

    http = session or requests.Session()
    with http.get(url, stream=True, timeout=120) as response:
        response.raise_for_status()
        for raw in response.iter_lines(chunk_size=1 << 20):
            if raw:
                yield raw.decode("utf-8", errors="replace")


def map_products(lines: Iterable[str], brands: list[Brand]) -> dict[str, str]:
    """parent_asin -> brand name, for products whose store matches a brand (case-insensitive)."""
    by_store = {s.strip().lower(): b.name for b in brands for s in b.stores}
    out = {}
    for line in lines:
        m = _STORE_RE.search(line)
        if not m or m.group(1).strip().lower() not in by_store:
            continue
        p = _PARENT_RE.search(line)
        if p:
            out[p.group(1)] = by_store[m.group(1).strip().lower()]
    return out


def aggregate_reviews(lines: Iterable[str], products: dict[str, str],
                      seed: int = 0) -> dict[tuple[str, str], dict]:
    """(brand, 'YYYY-MM') -> {n, stars_sum, texts}; texts is a reservoir sample of the month."""
    rng, out = random.Random(seed), {}
    for line in lines:
        p = _PARENT_RE.search(line)
        if not p or p.group(1) not in products:
            continue
        r = json.loads(line)
        month = pd.Timestamp(int(r["timestamp"]), unit="ms").strftime("%Y-%m")
        cell = out.setdefault((products[p.group(1)], month), {"n": 0, "stars_sum": 0.0, "texts": []})
        cell["n"] += 1
        cell["stars_sum"] += float(r.get("rating") or 0)
        text = f"{r.get('title') or ''}. {r.get('text') or ''}"[:512]
        if len(cell["texts"]) < SAMPLE_PER_MONTH:
            cell["texts"].append(text)
        else:
            k = rng.randrange(cell["n"])
            if k < SAMPLE_PER_MONTH:
                cell["texts"][k] = text
    return out


def local_tone_scorer() -> Callable[[list[str]], list[float]]:
    """DistilBERT SST-2 on the CPU: each text to P(positive) * 2 - 1."""
    from transformers import pipeline

    clf = pipeline("sentiment-analysis", model=TONE_MODEL, truncation=True, max_length=256)

    def score(texts: list[str]) -> list[float]:
        res = clf(texts, batch_size=32)
        return [r["score"] * 2 - 1 if r["label"] == "POSITIVE" else 1 - r["score"] * 2 for r in res]
    return score


def monthly_tone(cells: dict[tuple[str, str], dict],
                 scorer: Callable[[list[str]], list[float]]) -> pd.DataFrame:
    """Rows brand, month, n, star_tone, text_tone."""
    rows = []
    for (brand, month), c in sorted(cells.items()):
        scores = scorer(c["texts"]) if c["texts"] else []
        rows.append({"brand": brand, "month": month, "n": c["n"],
                     "star_tone": (c["stars_sum"] / c["n"] - 3) / 2,
                     "text_tone": float(np.mean(scores)) if scores else np.nan})
    return pd.DataFrame(rows, columns=["brand", "month", "n", "star_tone", "text_tone"])


def load_tone(brands: list[Brand], cache_dir: Path, session=None,
              scorer_factory: Callable = local_tone_scorer) -> pd.DataFrame:
    """Monthly tone per brand, from the cache or by streaming each category once."""
    cache_dir.mkdir(parents=True, exist_ok=True)
    frames = []
    for category in sorted({b.category for b in brands}):
        if not CATEGORY_RE.match(category):
            raise ValueError(f"bad Amazon category {category!r}")
        group = [b for b in brands if b.category == category]
        key = "-".join(sorted(re.sub(r"\W", "", b.name) for b in group))[:80]
        cache = cache_dir / f"tone-{category}-{key}.csv"
        if cache.exists():
            frames.append(pd.read_csv(cache))
            continue
        products_file = cache_dir / f"products-{category}-{key}.json"
        if products_file.exists():
            products = json.loads(products_file.read_text(encoding="utf-8"))
        else:
            log.info("reading product file of %s", category)
            products = map_products(_lines(META_URL.format(category=category), session), group)
            products_file.write_text(json.dumps(products), encoding="utf-8")
        log.info("%s: %d products of %d brands; reading reviews", category, len(products), len(group))
        cells = aggregate_reviews(_lines(REVIEWS_URL.format(category=category), session), products)
        tone = monthly_tone(cells, scorer_factory())
        tone.to_csv(cache, index=False)
        frames.append(tone)
    return pd.concat(frames, ignore_index=True) if frames else monthly_tone({}, lambda t: [])


# ---- sales ----------------------------------------------------------------------------------------


def quarterly_revenue(facts: dict) -> pd.Series:
    """Quarterly revenue indexed by period end, from an EDGAR companyfacts document."""
    gaap = facts.get("facts", {}).get("us-gaap", {})
    rows = {}
    for tag in reversed(REVENUE_TAGS):  # earlier tags in the list win on the same period
        for f in gaap.get(tag, {}).get("units", {}).get("USD", []):
            if "start" in f:
                rows[(f["start"], f["end"])] = float(f["val"])
    periods = pd.DataFrame([(pd.Timestamp(s), pd.Timestamp(e), v) for (s, e), v in rows.items()],
                           columns=["start", "end", "val"])
    if periods.empty:
        return pd.Series(dtype=float)
    days = (periods["end"] - periods["start"]).dt.days
    quarters = periods[(days >= 80) & (days <= 100)].set_index("end")["val"]
    for _, year in periods[(days >= 350) & (days <= 380)].iterrows():
        inside = periods[(days >= 80) & (days <= 100) & (periods["start"] >= year["start"])
                         & (periods["end"] <= year["end"])]
        if len(inside) == 3 and year["end"] not in quarters.index:
            quarters.loc[year["end"]] = year["val"] - inside["val"].sum()
    return quarters.sort_index()


def load_revenue(ticker: str, email: str, session=None) -> pd.Series:
    from stock_advisor.news.sources import PoliteSession

    if not email:
        raise ValueError("SEC_CONTACT_EMAIL is not set (the SEC requires a contact in the User-Agent)")
    http = session or PoliteSession(user_agent=f"stock_advisor {email}", min_delay=0.15)
    ciks = {r["ticker"].upper(): int(r["cik_str"]) for r in http.get(TICKERS_URL).json().values()}
    if ticker.upper() not in ciks:
        raise ValueError(f"{ticker} is not in the SEC ticker list")
    return quarterly_revenue(http.get(COMPANYFACTS_URL.format(cik=ciks[ticker.upper()])).json())


def yoy_growth_by_quarter(revenue: pd.Series) -> pd.Series:
    """Year-on-year growth per calendar quarter of the period end."""
    q = _full(revenue.groupby(revenue.index.to_period("Q")).last())
    return (q / q.shift(4) - 1).dropna()


def _full(s: pd.Series) -> pd.Series:
    """The series on every quarter from its first to its last, so shift(k) moves k quarters."""
    if s.empty:
        return s
    return s.reindex(pd.period_range(s.index.min(), s.index.max(), freq="Q"))


# ---- test -----------------------------------------------------------------------------------------


def quarterly_panel(tone: pd.DataFrame, revenue: dict[str, pd.Series],
                    closes: pd.DataFrame, brands: list[Brand], column: str = "text_tone") -> pd.DataFrame:
    """One row per brand-quarter: tone change, sales-growth change next quarter, returns."""
    market = closes["SPY"].resample("QE").last().pct_change()
    market.index = market.index.to_period("Q")
    rows = []
    for b in brands:
        t = tone[tone["brand"] == b.name].copy()
        if t.empty or b.ticker not in closes:
            log.warning("%s (%s) skipped: %s", b.name, b.ticker,
                        "no reviews matched its stores" if t.empty else "no prices")
            continue
        t["q"] = pd.PeriodIndex(t["month"], freq="M").asfreq("Q")
        t["w"] = t[column] * t["n"]
        g = t.groupby("q").agg(n=("n", "sum"), w=("w", "sum"))
        g = g.reindex(pd.period_range(g.index.min(), g.index.max(), freq="Q"))
        level = (g["w"] / g["n"]).where(g["n"] >= MIN_REVIEWS_PER_QUARTER)
        change = level - level.shift(1).rolling(4, min_periods=3).mean()
        ret = closes[b.ticker].dropna().resample("QE").last().pct_change()
        ret.index = ret.index.to_period("Q")
        excess = ret - market.reindex(ret.index)
        growth = yoy_growth_by_quarter(revenue.get(b.ticker, pd.Series(dtype=float)))
        frame = pd.DataFrame({"tone_change": change})
        growth, excess, ret = _full(growth), _full(excess), _full(ret)
        frame["growth_change_next"] = (growth.shift(-1) - growth).reindex(frame.index)
        frame["excess_next"] = excess.shift(-1).reindex(frame.index)
        frame["excess_now"] = excess.reindex(frame.index)
        frame["ret_next"] = ret.shift(-1).reindex(frame.index)
        frame["brand"] = b.name
        rows.append(frame.dropna(subset=["tone_change"]))
    return pd.concat(rows) if rows else pd.DataFrame(
        columns=["tone_change", "growth_change_next", "excess_next", "excess_now", "ret_next", "brand"])


def rank_corr(x: pd.Series, y: pd.Series, shuffles: int = 1000, seed: int = 0) -> tuple[float, float, int]:
    """Spearman correlation, two-sided permutation p-value, pairs used."""
    pair = pd.concat([x, y], axis=1).dropna()
    if len(pair) < 8:
        return np.nan, np.nan, len(pair)
    a, b = pair.iloc[:, 0].rank().to_numpy(), pair.iloc[:, 1].rank().to_numpy()
    a, b = (a - a.mean()) / a.std(), (b - b.mean()) / b.std()
    rho = float(a @ b / len(a))
    rng = np.random.default_rng(seed)
    null = rng.permuted(np.tile(a, (shuffles, 1)), axis=1) @ b / len(a)
    return rho, float((np.abs(null) >= abs(rho)).mean()), len(pair)


def tone_portfolio(panel: pd.DataFrame) -> tuple[pd.Series, pd.Series]:
    """Equity of holding the brands whose tone did not fall, and of holding all, each quarter."""
    by_q = panel.dropna(subset=["ret_next"]).groupby(level=0)
    keep = by_q.apply(lambda g: g.loc[g["tone_change"] >= 0, "ret_next"].mean()).fillna(0.0)
    every = by_q["ret_next"].mean()
    index = (every.index + 1).to_timestamp(how="end").normalize()
    return (pd.Series((1 + keep.to_numpy()).cumprod(), index=index),
            pd.Series((1 + every.to_numpy()).cumprod(), index=index))


def _fmt(label: str, rho: float, p: float, n: int) -> str:
    if np.isnan(rho):
        return f"{label}: too few quarters ({n})"
    return f"{label}: rank corr {rho:+.2f} (p {p:.2f}, {n} brand-quarters)"


def verdict(panel: pd.DataFrame, brands: list[Brand]) -> str:
    """Plain verdict text: correlations whole and in both halves, baseline, and data notes."""
    names = ", ".join(f"{b.name} ({b.ticker})" for b in brands)
    if panel.empty:
        return (f"Review tone: no brand had enough reviews to test ({names}). "
                f"Amazon Reviews 2023 data stops {DATA_ENDS}.")
    periods = panel.index.unique().sort_values()
    mid = periods[len(periods) // 2]
    parts = {"whole": panel, "1st half": panel[panel.index < mid], "2nd half": panel[panel.index >= mid]}
    lines, sales_hits, ret_hits = [], 0, 0
    for label, part in parts.items():
        s = rank_corr(part["tone_change"], part["growth_change_next"])
        r = rank_corr(part["tone_change"], part["excess_next"])
        if label != "whole":
            sales_hits += int(s[0] > 0 and s[1] < 0.05)
            ret_hits += int(r[0] > 0 and r[1] < 0.05)
        span = f"{part.index.min()}-{part.index.max()}" if len(part) else "-"
        lines += [f"{label} {span}", "  " + _fmt("tone vs next-quarter sales growth change", *s),
                  "  " + _fmt("tone vs next-quarter return over SPY", *r)]
    base = rank_corr(panel["excess_now"], panel["excess_next"])
    head = (f"Review tone {'led' if sales_hits == 2 else 'did not reliably lead'} sales "
            f"({sales_hits} of 2 halves) and {'led' if ret_hits == 2 else 'did not reliably lead'} "
            f"returns ({ret_hits} of 2 halves) in this sample.")
    return "\n".join([head, *lines, "Baseline: " + _fmt("last quarter's return vs next", *base),
                      f"Brands (chosen by the draft: listed companies sold heavily on Amazon, one ticker "
                      f"each): {names}. A tone rise counts as positive; 'led' needs p<0.05 "
                      f"in both halves. Reviews: Amazon Reviews 2023, data stops {DATA_ENDS}. "
                      f"{BENCH_UNTESTED}"])


def run(brands: list[Brand], picture: Path, cache_dir: Path,
        tone_loader: Optional[Callable] = None, revenue_loader: Optional[Callable] = None,
        price_loader: Optional[Callable] = None, title: str = "Review tone") -> str:
    """Load the three kinds of data, run the test, draw the picture; returns the verdict text."""
    from stock_advisor import rule_backtest

    if tone_loader is None:
        tone_loader = lambda bs: load_tone(bs, cache_dir)  # noqa: E731
    if revenue_loader is None:
        from stock_advisor.news.settings import sec_contact_email
        email = sec_contact_email()
        revenue_loader = lambda t: load_revenue(t, email)  # noqa: E731
    if price_loader is None:
        from stock_advisor import market_data
        price_loader = lambda ts: market_data.fetch_close_prices(ts, period="max")  # noqa: E731
    tone = tone_loader(brands)
    revenue = {}
    for b in brands:
        try:
            revenue[b.ticker] = revenue_loader(b.ticker)
        except Exception as exc:  # one brand without SEC data must not sink the rest
            log.warning("no SEC revenue for %s: %s", b.ticker, exc)
    closes = price_loader(sorted({b.ticker for b in brands} | {"SPY"}))
    panel = quarterly_panel(tone, revenue, closes, brands)
    if not panel.empty and panel["ret_next"].notna().sum() >= 2:
        keep, every = tone_portfolio(panel)
        rule_backtest.draw_equity_png(title, {"All brands": every, "Tone not falling": keep}, picture)
    return verdict(panel, brands)

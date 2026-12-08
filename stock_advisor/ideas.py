"""Test the stock ideas the owner shares through the research inbox (requests Tasks R7 and R7a).

Three steps per inbox item tagged `stock`:

1. **Draft.** Claude turns the post's summary into at most two test plans: the claim, the data
   it needs, the test (a backtest, an event study or a lead-lag correlation, with a fair
   baseline and both halves of the history) and the module that runs it. There is no "not
   testable": an idea no module covers becomes a plan of kind `needs_module` (a worker builds
   the module, as Task R7a built `review_tone` and `signal_vote`), and one that needs paid data
   or more than ``MAX_FREE_USD`` of API spend becomes `needs_paid` with a question in
   `docs/inbox.md`. One request per item; its tokens and price are stored and logged.
2. **Approve.** The owner reads the draft and approves one plan with
   `python -m stock_advisor.ideas_cli approve <item> --plan <n>`. Nothing runs before.
3. **Test.** Light kinds run at once; a heavy kind (``HEAVY``: it streams tens of GB) is added
   to the PC's job queue, and the queue job (`ideas_cli run`) runs it and sends the verdict.

Test kinds (``KINDS``):
- `price_rule`: price above its average or an average crossover on one instrument, against
  buy-and-hold (`rule_backtest`, Task R5's code).
- `signal_vote`: a layered setup of three analyst rules and a vote, against the single rule and
  buy-and-hold on several instruments (`signal_vote`).
- `review_tone`: customer-review tone against next-quarter sales and returns for listed brands
  (`review_tone`: Amazon Reviews 2023, SEC EDGAR revenue, Yahoo prices).

Telegram: the CLI sends each draft and each verdict (with its picture) to the owner's chat through
the one-way alert bot of Task R6; `--no-send` skips it. The owner approves on the PC, not by a
Telegram reply (the owner, 2026-11-29: "a)"; docs/decisions.md).

The state lives in `data/cache/ideas/ideas.json` (gitignored): it holds the owner's shared content.
"""
from __future__ import annotations

import json
import logging
import re
import subprocess
import sys
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Optional

import pandas as pd

from stock_advisor import rule_backtest
from stock_advisor.news.settings import get_setting
from stock_advisor.news.sources.research_inbox import PROJECT_TAG, USABLE_STATUS, items_path
from stock_advisor.proven import BENCH_UNTESTED

log = logging.getLogger(__name__)

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DIR = ROOT / "data" / "cache" / "ideas"
INBOX_DOC = ROOT / "docs" / "inbox.md"
JOBQ = ROOT.parent / ".claude" / "job-queue" / "jobq.ps1"

# Claude Sonnet 5.5 at low effort: drafting a plan from a five-line summary needs judgement but
# little reasoning. Prices read 2026-11-29 from the claude-api skill's model table (cached
# 2026-10-06): US$2 in and US$10 out per million tokens. Measured: about US$0.003-0.01 an idea.
MODEL = "claude-sonnet-5-5"
PRICE_IN_PER_MTOK = 2.0
PRICE_OUT_PER_MTOK = 10.0
MAX_TOKENS = 6000
MAX_FREE_USD = 5.0
RUNNABLE = ("price_rule", "signal_vote", "review_tone")
KINDS = RUNNABLE + ("needs_module", "needs_paid")
HEAVY = ("review_tone",)
# What each module really runs; the draft message shows this, not the model's wording, so the
# phone never promises a measure the module does not compute.
KIND_TESTS = {
    "price_rule": ("Backtest from the first usable day: yearly return, deepest fall, trades and "
                   "time in the market, whole period and both halves, 0.1% a trade.",
                   "Buy-and-hold of the same instrument."),
    "signal_vote": ("Backtest of three price analysts (trend, momentum, mean reversion) and a "
                    "2-of-3 vote: yearly return and deepest fall, whole period and both halves, "
                    "0.1% a trade. A proxy without the LLM.",
                    "The single trend rule (close above its 200-day average) and buy-and-hold."),
    "review_tone": ("Quarterly tone change (a small local text model on sampled reviews) "
                    "against the next quarter's change in sales growth and return over SPY: "
                    "rank correlation with a shuffled-tone p-value, whole period and both halves; "
                    "picture: brands whose tone did not fall against all brands.",
                    "Last quarter's return as the predictor, and the shuffled-tone placebo."),
}
RULES = ("price_vs_ma", "ma_cross", "none")

BRAND_SCHEMA = {
    "type": "object",
    "properties": {"name": {"type": "string"}, "ticker": {"type": "string"},
                   "stores": {"type": "array", "items": {"type": "string"}},
                   "category": {"type": "string"}},
    "required": ["name", "ticker", "stores", "category"],
    "additionalProperties": False,
}
PLAN_SCHEMA = {
    "type": "object",
    "properties": {
        "name": {"type": "string"},
        "claim": {"type": "string"},
        "data": {"type": "string"},
        "test": {"type": "string"},
        "baseline": {"type": "string"},
        "kind": {"type": "string", "enum": list(KINDS)},
        "module": {"type": "string"},
        "cost_usd": {"type": "number"},
        "rule": {"type": "string", "enum": list(RULES)},
        "instrument": {"type": "string"},
        "average": {"type": "string", "enum": ["sma", "ema"]},
        "window": {"type": "integer"},
        "fast": {"type": "integer"},
        "slow": {"type": "integer"},
        "entry": {"type": "string"},
        "exit": {"type": "string"},
        "instruments": {"type": "array", "items": {"type": "string"}},
        "brands": {"type": "array", "items": BRAND_SCHEMA},
    },
    "required": ["name", "claim", "data", "test", "baseline", "kind", "module", "cost_usd",
                 "rule", "instrument", "average", "window", "fast", "slow", "entry", "exit",
                 "instruments", "brands"],
    "additionalProperties": False,
}
DRAFT_SCHEMA = {
    "type": "object",
    "properties": {"reason": {"type": "string"}, "plans": {"type": "array", "items": PLAN_SCHEMA}},
    "required": ["reason", "plans"],
    "additionalProperties": False,
}

SYSTEM_PROMPT = (
    "You turn a summary of a social-media post about investing into a test plan that checks "
    "the post's claim on historical data. Every idea is testable: there is no 'not testable' "
    "answer. Give the most literal reading as the first plan; where the post is vague, add at "
    "most one named alternative as a second plan; an alternative of a runnable kind must "
    "differ in what that kind takes (instrument, rule, windows, instruments, brands), since "
    "each kind runs one fixed test.\n"
    "Each plan states: name (a few words); claim (what the post says will happen, one "
    "sentence); data (what data the test needs and where it comes from, free public sources "
    "first); test (a backtest, an event study, or a lead-lag correlation, always split into "
    "two halves of the history to show whether it holds out of sample); baseline (the fair "
    "comparison, for example buy-and-hold or the simple rule the idea would replace); kind; "
    "module; cost_usd (estimated API or data spend in US dollars, 0 when free).\n"
    "Kinds the project can run now:\n"
    "- price_rule: hold one instrument or cash after each daily close. rule price_vs_ma: hold "
    "while the close is above its `window`-day average (`average` sma or ema; fast and slow 0). "
    "rule ma_cross: hold while the `fast`-day average is above the `slow`-day one (window 0). "
    "instrument is a Yahoo Finance symbol (^GSPC, SPY, QQQ, ^HSI, 2800.HK, AAPL, 0700.HK). "
    "entry and exit restate the rule in plain English. module rule_backtest.\n"
    "- signal_vote: a layered or multi-analyst trading setup (several signals combined by a "
    "decision layer, for example an AI agent team) tested as three price analysts (trend, "
    "momentum, mean reversion) and a 2-of-3 vote, against the single trend rule and "
    "buy-and-hold on `instruments` (Yahoo symbols, for example SPY, QQQ, ^HSI). module "
    "signal_vote.\n"
    "- review_tone: customer-review tone leading a company's sales and share price. `brands`: "
    "10 to 20 listed companies sold heavily on Amazon, one brand per US ticker, each with its "
    "Amazon store names as they appear on listings and its Amazon Reviews 2023 category (for "
    "example Clothing_Shoes_and_Jewelry, Toys_and_Games, Beauty_and_Personal_Care, "
    "Electronics, Sports_and_Outdoors, Home_and_Kitchen); prefer few categories. Data: Amazon "
    "Reviews 2023 (to Sept 2023), SEC EDGAR quarterly revenue, Yahoo prices. module "
    "review_tone.\n"
    "If none fits, use kind needs_module and in module describe the new data loader or test "
    "kind to build, with its free data source. Use needs_paid only when the test needs paid "
    "data or more than US$5 of API calls; say what and the cost in data and cost_usd.\n"
    "Fields a kind does not use: empty strings, 0, empty lists, rule none, average sma.\n"
    "reason says in one plain sentence how you read the post."
)


@dataclass
class Plan:
    name: str
    claim: str
    data: str
    test: str
    baseline: str
    kind: str
    module: str
    cost_usd: float
    rule: str
    instrument: str
    average: str
    window: int
    fast: int
    slow: int
    entry: str
    exit: str
    instruments: list
    brands: list


@dataclass
class Idea:
    """One inbox item's progress. status: drafted, needs_module, needs_paid, error, queued, tested.

    Drafts before Task R7a may still read not_testable; `ideas_cli draft --redo` replaces them.
    """

    item_id: int
    title: str
    status: str
    reason: str = ""
    plans: list = field(default_factory=list)
    tokens_in: int = 0
    tokens_out: int = 0
    cost_usd: float = 0.0
    drafted_at: str = ""
    approved_plan: Optional[int] = None
    job: str = ""
    verdict: str = ""
    picture: str = ""
    sent: list = field(default_factory=list)


def cost_usd(tokens_in: int, tokens_out: int) -> float:
    return tokens_in * PRICE_IN_PER_MTOK / 1e6 + tokens_out * PRICE_OUT_PER_MTOK / 1e6


# ---- state --------------------------------------------------------------------------------------


def load_state(folder: Path) -> dict[int, Idea]:
    path = folder / "ideas.json"
    if not path.exists():
        return {}
    raw = json.loads(path.read_text(encoding="utf-8"))
    out = {}
    for k, v in raw.items():
        # Task R7 stored `rules` and `approved_rule`; their old drafts carry over as they are.
        v.setdefault("plans", v.pop("rules", []))
        v.setdefault("approved_plan", v.pop("approved_rule", None))
        out[int(k)] = Idea(**v)
    return out


def save_state(folder: Path, state: dict[int, Idea]) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    data = {str(k): asdict(v) for k, v in sorted(state.items())}
    (folder / "ideas.json").write_text(json.dumps(data, indent=2), encoding="utf-8")


# ---- inbox --------------------------------------------------------------------------------------


def read_inbox(path: Optional[Path] = None) -> list[dict]:
    """Inbox lines tagged `stock` whose summary is ready, oldest first. Read only."""
    path = Path(path) if path else items_path()
    out = []
    for raw in path.read_text(encoding="utf-8").splitlines():
        if not raw.strip():
            continue
        try:
            line = json.loads(raw)
        except ValueError:
            continue
        if PROJECT_TAG in (line.get("projects") or []) and line.get("status") in USABLE_STATUS:
            out.append(line)
    return out


def build_prompt(line: dict) -> str:
    parts = [f"Title: {line.get('title', '')}", "Summary:"]
    parts += [f"- {s}" for s in line.get("summary") or []]
    if line.get("topics"):
        parts.append("Topics: " + ", ".join(line["topics"]))
    return "\n".join(parts)


# ---- step 1: draft ------------------------------------------------------------------------------


def make_client():
    """A real Anthropic client; it reads ANTHROPIC_API_KEY from the environment (`.env`)."""
    import anthropic

    get_setting("ANTHROPIC_API_KEY")  # loads `.env` into the environment; the value stays there
    return anthropic.Anthropic()


def _ask(client, prompt: str):
    """One request. Returns (answer text or None, tokens in, tokens out)."""
    response = client.beta.messages.create(
        model=MODEL,
        max_tokens=MAX_TOKENS,
        system=SYSTEM_PROMPT,
        messages=[{"role": "user", "content": prompt}],
        output_config={"effort": "low",
                       "format": {"type": "json_schema", "schema": DRAFT_SCHEMA}},
        # A safety decline is re-run on a model the API picks, inside the same call.
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
    )
    usage = response.usage
    tokens = (usage.input_tokens or 0, usage.output_tokens or 0)
    if response.stop_reason != "end_turn":
        return None, *tokens
    text = next((b.text for b in response.content if b.type == "text"), None)
    return text, *tokens


def _plan_ok(p: Plan) -> bool:
    if p.kind not in KINDS or p.rule not in RULES or p.average not in ("sma", "ema"):
        return False
    if p.kind == "price_rule":
        return bool(p.instrument) and (
            (p.rule == "price_vs_ma" and p.window >= 2)
            or (p.rule == "ma_cross" and 1 <= p.fast < p.slow))
    if p.kind == "signal_vote":
        return bool(p.instruments)
    if p.kind == "review_tone":
        from stock_advisor.review_tone import CATEGORY_RE
        return bool(p.brands) and all(
            b["ticker"] and b["stores"] and CATEGORY_RE.match(b["category"]) for b in p.brands)
    return bool(p.module or p.data)


def parse_draft(text: Optional[str]) -> Optional[tuple[str, list[Plan]]]:
    """(reason, plans) from the JSON answer, or None if it does not fit the schema."""
    try:
        data = json.loads(text or "")
        plans = [Plan(**p) for p in data["plans"]][:2]
        reason = str(data["reason"]).strip()
    except (TypeError, ValueError, KeyError):
        return None
    if not plans or not all(_plan_ok(p) for p in plans):
        return None
    for p in plans:  # the price ceiling is ours, not the model's: over it, the owner decides
        if p.kind in RUNNABLE and p.cost_usd > MAX_FREE_USD:
            p.kind = "needs_paid"
    return reason, plans


def status_of(plans: list[Plan]) -> str:
    kinds = [p.kind for p in plans]
    if any(k in RUNNABLE for k in kinds):
        return "drafted"
    return "needs_paid" if "needs_paid" in kinds else "needs_module"


def draft_new(state: dict[int, Idea], lines: list[dict], client=None,
              only: Optional[set[int]] = None, redo: bool = False,
              now: Callable[[], datetime] = lambda: datetime.now(timezone.utc)) -> list[Idea]:
    """Draft every inbox line not in ``state`` yet (or only the ids in ``only``).

    With ``redo``, the ids in ``only`` are drafted again even if they are in ``state``; the
    idea's total cost keeps the earlier drafts.
    """
    done = []
    for line in lines:
        item_id = int(line["id"])
        if only is not None and item_id not in only:
            continue
        if item_id in state and not (redo and only is not None):
            continue
        client = client if client is not None else make_client()
        text, tokens_in, tokens_out = _ask(client, build_prompt(line))
        parsed = parse_draft(text)
        this_cost = round(cost_usd(tokens_in, tokens_out), 5)
        earlier = state[item_id].cost_usd if item_id in state else 0.0
        idea = Idea(item_id=item_id, title=str(line.get("title") or ""), status="error",
                    tokens_in=tokens_in, tokens_out=tokens_out,
                    cost_usd=round(earlier + this_cost, 5),
                    drafted_at=now().isoformat(timespec="seconds"))
        if parsed is not None:
            idea.reason, plans = parsed
            idea.plans = [asdict(p) for p in plans]
            idea.status = status_of(plans)
        state[item_id] = idea
        log.info("idea %d %s, %d in / %d out tokens, US$%.4f this draft", item_id, idea.status,
                 tokens_in, tokens_out, this_cost)
        done.append(idea)
    return done


def _plan_lines(n: int, p: dict) -> list[str]:
    test, baseline = KIND_TESTS.get(p["kind"], (p["test"], p["baseline"]))
    out = ["", f"Test {n}: {p['name']} ({p['kind']})", f"Claim: {p['claim']}",
           f"Data: {p['data']}", f"Test: {test}", f"Against: {baseline}"]
    if p["kind"] == "price_rule":
        out += [f"Buy: {p['entry']}", f"Sell: {p['exit']}"]
    if p["kind"] == "signal_vote":
        out.append("On: " + ", ".join(p["instruments"]))
    if p["kind"] == "review_tone":
        out.append("Brands: " + ", ".join(f"{b['name']} ({b['ticker']})" for b in p["brands"]))
    if p["kind"] in HEAVY:
        out.append("Runs as a queue job (large download); the verdict follows by Telegram.")
    if p["kind"] == "needs_module":
        out.append(f"Not built yet: {p['module']}. Ask the orchestrator to build it.")
    if p["kind"] == "needs_paid":
        out.append(f"Needs paid data or API spend (about US${p['cost_usd']:,.2f}): "
                   "question in docs/inbox.md.")
    return out


def draft_message(idea: Idea) -> str:
    """The phone text for a drafted idea: each test plan and the command that approves it."""
    if idea.status == "error":
        return f"Idea {idea.item_id} ({idea.title}): the draft failed; run ideas_cli draft again."
    out = [f"Idea {idea.item_id}: {idea.title}", idea.reason]
    for n, p in enumerate(idea.plans, start=1):
        out += _plan_lines(n, p)
    runnable = [n for n, p in enumerate(idea.plans, start=1) if p["kind"] in RUNNABLE]
    if runnable:
        out += ["", "To run a test, on the PC:",
                f"python -m stock_advisor.ideas_cli approve {idea.item_id} --plan {runnable[0]}"]
    return "\n".join(out)


def inbox_question(idea: Idea) -> str:
    """A docs/inbox.md entry for an idea whose plans need paid data or API spend."""
    paid = [p for p in idea.plans if p["kind"] == "needs_paid"]
    cost = sum(p["cost_usd"] for p in paid)
    return "\n".join([
        f"**May the idea tester spend about US${cost:,.2f} to test shared idea {idea.item_id}?** "
        f"(ideas_cli, {datetime.now(timezone.utc):%Y-%m-%d})",
        f"- What it is: the shared post \"{idea.title}\" can only be tested with paid data or "
        f"more than US${MAX_FREE_USD:.0f} of API calls. Data needed: {paid[0]['data']}",
        f"- Example: {paid[0]['claim']} Test: {paid[0]['test']}",
        "- Why it matters: without the spend this idea stays untested; with it, the tester "
        "runs and sends the verdict by Telegram.",
        "- Options: **Default:** (a) do not spend; the idea waits. Or (b) approve the spend "
        "and a worker builds and runs the test.",
        "",
    ])


def add_to_inbox(text: str, path: Path = INBOX_DOC) -> None:
    """Insert ``text`` at the top of the Open section of docs/inbox.md, keeping everything else."""
    doc = path.read_text(encoding="utf-8")
    marker = "## Open\n"
    i = doc.find(marker)
    doc = doc + "\n" + text if i < 0 else doc[:i + len(marker)] + "\n" + text + doc[i + len(marker):]
    path.write_text(doc, encoding="utf-8")


# ---- step 3: test -------------------------------------------------------------------------------


def load_close(symbol: str) -> pd.Series:
    from stock_advisor import price_store
    return price_store.read_bars(symbol, "1d", adjusted=True)["close"].dropna()


def run_rule(rule: Plan, close: pd.Series) -> pd.DataFrame:
    if rule.rule == "price_vs_ma":
        return rule_backtest.backtest(close, window=rule.window, kind=rule.average)
    return rule_backtest.backtest_cross(close, rule.fast, rule.slow, kind=rule.average)


def _pct(x: float) -> str:
    return f"{x * 100:.1f}%"


def verdict_text(rule: Plan, bt: pd.DataFrame) -> str:
    """Plain verdict: yearly return and deepest fall of rule and holding, whole and halves."""
    mid = bt.index[0] + (bt.index[-1] - bt.index[0]) / 2
    parts = {"whole": bt, "1st half": bt.loc[:mid], "2nd half": bt.loc[mid:]}
    rows, wins = [], 0
    for label, part in parts.items():
        r, h = metrics_pair(part)
        if label != "whole" and r["yearly"] > h["yearly"]:
            wins += 1
        rows.append(f"{label} {part.index[0]:%Y}-{part.index[-1]:%Y}: rule {_pct(r['yearly'])} "
                    f"a year (fall {_pct(r['max_dd'])}), hold {_pct(h['yearly'])} "
                    f"(fall {_pct(h['max_dd'])})")
    whole_r, whole_h = metrics_pair(bt)
    beats = whole_r["yearly"] > whole_h["yearly"]
    head = (f"{rule.name} on {rule.instrument}: "
            f"{'beat' if beats else 'did not beat'} buy-and-hold in this one backtest "
            f"({wins} of 2 halves); {whole_r['trades']} trades, "
            f"in the market {_pct(whole_r['in_market'])} of days.")
    return "\n".join([head, *rows, f"Costs 0.1% a trade; cash earns nothing. {BENCH_UNTESTED}"])


def metrics_pair(part: pd.DataFrame) -> tuple[dict, dict]:
    return (rule_backtest.metrics(part["rule"], part["pos"]),
            rule_backtest.metrics(part["hold"]))


def _price_rule(plan: Plan, picture: Path, title: str, loader, **_) -> str:
    close = loader(plan.instrument)
    if len(close) <= max(plan.window, plan.slow) + 20:
        raise ValueError(f"the price store has too few daily bars for {plan.instrument}")
    bt = run_rule(plan, close)
    rule_backtest.draw_equity_png(title, {f"Hold {plan.instrument}": bt["hold"], "Rule": bt["rule"]},
                                  picture)
    return verdict_text(plan, bt)


def _signal_vote(plan: Plan, picture: Path, title: str, loader, **_) -> str:
    from stock_advisor import signal_vote

    text, results = signal_vote.run(plan.instruments, loader)
    if results:
        symbol, bt = next(iter(results.items()))
        rule_backtest.draw_equity_png(f"{title} ({symbol})", {
            f"Hold {symbol}": bt["hold"], "Single rule": bt["single"], "Layered": bt["layered"]},
            picture)
    return text


def _review_tone(plan: Plan, picture: Path, title: str, folder: Path, review_loaders=None, **_) -> str:
    from stock_advisor import review_tone

    brands = [review_tone.Brand(**b) for b in plan.brands]
    return review_tone.run(brands, picture, folder / "reviews", title=title, **(review_loaders or {}))


RUNNERS = {"price_rule": _price_rule, "signal_vote": _signal_vote, "review_tone": _review_tone}


def _approved(state: dict[int, Idea], item_id: int, plan_number: int) -> tuple[Idea, Plan]:
    idea = state.get(item_id)
    if idea is None or idea.status not in ("drafted", "queued", "tested"):
        raise ValueError(f"idea {item_id} has no runnable test plan")
    if not 1 <= plan_number <= len(idea.plans):
        raise ValueError(f"idea {item_id} has {len(idea.plans)} plan(s)")
    plan = Plan(**idea.plans[plan_number - 1])
    if plan.kind not in RUNNABLE:
        raise ValueError(f"plan {plan_number} of idea {item_id} is {plan.kind}, not runnable yet")
    return idea, plan


def run_plan(state: dict[int, Idea], item_id: int, plan_number: int, folder: Path,
             loader: Callable[[str], pd.Series] = load_close, review_loaders=None) -> Idea:
    """Run plan ``plan_number`` (1-based) of a drafted idea; save verdict and picture."""
    idea, plan = _approved(state, item_id, plan_number)
    picture = folder / f"idea-{item_id}-plan-{plan_number}.png"
    folder.mkdir(parents=True, exist_ok=True)
    picture.unlink(missing_ok=True)
    idea.verdict = RUNNERS[plan.kind](plan, picture, f"Idea {item_id}: {plan.name}", loader=loader,
                                      folder=folder, review_loaders=review_loaders)
    idea.approved_plan, idea.status = plan_number, "tested"
    idea.picture = str(picture) if picture.exists() else ""
    log.info("idea %d plan %d tested", item_id, plan_number)
    return idea


def job_script(item_id: int, plan_number: int, folder: Path) -> Path:
    """The queue job's script: it runs `ideas_cli run` with this environment's python."""
    jobs = folder / "jobs"
    jobs.mkdir(parents=True, exist_ok=True)
    path = jobs / f"idea-{item_id}-plan-{plan_number}.ps1"
    path.write_text("\n".join([
        "$ErrorActionPreference = 'Stop'",
        f"$env:PYTHONPATH = '{ROOT}'",
        f"& '{sys.executable}' -m stock_advisor.ideas_cli run {item_id} --plan {plan_number}",
        "exit $LASTEXITCODE",
        "",
    ]), encoding="utf-8")
    return path


def enqueue_with_jobq(script: Path, label: str) -> str:
    """Add the job to the PC's queue (cpu lane); returns the queue's one-line answer."""
    out = subprocess.run(
        ["powershell.exe", "-NoProfile", "-File", str(JOBQ), "add", "-Lane", "cpu",
         "-Script", str(script), "-Label", label, "-Threads", "4"],
        capture_output=True, text=True, check=True)
    return out.stdout.strip()


def approve(state: dict[int, Idea], item_id: int, plan_number: int, folder: Path,
            loader: Callable[[str], pd.Series] = load_close,
            enqueue: Callable[[Path, str], str] = enqueue_with_jobq, review_loaders=None) -> Idea:
    """The owner's approval: run a light plan now, or queue a heavy one (its job sends the verdict)."""
    idea, plan = _approved(state, item_id, plan_number)
    if plan.kind not in HEAVY:
        return run_plan(state, item_id, plan_number, folder, loader, review_loaders)
    label = re.sub(r"[^A-Za-z0-9 -]", "", f"stock idea {item_id} {plan.name}")[:60]
    answer = enqueue(job_script(item_id, plan_number, folder), label)
    match = re.search(r"job (\d+) queued", answer)
    idea.approved_plan, idea.status = plan_number, "queued"
    idea.job = match.group(1) if match else answer
    log.info("idea %d plan %d queued: %s", item_id, plan_number, answer)
    return idea


# ---- Telegram -----------------------------------------------------------------------------------


def telegram(post=None, transport=None):
    """(client, chat id) from the settings, or (None, "") when the bot is not set up."""
    from stock_advisor.news import notify, settings

    token, chat_id = settings.telegram_bot_token(), settings.telegram_chat_id()
    if not (token and chat_id):
        return None, ""
    return notify.TelegramClient(token, post=post, transport=transport), chat_id


def send(idea: Idea, step: str, client, chat_id: str) -> bool:
    """Send the draft (step "draft") or the verdict, after its picture (step "verdict")."""
    if step == "draft":
        ok = client.send_message(chat_id, draft_message(idea))
    else:
        head = f"Idea {idea.item_id}: {idea.title}"
        ok = True
        if idea.picture:
            # The caption shows only the verdict's first line, so it repeats the unproven mark
            # that the full verdict carries on its last line.
            first = idea.verdict.splitlines()[0]
            caption = first if BENCH_UNTESTED in first else f"{first}\n{BENCH_UNTESTED}"
            ok = client.send_photo(chat_id, Path(idea.picture), f"{head}\n{caption}")
        ok = client.send_message(chat_id, f"{head}\n{idea.verdict}") and ok
    log.info("idea %d %s %s", idea.item_id, step, "sent" if ok else "failed")
    if ok:
        idea.sent.append(step)
    return ok

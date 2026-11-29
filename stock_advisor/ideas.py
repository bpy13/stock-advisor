"""Test the stock ideas Brian shares through the research inbox (requests Task R7).

Three steps per inbox item tagged `stock`:

1. **Draft.** Claude turns the post's summary into at most two testable rules (the most literal
   reading plus at most one named alternative), or says in one line why it is not testable.
   One request per item; its tokens and price are stored with the draft and logged.
2. **Approve.** Brian reads the draft and approves one rule with
   `python -m stock_advisor.ideas_cli approve <item> --rule <n>`. Nothing is backtested before.
3. **Backtest.** The approved rule runs through `rule_backtest` (Task R5's code) on the price
   store's daily bars against buy-and-hold of the same instrument, whole period and both halves,
   0.1 % a trade, cash earning nothing. The verdict and one equity-curve picture are saved.

Telegram: the CLI sends each draft (or "not testable" line) and each verdict with its picture to
Brian's chat through the one-way alert bot of Task R6; `--no-send` skips it. Brian approves on
the PC, not by a Telegram reply (Brian, 2026-11-29: "a)"; docs/decisions.md).

The state lives in `data/cache/ideas/ideas.json` (gitignored): it holds Brian's shared content.
Only rules the backtester can run are drafted as testable: a price-above-average rule or an
average crossover on one instrument the store holds. Anything else is "not testable here".
"""
from __future__ import annotations

import json
import logging
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Optional

import pandas as pd

from stock_advisor import rule_backtest
from stock_advisor.news.settings import get_setting
from stock_advisor.news.sources.research_inbox import PROJECT_TAG, USABLE_STATUS, items_path

log = logging.getLogger(__name__)

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DIR = ROOT / "data" / "cache" / "ideas"

# Claude Sonnet 5.5 at low effort: drafting a rule from a five-line summary needs judgement but
# little reasoning. Prices read 2026-11-29 from the claude-api skill's model table (cached
# 2026-10-06): US$2 in and US$10 out per million tokens. Estimated cost per idea: US$0.01-0.03.
MODEL = "claude-sonnet-5-5"
PRICE_IN_PER_MTOK = 2.0
PRICE_OUT_PER_MTOK = 10.0
MAX_TOKENS = 4000
KINDS = ("price_vs_ma", "ma_cross")

RULE_SCHEMA = {
    "type": "object",
    "properties": {
        "name": {"type": "string"},
        "instrument": {"type": "string"},
        "kind": {"type": "string", "enum": list(KINDS)},
        "average": {"type": "string", "enum": ["sma", "ema"]},
        "window": {"type": "integer"},
        "fast": {"type": "integer"},
        "slow": {"type": "integer"},
        "entry": {"type": "string"},
        "exit": {"type": "string"},
        "timeframe": {"type": "string"},
    },
    "required": ["name", "instrument", "kind", "average", "window", "fast", "slow",
                 "entry", "exit", "timeframe"],
    "additionalProperties": False,
}
DRAFT_SCHEMA = {
    "type": "object",
    "properties": {
        "testable": {"type": "boolean"},
        "reason": {"type": "string"},
        "rules": {"type": "array", "items": RULE_SCHEMA},
    },
    "required": ["testable", "reason", "rules"],
    "additionalProperties": False,
}

SYSTEM_PROMPT = (
    "You turn a summary of a social-media post about investing into a trading rule that a "
    "simple backtester can run on daily closing prices of one instrument.\n"
    "The backtester can only hold the instrument or hold cash, deciding after each day's close. "
    "It supports two kinds of rule:\n"
    "- price_vs_ma: hold while the close is above its `window`-day moving average "
    "(`average` sma or ema); set fast and slow to 0.\n"
    "- ma_cross: hold while the `fast`-day average is above the `slow`-day average; set "
    "window to 0.\n"
    "instrument is a Yahoo Finance symbol, for example ^GSPC (S&P 500 index), SPY, QQQ, ^HSI, "
    "2800.HK, AAPL, 0700.HK.\n"
    "Give the most literal reading of the post as the first rule. Where the post is vague, you "
    "may add at most one alternative reading as a second rule; name each rule in a few words.\n"
    "entry, exit and timeframe restate the rule in plain English, one sentence each.\n"
    "If the post states no rule, or its idea needs data other than daily prices (reviews, "
    "news, fundamentals, order books), or does not fit the two kinds, set testable false, "
    "rules empty, and give the reason in one plain sentence of at most 20 words. Never invent "
    "a rule the post does not state. When testable, reason says in one sentence how you read "
    "the post."
)


@dataclass
class Rule:
    name: str
    instrument: str
    kind: str
    average: str
    window: int
    fast: int
    slow: int
    entry: str
    exit: str
    timeframe: str


@dataclass
class Idea:
    """One inbox item's progress. status: drafted, not_testable, error, tested."""

    item_id: int
    title: str
    status: str
    reason: str = ""
    rules: list = field(default_factory=list)
    tokens_in: int = 0
    tokens_out: int = 0
    cost_usd: float = 0.0
    drafted_at: str = ""
    approved_rule: Optional[int] = None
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
    return {int(k): Idea(**v) for k, v in raw.items()}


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


def parse_draft(text: Optional[str]) -> Optional[tuple[bool, str, list[Rule]]]:
    """(testable, reason, rules) from the JSON answer, or None if it does not fit the schema."""
    try:
        data = json.loads(text or "")
        rules = [Rule(**r) for r in data["rules"]][:2]
        testable, reason = bool(data["testable"]), str(data["reason"]).strip()
    except (TypeError, ValueError, KeyError):
        return None
    if any(r.kind not in KINDS or r.average not in ("sma", "ema") for r in rules):
        return None
    if any((r.kind == "price_vs_ma" and r.window < 2)
           or (r.kind == "ma_cross" and not 1 <= r.fast < r.slow) for r in rules):
        return None
    if testable and not rules:
        return None
    return testable, reason, rules if testable else []


def draft_new(state: dict[int, Idea], lines: list[dict], client=None,
              only: Optional[set[int]] = None,
              now: Callable[[], datetime] = lambda: datetime.now(timezone.utc)) -> list[Idea]:
    """Draft every inbox line not in ``state`` yet (or only the ids in ``only``)."""
    done = []
    for line in lines:
        item_id = int(line["id"])
        if item_id in state or (only is not None and item_id not in only):
            continue
        client = client if client is not None else make_client()
        text, tokens_in, tokens_out = _ask(client, build_prompt(line))
        parsed = parse_draft(text)
        idea = Idea(item_id=item_id, title=str(line.get("title") or ""), status="error",
                    tokens_in=tokens_in, tokens_out=tokens_out,
                    cost_usd=round(cost_usd(tokens_in, tokens_out), 5),
                    drafted_at=now().isoformat(timespec="seconds"))
        if parsed is not None:
            testable, idea.reason, rules = parsed
            idea.rules = [asdict(r) for r in rules]
            idea.status = "drafted" if testable else "not_testable"
        state[item_id] = idea
        log.info("idea %d %s, %d in / %d out tokens, US$%.4f", item_id, idea.status,
                 tokens_in, tokens_out, idea.cost_usd)
        done.append(idea)
    return done


def draft_message(idea: Idea) -> str:
    """The phone text for a drafted idea: each rule and the command that approves it."""
    if idea.status == "not_testable":
        return f"Idea {idea.item_id} ({idea.title}): not testable: {idea.reason}"
    if idea.status == "error":
        return f"Idea {idea.item_id} ({idea.title}): the draft failed; run ideas_cli draft again."
    out = [f"Idea {idea.item_id}: {idea.title}", idea.reason]
    for n, r in enumerate(idea.rules, start=1):
        out += ["", f"Rule {n}: {r['name']} ({r['instrument']}, {r['timeframe']})",
                f"Buy: {r['entry']}", f"Sell: {r['exit']}"]
    out += ["", "To test one, run on the PC:",
            f"python -m stock_advisor.ideas_cli approve {idea.item_id} --rule 1"]
    return "\n".join(out)


# ---- step 3: backtest ---------------------------------------------------------------------------


def load_close(symbol: str) -> pd.Series:
    from stock_advisor import price_store
    return price_store.read_bars(symbol, "1d", adjusted=True)["close"].dropna()


def run_rule(rule: Rule, close: pd.Series) -> pd.DataFrame:
    if rule.kind == "price_vs_ma":
        return rule_backtest.backtest(close, window=rule.window, kind=rule.average)
    return rule_backtest.backtest_cross(close, rule.fast, rule.slow, kind=rule.average)


def _pct(x: float) -> str:
    return f"{x * 100:.1f}%"


def verdict_text(rule: Rule, bt: pd.DataFrame) -> str:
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
            f"{'beats' if beats else 'does not beat'} buy-and-hold "
            f"({wins} of 2 halves); {whole_r['trades']} trades, "
            f"in the market {_pct(whole_r['in_market'])} of days.")
    return "\n".join([head, *rows, "Costs 0.1% a trade; cash earns nothing."])


def metrics_pair(part: pd.DataFrame) -> tuple[dict, dict]:
    return (rule_backtest.metrics(part["rule"], part["pos"]),
            rule_backtest.metrics(part["hold"]))


def approve(state: dict[int, Idea], item_id: int, rule_number: int, folder: Path,
            loader: Callable[[str], pd.Series] = load_close) -> Idea:
    """Backtest rule ``rule_number`` (1-based) of a drafted idea; save verdict and picture."""
    idea = state.get(item_id)
    if idea is None or idea.status not in ("drafted", "tested"):
        raise ValueError(f"idea {item_id} has no testable draft")
    if not 1 <= rule_number <= len(idea.rules):
        raise ValueError(f"idea {item_id} has {len(idea.rules)} rule(s)")
    rule = Rule(**idea.rules[rule_number - 1])
    close = loader(rule.instrument)
    longest = max(rule.window, rule.slow)
    if len(close) <= longest + 20:
        raise ValueError(f"the price store has too few daily bars for {rule.instrument}")
    bt = run_rule(rule, close)
    picture = folder / f"idea-{item_id}-rule-{rule_number}.png"
    folder.mkdir(parents=True, exist_ok=True)
    rule_backtest.draw_equity_png(
        f"Idea {item_id}: {rule.name}",
        {f"Hold {rule.instrument}": bt["hold"], "Rule": bt["rule"]}, picture)
    idea.approved_rule, idea.status = rule_number, "tested"
    idea.verdict, idea.picture = verdict_text(rule, bt), str(picture)
    log.info("idea %d rule %d tested", item_id, rule_number)
    return idea


# ---- Telegram -----------------------------------------------------------------------------------


def telegram(post=None):
    """(client, chat id) from the settings, or (None, "") when the bot is not set up."""
    from stock_advisor.news import notify, settings

    token, chat_id = settings.telegram_bot_token(), settings.telegram_chat_id()
    if not (token and chat_id):
        return None, ""
    return notify.TelegramClient(token, post=post), chat_id


def send(idea: Idea, step: str, client, chat_id: str) -> bool:
    """Send the draft (step "draft") or the verdict with its picture (step "verdict")."""
    if step == "draft":
        ok = client.send_message(chat_id, draft_message(idea))
    else:
        ok = client.send_photo(chat_id, Path(idea.picture),
                               f"Idea {idea.item_id}: {idea.title}\n{idea.verdict}")
    log.info("idea %d %s %s", idea.item_id, step, "sent" if ok else "failed")
    if ok:
        idea.sent.append(step)
    return ok

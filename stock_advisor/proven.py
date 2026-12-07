"""Which signals the tool may present as proven, and the word that marks the rest.

A signal is proven only when its ledger row (`docs/ledger/signals.csv`) has passed all five
gates of the bench (milestone 3). None has yet. Every recommendation or forecast built on a
signal outside `PROVEN_SIGNALS` must show `UNPROVEN_WORD` beside it, and no text may call it
"proven". `tests/test_honest_labels.py` checks every surface against this list (round 13,
Task 1.2; the surfaces come from `docs/research/2026-12-07-what-the-tool-shows.md`).

Names are ledger `signal` values. Add one only after its ledger row says `passed`; the test
fails otherwise.
"""

PROVEN_SIGNALS: frozenset[str] = frozenset()

UNPROVEN_WORD = "unproven"

# The news model's own walk-forward test (|t| of 2 or more, news_backtest) is far weaker than
# the five gates, so a news forecast that passed it is shown with these words, never "proven".
NEWS_TEST_PASSED = "news backtest passed"
NOT_FIVE_GATES = "not the five gates"
# The news backtest table's yes/no column (stored in results.json as "proven") and the line
# shown with that table.
NEWS_TEST_COLUMN = "passed news backtest"
NEWS_TEST_NOTE = ("A pass here is the news model's own test (|t| of 2 or more), not the five "
                  f"gates: still {UNPROVEN_WORD}.")


def methods_sentence() -> str:
    """The dashboard's sentence on which methods passed the five gates, from PROVEN_SIGNALS."""
    if not PROVEN_SIGNALS:
        return "No method has passed the five-gate test."
    return (f"Passed the five-gate test: {', '.join(sorted(PROVEN_SIGNALS))}. "
            f"Every other method is {UNPROVEN_WORD}.")

# The last words of every ideas verdict (price rule, layered vote, review tone): those runs
# are single backtests outside the ledger.
BENCH_UNTESTED = f"Untested by the signals bench: {UNPROVEN_WORD}."

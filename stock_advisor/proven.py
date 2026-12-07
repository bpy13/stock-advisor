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

# Code map: stock

Built 2026-12-08 from commit baa9f2d by the framework's `tools\codemap.ps1` (a script; no LLM).
Read this before opening files. It is rebuilt when the tracked file list changes.
<!-- codemap files=6b27cf88ff36 -->

## Folders
Root files: `.env.example`, `.gitignore`, `CLAUDE.md`, `LICENSE`, `README.md`, `app.py`, `environment.yml`, `pytest.ini`, `requirements.txt`, `ruff.toml`, `service.json`
- `.claude/`: 1 file; mostly .json
- `.github/`: 1 file; mostly .yml
- `config/`: 3 files; mostly .csv, .txt
- `data/`: 1 file; mostly .gitkeep
- `docs/`: 294 files; mostly .md, .svg
  - `docs/board/`: 153 files; mostly .md
  - `docs/study-results/`: 72 files; mostly .md, .svg
  - `docs/plans/`: 26 files; mostly .md
  - `docs/research/`: 26 files; mostly .md, .png
  - `docs/proposals/`: 2 files; mostly .md
  - `docs/ledger/`: 1 file; mostly .csv
  - `docs/reports/`: 1 file; mostly .md; One file a week, `<yyyy-MM-dd>.md`, dated the Sunday it covers, written by the standing Fable
  - `docs/reviews/`: 1 file; mostly .md
- `sample_data/`: 2 files; mostly .json
- `scripts/`: 40 files; mostly .py, .ps1
- `stock_advisor/`: 90 files; mostly .py; Stock Advisor: relative-valuation buy/sell reporting powered by Yahoo Finance.
  - `stock_advisor/news/`: 32 files; mostly .py; News event module: collects headlines, scores them and links them to market reactions.
  - `stock_advisor/bench/`: 16 files; mostly .py; Signals test bench: ledger of every test, gates and their config.
  - `stock_advisor/price_sources/`: 4 files; mostly .py; Price sources. Each module has ``fetch(symbol, interval, start, end) -> (raw, adjusted)``.
- `tests/`: 125 files; mostly .py, .json
  - `tests/fixtures/`: 34 files; mostly .json, .xml
  - `tests/news/`: 26 files; mostly .py

## Entry points
- `app.py`: Interactive Stock Advisor app: browse the buy/sell/hold report and drill into
- `stock_advisor/cli.py`: Command-line entrypoint: python -m stock_advisor.cli [SYMBOLS...] [options]
- `scripts/backfill_news.py`: Backfill the news store with history from every source, then score, categorize and cluster.
- `scripts/backtest_ma_rule.py`: Backtest the "200-day rule" from a shared video (requests Task R5, 2026-11-28).
- `scripts/bench_round.py`: One round of the signals bench: every selected `planned` ledger row through the gates.
- `scripts/build_aliases.py`: Draft names-file rows for watchlist symbols that `config/aliases.csv` does not list yet.
- `scripts/check_edgar_day.py`: Live check for Task 6.1: fetch one past day of 8-Ks for the whole US watchlist.
- `scripts/label_history.py`: Label the whole linked news history with Claude Haiku through the batch API (Task 7.3).
- `scripts/label_history_quote.py`: Quote the cost of labelling the whole linked news history (Task 7.2). Reads only; no paid call.
- `scripts/label_sample.py`: Label a 200-story sample with Claude Haiku and report the measured cost (Task 5.5).
- `scripts/link_history.py`: Link every stored news story to watchlist symbols and drivers (Task 5.2).
- `scripts/load_borrow_rates.py`: Read today's stock-loan rates for the watchlist from Futu OpenD into the rate store.
- and 30 more runnable scripts: scripts/ (15), stock_advisor/ (9), stock_advisor/bench/ (4), stock_advisor/news/ (2)
- `service.json`: how the service is started
- CI: `.github/workflows/ci.yml`

## Tests
- `tests/`: 65 test files
- `tests/news/`: 26 test files
- run: `python -m pytest -q` from `.` (in the project's Python env; config `pytest.ini`)

## Most imported modules
- `stock_advisor/news/store.py` (1040 lines, imported by 36): SQLite store for news items, their scores and the events they form.
- `stock_advisor/news/models.py` (88 lines, imported by 36): Plain data classes shared by every news source, the store and the scorers.
- `stock_advisor/news/settings.py` (71 lines, imported by 31): Settings and secrets for the news module, read from the gitignored `.env`.
- `stock_advisor/news/label.py` (308 lines, imported by 22): Label linked news stories with Claude Haiku: relevant, event type, novelty, severity.
- `stock_advisor/bench/signals.py` (776 lines, imported by 21): Signals the bench can test, registered by name.
- `stock_advisor/news/sources/__init__.py` (104 lines, imported by 21): Shared contract and polite-HTTP helper for every news source adapter.
- `stock_advisor/watchlist.py` (76 lines, imported by 21): The list of stocks and series the tool follows.
- `stock_advisor/bench/config.py` (23 lines, imported by 21): Fixed settings of the signals bench. Later tasks only add names here.
- `stock_advisor/bench/ledger.py` (157 lines, imported by 18): Ledger of every signal test: a row is written before the run, failures stay.
- `stock_advisor/price_store.py` (141 lines, imported by 18): On-disk store of price bars, per source, interval and symbol.

## Largest other modules
- `stock_advisor/news/model.py` (1017 lines, imported by 10): Analog and regression model: predict an event's market reaction from similar past events.
- `stock_advisor/news_backtest_cli.py` (838 lines, imported by 8): Walk-forward backtest of the news model: python -m stock_advisor.news_backtest_cli
- `stock_advisor/bench/gates.py` (834 lines, imported by 15): The five gates of milestone 3, run in order on one signal variant; a fail stops the signal.
- `stock_advisor/bench/news_events.py` (720 lines, imported by 3): News event studies: round 1's market-level kinds (Task 4.3a of the signals-bench plan) and
- `stock_advisor/ideas.py` (607 lines, imported by 4)

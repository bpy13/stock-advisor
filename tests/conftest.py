import os

# Each BLAS/OpenMP thread reserves tens of MB of private memory when numpy, scipy and torch load
# (about 1.5 GB with 20 logical CPUs, measured in R30); no test needs the threads. Set before
# numpy is first imported.
for _var in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
    os.environ[_var] = "1"  # assigned, not setdefault: the job queue sets 4 and would win

import pytest  # noqa: E402


@pytest.fixture(autouse=True)
def _no_real_memory_guard(monkeypatch):
    """Mark the guard as already started so `news_cli.main --watch` starts no real thread.

    tests/test_memory_guard.py resets the flag for its own tests.
    """
    monkeypatch.setattr("stock_advisor.memory_guard._started", True)


@pytest.fixture(autouse=True)
def _no_real_telegram(monkeypatch):
    """Blank the Telegram settings so no test can send a real alert to the owner's phone.

    `settings.load_env` never overwrites variables that already exist, so these empty values
    win over the real token in `.env`. A test that needs a token sets its own fake one.
    """
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "")


@pytest.fixture(autouse=True)
def _no_paid_search(monkeypatch):
    """No test may make a paid web search (Task 3.6): the real client cannot be built. Tests of
    the search caller pass a fake client."""
    def refuse():
        raise RuntimeError("no real web search in tests")

    monkeypatch.setattr("stock_advisor.news.search.make_client", refuse)


@pytest.fixture(autouse=True)
def _no_real_borrow_rates(monkeypatch, tmp_path):
    """The long-short gate reads the stock-loan rate store; tests never read the real one
    under data/ (round 17 Task 1.2). A test that needs rates passes its own store."""
    monkeypatch.setattr("stock_advisor.bench.borrow_rates.STORE_PATH", tmp_path / "no-borrow-rates.parquet")
    # The reader is on by default (Task 1.5): no test may reach a real OpenD on this PC.
    monkeypatch.setattr("stock_advisor.bench.borrow_rates._port_open", lambda: False)


@pytest.fixture(autouse=True)
def _drop_real_embedder_after_slow_tests(request):
    """The real sentence model stays in memory once loaded (about 100 MB, plus its torch
    buffers): drop it after each test that loaded it, so later tests do not carry it (R30)."""
    yield
    from stock_advisor.news import scoring

    if scoring._embedder is not None:
        scoring._embedder = None
        import gc

        gc.collect()

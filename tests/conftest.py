import pytest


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

"""Fixed settings of the signals bench. Later tasks only add names here."""

from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parent.parent.parent

# Data after this date stays unseen until gate 5 opens it, once per signal variant.
HOLDOUT_START = "2024-12-01"

# Index timing rows start when all three indices have real opens (round 3, decision 4): before
# it the S&P 500 stands alone and Yahoo's early ^GSPC opens may repeat the close.
TIMESERIES_START = "1987-01-01"

# Gate pass marks.
GATE_T_STAT = 3.0
GATE_DEFLATED_SHARPE = 0.95
GATE_OVERFITTING = 0.05
GATE_FALSE_FINDS = 0.05
GATE_HOLDOUT_SIZE = 0.5  # hold-out effect must be at least half the in-sample size

DATA_DIR = _REPO_ROOT / "data" / "bench"
LEDGER_PATH = _REPO_ROOT / "docs" / "ledger" / "signals.csv"

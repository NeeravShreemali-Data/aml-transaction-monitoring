"""Paths and fixed settings shared by the pipeline, the analysis and the tests."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RAW_DIR = ROOT / "data" / "raw"
SEED_DIR = ROOT / "data" / "seeds"
SQL_DIR = ROOT / "sql"
OUT_DIR = ROOT / "outputs"
DB_PATH = ROOT / "data" / "aml.db"

TRANS_FILE = RAW_DIR / "HI-Small_Trans.csv"
ACCOUNTS_FILE = RAW_DIR / "HI-Small_accounts.csv"
PATTERNS_FILE = RAW_DIR / "HI-Small_Patterns.txt"

# Published size of the HI-Small transaction file (rows, excluding header).
EXPECTED_TRANSACTIONS = 5_078_345

# FINTRAC thresholds are in Canadian dollars.
LCTR_THRESHOLD_CAD = 10_000.0
# Two cash transactions belong to the same 24-hour window when they are
# less than 24 hours apart. Timestamps are recorded to the minute, so the
# widest gap that still counts is 1,439 minutes.
WINDOW_MINUTES = 1439

# Evaluation periods. Almost all activity is on 1-10 September 2022; the few
# hundred rows dated 11-18 September are mostly the tail end of laundering
# chains and would inflate results, so they are excluded from evaluation.
TUNE_DAYS = ("2022-09-01", "2022-09-05")
TEST_DAYS = ("2022-09-06", "2022-09-10")

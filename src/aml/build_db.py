"""Build the SQLite database: raw layer, exchange-rate seed, then the SQL model.

Run from the repository root:
    python -m src.aml.build_db
"""
from __future__ import annotations

import csv
import sqlite3
import statistics
import time
from collections import defaultdict

from .config import (ACCOUNTS_FILE, DB_PATH, EXPECTED_TRANSACTIONS, PATTERNS_FILE,
                     SEED_DIR, SQL_DIR, TRANS_FILE)

SQL_FILES = [
    "01_staging.sql",
    "02_account_day.sql",
    "03_lctr_24h.sql",
    "04_rule_features.sql",
]


def derive_fx_rates(path) -> dict[str, tuple[float, int]]:
    """Units of each currency per 1 US dollar, from transactions paid in US
    dollars and received in another currency (median of the implied rates)."""
    rates: dict[str, list[float]] = defaultdict(list)
    with open(path, newline="") as f:
        r = csv.reader(f)
        next(r)
        for row in r:
            recv_amt, recv_cur, paid_amt, paid_cur = row[5], row[6], row[7], row[8]
            if paid_cur == "US Dollar" and recv_cur != "US Dollar":
                rates[recv_cur].append(float(recv_amt) / float(paid_amt))
    out = {cur: (statistics.median(v), len(v)) for cur, v in rates.items()}
    out["US Dollar"] = (1.0, 0)
    return out


def write_fx_seed(rates, seed_file) -> None:
    seed_file.parent.mkdir(parents=True, exist_ok=True)
    with open(seed_file, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["currency", "units_per_usd", "observations"])
        for cur in sorted(rates):
            w.writerow([cur, f"{rates[cur][0]:.8g}", rates[cur][1]])


def parse_patterns(path):
    """Yield (attempt_id, typology, detail, transaction fields...) rows."""
    attempt = 0
    typology = detail = None
    with open(path) as f:
        for line in f:
            line = line.strip()
            if line.startswith("BEGIN LAUNDERING ATTEMPT"):
                attempt += 1
                head = line.split(" - ", 1)[1]
                typology, _, detail = head.partition(":")
                typology, detail = typology.strip(), detail.strip()
            elif line.startswith("END LAUNDERING ATTEMPT") or not line:
                continue
            else:
                yield [attempt, typology, detail] + line.split(",")


def load_raw(con: sqlite3.Connection, trans_file, accounts_file, patterns_file, seed_file) -> int:
    con.executescript(
        """
        DROP TABLE IF EXISTS raw_transactions;
        CREATE TABLE raw_transactions (
            row_id INTEGER PRIMARY KEY,      -- line number in the file, keeps exact duplicates distinct
            ts TEXT, from_bank TEXT, from_account TEXT, to_bank TEXT, to_account TEXT,
            amount_received REAL, receiving_currency TEXT,
            amount_paid REAL, payment_currency TEXT,
            payment_format TEXT, is_laundering INTEGER);
        DROP TABLE IF EXISTS raw_accounts;
        CREATE TABLE raw_accounts (bank_name TEXT, bank_id TEXT, account_number TEXT,
                                   entity_id TEXT, entity_name TEXT);
        DROP TABLE IF EXISTS raw_patterns;
        CREATE TABLE raw_patterns (attempt_id INTEGER, typology TEXT, detail TEXT,
            ts TEXT, from_bank TEXT, from_account TEXT, to_bank TEXT, to_account TEXT,
            amount_received REAL, receiving_currency TEXT, amount_paid REAL,
            payment_currency TEXT, payment_format TEXT, is_laundering INTEGER);
        DROP TABLE IF EXISTS seed_fx_rates;
        CREATE TABLE seed_fx_rates (currency TEXT PRIMARY KEY, units_per_usd REAL, observations INTEGER);
        """
    )
    with open(trans_file, newline="") as f:
        r = csv.reader(f)
        next(r)
        rows = ((i, *row) for i, row in enumerate(r, start=1))
        con.executemany("INSERT INTO raw_transactions VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", rows)
    with open(accounts_file, newline="") as f:
        r = csv.reader(f)
        next(r)
        con.executemany("INSERT INTO raw_accounts VALUES (?,?,?,?,?)", r)
    con.executemany("INSERT INTO raw_patterns VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    parse_patterns(patterns_file))
    with open(seed_file, newline="") as f:
        r = csv.reader(f)
        next(r)
        con.executemany("INSERT INTO seed_fx_rates VALUES (?,?,?)", r)
    con.commit()
    return con.execute("SELECT COUNT(*) FROM raw_transactions").fetchone()[0]


def run_sql(con: sqlite3.Connection, name: str) -> None:
    con.executescript((SQL_DIR / name).read_text())
    con.commit()


def build(trans_file=TRANS_FILE, accounts_file=ACCOUNTS_FILE, patterns_file=PATTERNS_FILE,
          seed_file=SEED_DIR / "fx_rates_implied.csv", db_path=DB_PATH,
          expected_rows=EXPECTED_TRANSACTIONS, derive_seed=True, verbose=True) -> None:
    t0 = time.time()
    if derive_seed:
        write_fx_seed(derive_fx_rates(trans_file), seed_file)
    if db_path.exists():
        db_path.unlink()
    con = sqlite3.connect(db_path)
    con.execute("PRAGMA journal_mode=OFF")
    con.execute("PRAGMA synchronous=OFF")
    n = load_raw(con, trans_file, accounts_file, patterns_file, seed_file)
    if expected_rows is not None and n != expected_rows:
        raise SystemExit(f"Expected {expected_rows:,} transactions, loaded {n:,}")
    if verbose:
        print(f"raw layer loaded: {n:,} transactions ({time.time() - t0:.0f}s)")
    for name in SQL_FILES:
        t = time.time()
        run_sql(con, name)
        if verbose:
            print(f"{name} done ({time.time() - t:.0f}s)")
    con.close()
    if verbose:
        print(f"database built at {db_path} in {time.time() - t0:.0f}s")


if __name__ == "__main__":
    build()

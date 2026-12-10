"""Shared fixtures.

`mini_db` builds a tiny database from hand-written transactions through the
same SQL files as the real build, so the rule logic can be tested on cases
whose right answers are known. `full_db` is the real database; tests that
need it are skipped when it has not been built.
"""
import csv
import sqlite3
from pathlib import Path

import pytest

from src.aml.build_db import build
from src.aml.config import DB_PATH

HEADER = ["Timestamp", "From Bank", "Account", "To Bank", "Account", "Amount Received",
          "Receiving Currency", "Amount Paid", "Payment Currency", "Payment Format",
          "Is Laundering"]


def t(ts, fb, fa, tb, ta, amount, cur="Canadian Dollar", fmt="Cash", lab=0,
      recv_amount=None, recv_cur=None):
    return [ts, fb, fa, tb, ta, recv_amount if recv_amount is not None else amount,
            recv_cur or cur, amount, cur, fmt, lab]


# Exchange rates for the fixture: units per US dollar.
SEED = [("Canadian Dollar", 1.25), ("Euro", 0.8), ("US Dollar", 1.0)]

ROWS = [
    # 1. Two cash deposits 1,439 minutes apart share a 24-hour window -> aggregated report
    t("2022/09/01 00:00", "007", "A1", "007", "B1", 6000),
    t("2022/09/01 23:59", "007", "A1", "007", "B1", 6000),
    # 2. Exactly 24 hours apart -> separate windows, no report
    t("2022/09/01 00:00", "007", "A2", "007", "B2", 6000),
    t("2022/09/02 00:00", "007", "A2", "007", "B2", 6000),
    # 3. 25 hours apart -> no report
    t("2022/09/01 00:00", "007", "A3", "007", "B3", 6000),
    t("2022/09/02 01:00", "007", "A3", "007", "B3", 6000),
    # 4. A single cash amount of exactly $10,000 -> single report
    t("2022/09/01 10:00", "007", "A4", "007", "B4", 10000),
    # 5. $9,999.99 on its own -> no report
    t("2022/09/01 10:00", "007", "A5", "007", "B5", 9999.99),
    # 6. Structuring: three amounts of $8,000-$9,999 to one bank within three hours
    t("2022/09/02 09:00", "005", "A6", "008", "C1", 8500),
    t("2022/09/02 10:00", "005", "A6", "008", "C2", 9000),
    t("2022/09/02 12:00", "005", "A6", "008", "C3", 9900),
    # 7. Fan-out: one account pays five different accounts on one day (US dollars, ACH)
    *[t("2022/09/03 08:0%d" % i, "001", "A7", "002", f"D{i}", 100, "US Dollar", "ACH")
      for i in range(1, 6)],
    # 8. Return flow: back within 72 hours (yes), at exactly 72 hours (yes), 72h01 (no)
    t("2022/09/03 00:00", "001", "E1", "001", "E2", 500, "US Dollar", "Wire"),
    t("2022/09/05 23:59", "001", "E2", "001", "E1", 400, "US Dollar", "Wire"),
    t("2022/09/03 00:00", "001", "E5", "001", "E6", 500, "US Dollar", "Wire"),
    t("2022/09/06 00:00", "001", "E6", "001", "E5", 400, "US Dollar", "Wire"),
    t("2022/09/03 00:00", "001", "E3", "001", "E4", 500, "US Dollar", "Wire"),
    t("2022/09/06 00:01", "001", "E4", "001", "E3", 400, "US Dollar", "Wire"),
    # 9. Currency conversion inside the wallet, then a payment out the same day
    t("2022/09/04 09:00", "003", "F1", "003", "F1", 1000, "US Dollar", "ACH",
      recv_amount=800, recv_cur="Euro"),
    t("2022/09/04 11:00", "003", "F1", "004", "G1", 5000, "US Dollar", "ACH"),
    # 10. A payment in euros, converted to US and Canadian dollars; labelled laundering
    t("2022/09/04 12:00", "003", "H1", "004", "H2", 100, "Euro", "ACH", lab=1),
]


@pytest.fixture(scope="session")
def mini_db(tmp_path_factory) -> sqlite3.Connection:
    d: Path = tmp_path_factory.mktemp("mini")
    with open(d / "trans.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(HEADER)
        w.writerows(ROWS)
    with open(d / "accounts.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["Bank Name", "Bank ID", "Account Number", "Entity ID", "Entity Name"])
        w.writerow(["Test Bank #1", "007", "A1", "E00001", "Individual #1"])
    (d / "patterns.txt").write_text(
        "BEGIN LAUNDERING ATTEMPT - FAN-OUT:  Max 1-degree Fan-Out\n"
        "2022/09/04 12:00,003,H1,004,H2,100.00,Euro,100.00,Euro,ACH,1\n"
        "END LAUNDERING ATTEMPT - FAN-OUT\n")
    with open(d / "seed.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["currency", "units_per_usd", "observations"])
        w.writerows([(c, r, 0) for c, r in SEED])
    build(d / "trans.csv", d / "accounts.csv", d / "patterns.txt", d / "seed.csv",
          d / "mini.db", expected_rows=len(ROWS), derive_seed=False, verbose=False)
    return sqlite3.connect(d / "mini.db")


@pytest.fixture(scope="session")
def full_db():
    if not DB_PATH.exists():
        pytest.skip("full database not built; run python -m src.aml.build_db")
    return sqlite3.connect(DB_PATH)

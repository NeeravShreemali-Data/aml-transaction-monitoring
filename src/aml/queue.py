"""Write the operating settings into the database, build the alert table
(sql/05_alerts.sql) and export the tables Power BI reads.

Run after src.aml.analysis:
    python -m src.aml.queue
"""
from __future__ import annotations

import json
import sqlite3

import pandas as pd

from . import rules as R
from .config import DB_PATH, OUT_DIR, SQL_DIR

# The worked example assumes the team can review 500 alerts a day. This is a
# planning input, not something the data says; capacity_comparison.csv shows
# the other capacities.
OPERATING_CAPACITY = 500


def main() -> None:
    con = sqlite3.connect(DB_PATH)
    chosen = json.loads((OUT_DIR / "selected_thresholds.json").read_text())[str(OPERATING_CAPACITY)]
    con.executescript("""
        DROP TABLE IF EXISTS cfg_rule_thresholds;
        CREATE TABLE cfg_rule_thresholds (rule_code TEXT PRIMARY KEY, threshold REAL);
        DROP TABLE IF EXISTS cfg_capacity;
        CREATE TABLE cfg_capacity (alerts_per_day INTEGER);
        DROP TABLE IF EXISTS int_risk_scores;
        CREATE TABLE int_risk_scores (acct TEXT, txn_date TEXT, risk_score REAL);
        DROP TABLE IF EXISTS dim_rule;
        CREATE TABLE dim_rule (rule_code TEXT PRIMARY KEY, rule_name TEXT, rationale TEXT,
                               starting_threshold REAL, operating_threshold REAL);
    """)
    con.executemany("INSERT INTO cfg_rule_thresholds VALUES (?, ?)", chosen.items())
    con.execute("INSERT INTO cfg_capacity VALUES (?)", (OPERATING_CAPACITY,))
    scores = pd.read_csv(OUT_DIR / "test_scores.csv.gz")
    con.executemany("INSERT INTO int_risk_scores VALUES (?, ?, ?)", scores.itertuples(index=False))
    con.executemany("INSERT INTO dim_rule VALUES (?, ?, ?, ?, ?)",
                    [(r.code, r.name, r.rationale, r.baseline, chosen.get(r.code)) for r in R.RULES])
    con.execute("CREATE INDEX ix_scores ON int_risk_scores (acct, txn_date)")
    con.commit()
    for name in ("05_alerts.sql", "06_agent_views.sql"):
        con.executescript((SQL_DIR / name).read_text())
        con.commit()

    pbi = OUT_DIR / "powerbi"
    pbi.mkdir(exist_ok=True)
    pd.read_sql("SELECT * FROM fct_alerts ORDER BY txn_date, daily_rank", con).to_csv(
        pbi / "fct_alerts.csv", index=False)
    pd.read_sql("SELECT * FROM dim_rule", con).to_csv(pbi / "dim_rule.csv", index=False)
    pd.read_sql("""SELECT DISTINCT a.bank_id, a.bank_name FROM stg_accounts a
                   WHERE a.bank_id IN (SELECT bank_id FROM fct_alerts) ORDER BY a.bank_id""",
                con).to_csv(pbi / "dim_bank.csv", index=False)
    pd.read_sql("""SELECT txn_date, COUNT(*) AS account_days, SUM(is_laundering_day) AS laundering_account_days
                   FROM fct_rule_features WHERE txn_date BETWEEN '2022-09-06' AND '2022-09-10'
                   GROUP BY txn_date""", con).to_csv(pbi / "daily_totals.csv", index=False)
    n = con.execute("SELECT COUNT(*), SUM(in_model_queue), SUM(any_rule_hit) FROM fct_alerts").fetchone()
    print(f"fct_alerts: {n[0]:,} rows; model queue {n[1]:,}; rule hits {n[2]:,}")


if __name__ == "__main__":
    main()

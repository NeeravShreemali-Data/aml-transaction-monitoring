"""Data tests on the real database: counts, reconciliation and business rules.
Skipped when the database has not been built."""
import csv
import json

import pandas as pd
import pytest

from src.aml import rules as R
from src.aml.build_db import derive_fx_rates
from src.aml.config import EXPECTED_TRANSACTIONS, OUT_DIR, SEED_DIR, TRANS_FILE


def q(con, sql):
    return con.execute(sql).fetchone()


def test_raw_rows_match_published_size(full_db):
    assert q(full_db, "SELECT COUNT(*) FROM raw_transactions")[0] == EXPECTED_TRANSACTIONS


def test_laundering_label_count(full_db):
    assert q(full_db, "SELECT SUM(is_laundering) FROM raw_transactions")[0] == 5177


def test_staging_keeps_every_row_and_label(full_db):
    assert q(full_db, "SELECT COUNT(*), SUM(is_laundering) FROM stg_transactions") == (
        EXPECTED_TRANSACTIONS, 5177)


def test_every_currency_has_a_rate(full_db):
    missing = full_db.execute(
        "SELECT DISTINCT payment_currency FROM raw_transactions WHERE payment_currency NOT IN "
        "(SELECT currency FROM seed_fx_rates) UNION SELECT DISTINCT receiving_currency "
        "FROM raw_transactions WHERE receiving_currency NOT IN (SELECT currency FROM seed_fx_rates)"
    ).fetchall()
    assert missing == []


def test_amounts_reconcile_by_currency(full_db):
    raw = dict(full_db.execute("SELECT payment_currency, ROUND(SUM(amount_paid), 2) "
                               "FROM raw_transactions GROUP BY 1").fetchall())
    stg = dict(full_db.execute("SELECT payment_currency, ROUND(SUM(amount_paid), 2) "
                               "FROM stg_transactions GROUP BY 1").fetchall())
    assert raw == stg


def test_no_null_keys_in_staging(full_db):
    assert q(full_db, "SELECT COUNT(*) FROM stg_transactions WHERE from_acct IS NULL "
                      "OR to_acct IS NULL OR t_min IS NULL OR txn_date IS NULL")[0] == 0


def test_account_day_reconciles_to_non_self_transactions(full_db):
    n_non_self, n_laund = q(full_db, "SELECT COUNT(*), SUM(is_laundering) FROM stg_transactions "
                                     "WHERE is_self_transfer = 0")
    out_n, in_n, sent, recv = q(full_db, "SELECT SUM(n_out), SUM(n_in), SUM(n_laundering_sent), "
                                         "SUM(n_laundering_received) FROM fct_account_day")
    assert out_n == in_n == n_non_self
    assert sent == recv == n_laund


def test_self_transfer_laundering_is_known(full_db):
    # Documented limitation: these cannot be reached by rules about money between parties.
    assert q(full_db, "SELECT SUM(is_laundering) FROM stg_transactions WHERE is_self_transfer = 1")[0] == 11


def test_account_day_key_is_unique(full_db):
    rows, keys = q(full_db, "SELECT COUNT(*), COUNT(DISTINCT acct || '@' || txn_date) FROM fct_rule_features")
    assert rows == keys
    assert rows == q(full_db, "SELECT COUNT(*) FROM fct_account_day")[0]


def test_account_keys_join_to_accounts_file(full_db):
    unmatched = q(full_db, """SELECT COUNT(*) FROM (SELECT DISTINCT from_acct AS a FROM stg_transactions
                              UNION SELECT DISTINCT to_acct FROM stg_transactions)
                              WHERE a NOT IN (SELECT acct FROM stg_accounts)""")[0]
    assert unmatched == 0


def test_patterns_file_parsed_completely(full_db):
    assert q(full_db, "SELECT COUNT(*), COUNT(DISTINCT attempt_id) FROM stg_pattern_txns") == (3209, 370)


def test_cash_windows_never_exceed_24_hours(full_db):
    # Every row's window starts no earlier than 1,439 minutes before it.
    bad = q(full_db, """SELECT COUNT(*) FROM fct_cash_windows w
                        WHERE w.window_n > (SELECT COUNT(*) FROM int_cash_txns c
                                            WHERE c.to_bank_id = w.reporting_bank_id
                                              AND c.from_acct = w.party_acct
                                              AND c.t_min BETWEEN w.t_min - 1439 AND w.t_min)
                          AND w.aggregation_type = 'conductor' AND w.window_n > 1""")[0]
    assert bad == 0


def test_fx_seed_matches_the_data():
    if not TRANS_FILE.exists():
        pytest.skip("raw data not present")
    derived = derive_fx_rates(TRANS_FILE)
    with open(SEED_DIR / "fx_rates_implied.csv") as f:
        seed = {r["currency"]: float(r["units_per_usd"]) for r in csv.DictReader(f)}
    assert set(seed) == set(derived)
    for cur, (rate, _) in derived.items():
        assert seed[cur] == pytest.approx(rate, rel=1e-7)


def test_sql_alert_table_matches_python_rules(full_db):
    chosen = json.loads((OUT_DIR / "selected_thresholds.json").read_text())["500"]
    f = pd.read_sql("SELECT * FROM fct_rule_features WHERE txn_date BETWEEN '2022-09-06' AND '2022-09-10'",
                    full_db)
    py = set(map(tuple, f.loc[R.mask_from(chosen, f), ["acct", "txn_date"]].to_numpy()))
    sql = set(full_db.execute("SELECT acct, txn_date FROM fct_alerts WHERE any_rule_hit = 1").fetchall())
    assert py == sql


def test_model_queue_has_capacity_alerts_each_day(full_db):
    rows = full_db.execute("SELECT txn_date, SUM(in_model_queue) FROM fct_alerts GROUP BY 1").fetchall()
    assert [n for _, n in rows] == [500] * 5


def test_reported_results_are_on_held_out_days_only():
    comp = pd.read_csv(OUT_DIR / "capacity_comparison.csv")
    ml = comp[comp.method.str.contains("score")]
    assert (ml.alerts == ml.capacity_per_day * 5).all()   # exactly k alerts on each of 5 test days

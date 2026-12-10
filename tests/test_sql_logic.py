"""Rule and reporting logic on hand-built cases with known answers."""
import pytest


def one(con, sql, *args):
    return con.execute(sql, args).fetchone()


def lctr(con, acct, kind="conductor"):
    return con.execute(
        "SELECT trigger_type, ts, window_cad FROM fct_lctr_candidates "
        "WHERE aggregation_type = ? AND party_acct = ? ORDER BY ts", (kind, acct)).fetchall()


def feature(con, acct, date, col):
    return one(con, f"SELECT {col} FROM fct_rule_features WHERE acct = ? AND txn_date = ?",
               acct, date)[0]


def test_every_fixture_row_reaches_staging(mini_db):
    from tests.conftest import ROWS
    assert one(mini_db, "SELECT COUNT(*) FROM stg_transactions")[0] == len(ROWS)


def test_cash_1439_minutes_apart_is_one_window(mini_db):
    assert lctr(mini_db, "7|A1") == [("aggregated", "2022-09-01 23:59", 12000.0)]


def test_cash_exactly_24_hours_apart_is_not_aggregated(mini_db):
    assert lctr(mini_db, "7|A2") == []


def test_cash_25_hours_apart_is_not_aggregated(mini_db):
    assert lctr(mini_db, "7|A3") == []


def test_single_cash_of_exactly_10000_is_reported(mini_db):
    assert lctr(mini_db, "7|A4") == [("single", "2022-09-01 10:00", 10000.0)]


def test_single_cash_just_under_10000_is_not_reported(mini_db):
    assert lctr(mini_db, "7|A5") == []


def test_beneficiary_aggregation_mirrors_conductor_here(mini_db):
    # B1 received both deposits from A1, so the beneficiary view also triggers.
    assert lctr(mini_db, "7|B1", "beneficiary") == [("aggregated", "2022-09-01 23:59", 12000.0)]


def test_structuring_counts_near_threshold_amounts(mini_db):
    assert feature(mini_db, "5|A6", "2022-09-02", "max_near_8k") == 3
    assert feature(mini_db, "5|A6", "2022-09-02", "max_cash_window_cad") == pytest.approx(27400)


def test_fan_out_counts_distinct_receivers(mini_db):
    assert feature(mini_db, "1|A7", "2022-09-03", "n_receivers") == 5
    assert feature(mini_db, "1|A7", "2022-09-03", "n_out") == 5


def test_return_within_72_hours_counts(mini_db):
    assert feature(mini_db, "1|E1", "2022-09-03", "n_return_counterparties") == 1


def test_return_at_exactly_72_hours_counts(mini_db):
    assert feature(mini_db, "1|E5", "2022-09-03", "n_return_counterparties") == 1


def test_return_after_72_hours_does_not_count(mini_db):
    assert feature(mini_db, "1|E3", "2022-09-03", "n_return_counterparties") == 0


def test_in_wallet_conversion_is_counted_and_excluded_from_flows(mini_db):
    assert feature(mini_db, "3|F1", "2022-09-04", "n_self_fx") == 1
    # The self-transfer is not a payment to anyone: only the $5,000 payment counts.
    assert feature(mini_db, "3|F1", "2022-09-04", "out_usd") == pytest.approx(5000)
    assert feature(mini_db, "3|F1", "2022-09-04", "n_receivers") == 1


def test_currency_conversion_uses_seed_rates(mini_db):
    usd, cad = one(mini_db, "SELECT amount_paid_usd, amount_paid_cad FROM stg_transactions "
                            "WHERE from_acct = '3|H1'")
    assert usd == pytest.approx(125.0)      # 100 euros at 0.8 euros per US dollar
    assert cad == pytest.approx(156.25)     # 125 US dollars at 1.25 CAD per US dollar


def test_laundering_label_reaches_both_account_days(mini_db):
    assert feature(mini_db, "3|H1", "2022-09-04", "is_laundering_day") == 1
    assert feature(mini_db, "4|H2", "2022-09-04", "is_laundering_day") == 1
    assert feature(mini_db, "3|F1", "2022-09-04", "is_laundering_day") == 0


def test_bank_codes_with_leading_zeros_are_one_bank(mini_db):
    # "007" in the file and 7 as an integer must give the same account key.
    assert one(mini_db, "SELECT COUNT(*) FROM stg_transactions WHERE from_acct = '7|A1'")[0] == 2


def test_pattern_file_is_parsed(mini_db):
    assert one(mini_db, "SELECT typology, from_acct FROM stg_pattern_txns") == ("FAN-OUT", "3|H1")

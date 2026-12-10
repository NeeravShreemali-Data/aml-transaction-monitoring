-- 03_lctr_24h.sql
-- Large cash transaction candidates under FINTRAC's 24-hour rule, and the
-- cash features the structuring rule uses.
--
-- Each receiving bank is treated as the reporting entity. Cash it receives is
-- aggregated two ways, as FINTRAC describes:
--   conductor   = the same sending account, at the same receiving bank
--   beneficiary = the same receiving account
-- Two transactions share a window when they are less than 24 hours apart
-- (timestamps are to the minute, so up to 1,439 minutes). Amounts are
-- converted to Canadian dollars with the implied exchange rates.

DROP TABLE IF EXISTS int_cash_txns;
CREATE TABLE int_cash_txns AS
SELECT txn_id, ts, txn_date, t_min, from_acct, to_bank_id, to_acct,
       amount_paid_cad, is_laundering
FROM stg_transactions
WHERE payment_format = 'Cash' AND is_self_transfer = 0;
CREATE INDEX ix_cash_conductor ON int_cash_txns (to_bank_id, from_acct, t_min);

DROP TABLE IF EXISTS fct_cash_windows;
CREATE TABLE fct_cash_windows AS
SELECT 'conductor'                                AS aggregation_type,
       to_bank_id                                 AS reporting_bank_id,
       from_acct                                  AS party_acct,
       txn_id, ts, txn_date, t_min, amount_paid_cad, is_laundering,
       COUNT(*) OVER w                            AS window_n,
       SUM(amount_paid_cad) OVER w                AS window_cad,
       SUM(amount_paid_cad >= 7000 AND amount_paid_cad < 10000) OVER w AS window_near_7k,
       SUM(amount_paid_cad >= 8000 AND amount_paid_cad < 10000) OVER w AS window_near_8k,
       SUM(amount_paid_cad >= 9000 AND amount_paid_cad < 10000) OVER w AS window_near_9k
FROM int_cash_txns
WINDOW w AS (PARTITION BY to_bank_id, from_acct ORDER BY t_min
             RANGE BETWEEN 1439 PRECEDING AND CURRENT ROW)
UNION ALL
SELECT 'beneficiary', to_bank_id, to_acct,
       txn_id, ts, txn_date, t_min, amount_paid_cad, is_laundering,
       COUNT(*) OVER w, SUM(amount_paid_cad) OVER w,
       SUM(amount_paid_cad >= 7000 AND amount_paid_cad < 10000) OVER w,
       SUM(amount_paid_cad >= 8000 AND amount_paid_cad < 10000) OVER w,
       SUM(amount_paid_cad >= 9000 AND amount_paid_cad < 10000) OVER w
FROM int_cash_txns
WINDOW w AS (PARTITION BY to_acct ORDER BY t_min
             RANGE BETWEEN 1439 PRECEDING AND CURRENT ROW);

-- A report is triggered when a window reaches $10,000. A single transaction of
-- $10,000 or more is a report on its own; otherwise it is an aggregated report.
DROP TABLE IF EXISTS fct_lctr_candidates;
CREATE TABLE fct_lctr_candidates AS
SELECT aggregation_type, reporting_bank_id, party_acct, txn_id, ts, txn_date,
       amount_paid_cad, window_n, window_cad, is_laundering,
       CASE WHEN amount_paid_cad >= 10000 THEN 'single' ELSE 'aggregated' END AS trigger_type
FROM fct_cash_windows
WHERE window_cad >= 10000;

-- Structuring features per sending account and day (conductor view).
DROP TABLE IF EXISTS int_structuring_day;
CREATE TABLE int_structuring_day AS
SELECT party_acct      AS acct,
       txn_date,
       MAX(window_cad)      AS max_cash_window_cad,
       MAX(window_n)        AS max_cash_window_n,
       MAX(window_near_7k)  AS max_near_7k,
       MAX(window_near_8k)  AS max_near_8k,
       MAX(window_near_9k)  AS max_near_9k
FROM fct_cash_windows
WHERE aggregation_type = 'conductor'
GROUP BY party_acct, txn_date;
CREATE UNIQUE INDEX ix_struct ON int_structuring_day (acct, txn_date);

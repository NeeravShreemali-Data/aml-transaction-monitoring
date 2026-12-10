-- 04_rule_features.sql
-- Everything the monitoring rules need, one row per account per day.

-- Return flow: the account sends money to a counterparty, and that counterparty
-- sends money back to it within the next 72 hours (a two-hop cycle).
CREATE INDEX IF NOT EXISTS ix_stg_pair ON stg_transactions (from_acct, to_acct, t_min);

DROP TABLE IF EXISTS int_return_flow_day;
CREATE TABLE int_return_flow_day AS
SELECT o.from_acct                 AS acct,
       o.txn_date,
       COUNT(DISTINCT o.to_acct)   AS n_return_counterparties
FROM stg_transactions o
WHERE o.is_self_transfer = 0
  AND EXISTS (
        SELECT 1 FROM stg_transactions r
        WHERE r.from_acct = o.to_acct
          AND r.to_acct   = o.from_acct
          AND r.t_min >  o.t_min
          AND r.t_min <= o.t_min + 4320)
GROUP BY o.from_acct, o.txn_date;
CREATE UNIQUE INDEX ix_ret ON int_return_flow_day (acct, txn_date);

-- Currency conversion inside the account's own wallet (a self-transfer paid in
-- one currency and received in another). Almost all cross-currency activity in
-- this data is of this kind, so it is measured separately.
DROP TABLE IF EXISTS int_self_fx_day;
CREATE TABLE int_self_fx_day AS
SELECT from_acct AS acct, txn_date,
       COUNT(*)             AS n_self_fx,
       SUM(amount_paid_usd) AS self_fx_usd
FROM stg_transactions
WHERE is_self_transfer = 1 AND is_cross_currency = 1
GROUP BY from_acct, txn_date;
CREATE UNIQUE INDEX ix_sfx ON int_self_fx_day (acct, txn_date);

DROP TABLE IF EXISTS fct_rule_features;
CREATE TABLE fct_rule_features AS
SELECT d.*,
       COALESCE(r.n_return_counterparties, 0) AS n_return_counterparties,
       COALESCE(x.n_self_fx, 0)               AS n_self_fx,
       COALESCE(x.self_fx_usd, 0)             AS self_fx_usd,
       COALESCE(s.max_cash_window_cad, 0)     AS max_cash_window_cad,
       COALESCE(s.max_cash_window_n, 0)       AS max_cash_window_n,
       COALESCE(s.max_near_7k, 0)             AS max_near_7k,
       COALESCE(s.max_near_8k, 0)             AS max_near_8k,
       COALESCE(s.max_near_9k, 0)             AS max_near_9k,
       -- pass-through: share of the day's inflow that also left the account
       CASE WHEN d.in_usd > 0 AND d.out_usd > 0
            THEN MIN(d.in_usd, d.out_usd) / MAX(d.in_usd, d.out_usd) ELSE 0 END AS flow_balance
FROM fct_account_day d
LEFT JOIN int_return_flow_day r ON r.acct = d.acct AND r.txn_date = d.txn_date
LEFT JOIN int_structuring_day s ON s.acct = d.acct AND s.txn_date = d.txn_date
LEFT JOIN int_self_fx_day     x ON x.acct = d.acct AND x.txn_date = d.txn_date;

CREATE UNIQUE INDEX ix_rf ON fct_rule_features (acct, txn_date);

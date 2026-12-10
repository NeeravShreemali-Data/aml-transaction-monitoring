-- 02_account_day.sql
-- One row per account per calendar day with any non-self activity.
-- Self-transfers (same bank and account on both sides) are excluded: they
-- move no money between parties.

DROP TABLE IF EXISTS int_out_day;
CREATE TABLE int_out_day AS
SELECT from_acct                         AS acct,
       txn_date,
       COUNT(*)                          AS n_out,
       SUM(amount_paid_usd)              AS out_usd,
       MAX(amount_paid_usd)              AS max_out_usd,
       COUNT(DISTINCT to_acct)           AS n_receivers,
       SUM(payment_format = 'Cash')      AS n_out_cash,
       SUM(is_cross_currency)            AS n_out_cross_currency,
       SUM(payment_format = 'ACH')       AS n_out_ach,
       MAX(is_laundering)                AS sent_laundering,
       SUM(is_laundering)                AS n_laundering_sent
FROM stg_transactions
WHERE is_self_transfer = 0
GROUP BY from_acct, txn_date;

DROP TABLE IF EXISTS int_in_day;
CREATE TABLE int_in_day AS
SELECT to_acct                           AS acct,
       txn_date,
       COUNT(*)                          AS n_in,
       SUM(amount_received_usd)          AS in_usd,
       COUNT(DISTINCT from_acct)         AS n_senders,
       MAX(is_laundering)                AS received_laundering,
       SUM(is_laundering)                AS n_laundering_received
FROM stg_transactions
WHERE is_self_transfer = 0
GROUP BY to_acct, txn_date;

CREATE INDEX ix_out_day ON int_out_day (acct, txn_date);
CREATE INDEX ix_in_day  ON int_in_day  (acct, txn_date);

DROP TABLE IF EXISTS fct_account_day;
CREATE TABLE fct_account_day AS
WITH keys AS (
    SELECT acct, txn_date FROM int_out_day
    UNION
    SELECT acct, txn_date FROM int_in_day
)
SELECT k.acct, k.txn_date,
       COALESCE(o.n_out, 0)                AS n_out,
       COALESCE(o.out_usd, 0)              AS out_usd,
       COALESCE(o.max_out_usd, 0)          AS max_out_usd,
       COALESCE(o.n_receivers, 0)          AS n_receivers,
       COALESCE(o.n_out_cash, 0)           AS n_out_cash,
       COALESCE(o.n_out_cross_currency, 0) AS n_out_cross_currency,
       COALESCE(o.n_out_ach, 0)            AS n_out_ach,
       COALESCE(i.n_in, 0)                 AS n_in,
       COALESCE(i.in_usd, 0)               AS in_usd,
       COALESCE(i.n_senders, 0)            AS n_senders,
       -- label: the account sent or received at least one laundering transaction that day
       MAX(COALESCE(o.sent_laundering, 0), COALESCE(i.received_laundering, 0)) AS is_laundering_day,
       COALESCE(o.n_laundering_sent, 0)     AS n_laundering_sent,
       COALESCE(i.n_laundering_received, 0) AS n_laundering_received
FROM keys k
LEFT JOIN int_out_day o ON o.acct = k.acct AND o.txn_date = k.txn_date
LEFT JOIN int_in_day  i ON i.acct = k.acct AND i.txn_date = k.txn_date;

CREATE UNIQUE INDEX ix_fad ON fct_account_day (acct, txn_date);

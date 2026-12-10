-- 01_staging.sql
-- Staging layer: one cleaned row per raw transaction. Nothing is dropped here;
-- quality issues are flagged so tests and analysis can decide what to do.

DROP TABLE IF EXISTS stg_transactions;
CREATE TABLE stg_transactions AS
WITH base AS (
    SELECT
        t.row_id                                              AS txn_id,
        replace(t.ts, '/', '-')                               AS ts,
        substr(replace(t.ts, '/', '-'), 1, 10)                AS txn_date,
        -- minutes since 2022-09-01 00:00, used for rolling 24-hour windows
        CAST(round((julianday(replace(t.ts, '/', '-')) - julianday('2022-09-01 00:00')) * 1440) AS INTEGER)
                                                              AS t_min,
        CAST(t.from_bank AS INTEGER)                          AS from_bank_id,
        t.from_account,
        CAST(t.to_bank AS INTEGER)                            AS to_bank_id,
        t.to_account,
        t.amount_paid, t.payment_currency,
        t.amount_received, t.receiving_currency,
        t.payment_format,
        t.is_laundering
    FROM raw_transactions t
)
SELECT
    b.txn_id, b.ts, b.txn_date, b.t_min,
    b.from_bank_id, b.from_account,
    b.from_bank_id || '|' || b.from_account                  AS from_acct,
    b.to_bank_id, b.to_account,
    b.to_bank_id || '|' || b.to_account                      AS to_acct,
    b.amount_paid, b.payment_currency,
    b.amount_received, b.receiving_currency,
    b.amount_paid / fp.units_per_usd                          AS amount_paid_usd,
    b.amount_paid / fp.units_per_usd * cad.units_per_usd      AS amount_paid_cad,
    b.amount_received / fr.units_per_usd                      AS amount_received_usd,
    b.payment_format,
    CASE WHEN b.from_bank_id = b.to_bank_id AND b.from_account = b.to_account THEN 1 ELSE 0 END
                                                              AS is_self_transfer,
    CASE WHEN b.payment_currency <> b.receiving_currency THEN 1 ELSE 0 END
                                                              AS is_cross_currency,
    b.is_laundering
FROM base b
JOIN seed_fx_rates fp  ON fp.currency  = b.payment_currency
JOIN seed_fx_rates fr  ON fr.currency  = b.receiving_currency
JOIN seed_fx_rates cad ON cad.currency = 'Canadian Dollar';

CREATE INDEX ix_stg_from ON stg_transactions (from_acct, t_min);
CREATE INDEX ix_stg_to   ON stg_transactions (to_acct, t_min);
CREATE INDEX ix_stg_date ON stg_transactions (txn_date);

DROP TABLE IF EXISTS stg_accounts;
CREATE TABLE stg_accounts AS
SELECT CAST(bank_id AS INTEGER) || '|' || account_number AS acct,
       CAST(bank_id AS INTEGER)                          AS bank_id,
       bank_name, account_number, entity_id, entity_name,
       substr(entity_name, 1, instr(entity_name, ' #') - 1) AS entity_type
FROM raw_accounts;
CREATE INDEX ix_acc ON stg_accounts (acct);

-- Laundering pattern labels, matched back to transactions. One transaction can
-- appear in more than one attempt; keep the first typology for reporting.
DROP TABLE IF EXISTS stg_pattern_txns;
CREATE TABLE stg_pattern_txns AS
SELECT p.attempt_id, p.typology,
       replace(p.ts, '/', '-')                              AS ts,
       CAST(p.from_bank AS INTEGER) || '|' || p.from_account AS from_acct,
       CAST(p.to_bank AS INTEGER) || '|' || p.to_account     AS to_acct,
       p.amount_paid, p.payment_currency
FROM raw_patterns p;

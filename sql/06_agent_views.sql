-- 06_agent_views.sql
-- The only objects the AI agent may read. They cover the test days and leave out
-- every laundering label: an investigator does not know the answer, so the
-- agent must not either.

DROP VIEW IF EXISTS v_agent_alerts;
CREATE VIEW v_agent_alerts AS
SELECT acct, txn_date, risk_score, daily_rank, in_model_queue,
       hit_r1_structuring, hit_r2_fan_out, hit_r3_fan_in, hit_r4_pass_through,
       hit_r5_return_flow, hit_r6_convert_then_pay, any_rule_hit,
       n_out, out_usd, n_receivers, n_in, in_usd, n_senders, n_self_fx,
       n_return_counterparties, max_near_8k
FROM fct_alerts;

DROP VIEW IF EXISTS v_agent_transactions;
CREATE VIEW v_agent_transactions AS
SELECT txn_id, ts, txn_date, t_min, from_acct, to_acct, amount_paid, payment_currency,
       amount_received, receiving_currency, amount_paid_usd, payment_format,
       is_self_transfer, is_cross_currency
FROM stg_transactions
WHERE txn_date BETWEEN '2022-09-06' AND '2022-09-10';

DROP VIEW IF EXISTS v_agent_rules;
CREATE VIEW v_agent_rules AS
SELECT rule_code, rule_name, rationale, starting_threshold, operating_threshold FROM dim_rule;

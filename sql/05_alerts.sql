-- 05_alerts.sql
-- The alert table for the investigation team and Power BI, for the test days.
-- Inputs written by src/aml/queue.py:
--   cfg_rule_thresholds (rule_code, threshold)  rules chosen for the operating capacity
--   cfg_capacity        (alerts_per_day)        how many alerts the team reviews a day
--   int_risk_scores     (acct, txn_date, risk_score)  gradient boosting, behaviour features
-- A rule with no row in cfg_rule_thresholds is switched off.

DROP TABLE IF EXISTS fct_alerts;
CREATE TABLE fct_alerts AS
WITH th AS (
    SELECT
        (SELECT threshold FROM cfg_rule_thresholds WHERE rule_code = 'R1_STRUCTURING')      AS r1,
        (SELECT threshold FROM cfg_rule_thresholds WHERE rule_code = 'R2_FAN_OUT')          AS r2,
        (SELECT threshold FROM cfg_rule_thresholds WHERE rule_code = 'R3_FAN_IN')           AS r3,
        (SELECT threshold FROM cfg_rule_thresholds WHERE rule_code = 'R4_PASS_THROUGH')     AS r4,
        (SELECT threshold FROM cfg_rule_thresholds WHERE rule_code = 'R5_RETURN_FLOW')      AS r5,
        (SELECT threshold FROM cfg_rule_thresholds WHERE rule_code = 'R6_CONVERT_THEN_PAY') AS r6
),
scored AS (
    SELECT f.*, s.risk_score,
           ROW_NUMBER() OVER (PARTITION BY f.txn_date ORDER BY s.risk_score DESC, f.acct) AS daily_rank
    FROM fct_rule_features f
    JOIN int_risk_scores s ON s.acct = f.acct AND s.txn_date = f.txn_date
),
flagged AS (
    SELECT s.*,
        COALESCE(s.max_near_8k >= th.r1, 0)                                   AS hit_r1_structuring,
        COALESCE(s.n_receivers >= th.r2, 0)                                   AS hit_r2_fan_out,
        COALESCE(s.n_senders >= th.r3, 0)                                     AS hit_r3_fan_in,
        COALESCE(s.flow_balance >= th.r4 AND s.out_usd >= 10000, 0)           AS hit_r4_pass_through,
        COALESCE(s.n_return_counterparties >= th.r5, 0)                       AS hit_r5_return_flow,
        COALESCE(s.out_usd >= th.r6 AND s.n_self_fx >= 1, 0)                  AS hit_r6_convert_then_pay
    FROM scored s CROSS JOIN th
)
SELECT acct,
       CAST(substr(acct, 1, instr(acct, '|') - 1) AS INTEGER) AS bank_id,
       txn_date, risk_score, daily_rank,
       CASE WHEN daily_rank <= (SELECT alerts_per_day FROM cfg_capacity) THEN 1 ELSE 0 END AS in_model_queue,
       hit_r1_structuring, hit_r2_fan_out, hit_r3_fan_in, hit_r4_pass_through,
       hit_r5_return_flow, hit_r6_convert_then_pay,
       MAX(hit_r1_structuring, hit_r2_fan_out, hit_r3_fan_in, hit_r4_pass_through,
           hit_r5_return_flow, hit_r6_convert_then_pay) AS any_rule_hit,
       n_out, out_usd, n_receivers, n_in, in_usd, n_senders, n_self_fx,
       n_return_counterparties, max_near_8k,
       is_laundering_day
FROM flagged
WHERE daily_rank <= (SELECT alerts_per_day FROM cfg_capacity)
   OR MAX(hit_r1_structuring, hit_r2_fan_out, hit_r3_fan_in, hit_r4_pass_through,
          hit_r5_return_flow, hit_r6_convert_then_pay) = 1;

CREATE UNIQUE INDEX ix_alerts ON fct_alerts (acct, txn_date);

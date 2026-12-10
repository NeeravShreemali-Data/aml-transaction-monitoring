# KPI dictionary

| KPI | Definition | Formula | Grain | Owner |
| --- | --- | --- | --- | --- |
| Alerts | Account-days flagged for review | Count of account-days where any active rule fires, or the risk score ranks the account-day within the daily capacity | Account-day | AML Operations |
| Alerts per day | Average daily alert volume | Alerts ÷ number of days in the period | Day | AML Operations |
| Precision (share of alerts that are laundering) | Of the alerts, the share that involve laundering | Alerts where the account sent or received at least one laundering transaction that day ÷ alerts | Alert | AML Analytics |
| Recall (account-days) | Of the account-days with laundering, the share that were alerted | Alerted laundering account-days ÷ all laundering account-days | Account-day | AML Analytics |
| Transaction coverage | Of the laundering transactions, the share an investigator would reach | Laundering transactions whose sending or receiving account-day was alerted ÷ all laundering transactions | Transaction | AML Analytics |
| Capacity | Alerts the team can review per day | Planning input (100, 250, 500, 1,000) | Day | AML Operations |
| Average precision | How well a score ranks laundering account-days above the rest, over all cut-offs | scikit-learn `average_precision_score` on the test days | Model | Model Risk Management |
| Large cash transaction report candidate | A cash transaction whose 24-hour window reaches $10,000 CAD | Window sum ≥ 10,000 CAD; single when the transaction alone is ≥ 10,000 | Transaction | AML Compliance |
| Agent checker pass rate | Share of drafts where every number traces to a tool result, accounts are real and no decision language is used | Drafts passing `checker.check` ÷ drafts | Draft | AML Analytics |

## Notes

- **Two kinds of recall.** Recall counts account-days; transaction coverage counts transactions.
  One large laundering account-day can hold many laundering transactions, so the two differ.
- **Self-transfers** (same bank and account on both sides) are left out of account-day activity,
  because they move no money between parties. 11 laundering transactions are self-transfers, so
  no rule about payments between parties can reach them.
- **24-hour window.** Two cash transactions are in one window when they are less than 24 hours
  apart. Timestamps are to the minute, so the widest gap is 1,439 minutes; transactions exactly
  24 hours apart are not aggregated. This is a stated assumption, tested in
  `tests/test_sql_logic.py`.
- **Exchange rates.** Each currency's rate is the median of the rates implied by transactions paid
  in US dollars and received in that currency (`data/seeds/fx_rates_implied.csv`).

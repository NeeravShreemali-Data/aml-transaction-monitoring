# Requirements

## Business questions

| # | Question | Answered in |
| --- | --- | --- |
| Q1 | How many alerts does each rule raise, and what share involve laundering? | `outputs/rule_grid_test.csv`, `images/rule_tradeoffs.png` |
| Q2 | Which rule settings catch the most laundering within a daily capacity? | `src/aml/rules.py` `select_rules`, `outputs/selected_thresholds.json` |
| Q3 | Does a risk score rank alerts better than the rules at the same capacity? | `outputs/capacity_comparison.csv`, `images/capacity_comparison.png` |
| Q4 | How much of the result depends on signals that may be quirks of the simulator? | the three model feature sets in `src/aml/model.py` |
| Q5 | Which laundering patterns does each method reach? | `outputs/typology_coverage_500.csv`, `images/typology_coverage.png` |
| Q6 | Which cash transactions trigger a large cash transaction report under the 24-hour rule? | `sql/03_lctr_24h.sql`, `outputs/lctr_candidates_summary.csv` |
| Q7 | Can an AI agent draft safe, accurate case summaries? | `src/aml/agent/`, `evals/`, `outputs/agent_eval_*` |

## Data requirements

- Source: IBM Transactions for Anti Money Laundering, HI-Small files, from Kaggle (CDLA-Sharing 1.0).
- Grain of the main fact table: one row per account per calendar day with any payment to or from
  another account (`fct_account_day`).
- Account key: bank ID as an integer plus account number (account numbers alone are not unique).
- Amounts converted to US and Canadian dollars with exchange rates implied by the data itself.

## Evaluation design

- Tuning and model training: 1-5 September 2022. Testing: 6-10 September 2022.
- 11-18 September is excluded: it holds 1,108 transactions, of which 655 are laundering, the tail
  end of laundering chains, which would make any method look better than it is.
- An alert is an account-day. It is a true positive when the account sent or received at least
  one laundering transaction that day.
- Capacity (alerts reviewed per day) is a planning input, not a fact from the data. Results are
  shown for 100, 250, 500 and 1,000.

## Non-functional requirements

- One command rebuilds everything (`python run_pipeline.py`).
- Tests cover the rule logic on hand-built cases, data reconciliation and the AI layer.
- The AI agent is read-only and cannot see laundering labels.

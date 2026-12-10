# Model card: alert risk score

| Field | Value |
| --- | --- |
| Model | Gradient boosting classifier (scikit-learn `HistGradientBoostingClassifier`, 300 iterations, learning rate 0.05, 31 leaves, L2 1.0, seed 42) |
| Purpose | Rank account-days so investigators review the riskiest first. It does not decide anything. |
| Owner | AML Analytics (fictional) |
| Model risk tier | High: it shapes which possible crime is reviewed (a judgement for Model Risk Management under OSFI E-23) |
| Training data | Account-days on 1-5 September 2022 from the synthetic IBM HI-Small dataset: 1,147,061 rows, 3,170 laundering |
| Test data | Account-days on 6-10 September 2022: 1,168,899 rows, 3,960 laundering |
| Features | 15 behaviour features per account-day: payments out (count, US dollar amount, largest payment), payments in (count, US dollar amount), distinct receivers and senders, counterparties that sent money back within 72 hours, in/out balance, cash window total and count, cash amounts of $8,000-$9,999 CAD in 24 hours, outgoing cross-currency payments, in-wallet conversions (count and amount) |
| Not used | Payment format (a simulator quirk), any label or pattern information |

## Results on the test days

| Measure | Value |
| --- | --- |
| Average precision | 0.200 (the share of laundering account-days is 0.0034) |
| Share of alerts that are laundering, top 500 a day | 33.6% |
| Laundering account-days caught, top 500 a day | 21.2% |
| Laundering transactions reached, top 500 a day | 54.2% |

## Checks run

| Check | Result |
| --- | --- |
| Same model without the in-wallet conversion features | Average precision 0.076; 13.8% of the top 500 a day are laundering, still above the tuned rules' 9.9% |
| Same model with payment formats added | Average precision 0.286; rejected, because it learns the simulator's ACH quirk |
| Logistic regression on the same features | Average precision 0.052; the simpler model ranks far worse |
| Time-based split | Training days come before test days; no account-day appears in both |

## Known limits

- Synthetic data with complete labels; real labels are incomplete and delayed.
- The in-wallet conversion signal may be partly a simulator effect; it must be tested on real data.
- Features use only the same day. Account history (for example, a sudden change from normal
  behaviour) would likely help and is left for later work.
- The score's values are for ranking; they should not be read as probabilities.

## Monitoring

- Weekly: share of score-queue alerts confirmed by investigators, against 33.6% in testing.
- Monthly: distribution of each feature against the training days (population stability).
- Retrain and re-validate if precision falls by a third or more for two weeks in a row, or a
  feature's distribution shifts materially.

## Inventory entry (OSFI E-23 style)

| Field | Value |
| --- | --- |
| ID | AML-RS-001 |
| Type | Machine learning, supervised classification |
| Use | Alert prioritisation |
| Decision made by | Investigator |
| Validation status | Not independently validated (portfolio project) |
| Code | `src/aml/model.py`, trained in `src/aml/analysis.py` |

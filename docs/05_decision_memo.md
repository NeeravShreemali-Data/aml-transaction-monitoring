# Decision memo: re-tuning transaction monitoring

*To: Chief Anti-Money Laundering Officer · From: AML Analytics · Fictional bank, synthetic data*

## Recommendation

Rank the daily alert queue with the behaviour-based risk score, keep the cash-structuring rule
switched on as a regulatory control, and run both side by side as a pilot before any change goes
live. At 500 alerts a day on held-out test days, the risk score's alerts were laundering 33.6% of
the time, against 9.9% for the best tuned rules and 2.75% for today's starting rules.

## The numbers (test days 6-10 September 2022)

| Method | Alerts per day | Share of alerts that are laundering | Laundering transactions reached |
| --- | --- | --- | --- |
| Starting rules (all six, default thresholds) | 7,688 | 2.75% | 64.4% |
| Tuned rules, within 500 a day | 479 | 9.9% | 23.7% |
| Risk score, top 500 a day | 500 | 33.6% | 54.2% |
| Risk score without the currency-conversion signal, top 500 a day | 500 | 13.8% | 35.6% |

## Why

- The starting rules reach 64.4% of laundering transactions but need about 7,688 reviews a day,
  far beyond the team's capacity, and 97% of those alerts are not laundering.
- Tuning the rules to fit 500 a day raises their precision to 9.9% but cuts coverage to 23.7%:
  no single rule is both precise and broad.
- The risk score combines the same signals and ranks account-days, so the team reviews the
  riskiest 500 first. It reaches more than twice the laundering of the tuned rules at the same
  workload.

## Risks and how they are handled

- **A signal may be a simulator quirk.** In-wallet currency conversion followed by payments out
  is the strongest single signal in this data. Without it the score still beats the rules
  (13.8% against 9.9%), but the gain is smaller. Before relying on it, test it on the bank's own
  data.
- **Payment format.** 87% of laundering in this data is ACH. A model that sees payment formats
  scores higher (40.6%) but is learning the simulator, so it is not recommended.
- **Model risk.** The score is a model under OSFI Guideline E-23 (effective 1 May 2027). It needs
  independent validation, an inventory entry and monitoring: see `08_model_card_risk_score.md`.
- **Regulatory coverage.** Structuring stays on whatever the capacity. The 24-hour large cash
  report logic is separate and unaffected.

## Next steps

1. Pilot for one month: both queues produced daily, investigators work the score queue, and a
   sample of rule-only alerts is reviewed to check what the score misses.
2. Independent validation by Model Risk Management.
3. Decide on go-live after the pilot results.

*Synthetic data: these results show the method, not the bank's real performance.*

# Business ticket

*The bank, the people and the ticket are fictional. The data is IBM's synthetic AML dataset.*

| Field | Value |
| --- | --- |
| Ticket | AML-ANALYTICS-001 |
| Raised by | AML Operations Manager, Financial Crime Unit |
| For | Chief Anti-Money Laundering Officer; Model Risk Management |
| Priority | High |

## Request

Our transaction-monitoring rules raise far more alerts than the investigation team can review.
Most alerts turn out to be normal activity, so investigators spend their time closing false
alerts while real cases wait.

Please:

1. Measure how well each monitoring rule works: how many alerts it raises and how many of them
   involve laundering.
2. Re-tune the rules so the daily alert volume fits the team's capacity, while catching as much
   laundering as possible. Regulatory rules (cash structuring) must stay switched on.
3. Test whether a risk score can rank alerts better than the rules alone, at the same capacity.
4. Show which large cash transaction reports the 24-hour rule would trigger.
5. Give the investigators a first-draft case summary for each alert, without letting any tool
   decide a case or change data.

## Constraints

- Results must be measured on days the tuning never saw.
- Every number must be reproducible from code.
- Any model or AI tool needs documentation that Model Risk Management can review (purpose, data,
  tests, limits, monitoring), in line with OSFI Guideline E-23, which takes effect on 1 May 2027.
- A person makes every decision about an alert.

## Done when

- Rule-by-rule performance and a tuned rule set for capacities of 100, 250, 500 and 1,000 alerts a day.
- A risk-score comparison at the same capacities.
- An alert table and Power BI specification for the team.
- A case-summary agent with a published evaluation.
- A one-page decision memo.

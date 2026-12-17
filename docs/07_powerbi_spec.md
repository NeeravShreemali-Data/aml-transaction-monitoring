# Power BI specification

The report is built: `powerbi/aml_transaction_monitoring.pbix`, with the model in
`powerbi/model.tmdl` and screenshots in `images/powerbi/`. The sections below are the
specification it was built from; [Built report](#built-report) at the end says what the file
contains and what is still to do.

## Tables

| Table | File | Grain | Notes |
| --- | --- | --- | --- |
| fct_alerts | `outputs/powerbi/fct_alerts.csv` | Account-day on 6-10 Sep 2022 that is in the model queue or hit a rule | 4,225 rows |
| dim_rule | `outputs/powerbi/dim_rule.csv` | Rule | Name, rationale, starting and operating thresholds |
| dim_bank | `outputs/powerbi/dim_bank.csv` | Bank | Banks that appear in the alerts |
| daily_totals | `outputs/powerbi/daily_totals.csv` | Day | All account-days and laundering account-days, for recall |
| dim_date | built in Power BI | Day | `CALENDAR(DATE(2022,9,6), DATE(2022,9,10))` |
| dim_user_bank | maintained by AML Operations | User and bank | Security table: which banks each user may see |
| capacity_comparison | `outputs/capacity_comparison.csv` | Method and capacity | For the management page only |
| rule_grid_test | `outputs/rule_grid_test.csv` | Rule and threshold | For the management page only |

## Relationships

In Power Query, set `txn_date` to the Date type in fct_alerts and daily_totals first; the CSVs
store it as text.

- dim_date[Date] 1 → * fct_alerts[txn_date] (single direction)
- dim_date[Date] 1 → * daily_totals[txn_date]
- dim_bank[bank_id] 1 → * fct_alerts[bank_id]

Rule hits are six flag columns in fct_alerts. If a rule slicer is needed, unpivot them in Power
Query into a bridge table (acct, txn_date, rule_code) related to dim_rule.

## Measures (DAX)

```DAX
Model Queue Alerts = CALCULATE ( COUNTROWS ( fct_alerts ), fct_alerts[in_model_queue] = 1 )

Rule Alerts = CALCULATE ( COUNTROWS ( fct_alerts ), fct_alerts[any_rule_hit] = 1 )

Alert Days = DISTINCTCOUNT ( fct_alerts[txn_date] )

Model Queue Alerts per Day = DIVIDE ( [Model Queue Alerts], [Alert Days] )

Rule Alerts per Day = DIVIDE ( [Rule Alerts], [Alert Days] )

Model Queue Confirmed =
    CALCULATE ( COUNTROWS ( fct_alerts ),
        fct_alerts[in_model_queue] = 1, fct_alerts[is_laundering_day] = 1 )

Rule Confirmed =
    CALCULATE ( COUNTROWS ( fct_alerts ),
        fct_alerts[any_rule_hit] = 1, fct_alerts[is_laundering_day] = 1 )

Model Queue Precision = DIVIDE ( [Model Queue Confirmed], [Model Queue Alerts] )

Rule Precision = DIVIDE ( [Rule Confirmed], [Rule Alerts] )

Laundering Account-Days = SUM ( daily_totals[laundering_account_days] )

Model Queue Recall = DIVIDE ( [Model Queue Confirmed], [Laundering Account-Days] )
```

### Values to check after building (all five test days, no filters)

| Measure | Expected |
| --- | --- |
| Model Queue Alerts | 2,500 |
| Model Queue Alerts per Day | 500 |
| Rule Alerts | 2,394 |
| Model Queue Precision | 33.6% |
| Rule Precision | 9.9% |
| Model Queue Recall | 21.2% |

If any value differs, a relationship or filter is wrong; fix it before publishing.

## Row-level security

Each bank in this data is a separate institution, and a bank only sees its own customers. The
`Investigator` role filters dim_bank:

```DAX
dim_bank[bank_id]
    IN CALCULATETABLE (
        VALUES ( dim_user_bank[bank_id] ),
        dim_user_bank[user_email] = USERPRINCIPALNAME ()
    )
```

dim_user_bank has no relationship to other tables; the role reads it directly. The
`AML Management` role has no filter and is the only role that sees the management page.

Recall uses all banks' totals, so it is shown only on the management page.

**Labels.** `is_laundering_day` stands in for investigation outcomes, which a real team only
knows after review. Hide the column from investigators with object-level security (set in
Tabular Editor), and keep precision and recall on the management page.

## Pages

1. **Daily alert queue** (investigators). Date slicer; a toggle between the model queue and rule
   alerts. A table sorted by daily rank: account, bank, risk score, rules hit, payments out and
   in, distinct receivers and senders. Drill-through to an account-day detail page.
2. **Rule performance** (management). `rule_grid_test`: alerts per day against precision for each
   rule setting, and the operating threshold from dim_rule.
3. **Capacity comparison** (management). `capacity_comparison`: precision and transaction coverage
   by capacity for tuned rules and the risk score, matching `images/capacity_comparison.png`.

## Prepared for Copilot and AI agents

So that Copilot or a Fabric data agent answers questions from this model correctly:

- **AI data schema:** include fct_alerts, dim_rule, dim_bank and dim_date; leave out the security
  table and the label column.
- **Verified answers:** for "How many alerts are in today's queue?" (Model Queue Alerts with the
  latest date) and "Which rules fired for this account?" (the six flags).
- **AI instructions:** "An alert is an account-day. Precision means the share of alerts confirmed
  as laundering. Never describe an alert as confirmed laundering; investigators decide."
- **Descriptions** on every measure, copied from `docs/03_kpi_dictionary.md`.

Whether Copilot can be demonstrated depends on the Fabric capacity available; the preparation is
documented either way.

## Built report

The model was created by pasting `powerbi/model.tmdl` into TMDL view in Power BI Desktop (it
defines every table, relationship, measure and both roles), then refreshing. The report pages
were then built by hand.

**To open it on another computer:** copy the six CSVs (`outputs/powerbi/fct_alerts.csv`,
`dim_rule.csv`, `dim_bank.csv`, `daily_totals.csv`, plus `outputs/capacity_comparison.csv` and
`outputs/rule_grid_test.csv`) into `C:\aml-powerbi\`, or change the paths in Power Query,
then refresh.

**Checked after refresh:** fct_alerts has 4,225 rows and capacity_comparison 29. With no
filters, the cards show Model Queue Alerts 2,500, Model Queue Precision 33.6%, Model Queue Recall
21.2%, Rule Alerts 2,394 and Rule Precision 9.9%, matching the expected values above.

| Page | What it shows |
| --- | --- |
| Alert Queue | Five KPI cards, a date slicer, and the model queue (visual filter `in_model_queue = 1`) sorted by risk score |
| Capacity Comparison | Precision by daily capacity for each method in `capacity_comparison` |
| Rule Thresholds | `rule_grid_test`: every rule setting with alerts per day, confirmed alerts, precision and recall |

![Alert queue](../images/powerbi/01_alert_queue.png)

![Capacity comparison](../images/powerbi/02_capacity_comparison.png)

![Rule thresholds](../images/powerbi/03_rule_thresholds.png)

**Not built yet:** the model-queue/rule-alerts toggle, the bank column and drill-through page on
the investigator page, object-level security on `is_laundering_day` (needs Tabular Editor), and
the Copilot preparation. The security table `dim_user_bank` holds two placeholder users
(`investigator.a@example.com`, `investigator.b@example.com`) to show how the Investigator role
works; it has not been tested with "View as" yet.


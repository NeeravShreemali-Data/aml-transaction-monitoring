# AI usage log

This project was built with an AI coding assistant (Claude). This log records what the assistant
drafted, how the work was checked, and what was changed after review.

## What the assistant drafted

- SQL for the staging, account-day, cash-window, rule-feature and alert layers.
- Python for the build, the rule search, the models, the charts and the AI agent.
- Tests and documents.
- The Power BI model as a TMDL script; the assistant also built the report pages in Power BI
  Desktop on my laptop through screen control.

## How the work was checked

- **Reconciliation tests** tie every layer back to the raw file: all 5,078,345 transactions and
  5,177 laundering labels, totals by currency, and account-day counts.
- **Hand-built cases** with known answers test the 24-hour window (1,439 minutes apart, exactly
  24 hours, 25 hours), the $10,000 boundary, structuring, fan-out, the 72-hour return window,
  in-wallet conversions and exchange rates.
- **SQL against Python:** the SQL alert table must flag exactly the account-days the Python
  rules flag.
- **Every figure in the documents** was read against the output files.
- **Every chart** was rendered and looked at before use.
- **Power BI cards** were compared with the expected values in `docs/07_powerbi_spec.md`
  after refresh (all five matched).

## Problems found and fixed during review

| Problem | How it was found | Fix |
| --- | --- | --- |
| The first rule-selection method (adding the most precise rules first) stopped early and used only 584 of 1,000 daily alerts | Comparing alert volume with capacity | Replaced with a search over every combination of rule settings |
| The cross-currency rule never fired | It raised zero alerts on all days | Found that 69,979 of 72,170 currency changes are self-transfers; rebuilt the rule around in-wallet conversions |
| A very high score (78% precision at 100 alerts a day) could have come from a simulator quirk | Questioned before reporting | Added a model without the conversion features and reported both |
| Bitcoin's exchange rate was rounded to six decimals | Reading the seed file | Saved rates to eight significant digits |
| A data test ran for over ten minutes | Test timing | Added an index on the cash table |
| The agent's lookup of one account's payments was stopped by the query time limit | Running the evaluation | Rewrote the lookup to use the account-and-time index |
| `COUNT(*)` on an agent view was refused by the guard | Agent test | Allowed only the empty-column read SQLite uses for counting, on the view's base tables only |
| One FINTRAC indicator was filed under the wrong section | Checking each summary against the source page | Moved it to the wire-transfer section (s8) |
| A chart title claimed looser thresholds always lower precision, which the conversion rule contradicts | Reading the chart against the data | Title now states a figure computed from the results |
| The agent summarised the wrong account | Reading failed cases from the first live model run | Removed a real account key from the tool description; the checker now requires a lookup of the requested alert |
| The checker rejected correct drafts ("$1.34 million", "cannot determine whether") | Same review | Taught it magnitudes and refusals, with tests for both |
| Evaluation scores hid that a model gave a false reason in 13 of 30 summaries and never cited a relevant indicator | Reading the drafts instead of trusting the scores | Added two checks and re-scored both live runs |

## What a person must still do

- Finish the Power BI items listed under "Not built yet" in `docs/07_powerbi_spec.md`.
- Run the agent evaluation with Claude (needs an API key) and add it to `docs/09_agent_card.md`.
- Be able to explain every query and figure without notes.

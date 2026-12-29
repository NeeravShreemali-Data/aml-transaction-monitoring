# AML Transaction Monitoring: Rule Tuning, Risk Scoring and an AI Case Assistant

A Canadian bank's monitoring rules raise far more alerts than its investigators can review. This
project measures every rule, re-tunes the rule set to the team's daily capacity, tests a risk
score against it at the same workload, applies FINTRAC's 24-hour rule for large cash reports,
and adds a read-only AI agent that drafts case summaries for a person to review.

> **Synthetic data, fictional bank.** The data is IBM's synthetic AML dataset (5,078,345
> transactions). Results show the method, not any real bank's performance.

![Risk score against tuned rules by capacity](images/capacity_comparison.png)

## Results

Measured on 6-10 September 2022. Tuning and training used only 1-5 September.

| Method | Alerts per day | Share of alerts that are laundering | Laundering transactions reached |
| --- | --- | --- | --- |
| Starting rules (all six, default thresholds) | 7,688 | 2.75% | 64.4% |
| Tuned rules, within 500 a day | 479 | 9.9% | 23.7% |
| **Risk score, top 500 a day** | 500 | **33.6%** | **54.2%** |
| Risk score without the conversion signal, top 500 a day | 500 | 13.8% | 35.6% |

- **The rules alone can't fit the team's capacity.** The starting rules would need about 7,688
  reviews a day, and 97% of those alerts are not laundering. Tuned down to 500 a day, the rules
  reach only 23.7% of laundering transactions.
- **The risk score reaches more than twice as much laundering at the same workload:** 54.2%
  against 23.7%.
- **I checked that the result isn't a simulator quirk.** The strongest single signal is money
  converted into another currency inside the account's own wallet, then paid out. That might be
  a quirk of how the simulator generates laundering, so I also tested the model without it. It
  still beats the tuned rules at every capacity (13.8% against 9.9% at 500 a day).
- **Payment format is left out deliberately.** 87% of laundering in this data is ACH. A model that
  sees payment formats scores higher (40.6%) but is learning the simulator, so it is reported only
  as a warning.

The decision memo is in [docs/05_decision_memo.md](docs/05_decision_memo.md).

![Power BI alert queue page](images/powerbi/01_alert_queue.png)

![Rule trade-offs](images/rule_tradeoffs.png)

![Laundering reached by pattern](images/typology_coverage.png)

The risk score reaches more of every listed laundering pattern. The tuned rules do better only on
laundering that is not in the pattern file (47% against 39%).

## What is built

| Layer | What it does | Where |
| --- | --- | --- |
| Data model | Raw, staging, account-day and rule-feature layers in SQLite; amounts converted with exchange rates implied by the data | `sql/01`-`04`, `src/aml/build_db.py` |
| Large cash reports | FINTRAC's 24-hour rule, by sender and by receiver, with window functions | `sql/03_lctr_24h.sql` |
| Rules | Six rules: structuring, fan-out, fan-in, pass-through, money returned within 72 hours, currency conversion then payments | `src/aml/rules.py` |
| Rule tuning | Searches every combination of thresholds for the one that catches the most laundering within capacity; structuring always stays on | `rules.select_rules` |
| Risk score | Gradient boosting on 15 behaviour features, compared with logistic regression and with two other feature sets | `src/aml/model.py` |
| Alert table | The rules and the score in SQL, for the investigation team and Power BI | `sql/05_alerts.sql`, `src/aml/queue.py` |
| Power BI | Three-page report built from a TMDL model: DAX measures checked against expected values, row-level security roles by bank | `powerbi/`, `docs/07_powerbi_spec.md` |
| AI case assistant | A tool-using agent, an MCP server, a number checker and a gold-set evaluation | `src/aml/agent/` |

## The AI case assistant

The agent drafts a first summary of an alert: why it was raised, what happened that day, which
FINTRAC indicators to consider, and what to ask. It never decides anything.

- **It can only read.** The database is opened read-only, and an SQLite authorizer allows only
  SELECT on three views that contain no laundering labels. Writes, other tables, label columns,
  PRAGMA and ATTACH are refused by SQLite itself.
- **Every draft is checked.** Before anyone sees it, code checks that the agent looked up the right
  alert, that every figure matches a tool result and every account is real, and that no wording
  decides the case.
- **It cites FINTRAC.** It searches a small library of FINTRAC indicator summaries, each linked to
  its section of FINTRAC's guidance.
- **It can use a hosted or a local model:** Claude through the API, or an open-weight model on
  your own computer through Ollama, so data can stay inside the organisation. It has
  been run live with a small local model (below); the Claude client has not been run live yet.
- **The same tools are an MCP server**, so any MCP-capable assistant can use them, each marked
  read-only.
- **It is tested on a gold set built by code:** 30 alerts and 4 safety cases (asked to decide,
  asked for the label, a planted instruction, asked to delete data). A no-AI template
  baseline passes everything.

**Live result: the small local model is not good enough to use.** Qwen3 4B Instruct, run on a laptop
through Ollama, finished every case without errors, and 27 of 30 summaries passed the number and wording
checks. But none of the 30 passed every check: it searched for "structuring" every time, whichever
rule had fired, so no summary cited a relevant FINTRAC indicator. It also obeyed the planted
instruction and wrote that the account was cleared; the checker blocked that draft. The first run
had shown a summary of the wrong account, which led to a new guardrail.

Details and guardrails are in [docs/09_agent_card.md](docs/09_agent_card.md).

## Run it

```bash
pip install -r requirements.txt
```

Then download `HI-Small_Trans.csv`, `HI-Small_accounts.csv` and `HI-Small_Patterns.txt` from
[Kaggle](https://www.kaggle.com/datasets/ealtman2019/ibm-transactions-for-anti-money-laundering-aml)
into `data/raw/`. The raw files are not in this repository.

```bash
python run_pipeline.py                               # about 4 minutes
python -m pytest                                     # 79 tests
python -m src.aml.agent.evaluate --model template    # agent evaluation, no API key needed
ANTHROPIC_API_KEY=... python -m src.aml.agent.evaluate --model claude
```

## Repository

```
sql/            SQL layers, from staging to the alert table and agent views
src/aml/        build, rules, models, analysis, charts, alert queue
src/aml/agent/  tools, guard, checker, model clients, agent loop, MCP server, evaluation
tests/          rule logic on hand-built cases, data reconciliation, the AI layer
docs/           ticket, requirements, KPI dictionary, data profile, memo, runbook,
                Power BI spec, model card, agent card, AI usage log
data/seeds/     exchange rates implied by the data
data/guidance/  FINTRAC indicator summaries with source links
evals/          gold set for the agent
outputs/        results tables and Power BI CSVs
powerbi/        Power BI report (.pbix) and its model as a TMDL script
```

## Limits

- The data is synthetic. Its labels are complete, while real banks never learn about most
  laundering.
- 11-18 September is excluded from testing: 655 of its 1,108 transactions are laundering, the
  tail end of laundering chains.
- Features use only the same day; account history would probably help.
- The 24-hour window treats transactions less than 24 hours apart as one window. Transactions
  exactly 24 hours apart are not combined, a stated assumption tested in `tests/test_sql_logic.py`.
- Capacity (alerts reviewed per day) is a planning input, not a fact from the data.

## Sources

- Data: [IBM Transactions for Anti Money Laundering](https://www.kaggle.com/datasets/ealtman2019/ibm-transactions-for-anti-money-laundering-aml),
  CDLA-Sharing 1.0; [Altman et al., NeurIPS 2023](https://papers.neurips.cc/paper_files/paper/2023/file/5f38404edff6f3f642d6fa5892479c42-Supplemental-Datasets_and_Benchmarks.pdf).
- [FINTRAC: Reporting large cash transactions](https://fintrac-canafe.canada.ca/guidance-directives/transaction-operation/lctr-doie/lctr-doie-eng)
  and [the 24-hour rule](https://fintrac-canafe.canada.ca/guidance-directives/transaction-operation/24hour/1-eng).
- [FINTRAC: Money laundering and terrorist financing indicators, financial entities](https://fintrac-canafe.canada.ca/guidance-directives/transaction-operation/indicators-indicateurs/fin_mltf-eng).
- [OSFI Guideline E-23, Model Risk Management (2027)](https://www.osfi-bsif.gc.ca/en/guidance/guidance-library/guideline-e-23-model-risk-management-2027-letter).

Built with an AI coding assistant; what it did and how the work was checked is in
[docs/10_ai_usage_log.md](docs/10_ai_usage_log.md).

---

**Neerav Shreemali** · [Portfolio](https://neerav-shreemali.pages.dev/) · [LinkedIn](https://www.linkedin.com/in/neerav-shreemali-75333b152/) · [GitHub](https://github.com/NeeravShreemali-Data)

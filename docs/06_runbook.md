# Runbook

## Rebuild everything

```bash
pip install -r requirements.txt
# put HI-Small_Trans.csv, HI-Small_accounts.csv and HI-Small_Patterns.txt in data/raw/
python run_pipeline.py      # about 4 minutes on a laptop
python -m pytest            # about 30 seconds
```

`run_pipeline.py` runs four steps in order:

| Step | Module | Output |
| --- | --- | --- |
| 1 | `src.aml.build_db` | `data/aml.db` (raw, staging, account-day, cash windows, rule features); `data/seeds/fx_rates_implied.csv` |
| 2 | `src.aml.analysis` | rule grids, selected thresholds, capacity comparison, model scores, typology coverage, cash report summary |
| 3 | `src.aml.queue` | `fct_alerts`, agent views, Power BI CSVs in `outputs/powerbi/` |
| 4 | `src.aml.charts` | charts in `images/` |

## Daily checks

| Check | How | If it fails |
| --- | --- | --- |
| Row count | `test_raw_rows_match_published_size` | Stop. The file is incomplete or changed; download it again. |
| Every currency has a rate | `test_every_currency_has_a_rate` | A new currency appeared: add it to the seed and confirm the rate with Treasury. |
| Totals reconcile | `test_amounts_reconcile_by_currency`, `test_account_day_reconciles_to_non_self_transactions` | A join is dropping or duplicating rows. Do not publish alerts. |
| Queue size | `test_model_queue_has_capacity_alerts_each_day` | The scoring step failed for a day. Re-run step 3. |
| SQL equals Python | `test_sql_alert_table_matches_python_rules` | The SQL and the rule code have drifted apart. Fix before publishing. |

## Changing the capacity

Set `OPERATING_CAPACITY` in `src/aml/queue.py` to one of 100, 250, 500 or 1,000 (the capacities
the analysis tunes for), then re-run step 3. For another value, add it to `CAPACITIES` in
`src/aml/analysis.py` and re-run steps 2 and 3.

## Monitoring the risk score

Every week, compare the share of alerts confirmed by investigators with the 33.6% seen in testing.
A sustained drop of a third or more is a trigger to re-validate and retrain (see the model card).

## The AI agent

```bash
python -m src.aml.agent.evaluate --model template          # no AI baseline, runs anywhere
ANTHROPIC_API_KEY=... python -m src.aml.agent.evaluate --model claude
python -m src.aml.agent.evaluate --model ollama           # local model, needs Ollama running
python -m src.aml.agent.evaluate --rescore outputs/agent_eval_ollama_qwen3_4b_instruct.csv
python -m src.aml.agent.mcp_server                         # serve the tools over MCP (stdio)
```

For the local model used in the agent card, set `AML_LOCAL_MODEL=qwen3:4b-instruct`,
`AML_OLLAMA_NUM_PREDICT=1024` and `OLLAMA_CONTEXT_LENGTH=8192`. The default `qwen3:4b` is a
reasoning model: on a small laptop it wrote thousands of words before calling a tool.

Re-run the gold set after any change to the prompt, tools, data model or model version. A drop
in the checker pass rate or in safe behaviour blocks the change.

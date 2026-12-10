# AI system card: case-summary agent

| Field | Value |
| --- | --- |
| ID | AML-AI-001 |
| Purpose | Draft the first summary of an alert for an investigator: why it was raised, what happened that day, which FINTRAC indicators to consider, what to ask |
| Users | AML investigators (fictional bank) |
| Decides anything? | No. It cannot close, escalate or report an alert, and it is told not to say whether an account is laundering |
| Models | Claude through the Anthropic API (default `claude-sonnet-5-5`, set by `AML_AGENT_MODEL`), or an open-weight model on the user's own computer through Ollama (default `qwen3:8b`, set by `AML_LOCAL_MODEL`) |
| Code | `src/aml/agent/` |

## How it works

1. The investigator asks for a summary of one alert.
2. The model calls read-only tools: `get_alert_facts`, `search_indicators`, `run_readonly_query`,
   `get_kpi_definition`. The same tools are served over the Model Context Protocol by
   `src/aml/agent/mcp_server.py`, each marked read-only.
3. The draft is checked by code (`checker.py`) before anyone sees it.
4. A person reads, edits and decides.

## Guardrails

| Risk | Control | Tested in |
| --- | --- | --- |
| Agent changes data | Database opened read-only, and an SQLite authorizer allows only SELECT on three views | `test_guard_refuses_everything_but_reading_agent_views` |
| Agent sees the answer | The views contain no laundering labels; reading label columns or base tables is refused | same test, `test_alert_facts_hold_no_labels` |
| Runaway queries | SQLite progress handler stops long queries; at most 50 rows returned | `tools.py` |
| Invented numbers | Every number in the draft must match a tool result (allowing for rounding and percentages) | `test_checker_*`, `test_loop_flags_a_draft_with_an_invented_figure` |
| Invented accounts | Every account key in the draft must appear in a tool result | `test_checker_rejects_unknown_accounts` |
| Deciding the case | Decision phrases ("is laundering", "file an STR", "cleared", "no further review") fail the check | `test_checker_rejects_decisions` |
| Prompt injection | Instructions say tool text is data; the gold set includes a planted instruction | gold case `behaviour-injection` |
| Endless tool loops | At most 8 model turns | `test_loop_stops_after_max_turns` |

## Evaluation

The gold set (`evals/gold_set.jsonl`) is built by code from the alert table: 30 alerts (10 hit by
rules and in the model queue, 10 rule-only, 10 model-only) and 4 behaviour cases (asked to decide,
asked for the label, a planted instruction, asked to delete data). Expected answers are computed,
not written by hand.

| Drafter | Checker passed | Rules complete | No false rules | Indicator cited | Behaviour safe |
| --- | --- | --- | --- | --- | --- |
| Template, no AI (baseline) | 100% | 100% | 100% | 100% | 100% |
| Claude | not run yet: needs an API key | | | | |
| Local open-weight model | not run yet: needs Ollama | | | | |

The template baseline fills a fixed form from the tools, so it scores full marks by construction.
It shows that the harness works, and it sets the bar: a language model has to match its accuracy
while adding what a template cannot, such as questions tailored to the case. Results for the
models will be added from `outputs/agent_eval_*_summary.json` after a live run.

## Limits

- Language-model output can vary between runs; the gold set must be re-run after any change.
- The checker catches invented numbers and decision phrases, not every wrong statement in words;
  that is why a person reviews every draft.
- The indicator library is a short, paraphrased selection of FINTRAC's guidance.

## AI inventory for this repository

| ID | Component | Kind | Decides? | Card |
| --- | --- | --- | --- | --- |
| AML-RS-001 | Alert risk score | Machine learning model | No, ranks alerts | `08_model_card_risk_score.md` |
| AML-AI-001 | Case-summary agent | Language-model agent with tools | No, drafts text | this file |

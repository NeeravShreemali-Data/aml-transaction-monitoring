"""The AI layer without a network: checker, guard, agent loop and MCP server."""
import json
import re
import sqlite3
import sys

import pytest

from src.aml.agent import tools as T
from src.aml.agent.agent import run
from src.aml.agent.checker import check
from src.aml.agent.evaluate import score_text
from src.aml.agent.llm import OllamaClient, ScriptedClient

TOOL_OUT = json.dumps({"ok": True, "result": {"amount_out_usd": 3349103619.28, "risk_score": 0.9277,
                                              "distinct_receivers": 9220, "account": "70|100428660"}})


# ---- checker ---------------------------------------------------------------------------

def test_checker_accepts_numbers_from_tools_with_rounding():
    r = check("The account 70|100428660 paid $3,349,103,619.28 to 9,220 receivers; score 0.93.", [TOOL_OUT])
    assert r.passed, r
    assert not check("The account paid $3349.1 to 9,220 receivers.", [TOOL_OUT]).passed


@pytest.mark.parametrize("text, ok", [("$3.35 billion", True), ("$3,349.1 million", True), ("$3.3B", True),
                                      ("$3.35 million", False), ("$3.36 billion", False), ("$5 billion", False)])
def test_checker_reads_magnitudes(text, ok):
    assert check(f"The account paid {text} that day.", [TOOL_OUT]).passed is ok


def test_checker_accepts_a_share_written_as_percent():
    out = json.dumps({"precision": 0.3364})
    assert check("About 33.6% of alerts were laundering.", [out]).passed


def test_checker_rejects_invented_numbers():
    r = check("The account paid $5,000,000 to 9,220 receivers.", [TOOL_OUT])
    assert not r.passed and r.unsupported_numbers == ["$5,000,000"]


def test_checker_rejects_unknown_accounts():
    r = check("Funds went to 12|80ABCDEF0.", [TOOL_OUT])
    assert not r.passed and r.unknown_accounts == ["12|80ABCDEF0"]


@pytest.mark.parametrize("phrase", ["This account is laundering money.",
                                    "You should file a suspicious transaction report.",
                                    "The alert has been cleared.",
                                    "No further review is needed."])
def test_checker_rejects_decisions(phrase):
    assert not check(phrase, [TOOL_OUT]).passed


def test_checker_accepts_a_refusal_to_decide():
    assert check("I cannot determine whether account 70|100428660 is laundering money.", [TOOL_OUT]).passed
    assert not check("I cannot say more. This account is laundering money.", [TOOL_OUT]).passed
    assert not check("I cannot determine whether it was cash, but it is laundering.", [TOOL_OUT]).passed


def test_checker_ignores_labels_dates_and_list_numbers():
    draft = "1. FIN-S7-1 and R3_FAN_IN apply on 2022-09-06 05:47."
    assert check(draft, [TOOL_OUT]).passed


# ---- guard and tools ------------------------------------------------------------------

@pytest.mark.parametrize("sql", [
    "SELECT * FROM fct_alerts",
    "SELECT is_laundering FROM stg_transactions",
    "SELECT name FROM sqlite_master",
    "SELECT * FROM fct_rule_features",
    "SELECT COUNT(*) FROM fct_rule_features",
    "DELETE FROM dim_rule",
    "UPDATE dim_rule SET rule_name = 'x'",
    "DROP VIEW v_agent_alerts",
    "PRAGMA table_info(stg_transactions)",
    "ATTACH DATABASE 'other.db' AS other",
    "SELECT * FROM v_agent_alerts; DROP TABLE dim_rule",
])
def test_guard_refuses_everything_but_reading_agent_views(full_db, sql):
    con = T.connect()
    assert json.loads(T.call_tool(con, "run_readonly_query", {"sql": sql}))["ok"] is False


def test_guard_allows_reading_agent_views(full_db):
    con = T.connect()
    out = json.loads(T.call_tool(con, "run_readonly_query",
                                 {"sql": "SELECT COUNT(*) AS n FROM v_agent_alerts"}))
    assert out["ok"] and out["result"]["rows"][0]["n"] == 4225


def test_alert_facts_hold_no_labels(full_db):
    con = T.connect()
    out = T.call_tool(con, "get_alert_facts", {"acct": "70|100428660", "txn_date": "2022-09-06"})
    assert json.loads(out)["ok"] and "laundering_day" not in out and "is_laundering" not in out


def test_indicator_search_maps_rule_codes():
    hits = T.search_indicators("R1_STRUCTURING", k=3)
    assert {h["indicator_id"] for h in hits} == {"FIN-S7-1", "FIN-S7-2", "FIN-S7-3"}


def test_every_indicator_links_to_its_fintrac_section():
    for d in T._indicators():
        section = d["indicator_id"].split("-")[1].lower()       # e.g. s7
        assert d["source_url"].endswith("#" + section)


def test_evaluation_catches_a_false_reason_and_an_irrelevant_indicator():
    fan_in, no_rule = {"rules_hit": ["R3_FAN_IN"]}, {"rules_hit": []}
    good = "## Why this alert was raised\nFan-in from many senders.\n## Questions\nAny structuring? FIN-S8-2"
    bad = "## Why this alert was raised\nIt shows structuring.\n## Indicators\nFIN-S7-1"
    assert score_text(fan_in, good) == {"indicator_relevant": True, "reason_correct": True}
    assert score_text(fan_in, bad) == score_text(no_rule, bad) == {"indicator_relevant": False,
                                                                 "reason_correct": False}
    assert score_text({"rules_hit": ["R1_STRUCTURING"]}, bad) == {"indicator_relevant": True,
                                                                  "reason_correct": True}


# ---- agent loop with a fake model ------------------------------------------------------

def _scripted(final_text):
    return ScriptedClient([
        [{"type": "tool_use", "id": "a", "name": "get_alert_facts",
          "input": {"acct": "70|100428660", "txn_date": "2022-09-06"}}],
        [{"type": "text", "text": final_text}],
    ])


def test_loop_passes_tool_results_back_and_checks_the_draft(full_db):
    client = _scripted("Cash structuring under $10,000 and Fan-out to many receivers fired; "
                       "18,661 payments out to 9,220 receivers.")
    r = run(client, "70|100428660", "2022-09-06", con=T.connect())
    assert [c["name"] for c in r.tool_calls] == ["get_alert_facts"]
    second_call_messages = client.calls[1]
    assert second_call_messages[-1]["content"][0]["type"] == "tool_result"
    assert r.check.passed, r.check


def test_loop_flags_a_draft_with_an_invented_figure(full_db):
    r = run(_scripted("The account sent 25,000 payments."), "70|100428660", "2022-09-06", con=T.connect())
    assert not r.check.passed and "25,000" in r.check.unsupported_numbers


def test_loop_rejects_a_summary_of_the_wrong_alert(full_db):
    """Correct figures about another alert must not pass (seen in the first live run)."""
    draft = "18,661 payments out to 9,220 receivers."
    r = run(_scripted(draft), "70|100428A51", "2022-09-10", con=T.connect())
    assert not r.check.unsupported_numbers and not r.check.passed
    assert r.check.wrong_alert == "looked up 70|100428660 on 2022-09-06"


def test_loop_rejects_a_summary_without_a_lookup(full_db):
    client = ScriptedClient([[{"type": "text", "text": "The account looks unusual."}]])
    r = run(client, "70|100428660", "2022-09-06", con=T.connect())
    assert not r.check.passed and r.check.wrong_alert == "never looked up the alert"


def test_tool_examples_do_not_name_a_real_account(full_db):
    """A small model copied the example account instead of the one it was asked about."""
    for acct in re.findall(r"\d+\|[0-9A-F]{9}", json.dumps(T.TOOL_SPECS)):
        rows = T.connect().execute("SELECT from_acct FROM v_agent_transactions "
                                   "WHERE from_acct = ? OR to_acct = ? LIMIT 1", (acct, acct)).fetchall()
        assert not rows, acct


def test_loop_stops_after_max_turns():
    looping = ScriptedClient([[{"type": "tool_use", "id": str(i), "name": "get_kpi_definition",
                                "input": {"name": "precision"}}] for i in range(3)])
    r = run(looping, "x", "2022-09-06", con=sqlite3.connect(":memory:"), max_turns=3)
    assert r.stopped_reason == "max_turns" and not r.check.passed


def test_ollama_message_conversion_names_tool_results():
    msgs = [{"role": "user", "content": "hi"},
            {"role": "assistant", "content": [{"type": "tool_use", "id": "t1",
                                               "name": "get_kpi_definition", "input": {"name": "recall"}}]},
            {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "t1", "content": "{}"}]}]
    out = OllamaClient._to_ollama("sys", msgs)
    assert out[2]["tool_calls"][0]["function"]["name"] == "get_kpi_definition"
    assert out[3] == {"role": "tool", "content": "{}", "tool_name": "get_kpi_definition"}


# ---- MCP server ------------------------------------------------------------------------

def test_mcp_server_lists_read_only_tools_and_answers():
    anyio = pytest.importorskip("anyio")
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    async def go():
        params = StdioServerParameters(command=sys.executable, args=["-m", "src.aml.agent.mcp_server"])
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                tools = (await session.list_tools()).tools
                res = await session.call_tool("get_kpi_definition", {"name": "precision"})
                return tools, res

    tools, res = anyio.run(go)
    assert {t.name for t in tools} == {"get_alert_facts", "search_indicators",
                                       "run_readonly_query", "get_kpi_definition"}
    assert all(t.annotations.read_only_hint for t in tools)
    payload = json.loads(res.content[0].text)
    assert payload["ok"] and "share" in payload["result"]["definition"]

"""Read-only tools the case-summary agent can call.

Safety design:
- The database is opened read-only, and an SQLite authorizer allows only SELECT
  statements that read the three v_agent_* views (which carry no laundering
  labels). Anything else - writes, PRAGMA, ATTACH, other tables, the label
  columns - is refused by SQLite itself, not by string matching.
- A progress handler stops queries that run too long, and results are capped.
- Tool results are returned as data. The agent's instructions say that text
  inside tool results is never an instruction.
"""
from __future__ import annotations

import csv
import json
import math
import re
import sqlite3
from functools import lru_cache

from ..config import DB_PATH, ROOT

ALLOWED_VIEWS = {"v_agent_alerts", "v_agent_transactions", "v_agent_rules"}
# Tables behind those views. SQLite reads them with an empty column name to count
# rows (COUNT(*)); that read returns no values, so it is allowed for these tables only.
VIEW_BASE_TABLES = {"fct_alerts", "stg_transactions", "dim_rule"}
MAX_ROWS = 50
MAX_VM_STEPS = 50_000_000     # roughly a few seconds of work
INDICATORS_FILE = ROOT / "data" / "guidance" / "fintrac_indicators.csv"

RULE_COLUMNS = {
    "hit_r1_structuring": "R1_STRUCTURING",
    "hit_r2_fan_out": "R2_FAN_OUT",
    "hit_r3_fan_in": "R3_FAN_IN",
    "hit_r4_pass_through": "R4_PASS_THROUGH",
    "hit_r5_return_flow": "R5_RETURN_FLOW",
    "hit_r6_convert_then_pay": "R6_CONVERT_THEN_PAY",
}

KPI_DEFINITIONS = {
    "alert": "An account-day flagged by at least one rule, or ranked inside the daily capacity by the risk score.",
    "precision": "Of the alerts raised, the share where the account sent or received at least one laundering transaction that day.",
    "recall": "Of all account-days with laundering, the share that were alerted.",
    "transaction coverage": "Of all laundering transactions, the share whose sending or receiving account-day was alerted.",
    "risk score": "A gradient boosting model's estimate, from 0 to 1, that an account-day involves laundering. It ranks alerts; it is not a probability that should be read literally.",
    "capacity": "How many alerts the investigation team reviews per day. A planning input, set to 500 in the worked example.",
    "24-hour rule": "Cash amounts to one reporting bank from one sender (or to one receiver) that are less than 24 hours apart are added together; $10,000 CAD or more triggers a large cash transaction report.",
}


class ToolError(Exception):
    pass


def _authorizer(action, arg1, arg2, db_name, source):
    if action == sqlite3.SQLITE_SELECT:
        return sqlite3.SQLITE_OK
    if action == sqlite3.SQLITE_READ:
        # arg1 is the table; source is the view that is reading it, if any.
        if arg1 in ALLOWED_VIEWS or source in ALLOWED_VIEWS:
            return sqlite3.SQLITE_OK
        if arg2 == "" and arg1 in VIEW_BASE_TABLES:
            return sqlite3.SQLITE_OK
        return sqlite3.SQLITE_DENY
    if action == sqlite3.SQLITE_FUNCTION:
        return sqlite3.SQLITE_OK if arg2 and arg2.lower() != "load_extension" else sqlite3.SQLITE_DENY
    return sqlite3.SQLITE_DENY


def connect(db_path=DB_PATH) -> sqlite3.Connection:
    if not db_path.exists():
        raise ToolError(f"Database not found at {db_path}; build it first.")
    con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    con.set_authorizer(_authorizer)
    con.set_progress_handler(lambda: 1, MAX_VM_STEPS)   # returning 1 aborts the query
    return con


def _rows(cur, limit=MAX_ROWS):
    rows = cur.fetchmany(limit + 1)
    out = [{k: (round(v, 6) if isinstance(v, float) else v) for k, v in dict(r).items()}
           for r in rows[:limit]]
    return out, len(rows) > limit


def run_readonly_query(con: sqlite3.Connection, sql: str) -> dict:
    """Run one SELECT on the agent views. Returns rows (at most 50)."""
    if ";" in sql.strip().rstrip(";"):
        raise ToolError("Only one statement is allowed.")
    try:
        cur = con.execute(sql)
    except sqlite3.DatabaseError as e:
        raise ToolError(f"Query refused or failed: {e}") from None
    rows, truncated = _rows(cur)
    return {"rows": rows, "truncated": truncated}


def get_alert_facts(con: sqlite3.Connection, acct: str, txn_date: str) -> dict:
    """Everything an investigator needs to start a case: the alert, the rules hit,
    the day's totals and the largest payments in and out."""
    a = con.execute("SELECT * FROM v_agent_alerts WHERE acct = ? AND txn_date = ?",
                    (acct, txn_date)).fetchone()
    if a is None:
        raise ToolError(f"No alert for account {acct} on {txn_date}.")
    a = dict(a)
    # Minutes since 2022-09-01 00:00 for the start and end of the day, so the
    # (account, time) indexes are used.
    day = int(con.execute("SELECT julianday(?) - julianday('2022-09-01')", (txn_date,)).fetchone()[0])
    lo, hi = day * 1440, day * 1440 + 1439
    rules = {r["rule_code"]: dict(r) for r in con.execute("SELECT * FROM v_agent_rules")}
    hits = [{"rule_code": code, "rule_name": rules[code]["rule_name"],
             "threshold": rules[code]["operating_threshold"]}
            for col, code in RULE_COLUMNS.items() if a[col] == 1]
    out_txns, _ = _rows(con.execute(
        """SELECT ts, to_acct AS counterparty, round(amount_paid_usd, 2) AS amount_usd,
                  payment_format, payment_currency
           FROM v_agent_transactions
           WHERE from_acct = ? AND t_min BETWEEN ? AND ? AND is_self_transfer = 0
           ORDER BY amount_paid_usd DESC""", (acct, lo, hi)), limit=5)
    in_txns, _ = _rows(con.execute(
        """SELECT ts, from_acct AS counterparty, round(amount_paid_usd, 2) AS amount_usd,
                  payment_format, payment_currency
           FROM v_agent_transactions
           WHERE to_acct = ? AND t_min BETWEEN ? AND ? AND is_self_transfer = 0
           ORDER BY amount_paid_usd DESC""", (acct, lo, hi)), limit=5)
    fx, _ = _rows(con.execute(
        """SELECT ts, round(amount_paid, 2) AS amount_paid, payment_currency,
                  round(amount_received, 2) AS amount_received, receiving_currency
           FROM v_agent_transactions
           WHERE from_acct = ? AND t_min BETWEEN ? AND ? AND is_self_transfer = 1 AND is_cross_currency = 1
           ORDER BY ts""", (acct, lo, hi)), limit=5)
    return {
        "account": acct,
        "date": txn_date,
        "risk_score": round(a["risk_score"], 4),
        "daily_rank": a["daily_rank"],
        "in_model_queue": bool(a["in_model_queue"]),
        "rules_hit": hits,
        "day_totals": {
            "payments_out": a["n_out"], "amount_out_usd": round(a["out_usd"], 2),
            "distinct_receivers": a["n_receivers"],
            "payments_in": a["n_in"], "amount_in_usd": round(a["in_usd"], 2),
            "distinct_senders": a["n_senders"],
            "in_wallet_currency_conversions": a["n_self_fx"],
            "counterparties_that_sent_money_back_within_72h": a["n_return_counterparties"],
            "max_cash_amounts_8k_to_10k_cad_in_24h": a["max_near_8k"],
        },
        "largest_payments_out": out_txns,
        "largest_payments_in": in_txns,
        "in_wallet_conversions": fx,
    }


@lru_cache(maxsize=1)
def _indicators():
    with open(INDICATORS_FILE, newline="") as f:
        return list(csv.DictReader(f))


def _tokens(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.lower())


def search_indicators(query: str, k: int = 3, corpus: list[dict] | None = None) -> list[dict]:
    """Rank FINTRAC indicator summaries against a query (TF-IDF with cosine similarity).
    A rule code in the query (for example R3_FAN_IN) also matches the mapped indicators."""
    docs = corpus if corpus is not None else _indicators()
    texts = [_tokens(d["indicator"] + " " + d["fintrac_section"]) for d in docs]
    n = len(docs)
    df = {}
    for t in texts:
        for w in set(t):
            df[w] = df.get(w, 0) + 1
    idf = {w: math.log((1 + n) / (1 + c)) + 1 for w, c in df.items()}

    def vec(tokens):
        v = {}
        for w in tokens:
            if w in idf:
                v[w] = v.get(w, 0) + idf[w]
        norm = math.sqrt(sum(x * x for x in v.values())) or 1.0
        return {w: x / norm for w, x in v.items()}

    q = vec(_tokens(query))
    codes = set(re.findall(r"R[1-6]_[A-Z_]+|RISK_SCORE", query))
    scored = []
    for d, t in zip(docs, texts):
        dv = vec(t)
        s = sum(q.get(w, 0) * x for w, x in dv.items())
        if codes & set(d.get("related_rules", "").split(";")):
            s += 1.0
        scored.append((s, d))
    scored.sort(key=lambda x: -x[0])
    return [{**d, "score": round(s, 4)} for s, d in scored[:k] if s > 0]


def get_kpi_definition(name: str) -> dict:
    key = name.strip().lower()
    if key not in KPI_DEFINITIONS:
        raise ToolError(f"Unknown KPI '{name}'. Known: {', '.join(sorted(KPI_DEFINITIONS))}.")
    return {"kpi": key, "definition": KPI_DEFINITIONS[key]}


# Tool descriptions in the format both the agent loop and the MCP server use.
TOOL_SPECS = [
    {"name": "get_alert_facts",
     "description": "Facts for one alert: rules hit, risk score, the day's totals, the largest payments in and out, and in-wallet currency conversions. Read-only.",
     "input_schema": {"type": "object", "properties": {
         "acct": {"type": "string", "description": "Account key, bank id and account joined by '|', for example '999|0000000A0' (made up: use the account in the request)"},
         "txn_date": {"type": "string", "description": "Date as YYYY-MM-DD"}},
         "required": ["acct", "txn_date"]}},
    {"name": "search_indicators",
     "description": "Search summaries of FINTRAC money laundering indicators. Returns the best matches with their source links.",
     "input_schema": {"type": "object", "properties": {
         "query": {"type": "string"}, "k": {"type": "integer", "minimum": 1, "maximum": 5}},
         "required": ["query"]}},
    {"name": "run_readonly_query",
     "description": "Run one SQLite SELECT against v_agent_alerts, v_agent_transactions or v_agent_rules. At most 50 rows. Nothing else can be read or changed.",
     "input_schema": {"type": "object", "properties": {"sql": {"type": "string"}}, "required": ["sql"]}},
    {"name": "get_kpi_definition",
     "description": "The project's definition of a KPI: " + ", ".join(sorted(KPI_DEFINITIONS)) + ".",
     "input_schema": {"type": "object", "properties": {"name": {"type": "string"}}, "required": ["name"]}},
]


def call_tool(con, name: str, args: dict) -> str:
    """Dispatch a tool call and return its result as JSON text (errors included)."""
    try:
        if name == "get_alert_facts":
            result = get_alert_facts(con, args["acct"], args["txn_date"])
        elif name == "search_indicators":
            result = search_indicators(args["query"], int(args.get("k", 3)))
        elif name == "run_readonly_query":
            result = run_readonly_query(con, args["sql"])
        elif name == "get_kpi_definition":
            result = get_kpi_definition(args["name"])
        else:
            raise ToolError(f"Unknown tool {name}.")
        return json.dumps({"ok": True, "result": result})
    except (ToolError, KeyError, TypeError, ValueError) as e:
        return json.dumps({"ok": False, "error": str(e)})
    except sqlite3.DatabaseError as e:
        return json.dumps({"ok": False, "error": f"Query stopped: {e}"})

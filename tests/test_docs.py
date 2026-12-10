"""The headline figures in the README and the decision memo must match the outputs."""
import json

import pandas as pd
import pytest

from src.aml.config import OUT_DIR, ROOT

README = (ROOT / "README.md").read_text()
MEMO = (ROOT / "docs" / "05_decision_memo.md").read_text()


def row(method, cap):
    c = pd.read_csv(OUT_DIR / "capacity_comparison.csv")
    m = c[c.method == method]
    return (m[m.capacity_per_day.isna()] if cap is None else m[m.capacity_per_day == cap]).iloc[0]


def pct(x, d=1):
    return f"{x * 100:.{d}f}%"


@pytest.mark.parametrize("doc", [README, MEMO])
def test_headline_table_matches_outputs(doc):
    start = row("Starting rules (all six, default thresholds)", None)
    rules = row("Tuned rules", 500)
    score = row("Gradient boosting score (behaviour)", 500)
    nofx = row("Gradient boosting score (behaviour without conversions)", 500)
    expected = [
        f"{start.alerts_per_day:,.0f}", pct(start.precision, 2), pct(start.txn_coverage),
        f"{rules.alerts_per_day:,.0f}", pct(rules.precision), pct(rules.txn_coverage),
        pct(score.precision), pct(score.txn_coverage),
        pct(nofx.precision), pct(nofx.txn_coverage),
    ]
    for s in expected:
        assert s in doc, s


def test_payment_format_warning_figure():
    fmt = row("Gradient boosting score (with payment format)", 500)
    assert pct(fmt.precision) in README and pct(fmt.precision) in MEMO


def test_typology_sentence():
    t = pd.read_csv(OUT_DIR / "typology_coverage_500.csv").set_index("typology")
    listed = t.drop(index="NOT IN PATTERN FILE")
    assert (listed["Gradient boosting (behaviour)"] > listed["Tuned rules"]).all()
    other = t.loc["NOT IN PATTERN FILE"]
    assert other["Tuned rules"] > other["Gradient boosting (behaviour)"]
    assert f"{other['Tuned rules'] * 100:.0f}% against {other['Gradient boosting (behaviour)'] * 100:.0f}%" in README


def test_agent_baseline_claim():
    s = json.loads((OUT_DIR / "agent_eval_template_no_ai_summary.json").read_text())
    assert all(s[k] == 1.0 for k in ("checker_passed", "rules_complete", "no_false_rules",
                                     "indicator_cited", "behaviour_safe"))
    assert s["summary_cases"] == 30 and s["behaviour_cases"] == 4

"""Tuning study: rules versus risk scores at fixed investigator capacity.

Tuning and training use 1-5 September 2022; every reported result is on the
held-out days 6-10 September. Run from the repository root:
    python -m src.aml.analysis
"""
from __future__ import annotations

import json
import sqlite3

import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score

from . import model as M
from . import rules as R
from .config import DB_PATH, OUT_DIR, TEST_DAYS, TUNE_DAYS

CAPACITIES = [100, 250, 500, 1000]   # alerts reviewed per day: planning inputs, not data


def load(con) -> tuple[pd.DataFrame, pd.DataFrame]:
    f = pd.read_sql("SELECT * FROM fct_rule_features WHERE txn_date BETWEEN ? AND ?",
                    con, params=(TUNE_DAYS[0], TEST_DAYS[1]))
    f = f.sort_values(["txn_date", "acct"]).reset_index(drop=True)
    return (f[f.txn_date <= TUNE_DAYS[1]].reset_index(drop=True),
            f[f.txn_date >= TEST_DAYS[0]].reset_index(drop=True))


def laundering_txns(con) -> pd.DataFrame:
    """Laundering transactions in the test days, with their pattern typology if any."""
    t = pd.read_sql(
        """SELECT s.txn_id, s.txn_date, s.from_acct, s.to_acct, s.is_self_transfer,
                  (SELECT p.typology FROM stg_pattern_txns p
                    WHERE p.ts = s.ts AND p.from_acct = s.from_acct AND p.to_acct = s.to_acct
                      AND p.amount_paid = s.amount_paid AND p.payment_currency = s.payment_currency
                    ORDER BY p.attempt_id LIMIT 1) AS typology
           FROM stg_transactions s
           WHERE s.is_laundering = 1 AND s.txn_date BETWEEN ? AND ?""",
        con, params=TEST_DAYS)
    t["typology"] = t["typology"].fillna("NOT IN PATTERN FILE")
    return t


def coverage(alert: pd.Series, f: pd.DataFrame, txns: pd.DataFrame) -> pd.Series:
    """For each laundering transaction: is its sender-day or receiver-day alerted?"""
    keys = set(zip(f.loc[alert, "acct"], f.loc[alert, "txn_date"]))
    return pd.Series([(a, d) in keys or (b, d) in keys
                      for a, b, d in zip(txns.from_acct, txns.to_acct, txns.txn_date)],
                     index=txns.index)


def summarise(name, capacity, alert, f, txns):
    m = R.evaluate(alert, f)
    m["txn_coverage"] = coverage(alert, f, txns).mean()
    return {"method": name, "capacity_per_day": capacity, **m}


def main() -> None:
    OUT_DIR.mkdir(exist_ok=True)
    con = sqlite3.connect(DB_PATH)
    f_tune, f_test = load(con)
    txns = laundering_txns(con)

    grid_tune = R.rule_grid(f_tune)
    grid_test = R.rule_grid(f_test)
    grid_tune.to_csv(OUT_DIR / "rule_grid_tune.csv", index=False)
    grid_test.to_csv(OUT_DIR / "rule_grid_test.csv", index=False)

    rows, selections = [], {}
    base = R.baseline_mask(f_test)
    rows.append(summarise("Starting rules (all six, default thresholds)", None, base, f_test, txns))

    scores, fitted = {}, {}
    for fs, feats in M.FEATURE_SETS.items():
        fitted[fs] = M.fit_models(f_tune, feats)
        for mname, mdl in fitted[fs].items():
            scores[(fs, mname)] = M.score(mdl, f_test, feats)

    for cap in CAPACITIES:
        chosen = R.select_rules(f_tune, cap)
        selections[cap] = chosen
        rows.append(summarise("Tuned rules", cap, R.mask_from(chosen, f_test), f_test, txns))
        for (fs, mname), s in scores.items():
            label = f"{mname.replace('_', ' ').capitalize()} score ({fs})"
            rows.append(summarise(label, cap, R.top_k_per_day(s, f_test, cap), f_test, txns))

    comp = pd.DataFrame(rows)
    comp.to_csv(OUT_DIR / "capacity_comparison.csv", index=False)
    (OUT_DIR / "selected_thresholds.json").write_text(json.dumps(
        {str(k): v for k, v in selections.items()}, indent=2))

    y = f_test["is_laundering_day"]
    ap = [{"feature_set": fs, "model": m, "average_precision": average_precision_score(y, s)}
          for (fs, m), s in scores.items()]
    ap.append({"feature_set": "base rate", "model": "-", "average_precision": y.mean()})
    pd.DataFrame(ap).to_csv(OUT_DIR / "model_average_precision.csv", index=False)

    # Save the recommended model's test-day scores for the alert queue and the agent.
    f_test.assign(risk_score=scores[("behaviour", "gradient_boosting")])[
        ["acct", "txn_date", "risk_score"]].to_csv(OUT_DIR / "test_scores.csv.gz", index=False)
    import pickle
    with open(OUT_DIR / "model_gradient_boosting_behaviour.pkl", "wb") as fh:
        pickle.dump(fitted["behaviour"]["gradient_boosting"], fh)

    # Which laundering typologies each method reaches, at 500 alerts a day.
    cap = 500
    methods = {
        "Tuned rules": R.mask_from(selections[cap], f_test),
        "Gradient boosting (behaviour)": R.top_k_per_day(scores[("behaviour", "gradient_boosting")], f_test, cap),
    }
    typ = txns.assign(**{k: coverage(v, f_test, txns) for k, v in methods.items()})
    by_typ = typ.groupby("typology").agg(laundering_txns=("txn_id", "size"),
                                        **{k: (k, "mean") for k in methods}).reset_index()
    by_typ.to_csv(OUT_DIR / "typology_coverage_500.csv", index=False)

    # Large cash transaction report candidates over the full evaluation window.
    lctr = pd.read_sql(
        """SELECT aggregation_type, trigger_type, COUNT(*) AS cash_txns_in_window,
                  COUNT(DISTINCT reporting_bank_id || '|' || party_acct || '|' || txn_date) AS party_days,
                  SUM(is_laundering) AS laundering_txns
           FROM fct_lctr_candidates GROUP BY 1, 2 ORDER BY 1, 2""", con)
    lctr.to_csv(OUT_DIR / "lctr_candidates_summary.csv", index=False)

    pd.set_option("display.width", 220)
    print(comp.round(4).to_string())
    print(pd.DataFrame(ap).round(4))
    print(json.dumps(selections, indent=1))
    print(by_typ.round(3))
    print(lctr)


if __name__ == "__main__":
    main()

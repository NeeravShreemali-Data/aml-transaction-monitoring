"""Monitoring rules, their threshold grids and the evaluation used to tune them.

Every rule works on one row per account per day (table fct_rule_features).
An alert is an account-day flagged by at least one rule. An alert is a true
positive when the account sent or received a laundering transaction that day.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd


@dataclass(frozen=True)
class Rule:
    code: str
    name: str
    rationale: str
    column: str
    grid: tuple
    baseline: float               # starting threshold, set before looking at results
    extra: str | None = None      # optional fixed condition, as a pandas query string
    mandatory: bool = False       # regulatory rules stay on whatever the capacity

    def hits(self, f: pd.DataFrame, threshold: float) -> pd.Series:
        m = f[self.column] >= threshold
        if self.extra:
            m &= f.eval(self.extra)
        return m


RULES: list[Rule] = [
    Rule("R1_STRUCTURING", "Cash structuring under $10,000",
         "Several cash amounts of $8,000 to $9,999 (CAD) from one account at one bank within "
         "24 hours: splitting cash to stay under the large cash reporting threshold.",
         "max_near_8k", (2, 3), baseline=2, mandatory=True),
    Rule("R2_FAN_OUT", "Fan-out to many receivers",
         "One account pays many different accounts in a day: a common way to spread funds.",
         "n_receivers", (5, 6, 8, 10, 12, 13, 14, 15, 20), baseline=5),
    Rule("R3_FAN_IN", "Fan-in from many senders",
         "One account is paid by many different accounts in a day: a common way to gather funds.",
         "n_senders", (4, 5, 6, 8, 10, 12, 15, 20, 25), baseline=5),
    Rule("R4_PASS_THROUGH", "Pass-through of funds",
         "Money in and money out of an account on the same day are nearly equal and large: "
         "the account may be a pass-through ('mule') account.",
         "flow_balance", (0.8, 0.9, 0.95), baseline=0.9, extra="out_usd >= 10000"),
    Rule("R5_RETURN_FLOW", "Money returns to its sender",
         "An account sends money and the receiver sends money back within 72 hours: "
         "a two-step cycle, often used to make funds look like ordinary business.",
         "n_return_counterparties", (1, 2), baseline=1),
    Rule("R6_CONVERT_THEN_PAY", "Currency conversion, then payments out",
         "An account converts money into another currency inside its own wallet and pays other "
         "accounts the same day: changing currency is a common layering step. The threshold is "
         "the day's outgoing amount in US dollars.",
         "out_usd", (1000, 10000, 25000, 50000, 100000), baseline=10000, extra="n_self_fx >= 1"),
]
RULES_BY_CODE = {r.code: r for r in RULES}


def evaluate(alert: pd.Series, f: pd.DataFrame) -> dict:
    """Alert metrics for one boolean mask over the rows of f."""
    n_days = f["txn_date"].nunique()
    y = f["is_laundering_day"].astype(bool)
    tp = int((alert & y).sum())
    n_alerts = int(alert.sum())
    return {
        "alerts": n_alerts,
        "alerts_per_day": n_alerts / n_days,
        "true_positives": tp,
        "precision": tp / n_alerts if n_alerts else np.nan,
        "recall": tp / int(y.sum()),
    }


def rule_grid(f: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for r in RULES:
        for t in r.grid:
            m = r.hits(f, t)
            rows.append({"rule": r.code, "threshold": t, **evaluate(m, f)})
    return pd.DataFrame(rows)


def baseline_mask(f: pd.DataFrame) -> pd.Series:
    m = pd.Series(False, index=f.index)
    for r in RULES:
        m |= r.hits(f, r.baseline)
    return m


def select_rules(f_tune: pd.DataFrame, capacity_per_day: float) -> dict:
    """Search every combination of rule settings on the tuning days. Each rule is
    either off or at one of its grid thresholds; mandatory rules are never off.
    Keep the combinations whose alert volume fits the capacity and choose the one
    that catches the most laundering account-days (ties: fewer alerts).
    Returns {rule_code: threshold}."""
    import itertools

    n_days = f_tune["txn_date"].nunique()
    y = f_tune["is_laundering_day"].to_numpy().astype(bool)
    raw = []
    for r in RULES:
        opts = [] if r.mandatory else [(None, None)]
        for t in r.grid:
            opts.append((t, r.hits(f_tune, t).to_numpy()))
        raw.append(opts)
    # Only rows that some rule could flag can change the result; pack them as bits.
    any_hit = np.zeros(len(f_tune), bool)
    for opts in raw:
        for t, m in opts:
            if m is not None:
                any_hit |= m
    idx = np.flatnonzero(any_hit)
    pack = lambda m: np.packbits(m[idx])
    y_bits = pack(y)
    zero = np.zeros_like(y_bits)
    options = [[(t, zero if m is None else pack(m)) for t, m in opts] for opts in raw]
    popcount = np.array([bin(i).count("1") for i in range(256)], dtype=np.int64)
    limit = capacity_per_day * n_days

    best, best_key = None, None
    for combo in itertools.product(*options):
        bits = combo[0][1].copy()
        for _, b in combo[1:]:
            np.bitwise_or(bits, b, out=bits)
        n = int(popcount[bits].sum())
        if n > limit:
            continue
        key = (int(popcount[bits & y_bits].sum()), -n)
        if best_key is None or key > best_key:
            best_key = key
            best = {r.code: t for r, (t, _) in zip(RULES, combo) if t is not None}
    return best


def mask_from(chosen: dict, f: pd.DataFrame) -> pd.Series:
    m = pd.Series(False, index=f.index)
    for code, t in chosen.items():
        m |= RULES_BY_CODE[code].hits(f, t)
    return m


def top_k_per_day(score: pd.Series, f: pd.DataFrame, k: int) -> pd.Series:
    """Flag the k highest-scoring account-days on each day (ties broken by row order)."""
    rank = score.groupby(f["txn_date"]).rank(method="first", ascending=False)
    return rank <= k

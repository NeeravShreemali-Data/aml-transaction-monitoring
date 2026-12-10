"""Risk scores for account-days, compared with the rules at the same alert capacity.

Two feature sets are trained, because the simulator puts most laundering in ACH
payments. A model that sees payment formats can learn that quirk instead of
behaviour, so the behaviour-only model is the one recommended.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

BEHAVIOUR_FEATURES = [
    "n_out", "out_usd", "max_out_usd", "n_receivers",
    "n_in", "in_usd", "n_senders",
    "n_return_counterparties", "flow_balance",
    "max_cash_window_cad", "max_cash_window_n", "max_near_8k",
    "n_out_cross_currency", "n_self_fx", "self_fx_usd",
]
FORMAT_FEATURES = BEHAVIOUR_FEATURES + ["n_out_ach", "n_out_cash"]
# Ablation: behaviour without the in-wallet currency conversion features, to show
# how much of the result rests on that one signal.
NO_FX_FEATURES = [c for c in BEHAVIOUR_FEATURES if c not in ("n_self_fx", "self_fx_usd")]
FEATURE_SETS = {"behaviour": BEHAVIOUR_FEATURES,
                "behaviour without conversions": NO_FX_FEATURES,
                "with payment format": FORMAT_FEATURES}

LOG_COLUMNS = {"out_usd", "max_out_usd", "in_usd", "max_cash_window_cad", "self_fx_usd"}


def design(f: pd.DataFrame, features: list[str]) -> np.ndarray:
    X = f[features].astype(float).copy()
    for c in LOG_COLUMNS & set(features):
        X[c] = np.log1p(X[c])
    return X.to_numpy()


def fit_models(f_train: pd.DataFrame, features: list[str], seed: int = 42) -> dict:
    X, y = design(f_train, features), f_train["is_laundering_day"].to_numpy()
    logit = make_pipeline(StandardScaler(),
                          LogisticRegression(max_iter=2000, class_weight="balanced"))
    logit.fit(X, y)
    gbm = HistGradientBoostingClassifier(max_iter=300, learning_rate=0.05,
                                         max_leaf_nodes=31, l2_regularization=1.0,
                                         random_state=seed)
    gbm.fit(X, y)
    return {"logistic": logit, "gradient_boosting": gbm}


def score(model, f: pd.DataFrame, features: list[str]) -> pd.Series:
    return pd.Series(model.predict_proba(design(f, features))[:, 1], index=f.index)

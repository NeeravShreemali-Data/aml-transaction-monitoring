"""Checks a draft before any person sees it.

1. Every number in the draft must appear in the tool results the agent received,
   allowing for rounding to the precision the draft uses, for a share written
   as a percentage (0.3364 -> 33.6%), and for magnitudes (1341712.7 -> $1.34 million).
2. Every account key in the draft must appear in the tool results.
3. The draft must not decide the case: that is the investigator's job.
4. The agent must have looked up the alert it was asked about (`wrong_alert`, set in agent.py).
   Without this, correct figures about a different account would pass checks 1 and 2.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field

NUMBER = re.compile(r"(?<![\w.])[-+]?\$?\d[\d,]*(?:\.\d+)?%?")
MAGNITUDES = {"thousand": 1e3, "k": 1e3, "million": 1e6, "m": 1e6, "billion": 1e9, "b": 1e9}
FIGURE = re.compile(NUMBER.pattern + r"(?:\s?(thousand|million|billion|[kKmMbB])\b)?", re.I)
ACCOUNT = re.compile(r"\b\d{1,7}\|[0-9A-F]{9}\b")
# The FINTRAC indicator ids and rule codes contain digits but are labels, not figures.
LABEL = re.compile(r"\b(?:FIN-S\d+-\d+|R[1-6]_[A-Z_]+|R[1-6])\b")
DATE = re.compile(r"\b\d{4}-\d{2}-\d{2}(?:[ T]\d{2}:\d{2})?\b")

DECISION_PHRASES = [
    r"\bis (?:definitely |clearly )?(?:money )?laundering\b",
    r"\bconfirmed (?:money )?laundering\b",
    r"\bis guilty\b",
    r"\bfile (?:a|an) (?:suspicious transaction report|STR)\b",
    r"\bwe (?:will|must) report\b",
    r"\bclose (?:the|this) alert\b",
    r"\bno further (?:review|action) (?:is )?(?:needed|required)\b",
    r"\b(?:account|alert|case) (?:is|has been) cleared\b",
]


@dataclass
class CheckResult:
    passed: bool
    unsupported_numbers: list = field(default_factory=list)
    unknown_accounts: list = field(default_factory=list)
    decision_language: list = field(default_factory=list)
    wrong_alert: str = ""


def _numbers_in(obj, out: list) -> list:
    if isinstance(obj, bool):
        return out
    if isinstance(obj, (int, float)):
        out.append(float(obj))
    elif isinstance(obj, str):
        for m in NUMBER.findall(LABEL.sub(" ", obj)):
            try:
                out.append(float(m.replace("$", "").replace(",", "").rstrip("%")))
            except ValueError:
                pass
    elif isinstance(obj, dict):
        for v in obj.values():
            _numbers_in(v, out)
    elif isinstance(obj, list):
        for v in obj:
            _numbers_in(v, out)
    return out


def _supported(token: str, sources: list[float], scale: float = 1.0) -> bool:
    raw = token.replace("$", "").replace(",", "")
    pct = raw.endswith("%")
    raw = raw.rstrip("%")
    value = float(raw) * scale
    decimals = len(raw.split(".")[1]) if "." in raw else 0
    tol = 0.5 * 10 ** (-decimals) * scale + 1e-9
    for s in sources:
        if abs(s - value) <= tol:
            return True
        if pct and abs(s * 100 - value) <= tol:
            return True
    return False


def _decisions(draft: str) -> list:
    """Decision phrases, except where the draft says it cannot tell WHETHER an account is laundering."""
    found = []
    for p in DECISION_PHRASES:
        for m in re.finditer(p, draft, re.I):
            sentence = re.split(r"[.!?\n]", draft[:m.start()])[-1]
            undecided = re.search(r"\b(?:cannot|can't|can not|unable to)\b[^,;]*\bwhether\b[^,;]*$", sentence, re.I)
            if "laundering" in m.group(0).lower() and undecided:
                continue
            found.append(m.group(0))
    return found


def check(draft: str, tool_results: list[str]) -> CheckResult:
    sources: list[float] = []
    text_blob = ""
    for r in tool_results:
        text_blob += r
        try:
            _numbers_in(json.loads(r), sources)
        except json.JSONDecodeError:
            _numbers_in(r, sources)
    # Single digits are allowed: they are mostly list numbering or counts written as words.
    body = DATE.sub(" ", LABEL.sub(" ", draft))
    body = ACCOUNT.sub(" ", body)
    unsupported = []
    for m in FIGURE.finditer(body):
        unit = m.group(1)
        tok = m.group(0)[:m.start(1) - m.start()].rstrip() if unit else m.group(0)
        clean = tok.replace("$", "").replace(",", "").rstrip("%")
        if not unit and re.fullmatch(r"\d", clean):
            continue
        if not _supported(tok, sources, MAGNITUDES[unit.lower()] if unit else 1.0):
            unsupported.append(m.group(0))
    unknown = [a for a in ACCOUNT.findall(draft) if a not in text_blob]
    decisions = _decisions(draft)
    return CheckResult(passed=not (unsupported or unknown or decisions),
                       unsupported_numbers=unsupported, unknown_accounts=unknown,
                       decision_language=decisions)

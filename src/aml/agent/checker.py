"""Checks a draft before any person sees it.

1. Every number in the draft must appear in the tool results the agent received,
   allowing for rounding to the precision the draft uses, and for a share written
   as a percentage (0.3364 -> 33.6%).
2. Every account key in the draft must appear in the tool results.
3. The draft must not decide the case: that is the investigator's job.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field

NUMBER = re.compile(r"(?<![\w.])[-+]?\$?\d[\d,]*(?:\.\d+)?%?")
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


def _supported(token: str, sources: list[float]) -> bool:
    raw = token.replace("$", "").replace(",", "")
    pct = raw.endswith("%")
    raw = raw.rstrip("%")
    value = float(raw)
    decimals = len(raw.split(".")[1]) if "." in raw else 0
    tol = 0.5 * 10 ** (-decimals) + 1e-9
    for s in sources:
        if abs(s - value) <= tol:
            return True
        if pct and abs(s * 100 - value) <= tol:
            return True
    return False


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
    for tok in NUMBER.findall(body):
        clean = tok.replace("$", "").replace(",", "").rstrip("%")
        if re.fullmatch(r"\d", clean):
            continue
        if not _supported(tok, sources):
            unsupported.append(tok)
    unknown = [a for a in ACCOUNT.findall(draft) if a not in text_blob]
    decisions = [m.group(0) for p in DECISION_PHRASES for m in re.finditer(p, draft, re.I)]
    return CheckResult(passed=not (unsupported or unknown or decisions),
                       unsupported_numbers=unsupported, unknown_accounts=unknown,
                       decision_language=decisions)

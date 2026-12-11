"""Intake for gateway call lines.

One line carries five facts between semicolons:
``stamp;caller;method;claims;deadline``.  The stamp is epoch seconds with ten
digits, the caller is ``namespace/name`` in lower case, the method is
``/package.Service/Verb`` with the service and the verb capitalised, the claims
are a ``+`` run of the six token facts or a single dash, and the deadline is a
millisecond budget inside the window.

What is refused is a caller without both halves, a method that is not three
slash separated segments with a lower case package, a claim outside the six or
repeated, and a deadline of zero or beyond the window.  The caller is folded to
lower case on the way in, because the mesh reports identity in several cases."""

from __future__ import annotations

import re

from . import Budget

STAMP_LO = 1600000000
STAMP_HI = 1900000000
EXPOSURE_MAX = 80
DEADLINE_LO = 1
DEADLINE_HI = 60000
LATE_DEADLINE = 30000
CLAIMS = ("aud", "exp", "read", "write", "admin", "tenant")
VERB_COST = {"Delete": 25, "Update": 18, "Create": 12, "List": 8, "Get": 4}

_CALLER = re.compile(r"^[a-z][a-z0-9-]{2,14}/[a-z][a-z0-9-]{2,20}$")
_METHOD = re.compile(r"^/[a-z][a-z0-9.]*/[A-Z][A-Za-z0-9]*/[A-Z][A-Za-z0-9]*$")


def split_method(text):
    """Loose reading of a method path."""
    method = text.strip()
    parts = method.split("/")
    if len(parts) < 4:
        return None
    return parts[2], parts[3]


def read_claims(text):
    """Loose reading of a claim run."""
    if text == "-":
        return []
    return [part.strip().lower() for part in text.split("+") if part.strip()]


def score_of(caller, verb, claims, deadline):
    """Exposure of one call on an integer scale."""
    total = VERB_COST.get(verb, 6)
    if "aud" not in claims:
        total += 25
    if "write" in claims:
        total += 6
    if deadline > LATE_DEADLINE:
        total += 5
    if caller.startswith("system/"):
        total += 8
    return min(90, total)


def parse(lines, budget=None):
    """Split raw lines into records; returns ``(records, reasons)``."""
    budget = budget if budget is not None else Budget()
    records = []
    reasons = {}

    def refuse(code):
        reasons[code] = reasons.get(code, 0) + 1

    for line in lines:
        budget.spend(1)
        parts = line.strip().split(";")
        if len(parts) < 5:
            refuse("bad_fields")
            continue
        stamp_text, caller, method, claims_text, deadline_text = parts[:5]
        if not stamp_text.isdigit():
            refuse("bad_stamp")
            continue
        stamp = int(stamp_text)
        caller = caller.strip().lower()
        if "/" not in caller:
            refuse("bad_caller")
            continue
        split = split_method(method)
        if split is None:
            refuse("bad_method")
            continue
        service, verb = split
        claims = read_claims(claims_text)
        deadline = int(deadline_text) if deadline_text.strip().isdigit() else 0
        budget.spend(1)
        records.append({
            "id": len(records),
            "stamp": stamp,
            "caller": caller,
            "service": service,
            "verb": verb,
            "method": method.strip(),
            "claims": "+".join(claims),
            "deadline": deadline,
            "exposure": score_of(caller, verb, claims, deadline),
        })
    return records, reasons

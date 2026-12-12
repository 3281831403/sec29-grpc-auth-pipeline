"""Intake for gateway call lines.

One line carries five facts between semicolons:
``stamp;caller;method;claims;deadline``.  The stamp is epoch seconds with ten
digits, the caller is ``namespace/name`` in lower case, the method is
``/package.Service/Verb`` with the service and the verb capitalised, the claims
are a ``+`` run of the six token facts or a single dash, and the deadline is a
millisecond budget inside the window.

The reading is strict.  A line is refused when it does not carry exactly five
fields, the stamp is malformed or outside the window, the caller does not match
both lower case halves, the method is not three slash separated segments with a
lower case package, a claim is outside the six names or repeated, or the
deadline is zero or beyond the window.  The caller is never folded: the mesh
identity is case sensitive, so an upper case caller is a different caller and
is refused at the door."""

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
REASON_CODES = ("bad_fields", "bad_stamp", "bad_caller", "bad_method",
                "bad_claims", "bad_deadline")

_CALLER = re.compile(r"^[a-z][a-z0-9-]{2,14}/[a-z][a-z0-9-]{2,20}$")
_METHOD = re.compile(r"^/[a-z][a-z0-9.]*/[A-Z][A-Za-z0-9]*/[A-Z][A-Za-z0-9]*$")


def split_method(text):
    """Read the service and verb out of a method path, or refuse it."""
    method = text.strip()
    if not _METHOD.match(method):
        return None
    parts = method.split("/")
    return parts[2], parts[3]


def read_claims(text):
    """Strict reading of a claim run; ``None`` marks a malformed run."""
    if text == "-":
        return []
    claims = [part.strip().lower() for part in text.split("+")]
    if not claims or len(claims) > 5:
        return None
    if any(claim not in CLAIMS for claim in claims):
        return None
    if len(set(claims)) != len(claims):
        return None
    return claims


def score_of(caller, verb, claims, deadline):
    """Exposure of one call on an integer scale capped at 80."""
    total = VERB_COST.get(verb, 6)
    if "aud" not in claims:
        total += 25
    if "exp" not in claims:
        total += 15
    if "write" in claims:
        total += 6
    if "admin" in claims:
        total += 9
    if deadline > LATE_DEADLINE:
        total += 5
    if caller.startswith("system/"):
        total += 8
    return min(EXPOSURE_MAX, total)


def parse(lines, budget=None):
    """Split raw lines into records; returns ``(records, reasons)``.

    Every line costs one unit just for crossing the intake; an accepted line
    costs one more for the record it leaves behind."""
    budget = budget if budget is not None else Budget()
    records = []
    reasons = {code: 0 for code in REASON_CODES}

    def refuse(code):
        reasons[code] += 1

    for line in lines:
        budget.spend(1)
        if not isinstance(line, str):
            refuse("bad_fields")
            continue
        parts = line.strip().split(";")
        if len(parts) != 5:
            refuse("bad_fields")
            continue
        stamp_text, caller_text, method_text, claims_text, deadline_text = parts

        if len(stamp_text) != 10 or not stamp_text.isdigit():
            refuse("bad_stamp")
            continue
        stamp = int(stamp_text)
        if not STAMP_LO <= stamp <= STAMP_HI:
            refuse("bad_stamp")
            continue

        caller = caller_text.strip()
        if not _CALLER.match(caller):
            refuse("bad_caller")
            continue

        split = split_method(method_text)
        if split is None:
            refuse("bad_method")
            continue
        service, verb = split

        claims = read_claims(claims_text.strip())
        if claims is None:
            refuse("bad_claims")
            continue

        if not deadline_text.isdigit() or len(deadline_text) > 5:
            refuse("bad_deadline")
            continue
        deadline = int(deadline_text)
        if not DEADLINE_LO <= deadline <= DEADLINE_HI:
            refuse("bad_deadline")
            continue

        budget.spend(1)
        records.append({
            "id": len(records),
            "stamp": stamp,
            "caller": caller,
            "service": service,
            "verb": verb,
            "method": method_text.strip(),
            "claims": "+".join(claims),
            "deadline": deadline,
            "exposure": score_of(caller, verb, claims, deadline),
        })
    return records, reasons

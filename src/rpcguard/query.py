"""Question checking and hit assembly.

A question names one service, a floor on the exposure and a take.  The check is
strict: exactly the three keys, a service shaped like the middle segment, a
floor inside the scale and a take inside the documented window, none of them a
bool standing in for an int.  A refused question is not a request and moves
nothing: no counter, no budget unit, no cache entry.

Assembly walks the service bucket, already most exposed first, and stops at the
first call under the floor or once the take is filled.  The cache key is the
whole question triple, so two floors on one service never share an answer."""

from __future__ import annotations

import re

from . import Budget

EXPOSURE_MAX = 80
FLOOR_MAX = 80
TAKE_MAX = 28

_SERVICE = re.compile(r"^[A-Z][A-Za-z0-9]{2,15}$")


def check(spec):
    """Return ``(ok, reason)`` for a question."""
    if not isinstance(spec, dict):
        return False, "bad_shape"
    if set(spec) != {"service", "min_exposure", "take"}:
        return False, "bad_shape"
    service = spec["service"]
    floor = spec["min_exposure"]
    take = spec["take"]
    if not isinstance(service, str) or not _SERVICE.match(service):
        return False, "bad_service"
    if isinstance(floor, bool) or not isinstance(floor, int):
        return False, "bad_floor"
    if not 0 <= floor <= FLOOR_MAX:
        return False, "bad_floor"
    if isinstance(take, bool) or not isinstance(take, int):
        return False, "bad_take"
    if not 1 <= take <= TAKE_MAX:
        return False, "bad_take"
    return True, ""


def _hit(record):
    return {"id": record["id"],
            "stamp": record["stamp"],
            "caller": record["caller"],
            "service": record["service"],
            "verb": record["verb"],
            "exposure": record["exposure"]}


def run(index, cache, spec, budget=None):
    """Assemble the hit list for an already checked question."""
    budget = budget if budget is not None else Budget()
    service = spec["service"]
    floor = spec["min_exposure"]
    take = spec["take"]
    key = (service, floor, take)
    cached = cache.fetch(key)
    if cached is not None:
        return cached
    budget.spend(1)
    hits = []
    records = index["records"]
    for rid in index["postings"].get(service, ()):
        record = records[rid]
        if record["exposure"] < floor:
            break
        hits.append(_hit(record))
        if len(hits) == take:
            break
    cache.store(key, hits)
    return hits

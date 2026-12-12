"""End to end wiring for one gateway review.

``build`` turns a batch of raw lines into the state every later call works
against; ``search`` answers one question; ``summarize`` and ``text`` expose the
run summary.  A refused question never reaches the query stage, so it cannot
move a counter, warm the store or charge a budget unit."""

from __future__ import annotations

from . import Budget
from .cache import Cache
from . import index as index_mod
from . import ingest as ingest_mod
from . import query as query_mod
from . import report as report_mod

DEFAULT_CAPACITY = 8


def build(lines, capacity=DEFAULT_CAPACITY, budget=None):
    """Build the state for a batch of raw lines.

    The handed-in budget accounts for the intake and filing work; the state
    carries its own zeroed budget for the questions that follow, so the two
    stages are accounted separately and two runs of one batch read the same."""
    build_budget = Budget() if budget is None else budget
    records, reasons = ingest_mod.parse(lines, build_budget)
    index_obj = index_mod.build(records, build_budget)
    rejected = sum(reasons.values())
    return {
        "capacity": int(capacity),
        "records": records,
        "index": index_obj,
        "cache": Cache(int(capacity)),
        "budget": Budget(),
        "stats": {
            "seen": len(lines),
            "accepted": len(records),
            "rejected": rejected,
            "reject_reasons": reasons,
            "requests": 0,
            "hits": 0,
        },
    }


def search(state, spec):
    """Answer one question; ``{"ok": bool, "reason": str, "hits": [...]}``.

    A malformed question is refused before anything moves, so the request and
    hit counters, the cache and the budget all stay untouched."""
    ok, reason = query_mod.check(spec)
    if not ok:
        return {"ok": False, "reason": reason, "hits": []}
    hits = query_mod.run(state["index"], state["cache"], spec, state["budget"])
    state["stats"]["requests"] += 1
    state["stats"]["hits"] += len(hits)
    return {"ok": True, "reason": "", "hits": hits}


def summarize(state):
    """Return the run summary for a state."""
    return report_mod.build(state)


def text(state):
    """Return the rendered run summary for a state."""
    return report_mod.render(report_mod.build(state))

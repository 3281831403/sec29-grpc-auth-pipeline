"""Run summary.

Ten fixed keys and nothing else: the counts an analyst copies into a ticket,
the six reject reason totals, the two store counters and a version.  The text
form is the same document with sorted keys and no time based field, so two
runs over one batch render byte for byte the same line."""

from __future__ import annotations

import json

from .ingest import REASON_CODES


def build(state):
    """Collect the counters for a run."""
    stats = state["stats"]
    cache_stats = state["cache"].stats()
    reasons = stats.get("reject_reasons", {})
    return {
        "accepted": int(stats.get("accepted", 0)),
        "rejected": int(stats.get("rejected", 0)),
        "reject_reasons": {code: int(reasons.get(code, 0))
                           for code in REASON_CODES},
        "records": int(stats.get("accepted", 0)),
        "services": len(state["index"]["vocab"]),
        "requests": int(stats.get("requests", 0)),
        "hits": int(stats.get("hits", 0)),
        "cache_hits": int(cache_stats["hits"]),
        "cache_misses": int(cache_stats["misses"]),
        "version": "1",
    }


def render(report):
    """Render a summary as text."""
    return json.dumps(report, indent=1, sort_keys=True)

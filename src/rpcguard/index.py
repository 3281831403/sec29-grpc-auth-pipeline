"""Service postings over accepted calls.

A question names one service, so every accepted call is filed under the middle
segment of its method path.  Each bucket is ordered most exposed first, ties
falling back to the caller name and then to intake order, so a reader can stop
as soon as the floor is crossed or the take is filled.

The payload is one compact, deterministic JSON document: rows are positional
arrays and the service table is the only map.  Nothing time based is written, so
the same batch serializes to the same bytes twice, and a rebuilt index renders
identically again."""

from __future__ import annotations

import json

from . import Budget

_MAGIC = "GR4"
_ROW = ("id", "stamp", "caller", "service", "verb", "method", "claims",
        "deadline", "exposure")


def bucket_of(record):
    """The service bucket one call belongs to."""
    return record["service"]


def _order(records, rid):
    record = records[rid]
    return (-record["exposure"], record["caller"], rid)


def build(records, budget=None):
    """File every call under its service; one unit per record and per filing."""
    budget = budget if budget is not None else Budget()
    postings = {}
    for record in records:
        budget.spend(1)
        bucket = bucket_of(record)
        budget.spend(1)
        postings.setdefault(bucket, []).append(record["id"])
    for bucket, rids in postings.items():
        rids.sort(key=lambda rid: _order(records, rid))
    return {
        "records": records,
        "postings": postings,
        "vocab": sorted(postings),
    }


def serialize(index):
    """Write the index out as deterministic bytes."""
    payload = {
        "m": _MAGIC,
        "r": [[row[key] for key in _ROW] for row in index["records"]],
        "p": {bucket: list(rids)
              for bucket, rids in sorted(index["postings"].items())},
    }
    return json.dumps(payload, separators=(",", ":"), sort_keys=True).encode(
        "utf-8")


def deserialize(data):
    """Rebuild an index from :func:`serialize` output."""
    payload = json.loads(data.decode("utf-8"))
    if payload.get("m") != _MAGIC:
        raise ValueError("unknown index payload")
    records = [dict(zip(_ROW, row)) for row in payload["r"]]
    postings = {bucket: list(rids) for bucket, rids in payload["p"].items()}
    return {
        "records": records,
        "postings": postings,
        "vocab": sorted(postings),
    }

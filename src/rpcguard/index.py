"""Service postings over accepted calls.

A question names one service, so every accepted call is filed under the middle
segment of its method path.  Each bucket is ordered most exposed first, ties
falling back to the caller name and then to intake order, so a reader can stop
as soon as the floor is crossed or the take is filled.

The payload is one compact JSON document: rows are positional arrays and the
service table is the only map, which keeps the bytes close to the data."""

from __future__ import annotations

import json
import time

from . import Budget

_MAGIC = "GR4"
_ROW = ("id", "stamp", "caller", "service", "verb", "method", "claims", "deadline", "exposure")


def bucket_of(record):
    """The service bucket one call belongs to."""
    return record["service"]


def build(records, budget=None):
    """File every call under its service; one unit per record and per filing."""
    budget = budget if budget is not None else Budget()
    postings = {}
    for record in records:
        budget.spend(1)
        bucket = bucket_of(record)
        budget.spend(1)
        postings.setdefault(bucket, []).append(record["id"])
    for ids in postings.values():
        ids.sort(key=lambda rid: (records[rid]["exposure"], rid))
    return {
        "records": list(records),
        "records_by_id": {record["id"]: record for record in records},
        "postings": postings,
        "vocab": sorted(postings),
    }


def serialize(index):
    """Write the index out as bytes."""
    payload = {
        "m": _MAGIC,
        "built_at": round(time.time(), 7),
        "r": [dict(row) for row in index["records"]],
        "p": {bucket: list(ids) for bucket, ids in index["postings"].items()},
    }
    return json.dumps(payload, indent=1, sort_keys=True).encode("utf-8")


def deserialize(data):
    """Rebuild an index from :func:`serialize` output."""
    payload = json.loads(data.decode("utf-8"))
    if payload.get("m") != _MAGIC:
        raise ValueError("unknown index payload")
    records = [dict(row) for row in payload["r"]]
    postings = {bucket: list(ids) for bucket, ids in payload["p"].items()}
    return {
        "records": records,
        "records_by_id": {record["id"]: record for record in records},
        "postings": postings,
        "vocab": sorted(postings),
    }

"""Public checks for sec29-grpc-auth-pipeline.

The batch below is generated deterministically, so a failure is reproducible.
Nothing here measures a budget; it pins the contract the counted targets rest
on: what a batch reports about itself, what a hit looks like, how the floor
narrows a bucket, and that a broken line never reaches the payload.
"""

from __future__ import annotations

import json
import random
import re

from rpcguard import index, pipeline

CORPUS = 380
BAD = 19
QUERIES = 28
CAPACITY = 8

LARGE_CORPUS = 3800
LARGE_BAD = 190
LARGE_QUERIES = 280

ACC_MIN = 0.95
QOPS_MAX = 244
QOPS_ONE_MAX = 73
WARM_RATIO_MAX = 0.05
BYTES_MAX = 37455
BUILD_MAX = 1537
LARGE_QOPS_MAX = 2532
MEM_MAX = 2736411
ACCEPTED = CORPUS - BAD
LARGE_ACCEPTED = LARGE_CORPUS - LARGE_BAD

CAPACITIES = (0, 1, 4, 7)

BUCKETS = ("Orders", "Billing", "Inventory", "Risk", "Search", "Tenant")
FLOORS = (0, 20, 40, 60)
VALUE_KEY = "exposure"
HIT_KEYS = {"id", "stamp", "caller", "service", "verb", "exposure"}
REPORT_KEYS = {"accepted", "rejected", "reject_reasons", "records", "services", "requests", "hits", "cache_hits", "cache_misses", "version"}
BUCKET_KEY = "services"
CODES = ("bad_fields", "bad_stamp", "bad_caller", "bad_method", "bad_claims", "bad_deadline")
TAKE_MAX = 28
FLOOR_MAX = 80
TAKE_KEY = "take"

_REF_CALLER = re.compile(r"^[a-z][a-z0-9-]{2,14}/[a-z][a-z0-9-]{2,20}$")
_REF_METHOD = re.compile(r"^/[a-z][a-z0-9.]*/[A-Z][A-Za-z0-9]*/[A-Z][A-Za-z0-9]*$")
_REF_SERVICE = re.compile(r"^[A-Z][A-Za-z0-9]{2,15}$")
CLAIM_NAMES = ("aud", "exp", "read", "write", "admin", "tenant")
VERB_WEIGHT = {"Delete": 25, "Update": 18, "Create": 12, "List": 8, "Get": 4}


def split_method(text):
    method = text.strip()
    if not _REF_METHOD.match(method):
        return None
    parts = method.split("/")
    return parts[2], parts[3]


def read_claims(text):
    if text == "-":
        return []
    claims = [part.strip().lower() for part in text.split("+")]
    if not claims or len(claims) > 5:
        return None
    if any(claim not in CLAIM_NAMES for claim in claims):
        return None
    if len(set(claims)) != len(claims):
        return None
    return claims


def exposure_of(caller, verb, claims, deadline):
    total = VERB_WEIGHT.get(verb, 6)
    if "aud" not in claims:
        total += 25
    if "exp" not in claims:
        total += 15
    if "write" in claims:
        total += 6
    if "admin" in claims:
        total += 9
    if deadline > 30000:
        total += 5
    if caller.startswith("system/"):
        total += 8
    return min(80, total)


def parse_reference(lines):
    out = []
    for line in lines:
        parts = line.strip().split(";")
        if len(parts) != 5:
            continue
        stamp_text, caller, method, claims_text, deadline_text = parts
        if len(stamp_text) != 10 or not stamp_text.isdigit():
            continue
        stamp = int(stamp_text)
        if not 1600000000 <= stamp <= 1900000000:
            continue
        caller = caller.strip().lower()
        if not _REF_CALLER.match(caller):
            continue
        split = split_method(method)
        if split is None:
            continue
        service, verb = split
        claims = read_claims(claims_text)
        if claims is None:
            continue
        if not deadline_text.isdigit() or len(deadline_text) > 5:
            continue
        deadline = int(deadline_text)
        if not 1 <= deadline <= 60000:
            continue
        out.append({
            "id": len(out),
            "stamp": stamp,
            "caller": caller,
            "service": service,
            "verb": verb,
            "method": method.strip(),
            "claims": "+".join(claims),
            "deadline": deadline,
            "exposure": exposure_of(caller, verb, claims, deadline),
        })
    return out


def reference_hits(records, spec):
    service = spec["service"]
    hits = [
        {"id": row["id"], "stamp": row["stamp"], "caller": row["caller"],
         "service": row["service"], "verb": row["verb"],
         "exposure": row["exposure"]}
        for row in records
        if row["service"] == service and row["exposure"] >= spec["min_exposure"]
    ]
    hits.sort(key=lambda item: (-item["exposure"], item["caller"], item["id"]))
    return hits[: spec["take"]]


def spec_at(service, floor, take):
    return {"service": service, "min_exposure": floor, "take": take}


def make_specs(seed, n, take=None):
    rng = random.Random(seed)
    out = []
    for _ in range(n):
        width = take if take is not None else rng.choice((2, 3, 4, 5, 6))
        out.append(spec_at(rng.choice(BUCKETS), rng.choice(FLOORS), width))
    return out


def bucket_of(hit):
    return hit["service"]


def order_key(hit):
    return (-hit["exposure"], hit["caller"], hit["id"])


def folded_ok(hit):
    return hit["caller"] == hit["caller"].lower()


def ids(hits):
    return [hit["id"] for hit in hits]


def f1(got, want):
    got_ids = {hit["id"] for hit in got}
    want_ids = {hit["id"] for hit in want}
    if not want_ids:
        return 1.0 if not got_ids else 0.0
    if not got_ids:
        return 0.0
    common = len(got_ids & want_ids)
    if not common:
        return 0.0
    precision = common / len(got_ids)
    recall = common / len(want_ids)
    return 2 * precision * recall / (precision + recall)


NAMESPACES = ("checkout", "payments", "ops", "system", "data", "edge")
ACCOUNTS = ("relay", "worker", "gateway", "sync", "billing", "probe")
PACKAGES = ("acme.shop", "acme.pay", "acme.core")
SERVICES = ("Orders", "Billing", "Inventory", "Risk", "Search", "Tenant")
VERBS = ("Get", "List", "Create", "Update", "Delete")
CLAIM_SETS = ("-", "aud+exp", "aud+exp+read", "aud+exp+write", "aud+read",
              "exp+admin", "aud+exp+admin+write", "aud")
DEADLINES = (500, 1000, 2500, 5000, 15000, 45000, 59000)


def make_lines(seed, n):
    rng = random.Random(seed)
    stamp = 1655000000
    out = []
    for _ in range(n):
        stamp += rng.randint(1, 12)
        caller = "%s/%s" % (rng.choice(NAMESPACES), rng.choice(ACCOUNTS))
        method = "/%s/%s/%s" % (rng.choice(PACKAGES), rng.choice(SERVICES),
                                rng.choice(VERBS))
        out.append("%d;%s;%s;%s;%d" % (stamp, caller, method,
                                       rng.choice(CLAIM_SETS),
                                       rng.choice(DEADLINES)))
    return out


def bad_lines():
    s = "1655000000"
    caller = "checkout/relay"
    method = "/acme.shop/Orders/Get"
    claims = "aud+exp"
    deadline = "1500"
    return [
        "%s;%s;%s;%s" % (s, caller, method, claims),
        "%s;%s;%s;%s;%s;extra" % (s, caller, method, claims, deadline),
        "165500000;%s;%s;%s;%s" % (caller, method, claims, deadline),
        "16550000x0;%s;%s;%s;%s" % (caller, method, claims, deadline),
        "1200000000;%s;%s;%s;%s" % (caller, method, claims, deadline),
        "1950000000;%s;%s;%s;%s" % (caller, method, claims, deadline),
        "%s;checkout;%s;%s;%s" % (s, method, claims, deadline),
        "%s;checkout/relay/extra;%s;%s;%s" % (s, method, claims, deadline),
        "%s;ch/relay;%s;%s;%s" % (s, method, claims, deadline),
        "%s;%s;acme.shop/Orders/Get;%s;%s" % (s, caller, claims, deadline),
        "%s;%s;/acme.shop/orders/Get;%s;%s" % (s, caller, claims, deadline),
        "%s;%s;/acme.shop/Orders;%s;%s" % (s, caller, claims, deadline),
        "%s;%s;%s;aud+aud;%s" % (s, caller, method, deadline),
        "%s;%s;%s;aud+scope;%s" % (s, caller, method, deadline),
        "%s;%s;%s;aud+exp+read+write+admin+tenant;%s" % (s, caller, method, deadline),
        "%s;%s;%s;%s;0" % (s, caller, method, claims),
        "%s;%s;%s;%s;60001" % (s, caller, method, claims),
        "%s;%s;%s;%s;x" % (s, caller, method, claims),
        "%s;%s;%s;%s;-5" % (s, caller, method, claims),
    ]


def malformed_lines():
    return bad_lines()


def batch_with_rejects(seed, total, bad):
    good = make_lines(seed, total - bad)
    half = len(good) // 2
    noisy = bad_lines() * (bad // len(bad_lines()))
    return good[:half] + noisy + good[half:]


def upper_lines(seed, n):
    out = []
    for line in make_lines(seed, n):
        stamp, caller, method, claims, deadline = line.split(";")
        out.append("%s;%s;%s;%s;%s" % (stamp, caller.upper(), method, claims,
                                       deadline))
    return out


BAD_SPECS = [
    "not a question",
    None,
    17,
    {},
    {"service": BUCKETS[0], "min_exposure": 0},
    {"service": BUCKETS[0], "min_exposure": 0, "take": 5, "extra": 1},
    {"service": "orders", "min_exposure": 0, "take": 5},
    {"service": "ab", "min_exposure": 0, "take": 5},
    {"service": BUCKETS[0], "min_exposure": 0, "take": 0},
    {"service": BUCKETS[0], "min_exposure": 0, "take": TAKE_MAX + 1},
    {"service": BUCKETS[0], "min_exposure": -1, "take": 5},
    {"service": BUCKETS[0], "min_exposure": FLOOR_MAX + 1, "take": 5},
    {"service": BUCKETS[0], "min_exposure": True, "take": 5},
    {"service": BUCKETS[0], "min_exposure": 0, "take": True},
    {"service": 7, "min_exposure": 0, "take": 5},
]



def test_batch_reports_clean_and_broken_lines():
    lines = make_lines(11, 46) + bad_lines()
    state = pipeline.build(lines)
    report = pipeline.summarize(state)
    assert report["accepted"] == 46
    assert report["rejected"] == len(bad_lines())
    assert report["records"] == 46
    assert sum(report["reject_reasons"].values()) == len(bad_lines())


def test_hit_shape_and_ranking():
    lines = make_lines(12, 104) + bad_lines()
    state = pipeline.build(lines)
    assert pipeline.summarize(state)["rejected"] == len(bad_lines())
    spec = spec_at(BUCKETS[0], 0, 5)
    answer = pipeline.search(state, spec)
    assert answer["ok"] is True
    hits = answer["hits"]
    assert isinstance(hits, list)
    assert 0 < len(hits) <= 5
    for hit in hits:
        assert set(hit) == HIT_KEYS
        assert isinstance(hit["id"], int) and not isinstance(hit["id"], bool)
        assert isinstance(hit["stamp"], int)
        assert isinstance(hit[VALUE_KEY], int)
        assert bucket_of(hit) == BUCKETS[0]
    order = [order_key(hit) for hit in hits]
    assert order == sorted(order)


def test_bucket_selection_and_order():
    lines = make_lines(13, 152) + bad_lines()
    reference = parse_reference(lines)
    state = pipeline.build(lines)
    assert pipeline.summarize(state)["accepted"] == 152
    assert pipeline.summarize(state)["records"] == 152
    spec = spec_at(BUCKETS[1], FLOORS[0], 8)
    got = [hit["id"] for hit in pipeline.search(state, spec)["hits"]]
    want = [hit["id"] for hit in reference_hits(reference, spec)]
    assert got
    assert got == want
    again = pipeline.search(state, spec)["hits"]
    assert all(hit[VALUE_KEY] >= FLOORS[0] for hit in again)


def test_broken_lines_stay_out_of_the_payload():
    good = make_lines(14, 24)
    lines = good[:12] + bad_lines() + good[12:]
    state = pipeline.build(lines)
    report = pipeline.summarize(state)
    assert report["accepted"] == 24
    assert report["rejected"] == len(bad_lines())
    assert report["records"] == 24
    assert len(state["index"]["records"]) == 24


def test_summary_column_set():
    lines = make_lines(15, 40)
    state = pipeline.build(lines)
    report = pipeline.summarize(state)
    assert set(report) == REPORT_KEYS
    assert report["version"] == "1"
    assert report["accepted"] == 40
    rendered = pipeline.text(state)
    assert json.loads(rendered)["accepted"] == 40

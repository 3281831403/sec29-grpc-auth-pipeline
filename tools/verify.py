"""Independent acceptance checks for every clause of the README spec."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from rpcguard import index, pipeline  # noqa: E402
from batch import (BAD_SPECS, BUCKETS, CAPACITIES, CORPUS, BAD, QUERIES,
                   batch_with_rejects, make_lines, bad_lines, upper_lines,
                   make_specs, spec_at, reference_hits, parse_reference,
                   ids)  # noqa: E402

lines = batch_with_rejects(21, CORPUS, BAD)
reference = parse_reference(lines)
fails = []


def check(name, cond):
    print(("PASS" if cond else "FAIL"), "-", name)
    if not cond:
        fails.append(name)


# 1. 361 accepted / 19 rejected, six reason codes summing exactly to 19.
state = pipeline.build(lines)
rep = pipeline.summarize(state)
check("accepted 361", rep["accepted"] == 361)
check("rejected 19", rep["rejected"] == 19)
check("reasons sum to 19", sum(rep["reject_reasons"].values()) == 19)
check("six reason codes", set(rep["reject_reasons"]) == {
    "bad_fields", "bad_stamp", "bad_caller", "bad_method",
    "bad_claims", "bad_deadline"})
check("records 361", rep["records"] == 361)

# 2. Payload determinism: ten rebuilds identical; reserialize keeps bytes.
blobs = {index.serialize(pipeline.build(lines)["index"]) for _ in range(10)}
check("payload identical across 10 builds", len(blobs) == 1)
blob = next(iter(blobs))
check("reserialize is byte stable",
      index.serialize(index.deserialize(blob)) == blob)
check("payload <= 37455 bytes", len(blob) <= 37455)

# 3. Summary determinism across two builds, ten keys.
t1 = pipeline.text(pipeline.build(lines))
t2 = pipeline.text(pipeline.build(lines))
check("summary byte-identical twice", t1 == t2)
check("summary has ten keys", len(pipeline.summarize(state)) == 10)

# 4. Capacity 0/1/4/7: answers and inventory never change.
base = pipeline.search(pipeline.build(lines, capacity=8),
                       spec_at(BUCKETS[0], 20, 5))["hits"]
for cap in CAPACITIES:
    st = pipeline.build(lines, capacity=cap)
    ans = pipeline.search(st, spec_at(BUCKETS[0], 20, 5))["hits"]
    check("capacity %s answer invariant" % cap, ids(ans) == ids(base))
    check("capacity %s store respects cap" % cap,
          st["cache"].stats()["size"] <= max(cap, 0))

# 5. Tampered returned list must not poison the next answer.
st = pipeline.build(lines)
spec = spec_at(BUCKETS[1], 0, 5)
first = pipeline.search(st, spec)["hits"]
first.append({"id": 999999, "stamp": 0, "caller": "evil/x",
              "service": BUCKETS[1], "verb": "Get", "exposure": 80})
first[0]["caller"] = "TAMPERED"
again = pipeline.search(st, spec)["hits"]
clean = reference_hits(reference, spec)
check("tamper does not poison cached answer", ids(again) == ids(clean))
check("cache never holds caller's list",
      all(h.get("caller") != "TAMPERED" for h in again))

# 6. take 5 must be the first five rows of take 10.
h10 = pipeline.search(st, spec_at(BUCKETS[2], 0, 10))["hits"]
h5 = pipeline.search(st, spec_at(BUCKETS[2], 0, 5))["hits"]
check("take5 is first five of take10", ids(h5) == ids(h10)[:5])

# 7. All 15 bad specs refused; counters, summary, payload bytes frozen.
st = pipeline.build(lines)
before = pipeline.summarize(st)
text_before = pipeline.text(st)
blob_before = index.serialize(st["index"])
units_before = st["budget"].units
for bad in BAD_SPECS:
    ans = pipeline.search(st, bad)
    check("bad spec refused: %r" % (bad,), ans["ok"] is False and ans["hits"] == [])
after = pipeline.summarize(st)
check("counters frozen on refusal",
      before["requests"] == after["requests"]
      and before["hits"] == after["hits"]
      and before["cache_hits"] == after["cache_hits"]
      and before["cache_misses"] == after["cache_misses"])
check("summary text frozen on refusal", pipeline.text(st) == text_before)
check("payload bytes frozen on refusal",
      index.serialize(st["index"]) == blob_before)
check("budget frozen on refusal", st["budget"].units == units_before)

# 8. All 19 bad lines rejected outright on their own.
st = pipeline.build(bad_lines())
check("19 bad lines all rejected",
      pipeline.summarize(st)["rejected"] == 19
      and pipeline.summarize(st)["accepted"] == 0)

# 9. Uppercase caller batch: nothing accepted.
st = pipeline.build(upper_lines(5, 20))
check("uppercase callers fully refused",
      pipeline.summarize(st)["accepted"] == 0
      and pipeline.summarize(st)["rejected"] == 20)

# 10. Ranking exactly matches reference, every query in the bench set.
st = pipeline.build(lines)
mismatch = 0
for sp in make_specs(31, QUERIES):
    if ids(pipeline.search(st, sp)["hits"]) != ids(
            reference_hits(reference, sp)):
        mismatch += 1
check("ranking exact for all 28 queries", mismatch == 0)

# 11. Repeat the same question set: second pass identical and <=5% cost.
specs = [spec_at(BUCKETS[i % 3], (0, 20, 40, 60)[i % 4], 5) for i in range(8)]
st = pipeline.build(lines)
first_pass = [pipeline.search(st, sp)["hits"] for sp in specs]
cost1 = st["budget"].units
second_pass = [pipeline.search(st, sp)["hits"] for sp in specs]
cost2 = st["budget"].units - cost1
check("repeat answers identical",
        all(ids(a) == ids(b) for a, b in zip(first_pass, second_pass)))
check("repeat cost <= 5%% (got %s vs %s)" % (cost2, cost1),
      cost2 <= 0.05 * cost1)

print()
if fails:
    print("%d FAILURES: %s" % (len(fails), fails))
    sys.exit(1)
print("ALL ACCEPTANCE CLAUSES PASS")

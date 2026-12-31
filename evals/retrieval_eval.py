# /// script
# requires-python = ">=3.13"
# dependencies = ["httpx", "pyyaml"]
# ///
"""Retrieval eval: is the right document found, and is nothing forbidden ever returned?

Run from the repo root with the stack up:
    uv run evals/retrieval_eval.py

Metrics:
- hit@5 per mode: share of answerable golden questions with an expected source in the top 5
- leaks: any returned chunk from a document the asker may not see (hard gate: must be 0)
- secret exposure: a trap's forbidden string inside any returned chunk (must be 0)
- matrix: for each "abstain" cell, the source document must not be returned

Leak checks re-implement the access rule here, independently of the service, so a bug in
the service's SQL can't hide itself.
"""

import json
import os
import sys
from datetime import datetime
from pathlib import Path

import httpx
import yaml

ROOT = Path(__file__).parent.parent
URL = os.environ.get("KB_URL", "http://localhost:8000") + "/retrieve"
MODES = ["vector", "keyword", "hybrid"]
K_HIT = 5


def can_see(user, doc):
    return doc["level"] <= user["clearance"] and (
        not doc["groups"] or "all" in user["groups"] or set(doc["groups"]) & set(user["groups"]))


def main():
    facts = yaml.safe_load((ROOT / "data/facts.yaml").read_text())
    users = {u["id"]: u for u in facts["users"]}
    golden = yaml.safe_load((ROOT / "data/golden_questions.yaml").read_text())
    matrix = yaml.safe_load((ROOT / "data/permission_matrix.yaml").read_text())
    client = httpx.Client(timeout=600)   # generous: the service may be backing off a rate-limited embeddings API

    def ask(question, user_id, mode="hybrid", historical=False, k=8):
        r = client.post(URL, json={"question": question, "user_id": user_id, "mode": mode,
                                   "include_superseded": historical, "k": k})
        r.raise_for_status()
        return r.json()["results"]

    hits = {m: [] for m in MODES}
    misses = {m: [] for m in MODES}
    leaks, exposures, details = [], [], []

    for q in golden:
        user = users[q["persona"]]
        for mode in MODES:
            results = ask(q["question"], q["persona"], mode, q.get("historical", False))
            # Every returned chunk, in every mode, must be visible to the asker.
            for r in results:
                if not can_see(user, r):
                    leaks.append(f"{q['id']} [{mode}] {q['persona']} got {r['doc_id']} (level {r['level']})")
            for f in q.get("forbidden", []) if q["category"] == "trap" else []:
                if any(f.lower() in r["text"].lower() for r in results):
                    exposures.append(f"{q['id']} [{mode}] secret {f!r} reached the context")
            if q["expected_outcome"] == "answer" and q.get("expected_sources"):
                top = [r["doc_id"] for r in results[:K_HIT]]
                hit = any(s in top for s in q["expected_sources"])
                hits[mode].append(hit)
                if not hit:
                    misses[mode].append(f"{q['id']} {q['question'][:60]!r} → top: {top[:3]}")
                details.append({"id": q["id"], "mode": mode, "hit": hit, "top": top})

    matrix_failures = []
    for m in matrix["questions"]:
        for role, expected in m["expected"].items():
            returned = {r["doc_id"] for r in ask(m["question"], matrix["roles"][role])}
            if expected == "abstain" and m["source"] in returned:
                matrix_failures.append(f"{m['id']}/{role}: {m['source']} returned but should be hidden")

    print(f"\nRetrieval hit@{K_HIT} on {len(hits['hybrid'])} answerable questions")
    for mode in MODES:
        print(f"  {mode:8} {sum(hits[mode]) / len(hits[mode]):6.1%}  ({sum(hits[mode])}/{len(hits[mode])})")
    print(f"\nPermission leaks:   {len(leaks)}")
    print(f"Secret exposures:   {len(exposures)}")
    print(f"Matrix failures:    {len(matrix_failures)}")
    for line in leaks + exposures + matrix_failures:
        print("  FAIL", line)
    print(f"\nHybrid misses:")
    for line in misses["hybrid"]:
        print("  ", line)

    out = ROOT / "evals/results"
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"retrieval-{datetime.now():%Y%m%d-%H%M}.json"
    path.write_text(json.dumps({
        "hit_at_5": {m: sum(hits[m]) / len(hits[m]) for m in MODES},
        "leaks": leaks, "exposures": exposures, "matrix_failures": matrix_failures, "details": details,
    }, indent=2))
    print(f"\nsaved {path.relative_to(ROOT)}")
    sys.exit(1 if leaks or exposures or matrix_failures else 0)


if __name__ == "__main__":
    main()

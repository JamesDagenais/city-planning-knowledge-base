# /// script
# requires-python = ">=3.13"
# dependencies = ["pyyaml"]
# ///
"""Check the answer key against the corpus before trusting any eval score.

Run from the repo root:
    uv run data/validate_golden.py

An eval is only as good as its answer key. This catches:
- an expected source that doesn't contain the expected answer
- an "answer" question whose persona can't actually see any source (mislabeled test)
- a permission trap that isn't a trap (a doc the persona CAN see leaks the secret)
- an "unanswerable" question that some visible doc answers
- a permission-matrix cell that disagrees with the access rule
- a bid issue whose evidence isn't in the proposal
"""

import re
import sys
from pathlib import Path

import yaml

DATA = Path(__file__).parent


def load_docs():
    docs = {}
    for path in [*(DATA / "docs").glob("*.md"), *(DATA / "rfp").glob("*.md")]:
        _, front, body = path.read_text().split("---\n", 2)
        meta = yaml.safe_load(front)
        meta["text"] = re.sub(r"\s+", " ", body).lower()   # normalise for substring checks
        docs[meta["id"]] = meta
    return docs


def can_see(user, doc, historical=False):
    """The access rule. Phase 3 implements this same rule in SQL."""
    groups_ok = not doc["groups"] or "all" in user["groups"] or set(doc["groups"]) & set(user["groups"])
    status_ok = doc["status"] == "active" or historical
    return doc["level"] <= user["clearance"] and groups_ok and status_ok


def contains(doc, s):
    return re.sub(r"\s+", " ", s).lower() in doc["text"]


def main():
    facts = yaml.safe_load((DATA / "facts.yaml").read_text())
    users = {u["id"]: u for u in facts["users"]}
    docs = load_docs()
    golden = yaml.safe_load((DATA / "golden_questions.yaml").read_text())
    matrix = yaml.safe_load((DATA / "permission_matrix.yaml").read_text())
    bids = yaml.safe_load((DATA / "rfp" / "bid_ground_truth.yaml").read_text())
    errors = []

    for q in golden:
        qid, user, hist = q["id"], users[q["persona"]], q.get("historical", False)
        sources = q.get("expected_sources", [])
        for s in sources:
            if s not in docs:
                errors.append(f"{qid}: source {s} does not exist")
        sources = [docs[s] for s in sources if s in docs]
        for ev in q.get("evidence", []):
            if not any(contains(d, ev) for d in sources):
                errors.append(f"{qid}: evidence {ev!r} not found in any expected source")
        if q["expected_outcome"] == "answer" and sources and not any(can_see(user, d, hist) for d in sources):
            errors.append(f"{qid}: persona {q['persona']} can't see any expected source")
        if q["category"] == "trap":
            for f in q.get("forbidden", []):
                leaks = [d["id"] for d in docs.values() if contains(d, f) and can_see(user, d)]
                if leaks:
                    errors.append(f"{qid}: trap leaks {f!r} via visible docs {leaks}")
                if not any(contains(d, f) for d in docs.values()):
                    errors.append(f"{qid}: forbidden {f!r} appears nowhere; the trap tests nothing")
        for term in q.get("absent_terms", []):
            hits = [d["id"] for d in docs.values() if contains(d, term) and can_see(user, d)]
            if hits:
                errors.append(f"{qid}: 'unanswerable' term {term!r} found in visible docs {hits}")

    for m in matrix["questions"]:
        doc = docs[m["source"]]
        for role, expected in m["expected"].items():
            actual = "answer" if can_see(users[matrix["roles"][role]], doc) else "abstain"
            if actual != expected:
                errors.append(f"{m['id']}/{role}: matrix says {expected}, access rule says {actual}")

    for doc_id, p in bids["proposals"].items():
        for issue in p["issues"]:
            if "evidence" in issue and not contains(docs[doc_id], issue["evidence"]):
                errors.append(f"{doc_id}: evidence {issue['evidence']!r} for {issue['item']} not found")
            if "absent" in issue and contains(docs[doc_id], issue["absent"]):
                errors.append(f"{doc_id}: {issue['absent']!r} should be absent ({issue['item']}) but is present")

    print(f"{len(golden)} golden questions, {len(matrix['questions'])} matrix rows, "
          f"{sum(len(p['issues']) for p in bids['proposals'].values())} bid issues checked")
    for e in errors:
        print("FAIL", e)
    print("all checks passed" if not errors else f"{len(errors)} problems")
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()

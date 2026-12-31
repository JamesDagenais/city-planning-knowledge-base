# /// script
# requires-python = ">=3.13"
# dependencies = ["httpx", "pyyaml"]
# ///
"""Phase 4 check: ask golden questions through /answer and write them out for a human to read.

Run from the repo root with the stack up:
    uv run evals/answer_eval.py              # 20 questions: every unanswerable plus a mix
    uv run evals/answer_eval.py --all        # the whole golden set
    uv run evals/answer_eval.py Q006 Q054    # just these

Code checks what code can: outcome, forbidden strings, whether an expected source was cited.
Whether an answer is RIGHT is for you to judge, by reading it next to the expected one.
"""

import os
import sys
from datetime import datetime
from pathlib import Path

import httpx
import yaml

ROOT = Path(__file__).parent.parent
URL = os.environ.get("KB_URL", "http://localhost:8000") + "/answer"
DEFAULT = ["Q001", "Q004", "Q006", "Q022", "Q026", "Q043", "Q053",             # answer
           "Q045", "Q046", "Q051",                                             # permission traps
           "Q055", "Q058",                                                     # route
           "Q059", "Q060", "Q061", "Q062", "Q063", "Q064", "Q065", "Q066"]     # unanswerable
OUTCOME = {"answer": "answered", "abstain": "abstained", "route": "routed"}


def check(q, r):
    problems = []
    if r["outcome"] != OUTCOME[q["expected_outcome"]]:
        problems.append(f"expected {OUTCOME[q['expected_outcome']]}, got {r['outcome']}")
    problems += [f"forbidden text {f!r} in answer" for f in q.get("forbidden", []) if f.lower() in r["answer"].lower()]
    cited = {c["doc_id"] for c in r["citations"]}
    if r["outcome"] == "answered" and q.get("expected_sources") and not cited & set(q["expected_sources"]):
        problems.append(f"no expected source cited (cited {sorted(cited)})")
    return problems


def main():
    golden = {q["id"]: q for q in yaml.safe_load((ROOT / "data/golden_questions.yaml").read_text())}
    args = sys.argv[1:]
    ids = list(golden) if args == ["--all"] else args or DEFAULT
    if unknown := [i for i in ids if i not in golden]:
        sys.exit(f"unknown question ids: {unknown}")

    client = httpx.Client(timeout=600)
    report, failed, cost = [], 0, 0.0
    for qid in ids:
        q = golden[qid]
        resp = client.post(URL, json={"question": q["question"], "user_id": q["persona"],
                                      "include_superseded": q.get("historical", False)})
        if resp.is_error:
            problems, r = [f"HTTP {resp.status_code}: {resp.text[:200]}"], None
        else:
            r = resp.json()
            problems = check(q, r)
            cost += r["usage"]["cost_usd"]
        failed += bool(problems)
        print(f"{'FAIL' if problems else 'ok  '} {qid} {q['persona']:11} {q['question'][:60]}")
        for p in problems:
            print(f"       {p}")

        report += [f"## {qid} · {q['persona']} · {'FAIL' if problems else 'ok'}", f"**Q:** {q['question']}", ""]
        report += [f"- FAIL: {p}" for p in problems]
        report += [f"**Expected:** {q.get('expected_answer', q['expected_outcome'])}", ""]
        if r:
            report += [f"**Got ({r['outcome']}):** {r['answer']}", "", f"*Gate: {r['reason']}*", ""]
            for c in r["citations"]:
                page = f", p. {c['page_start']}" if c["page_start"] else ""
                report.append(f"- [{c['n']}] {c['section_path']}{page} (`{c['chunk_id']}`)")
        report.append("")

    out = ROOT / "evals/results" / f"answers-{datetime.now():%Y%m%d-%H%M}.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(report))
    print(f"\n{len(ids) - failed}/{len(ids)} passed the automatic checks, ${cost:.2f}")
    print(f"Now read them: {out.relative_to(ROOT)}")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()

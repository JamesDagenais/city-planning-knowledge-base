# /// script
# requires-python = ">=3.13"
# dependencies = ["anthropic", "pyyaml"]
# ///
"""Generate the Andilay Bay document corpus from facts.yaml + manifest.yaml.

Run from the repo root (uv reads the dependencies from the block above):
    uv run --env-file .env data/generate_docs.py                 # generate every missing doc
    uv run --env-file .env data/generate_docs.py --only guide-faq --force   # redo one doc

Design:
- The LLM writes the document BODY only. Access metadata (level, groups, status)
  goes into the front matter from the manifest, in code, so a model mistake can
  never mislabel a Confidential doc as Public.
- Sensitive fact sections are withheld from the prompt unless the manifest entry
  lists them under `uses`, so e.g. the land price can't leak into a public FAQ.
- Existing files are skipped, so re-running is safe and cheap (idempotent).
"""

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import anthropic
import yaml

DATA = Path(__file__).parent
MODEL = "claude-opus-5-5"
SENSITIVE = {"restricted", "code_enforcement_cases", "vendors", "past_performance", "seeded_issues"}
LENGTH_WORDS = {"short": "300-600", "medium": "700-1,200", "long": "1,500-2,500"}
FRONT_MATTER_KEYS = ["id", "title", "doc_type", "division", "level", "groups", "status", "effective_date", "supersedes"]
# USD per million tokens (Opus 5.5): input, output, cache write, cache read
PRICE = {"input": 4.00, "output": 20.00, "cache_write": 5.00, "cache_read": 0.20}

SYSTEM_RULES = """You write realistic municipal documents for the fictional City of Andilay Bay, \
Department of Planning & Community Development. The documents form a test corpus for a \
retrieval system, so factual consistency matters more than anything else.

Rules:
- Every number, date, name, section number, and policy ID must match the facts below exactly. \
Never invent a number that conflicts with them.
- You may invent supporting detail the facts don't cover (procedural boilerplate, commissioner \
names, street names, plausible Q&As) as long as it doesn't contradict them.
- Follow the document spec's brief precisely, including deliberate errors or odd content it asks \
for. Those are test cases. Never point out or correct a deliberate error.
- Write in the style of a real US city planning department: plain, formal, numbered sections \
where the document type has them, Markdown tables for tabular data.
- Output Markdown only: start with a single H1 title, no front matter, no commentary before or after.

<facts>
{facts}
</facts>"""


def load():
    facts = yaml.safe_load((DATA / "facts.yaml").read_text())
    manifest = yaml.safe_load((DATA / "manifest.yaml").read_text())
    docs = [manifest["defaults"] | d for d in manifest["documents"]]
    return facts, docs


def out_path(doc):
    return DATA / doc["dir"] / f"{doc['id']}.md"


def build_prompt(doc, facts):
    spec = {k: doc[k] for k in ("id", "title", "doc_type", "division", "effective_date", "brief") if k in doc}
    prompt = (
        f"Write this document. Target length: {LENGTH_WORDS[doc['length']]} words.\n\n"
        f"<spec>\n{yaml.safe_dump(spec, sort_keys=False, allow_unicode=True)}</spec>"
    )
    extra = {k: facts[k] for k in doc.get("uses", [])}
    if extra:
        prompt += f"\n\n<additional_facts>\n{yaml.safe_dump(extra, sort_keys=False, allow_unicode=True)}</additional_facts>"
    return prompt


def generate(client, system, doc, facts):
    with client.messages.stream(
        model=MODEL,
        max_tokens=16000,
        system=system,
        messages=[{"role": "user", "content": build_prompt(doc, facts)}],
    ) as stream:
        msg = stream.get_final_message()
    if msg.stop_reason != "end_turn":
        raise RuntimeError(f"stopped early: {msg.stop_reason}")
    body = "".join(b.text for b in msg.content if b.type == "text").strip()

    meta = {k: doc[k] for k in FRONT_MATTER_KEYS if k in doc}
    path = out_path(doc)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"---\n{yaml.safe_dump(meta, sort_keys=False, allow_unicode=True)}---\n\n{body}\n")
    return msg.usage


def cost(usage):
    return (
        usage.input_tokens * PRICE["input"]
        + usage.output_tokens * PRICE["output"]
        + (usage.cache_creation_input_tokens or 0) * PRICE["cache_write"]
        + (usage.cache_read_input_tokens or 0) * PRICE["cache_read"]
    ) / 1_000_000


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--only", nargs="*", help="doc ids to generate (default: all)")
    parser.add_argument("--force", action="store_true", help="overwrite existing files")
    parser.add_argument("--workers", type=int, default=6)
    args = parser.parse_args()

    facts, docs = load()
    if args.only:
        docs = [d for d in docs if d["id"] in args.only]
    todo = [d for d in docs if args.force or not out_path(d).exists()]
    print(f"{len(todo)} to generate, {len(docs) - len(todo)} already exist")

    public_facts = {k: v for k, v in facts.items() if k not in SENSITIVE}
    # The facts block is identical for every call, so cache it: later calls read it at ~5% of the price.
    system = [{
        "type": "text",
        "text": SYSTEM_RULES.format(facts=yaml.safe_dump(public_facts, sort_keys=False, allow_unicode=True)),
        "cache_control": {"type": "ephemeral"},
    }]

    client = anthropic.Anthropic()
    total, failed = 0.0, []
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = {pool.submit(generate, client, system, d, facts): d["id"] for d in todo}
        for future in as_completed(futures):
            doc_id = futures[future]
            try:
                usage = future.result()
                total += cost(usage)
                print(f"ok    {doc_id}  ({usage.output_tokens} out tokens, ${cost(usage):.3f})")
            except Exception as e:
                failed.append(doc_id)
                print(f"FAIL  {doc_id}: {e}")

    print(f"\ndone: {len(todo) - len(failed)} written, {len(failed)} failed, ~${total:.2f}")
    if failed:
        print("retry with: --only " + " ".join(failed))


if __name__ == "__main__":
    main()

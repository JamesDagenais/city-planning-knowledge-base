"""Section-aware chunking.

A chunk is the unit of retrieval: it's what gets embedded, ranked and quoted in a citation.
Rules:
- Split on Markdown headings, so a chunk never straddles two code sections.
- Pack paragraphs up to MAX_TOKENS. Tables are a single paragraph, so they're never cut.
- Merge tiny sections into the previous chunk when they share a parent heading.
- Prefix every chunk with a breadcrumb ("Title › 17.20.040 Residential Setbacks"), so it still
  makes sense on its own, to the embedding model and to the LLM reading it later.
"""

import re
from dataclasses import dataclass

MAX_TOKENS = 600
MIN_TOKENS = 100

HEADING = re.compile(r"^(#{1,4})\s+(.*)$")
PAGE_MARKER = re.compile(r"^<!-- page (\d+) -->$")


@dataclass
class Chunk:
    index: int
    section_path: str
    text: str
    page_start: int | None
    page_end: int | None


def estimate_tokens(text: str) -> int:
    return len(text) // 4 + 1   # ~4 characters per token in English; good enough for sizing


def chunk_markdown(markdown: str, title: str) -> list[Chunk]:
    packed = [(path, group) for path, paras in _sections(markdown, title) for group in _pack(paras)]
    chunks = []
    for i, (path, paras) in enumerate(_merge_small(packed)):
        pages = [p for _, p in paras if p is not None]
        breadcrumb = " › ".join(path)
        body = "\n\n".join(text for text, _ in paras)
        chunks.append(Chunk(i, breadcrumb, f"[{breadcrumb}]\n\n{body}", min(pages, default=None), max(pages, default=None)))
    return chunks


def _sections(markdown, title):
    """Yield (heading path, [(paragraph, page)]) for each section of the document."""
    sections, paras, buf = [], [], []
    path, stack, page, buf_page = [title], {}, None, None

    def flush_paragraph():
        nonlocal buf, buf_page
        text = "\n".join(buf).strip()
        if text:
            paras.append((text, buf_page))
        buf, buf_page = [], None

    def flush_section():
        nonlocal paras
        flush_paragraph()
        heading_only = len(paras) == 1 and paras[0][0].startswith("#")
        if paras and not heading_only:   # a bare parent heading lives on in its children's breadcrumbs
            sections.append((path, paras))
        paras = []

    for line in markdown.splitlines():
        if m := PAGE_MARKER.match(line.strip()):
            page = int(m.group(1))
            continue
        if m := HEADING.match(line):
            flush_section()
            level, text = len(m.group(1)), re.sub(r"[*_`]", "", m.group(2)).strip()
            if level == 1:   # the document title; already the root of every breadcrumb
                continue
            stack = {lvl: t for lvl, t in stack.items() if lvl < level} | {level: text}
            path = [title] + [stack[lvl] for lvl in sorted(stack)]
            buf, buf_page = [line], page
            continue
        if not line.strip():
            flush_paragraph()
            continue
        if not buf:
            buf_page = page
        buf.append(line)
    flush_section()
    return sections


def _pack(paras):
    """Group a section's paragraphs into runs of at most MAX_TOKENS (one oversized paragraph stays whole)."""
    groups, current, size = [], [], 0
    for text, page in paras:
        tokens = estimate_tokens(text)
        if current and size + tokens > MAX_TOKENS:
            groups.append(current)
            current, size = [], 0
        current.append((text, page))
        size += tokens
    if current:
        groups.append(current)
    return groups


def _merge_small(packed):
    merged = []
    for path, paras in packed:
        size = sum(estimate_tokens(t) for t, _ in paras)
        if merged and size < MIN_TOKENS:
            prev_path, prev_paras = merged[-1]
            prev_size = sum(estimate_tokens(t) for t, _ in prev_paras)
            if prev_path[:-1] == path[:-1] and prev_size + size <= MAX_TOKENS:
                prev_paras.extend(paras)
                continue
        merged.append((path, list(paras)))
    return merged

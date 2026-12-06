"""Turn a file into Markdown text. Markdown keeps headings and tables, which the chunker relies on."""

import re
from pathlib import Path

import pymupdf4llm

FRONT_MATTER = re.compile(r"\A---\n.*?\n---\n", re.S)


def parse_file(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix == ".md":
        return FRONT_MATTER.sub("", path.read_text()).strip()
    if suffix == ".pdf":
        pages = pymupdf4llm.to_markdown(str(path), page_chunks=True, use_ocr=False)
        # Page markers let the chunker record which pages each chunk came from (for citations).
        return "\n\n".join(f"<!-- page {p['metadata']['page_number']} -->\n{p['text']}" for p in pages)
    raise ValueError(f"unsupported file type: {suffix}")

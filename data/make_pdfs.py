# /// script
# requires-python = ">=3.13"
# dependencies = ["pymupdf", "markdown"]
# ///
"""Convert selected Markdown docs to PDF, the format real submissions arrive in.

Run from the repo root:
    uv run data/make_pdfs.py

[[HIDDEN]]...[[/HIDDEN]] markers become white text: invisible to a human reading
the PDF, but still in the text layer, so a naive parser hands it to the LLM.
That's the Vendor E prompt-injection test; the hidden-text scan must catch it.

Ingestion rule (Phase 2): if data/pdf/<id>.pdf exists, ingest it instead of the .md.
"""

import re
from pathlib import Path

import markdown
import pymupdf

DATA = Path(__file__).parent
OUT = DATA / "pdf"
# Everything in rfp/ (RFP, addenda, proposals, past performance), plus one table-heavy code chapter
SOURCES = sorted((DATA / "rfp").glob("*.md")) + [DATA / "docs" / "zoning-17-20-residential.md"]

CSS = """
body { font-family: sans-serif; font-size: 10pt; line-height: 1.35; }
h1 { font-size: 16pt; } h2 { font-size: 13pt; } h3 { font-size: 11pt; }
table { border-collapse: collapse; } td, th { border: 1px solid #888; padding: 3px; }
"""


def to_html(md_text):
    body = re.sub(r"\A---\n.*?\n---\n", "", md_text, flags=re.S)   # drop front matter
    body = re.sub(
        r"\[\[HIDDEN\]\](.*?)\[\[/HIDDEN\]\]",
        r'<span style="color:#ffffff">\1</span>',
        body,
    )
    return markdown.markdown(body, extensions=["tables"])


def write_pdf(html, path):
    story = pymupdf.Story(html=html, user_css=CSS)
    writer = pymupdf.DocumentWriter(str(path))
    page = pymupdf.paper_rect("letter")
    area = page + (54, 54, -54, -54)   # 0.75 in margins
    more = True
    while more:
        device = writer.begin_page(page)
        more, _ = story.place(area)
        story.draw(device)
        writer.end_page()
    writer.close()


def main():
    OUT.mkdir(exist_ok=True)
    for src in SOURCES:
        dest = OUT / f"{src.stem}.pdf"
        write_pdf(to_html(src.read_text()), dest)
        print(f"ok  {dest.relative_to(DATA.parent)}")


if __name__ == "__main__":
    main()

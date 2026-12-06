"""Ingest one document: chunk → embed → store, idempotently.

- Same text as last time (sha256 match): metadata is refreshed, nothing is re-embedded.
  That's how a reclassification (e.g. proposals going public after award) is cheap and instant.
- Changed text: the document's old chunks are replaced in one transaction, so a search never
  sees a half-updated document.
"""

import hashlib
from datetime import date
from typing import Literal

from pgvector import Vector
from pydantic import BaseModel, Field

from chunk import chunk_markdown


class DocMeta(BaseModel):
    id: str
    title: str
    doc_type: str
    division: str | None = None
    level: int = Field(ge=0, le=3)
    groups: list[str] = []
    status: Literal["active", "superseded"] = "active"
    effective_date: date | None = None
    supersedes: str | None = None
    uploaded_by: str | None = None
    approved_by: str | None = None


UPSERT_DOCUMENT = """
INSERT INTO documents (doc_id, title, doc_type, division, level, groups, status, effective_date,
                       supersedes, source_uri, sha256, uploaded_by, approved_by)
VALUES (%(id)s, %(title)s, %(doc_type)s, %(division)s, %(level)s, %(groups)s, %(status)s, %(effective_date)s,
        %(supersedes)s, %(source_uri)s, %(sha256)s, %(uploaded_by)s, %(approved_by)s)
ON CONFLICT (doc_id) DO UPDATE SET
    title = EXCLUDED.title, doc_type = EXCLUDED.doc_type, division = EXCLUDED.division,
    level = EXCLUDED.level, groups = EXCLUDED.groups, status = EXCLUDED.status,
    effective_date = EXCLUDED.effective_date, supersedes = EXCLUDED.supersedes,
    source_uri = EXCLUDED.source_uri, sha256 = EXCLUDED.sha256,
    uploaded_by = EXCLUDED.uploaded_by, approved_by = EXCLUDED.approved_by, ingested_at = now()
"""

INSERT_CHUNK = """
INSERT INTO chunks (chunk_id, doc_id, chunk_index, section_path, page_start, page_end, text, embedding)
VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
"""


def ingest_document(conn, embedder, meta: DocMeta, text: str, source_uri: str) -> tuple[str, int]:
    """Returns (outcome, chunk count). outcome: new | updated | unchanged."""
    sha = hashlib.sha256(text.encode()).hexdigest()
    params = meta.model_dump() | {"source_uri": source_uri, "sha256": sha}
    row = conn.execute("SELECT sha256 FROM documents WHERE doc_id = %s", (meta.id,)).fetchone()

    if row and row[0] == sha:
        conn.execute(UPSERT_DOCUMENT, params)
        return "unchanged", 0

    chunks = chunk_markdown(text, meta.title)
    # Embed BEFORE opening the transaction: a slow network call shouldn't hold database locks.
    vectors = embedder.embed([c.text for c in chunks], input_type="document")

    with conn.transaction():
        conn.execute(UPSERT_DOCUMENT, params)
        conn.execute("DELETE FROM chunks WHERE doc_id = %s", (meta.id,))
        with conn.cursor() as cur:
            cur.executemany(INSERT_CHUNK, [
                (f"{meta.id}#{c.index}", meta.id, c.index, c.section_path, c.page_start, c.page_end, c.text, Vector(v))
                for c, v in zip(chunks, vectors)
            ])
        if meta.supersedes:
            conn.execute("UPDATE documents SET status = 'superseded' WHERE doc_id = %s", (meta.supersedes,))
    return ("updated" if row else "new"), len(chunks)

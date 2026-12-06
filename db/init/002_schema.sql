-- Core RAG tables. Runs once, on first start with an empty pgdata volume.
--
-- Permissions live ONLY on documents. Chunks carry no access columns: every
-- search joins chunks to documents, so reclassifying a document (e.g. proposals
-- becoming public after award) takes effect instantly for all its chunks.

CREATE TABLE documents (
    doc_id          text PRIMARY KEY,                 -- stable id from the manifest, e.g. zoning-17-34-adu
    title           text NOT NULL,
    doc_type        text NOT NULL,
    division        text,
    level           smallint NOT NULL CHECK (level BETWEEN 0 AND 3),   -- 0 Public .. 3 Restricted
    groups          text[] NOT NULL DEFAULT '{}',     -- empty = no group restriction
    status          text NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'superseded')),
    effective_date  date,
    supersedes      text,                             -- doc_id of the version this one replaces
    source_uri      text,                             -- where the original file came from
    sha256          text NOT NULL,                    -- hash of the parsed text: unchanged hash = skip re-ingest
    uploaded_by     text,
    approved_by     text,
    ingested_at     timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE chunks (
    chunk_id        text PRIMARY KEY,                 -- "<doc_id>#<index>": stable and readable in citations
    doc_id          text NOT NULL REFERENCES documents ON DELETE CASCADE,
    chunk_index     int NOT NULL,
    section_path    text NOT NULL,                    -- breadcrumb, e.g. "Chapter 17.20 › 17.20.040 Residential Setbacks"
    page_start      int,                              -- PDFs only
    page_end        int,
    text            text NOT NULL,                    -- breadcrumb header + section text: exactly what was embedded
    embedding       vector(1024) NOT NULL,            -- voyage-4; changing models means re-embedding
    tsv             tsvector GENERATED ALWAYS AS (to_tsvector('english', text)) STORED,   -- keyword search (Phase 3)
    UNIQUE (doc_id, chunk_index)
);

CREATE INDEX chunks_tsv_idx ON chunks USING gin (tsv);
CREATE INDEX chunks_doc_idx ON chunks (doc_id);
-- No vector index: a few thousand chunks are compared exhaustively in milliseconds.
-- At millions of rows you'd add HNSW: CREATE INDEX ON chunks USING hnsw (embedding vector_cosine_ops);

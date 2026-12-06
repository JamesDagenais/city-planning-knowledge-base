"""Admin commands for the knowledge base. Run them inside the container:

    docker compose exec kb-service python cli.py ingest /data              # load the whole corpus
    docker compose exec kb-service python cli.py ingest /data --only 'zoning-*'
    docker compose exec kb-service python cli.py stats
    docker compose exec kb-service python cli.py sample 10                 # read random chunks
    docker compose exec kb-service python cli.py search "how far from the property line"

`search` here is raw vector search with NO permission filter: an admin debugging tool.
The real, permission-aware search is /retrieve (Phase 3).
"""

import argparse
from fnmatch import fnmatch
from pathlib import Path

import yaml
from pgvector import Vector

from db import connect
from embed import VoyageEmbedder
from ingest import DocMeta, ingest_document
from parse import parse_file


def cmd_ingest(args):
    root = Path(args.root)
    embedder = VoyageEmbedder()
    counts = {}
    with connect() as conn:
        for md in sorted([*root.glob("docs/*.md"), *root.glob("rfp/*.md")]):
            meta = DocMeta(**yaml.safe_load(md.read_text().split("---\n", 2)[1]))
            if args.only and not fnmatch(meta.id, args.only):
                continue
            pdf = root / "pdf" / f"{meta.id}.pdf"
            source = pdf if pdf.exists() else md   # real submissions arrive as PDFs, so prefer those
            outcome, n = ingest_document(conn, embedder, meta, parse_file(source), str(source))
            counts[outcome] = counts.get(outcome, 0) + 1
            print(f"{outcome:9} {meta.id:40} {n:3} chunks  ({source.suffix})")
    print(f"\n{counts}  embedding tokens: {embedder.tokens_used:,}")


def cmd_stats(args):
    with connect() as conn:
        docs, superseded = conn.execute(
            "SELECT count(*), count(*) FILTER (WHERE status = 'superseded') FROM documents").fetchone()
        chunks, avg_len, max_len = conn.execute(
            "SELECT count(*), avg(length(text))::int, max(length(text)) FROM chunks").fetchone()
        print(f"documents: {docs} ({superseded} superseded)")
        print(f"chunks:    {chunks}  avg ~{avg_len // 4} tokens, max ~{max_len // 4} tokens")
        for level, n in conn.execute("SELECT level, count(*) FROM documents GROUP BY level ORDER BY level"):
            print(f"  level {level}: {n} docs")


def cmd_sample(args):
    with connect() as conn:
        rows = conn.execute("SELECT chunk_id, text FROM chunks ORDER BY random() LIMIT %s", (args.n,)).fetchall()
    for chunk_id, text in rows:
        print(f"\n{'=' * 80}\n{chunk_id}\n{'-' * 80}\n{text}")


def cmd_search(args):
    embedder = VoyageEmbedder()
    query = Vector(embedder.embed([args.query], input_type="query")[0])
    with connect() as conn:
        rows = conn.execute("""
            SELECT chunk_id, section_path, 1 - (embedding <=> %s) AS similarity   -- <=> is cosine distance
            FROM chunks
            ORDER BY embedding <=> %s
            LIMIT %s""", (query, query, args.k)).fetchall()
    for chunk_id, path, similarity in rows:
        print(f"{similarity:.3f}  {chunk_id:45} {path}")


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(required=True)
    p = sub.add_parser("ingest"); p.add_argument("root"); p.add_argument("--only", help="doc id glob, e.g. 'zoning-*'"); p.set_defaults(fn=cmd_ingest)
    p = sub.add_parser("stats"); p.set_defaults(fn=cmd_stats)
    p = sub.add_parser("sample"); p.add_argument("n", type=int, nargs="?", default=10); p.set_defaults(fn=cmd_sample)
    p = sub.add_parser("search"); p.add_argument("query"); p.add_argument("-k", type=int, default=8); p.set_defaults(fn=cmd_search)
    args = parser.parse_args()
    args.fn(args)


if __name__ == "__main__":
    main()

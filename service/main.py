import os
import tempfile
from pathlib import Path
from typing import Annotated
from fastapi import FastAPI, Form, HTTPException, UploadFile
from fastapi.responses import JSONResponse
from pydantic import ValidationError
import psycopg

from db import connect
from embed import VoyageEmbedder
from ingest import DocMeta, ingest_document
from parse import parse_file

app = FastAPI()

@app.get("/health")
def health():
	url = os.environ.get("DATABASE_URL")
	if url is None:
		print("health: db error: DATABASE_URL not set")
		return JSONResponse(status_code=503, content={"status": "error", "db": "not configured"})
	try:
		with psycopg.connect(url, connect_timeout=3) as conn:
			conn.execute("SELECT 1")
		return {"status": "ok", "db": "ok"}
	except psycopg.OperationalError as e:
		print(f"health: db error: {e}")
		return JSONResponse(status_code=503, content={"status": "error", "db": "unreachable"})


@app.post("/ingest")
def ingest(file: UploadFile, metadata: Annotated[str, Form()]):
	"""Index one document. n8n (WF1) calls this after a document is approved.

	multipart/form-data: `file` (.md or .pdf) + `metadata` (JSON matching DocMeta:
	id, title, doc_type, level, groups, ...).
	"""
	try:
		meta = DocMeta.model_validate_json(metadata)
	except ValidationError as e:
		raise HTTPException(status_code=422, detail=e.errors(include_url=False, include_context=False))
	suffix = Path(file.filename or "").suffix.lower()
	if suffix not in (".md", ".pdf"):
		raise HTTPException(status_code=415, detail=f"unsupported file type {suffix!r}; send .md or .pdf")
	with tempfile.NamedTemporaryFile(suffix=suffix) as tmp:
		tmp.write(file.file.read())
		tmp.flush()
		text = parse_file(Path(tmp.name))
	with connect() as conn:
		outcome, n = ingest_document(conn, VoyageEmbedder(), meta, text, source_uri=file.filename)
	return {"doc_id": meta.id, "outcome": outcome, "chunks": n}

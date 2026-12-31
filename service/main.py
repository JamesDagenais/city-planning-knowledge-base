import os
import tempfile
from pathlib import Path
from typing import Annotated, Literal
from fastapi import FastAPI, Form, HTTPException, UploadFile
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, ValidationError
import psycopg

from db import connect, connect_app
from embed import VoyageEmbedder
from ingest import DocMeta, ingest_document
from parse import parse_file
from retrieve import UnknownUser, retrieve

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


class RetrieveRequest(BaseModel):
	question: str = Field(min_length=1, max_length=2000)
	user_id: str
	k: int = Field(default=8, ge=1, le=20)
	mode: Literal["hybrid", "vector", "keyword"] = "hybrid"
	include_superseded: bool = False   # only for explicitly historical questions


@app.post("/retrieve")
def retrieve_endpoint(req: RetrieveRequest):
	"""Return the chunks this user may see that best match the question, with citation metadata.

	Connects as kb_app, so Row-Level Security applies on top of the SQL filter.
	"""
	with connect_app() as conn:
		try:
			results = retrieve(conn, **req.model_dump())
		except UnknownUser:
			raise HTTPException(status_code=404, detail=f"unknown user {req.user_id!r}")
	return {"question": req.question, "user_id": req.user_id, "mode": req.mode, "results": results}

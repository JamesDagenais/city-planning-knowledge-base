import os
import tempfile
from pathlib import Path
from typing import Annotated, Literal
from fastapi import FastAPI, Form, HTTPException, UploadFile
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, ValidationError
import anthropic
import psycopg

from answer import answer_question
from db import connect, connect_app
from embed import VoyageEmbedder
from ingest import DocMeta, ingest_document
from llm import LLMError, Usage
from parse import parse_file
from retrieve import UnknownUser, audience_for, fetch_chunks, retrieve
from verify import check_citations, check_grounding

app = FastAPI()


@app.exception_handler(LLMError)
@app.exception_handler(anthropic.APIError)
def llm_failed(request, exc):
	"""Fail closed: no model output means an error for n8n to handle, never a guess."""
	print(f"{request.url.path}: llm error: {type(exc).__name__}: {exc}")
	return JSONResponse(status_code=502, content={"detail": "language model unavailable"})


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


class AnswerRequest(BaseModel):
	question: str = Field(min_length=1, max_length=2000)
	user_id: str
	k: int = Field(default=8, ge=1, le=20)
	include_superseded: bool = False


@app.post("/answer")
def answer_endpoint(req: AnswerRequest):
	"""Answer from the documents this user may see, with citations, or abstain / route."""
	with connect_app() as conn:
		try:
			audience = audience_for(conn, req.user_id)
			chunks = retrieve(conn, **req.model_dump())
		except UnknownUser:
			raise HTTPException(status_code=404, detail=f"unknown user {req.user_id!r}")
	# The connection is closed by now: model calls take seconds and shouldn't hold one open.
	return {"question": req.question, "user_id": req.user_id, **answer_question(req.question, chunks, audience)}


class VerifyRequest(BaseModel):
	answer: str = Field(min_length=1, max_length=20000)
	user_id: str
	cited_ids: list[str] = Field(max_length=20)
	retrieved_ids: list[str] = Field(max_length=20)
	grounding: bool = False   # also run the LLM check (costs one more model call)


@app.post("/verify")
def verify_endpoint(req: VerifyRequest):
	"""Independent second check on an answer: citations always, groundedness on request."""
	usage = Usage()
	problems = check_citations(req.cited_ids, req.retrieved_ids)
	if not problems:
		cited = sorted(set(req.cited_ids))
		with connect_app() as conn:
			try:
				chunks = fetch_chunks(conn, cited, req.user_id)
			except UnknownUser:
				raise HTTPException(status_code=404, detail=f"unknown user {req.user_id!r}")
		# Same message for "doesn't exist" and "not yours", so ids can't be probed.
		found = {c["chunk_id"] for c in chunks}
		problems = [f"source not available: {c}" for c in cited if c not in found]
		if not problems and req.grounding:
			problems = check_grounding(req.answer, chunks, usage)
	return {"ok": not problems, "problems": problems, "grounding_checked": usage.input_tokens > 0, "usage": usage}

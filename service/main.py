import os
from fastapi import FastAPI
from fastapi.responses import JSONResponse
import psycopg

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

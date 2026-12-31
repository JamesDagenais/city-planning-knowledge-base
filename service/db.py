import os

import psycopg
from pgvector.psycopg import register_vector


def connect(url_env: str = "DATABASE_URL"):
    """Open a connection that can send and receive pgvector values.

    DATABASE_URL      - kb, the owner: ingestion and admin tools. Bypasses Row-Level Security.
    APP_DATABASE_URL  - kb_app, read-only: everything that answers questions. RLS applies.

    autocommit: each statement commits on its own, and `with conn.transaction():`
    groups statements that must succeed or fail together.
    """
    conn = psycopg.connect(os.environ[url_env], connect_timeout=3, autocommit=True)
    register_vector(conn)
    return conn


def connect_app():
    return connect("APP_DATABASE_URL")

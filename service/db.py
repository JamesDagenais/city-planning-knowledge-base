import os

import psycopg
from pgvector.psycopg import register_vector


def connect():
    """Open a connection that can send and receive pgvector values.

    autocommit: each statement commits on its own, and `with conn.transaction():`
    groups statements that must succeed or fail together.
    """
    conn = psycopg.connect(os.environ["DATABASE_URL"], connect_timeout=3, autocommit=True)
    register_vector(conn)
    return conn

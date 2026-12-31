"""Permission-aware hybrid retrieval.

One SQL query does it all:
  allowed  - chunks whose document this user may see (active versions only, unless historical)
  vec      - top 40 of those by meaning (cosine distance between embeddings)
  kw       - top 40 of those by exact words and identifiers (Postgres full-text search)
  fused    - Reciprocal Rank Fusion: each chunk scores 1/(60 + rank) in each list, summed

Permissions are applied BEFORE ranking, inside the database. The model can never be shown
a chunk the user isn't allowed to see, so no prompt can trick it into revealing one.
"""

import re
from functools import lru_cache

from pgvector import Vector
from psycopg.rows import dict_row

from embed import VoyageEmbedder

POOL = 40   # candidates taken from each search before fusing
RRF_K = 60  # standard RRF constant: dampens the gap between rank 1 and rank 2

# Exact identifiers that embeddings blur: R-1, MU-D, 17.34.030, RZ-2026-03, DT-1.4, 2026-07, 2026-014
IDENTIFIER = re.compile(r"\b[A-Z]{1,4}-\d+(?:[.-]\d+)*\b|\b[A-Z]{1,2}-[A-Z]\b|\b\d{2}\.\d{2}(?:\.\d{3})?\b|\b\d{4}-\d{2,3}\b")
WEBSEARCH_OPERATORS = {"or", "and"}

HYBRID_SQL = """
WITH allowed AS (
    SELECT c.chunk_id, c.embedding, c.tsv
    FROM chunks c JOIN documents d USING (doc_id)
    WHERE (NOT %(app_filter)s OR (
              d.level <= %(clearance)s
              AND (d.groups = '{}' OR d.groups && %(groups)s::text[] OR 'all' = ANY (%(groups)s::text[]))))
      AND (d.status = 'active' OR %(include_superseded)s)
),
vec AS (
    SELECT chunk_id, ROW_NUMBER() OVER (ORDER BY embedding <=> %(qvec)s) AS r
    FROM allowed
    ORDER BY embedding <=> %(qvec)s
    LIMIT %(pool)s
),
kw AS (
    SELECT chunk_id, ROW_NUMBER() OVER (ORDER BY ts_rank_cd(tsv, q) DESC) AS r
    FROM allowed, websearch_to_tsquery('english', %(qtext)s) q
    WHERE tsv @@ q
    ORDER BY ts_rank_cd(tsv, q) DESC
    LIMIT %(pool)s
),
fused AS (
    SELECT chunk_id,
           SUM(1.0 / (%(rrf_k)s + r))::float8 AS rrf,
           MIN(r) FILTER (WHERE src = 'vec') AS vec_rank,
           MIN(r) FILTER (WHERE src = 'kw')  AS kw_rank
    FROM (SELECT chunk_id, r, 'vec' AS src FROM vec WHERE %(use_vec)s
          UNION ALL
          SELECT chunk_id, r, 'kw' FROM kw WHERE %(use_kw)s) ranked
    GROUP BY chunk_id
)
SELECT f.chunk_id, c.doc_id, d.title, d.doc_type, d.level, d.groups, d.status, d.effective_date,
       d.source_uri, c.section_path, c.page_start, c.page_end, c.text,
       round(f.rrf::numeric, 5)::float8 AS rrf, f.vec_rank, f.kw_rank
FROM fused f
JOIN chunks c USING (chunk_id)
JOIN documents d USING (doc_id)
ORDER BY f.rrf DESC
LIMIT %(k)s
"""


class UnknownUser(Exception):
    pass


def keyword_query(question: str) -> str:
    """'Is R-1 height 30?' -> '"R-1" OR is OR r OR 1 OR height OR 30' (websearch syntax).
    Identifiers are quoted so they match as phrases; stopwords are dropped by Postgres."""
    identifiers = [f'"{i}"' for i in IDENTIFIER.findall(question)]
    words = [w for w in re.findall(r"[a-z0-9]+", question.lower()) if w not in WEBSEARCH_OPERATORS]
    return " OR ".join(identifiers + words)


@lru_cache(maxsize=1024)
def embed_query(question: str) -> Vector:
    # Cached: the eval asks the same question in several modes; no need to pay for it twice.
    return Vector(VoyageEmbedder().embed([question], input_type="query")[0])


def act_as(conn, user_id: str) -> tuple[int, list[str]]:
    """Tell Row-Level Security who is asking. Call inside a transaction."""
    user = conn.execute("SELECT clearance, groups FROM users WHERE user_id = %s", (user_id,)).fetchone()
    if user is None:
        raise UnknownUser(user_id)
    clearance, groups = user
    # Transaction-local (third arg true): the next request on this connection starts clean.
    conn.execute("SELECT set_config('app.clearance', %s, true), set_config('app.groups', %s, true)",
                 (str(clearance), ",".join(groups)))
    return clearance, groups


def fetch_chunks(conn, chunk_ids: list[str], user_id: str) -> list[dict]:
    """Load chunks by id, as this user: RLS silently drops any they may not see."""
    with conn.transaction():
        act_as(conn, user_id)
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute("SELECT chunk_id, text FROM chunks WHERE chunk_id = ANY (%s)", (chunk_ids,))
            return cur.fetchall()


def audience_for(conn, user_id: str) -> str:
    row = conn.execute("SELECT clearance FROM users WHERE user_id = %s", (user_id,)).fetchone()
    if row is None:
        raise UnknownUser(user_id)
    return "staff" if row[0] > 0 else "public"


def retrieve(conn, question: str, user_id: str, k: int = 8, mode: str = "hybrid",
             include_superseded: bool = False, app_filter: bool = True) -> list[dict]:
    """mode: hybrid | vector | keyword. app_filter=False exists only to prove RLS works on its own."""
    qvec = embed_query(question)   # network call first, outside the transaction

    with conn.transaction():
        clearance, groups = act_as(conn, user_id)
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute(HYBRID_SQL, {
                "clearance": clearance, "groups": groups, "app_filter": app_filter,
                "include_superseded": include_superseded, "qvec": qvec, "qtext": keyword_query(question),
                "use_vec": mode in ("hybrid", "vector"), "use_kw": mode in ("hybrid", "keyword"),
                "pool": POOL, "rrf_k": RRF_K, "k": k,
            })
            return cur.fetchall()

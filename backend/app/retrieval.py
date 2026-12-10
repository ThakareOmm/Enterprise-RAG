from .embeddings import pg_vector
from .permissions import AUTHORIZED

SEARCH = AUTHORIZED + """, candidates AS MATERIALIZED (
    SELECT c.id, c.document_id, c.page, c.content, c.embedding, a.title, a.source, a.version
    FROM authorized a JOIN document_chunks c ON c.document_id = a.id
), ranked AS (
    SELECT id, document_id, page, content, title, source, version,
           embedding <=> %(embedding)s::vector AS distance
    FROM candidates
)
SELECT id, document_id, page, content, title, source, version, 1 - distance AS similarity
FROM ranked
WHERE distance <= 1 - %(minimum)s
ORDER BY distance, id
LIMIT %(top_k)s
"""

KEYWORD_SEARCH = AUTHORIZED + """, candidates AS MATERIALIZED (
    SELECT c.id, c.document_id, c.page, c.content, a.title, a.source, a.version,
           to_tsvector('simple', c.content) AS terms
    FROM authorized a JOIN document_chunks c ON c.document_id = a.id
), keyword AS (
    SELECT plainto_tsquery('simple', %(keyword)s) AS query
)
SELECT id, document_id, page, content, title, source, version, ts_rank(terms, query) AS similarity
FROM candidates CROSS JOIN keyword
WHERE terms @@ query
ORDER BY similarity DESC, id
LIMIT %(top_k)s
"""


def search(conn, scope, embedding, minimum, top_k=5):
    if not any(embedding):
        return []
    return conn.execute(
        SEARCH, scope | {"embedding": pg_vector(embedding), "minimum": minimum, "top_k": top_k},
    ).fetchall()


def search_keyword(conn, scope, keyword, top_k=5):
    return conn.execute(KEYWORD_SEARCH, scope | {"keyword": keyword, "top_k": top_k}).fetchall()

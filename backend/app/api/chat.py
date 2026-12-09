from time import perf_counter

from fastapi import APIRouter, Depends, HTTPException, Request
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field

from ..db import audit
from ..dependencies import actor, database, identity, scope
from ..embeddings import embed
from ..permissions import AUTHORIZED
from ..rag import answer
from ..retrieval import search

router = APIRouter(prefix="/chat", tags=["Chat"])


class Question(BaseModel):
    question: str = Field(min_length=1, max_length=2000)


@router.post("")
def chat(body: Question, request: Request, user_id=Depends(identity), conn=Depends(database, scope="function")):
    question = body.question.strip()
    if not question or chr(0) in question:
        raise HTTPException(422, "Enter a valid question.")
    started = perf_counter()
    settings = request.app.state.settings
    actor(conn, user_id)
    conn.commit()
    vector = embed(settings.embedding_mode, [question])[0]
    actor(conn, user_id)
    rows = search(conn, scope(request, conn, user_id), vector, settings.min_similarity)
    result, outcome = answer(settings, question, rows, request.app.state.http)
    drive_ids = list({row["document_id"] for row in rows if row["source"] == "drive"})
    if drive_ids:
        current = conn.execute(
            AUTHORIZED + "SELECT count(*) AS count FROM authorized WHERE id = ANY(%(drive_ids)s)",
            scope(request, conn, user_id) | {"drive_ids": drive_ids},
        ).fetchone()
        if current["count"] != len(drive_ids):
            rows = []
            result, outcome = answer(settings, question, rows, request.app.state.http)
    context_ids = list(dict.fromkeys(row["document_id"] for row in rows))
    history = conn.execute(
        """INSERT INTO chat_history (user_id, question, response, context_chunk_ids)
           VALUES (%s, %s, %s, %s) RETURNING id, created_at""",
        (user_id, question, Jsonb(result), [row["id"] for row in rows]),
    ).fetchone()
    audit(
        conn, "chat.completed", user_id, outcome=outcome, source_count=len(context_ids),
        elapsed_ms=round((perf_counter() - started) * 1000),
    )
    return history | result | {"question": question}


@router.get("/history")
def history(request: Request, user_id=Depends(identity), conn=Depends(database, scope="function")):
    actor(conn, user_id)
    history = conn.execute(
        AUTHORIZED + """
        SELECT h.id, h.question, h.response, h.created_at
        FROM chat_history h
        WHERE h.user_id = %(user_id)s AND NOT EXISTS (
            SELECT 1 FROM unnest(h.context_chunk_ids) AS context(id)
            WHERE NOT EXISTS (
                SELECT 1 FROM document_chunks c JOIN authorized a ON a.id = c.document_id WHERE c.id = context.id
            )
        )
        ORDER BY h.id DESC LIMIT 50
        """,
        scope(request, conn, user_id),
    ).fetchall()
    return [entry | entry.pop("response") for entry in history]

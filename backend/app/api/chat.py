from time import perf_counter

from fastapi import APIRouter, Depends, HTTPException, Request
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field

from ..db import audit
from ..dependencies import actor, database, identity, scope
from ..embeddings import embed, words
from ..permissions import AUTHORIZED
from ..rag import answer, document_matches
from ..retrieval import search, search_keyword

router = APIRouter(prefix="/chat", tags=["Chat"])


class Question(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    save_history: bool = True


def reserve_question(conn, user_id):
    allowed = conn.execute(
        """INSERT INTO chat_rate_limits (user_id, requests) VALUES (%s, 1)
           ON CONFLICT (user_id) DO UPDATE SET
               requests = CASE WHEN chat_rate_limits.window_started_at <= now() - interval '1 minute'
                   THEN 1 ELSE chat_rate_limits.requests + 1 END,
               window_started_at = CASE WHEN chat_rate_limits.window_started_at <= now() - interval '1 minute'
                   THEN now() ELSE chat_rate_limits.window_started_at END
           WHERE chat_rate_limits.requests < 12
              OR chat_rate_limits.window_started_at <= now() - interval '1 minute'
           RETURNING requests""", (user_id,),
    ).fetchone()
    if not allowed:
        raise HTTPException(429, "Question limit reached. Try again in a minute.", headers={"Retry-After": "60"})


@router.post("")
def chat(body: Question, request: Request, session=Depends(identity), conn=Depends(database, scope="function")):
    question = body.question.strip()
    if not question or chr(0) in question:
        raise HTTPException(422, "Enter a valid question.")
    started = perf_counter()
    settings = request.app.state.settings
    actor(conn, session)
    user_id = session.user_id
    reserve_question(conn, user_id)
    conn.commit()
    terms = words(question)
    vector = None if len(terms) == 1 else embed(settings.embedding_mode, [question])[0]
    actor(conn, session)
    search_scope = scope(request, conn, user_id)
    if vector is None:
        rows = search_keyword(conn, search_scope, terms[0])
    else:
        rows = search(conn, search_scope, vector, settings.min_similarity)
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
    cited_chunks = {citation["chunk_id"] for citation in result["citations"]}
    supporting_rows = [row for row in rows if row["id"] in cited_chunks]
    result["documents"] = document_matches(question, supporting_rows, "keyword" if vector is None else "vector")
    history = {"id": None, "created_at": None}
    if body.save_history:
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
def history(request: Request, session=Depends(identity), conn=Depends(database, scope="function")):
    actor(conn, session)
    user_id = session.user_id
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
    turns = []
    for entry in history:
        response = entry.pop("response")
        cited_documents = {citation["document_id"] for citation in response["citations"]}
        response["documents"] = [
            match for match in response.get("documents", []) if match["document_id"] in cited_documents
        ]
        turns.append(entry | response)
    return turns


@router.delete("/history", status_code=204)
def clear_history(session=Depends(identity), conn=Depends(database, scope="function")):
    actor(conn, session, write=True)
    removed = conn.execute("DELETE FROM chat_history WHERE user_id = %s", (session.user_id,)).rowcount
    audit(conn, "chat.history_cleared", session.user_id, removed_history=removed)

from uuid import UUID

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile

from ..db import audit
from ..dependencies import actor, database, identity, scope
from ..ingestion import MAX_BYTES, display_title, prepare_document, save_chunks
from ..permissions import AUTHORIZED

router = APIRouter(prefix="/documents", tags=["Documents"])


@router.get("")
def list_documents(request: Request, user_id=Depends(identity), conn=Depends(database, scope="function")):
    actor(conn, user_id)
    return conn.execute(
        AUTHORIZED + "SELECT * FROM authorized ORDER BY created_at DESC, id",
        scope(request, conn, user_id),
    ).fetchall()


@router.get("/{document_id}/chunks/{chunk_id}")
def read_chunk(
    request: Request, document_id: UUID, chunk_id: int, user_id=Depends(identity), conn=Depends(database, scope="function"),
):
    actor(conn, user_id)
    row = conn.execute(
        AUTHORIZED + """SELECT a.title, c.page, c.content
                        FROM authorized a JOIN document_chunks c ON c.document_id = a.id
                        WHERE a.id = %(document_id)s AND c.id = %(chunk_id)s""",
        scope(request, conn, user_id) | {"document_id": document_id, "chunk_id": chunk_id},
    ).fetchone()
    if not row:
        audit(conn, "document.unavailable", user_id)
        conn.commit()
        raise HTTPException(404, "Source unavailable.")
    audit(conn, "document.read", user_id, source_count=1)
    return row


@router.post("/upload", status_code=201)
def upload(
    request: Request, file: UploadFile = File(...), user_id=Depends(identity), conn=Depends(database, scope="function"),
):
    actor(conn, user_id, admin=True)
    conn.commit()
    title = display_title(file.filename or "")
    rows = prepare_document(request.app.state.settings.embedding_mode, file.file.read(MAX_BYTES + 1), title)
    actor(conn, user_id, admin=True, write=True)
    document = conn.execute(
        "INSERT INTO documents (title, owner_id) VALUES (%s, %s) RETURNING id, title, source, created_at",
        (title, user_id),
    ).fetchone()
    save_chunks(conn, document["id"], rows)
    audit(conn, "document.upload", user_id, document_id=str(document["id"]), chunks=len(rows))
    return document | {"chunk_count": len(rows)}

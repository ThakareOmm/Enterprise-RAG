from pathlib import PurePosixPath
from typing import Annotated
from urllib.parse import quote
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import Response

from ..db import audit, remove_document_history
from ..dependencies import actor, database, identity, scope
from ..ingestion import MAX_BYTES, OVERLAP, display_title, prepare_document, save_chunks
from ..permissions import AUTHORIZED
from ..rag import document_overview

router = APIRouter(prefix="/documents", tags=["Documents"])
DocumentVersion = Annotated[int, Query(ge=1, lt=2**31)]


@router.get("")
def list_documents(
    request: Request, q: Annotated[str, Query(max_length=100)] = "",
    limit: Annotated[int, Query(ge=1, le=100)] = 100,
    offset: Annotated[int, Query(ge=0, le=100_000)] = 0,
    session=Depends(identity), conn=Depends(database, scope="function"),
):
    actor(conn, session)
    user_id = session.user_id
    return conn.execute(
        AUTHORIZED + """SELECT * FROM authorized WHERE strpos(lower(title), lower(%(title)s)) > 0
                        OR %(title)s = '' ORDER BY updated_at DESC, id
                        LIMIT %(limit)s OFFSET %(offset)s""",
        scope(request, conn, user_id) | {"title": q.strip().replace(chr(0), ""), "limit": limit, "offset": offset},
    ).fetchall()


@router.get("/{document_id}/chunks/{chunk_id}")
def read_chunk(
    request: Request, document_id: UUID, chunk_id: int, session=Depends(identity), conn=Depends(database, scope="function"),
):
    actor(conn, session)
    user_id = session.user_id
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


def get_readable_document(request, conn, session, document_id, version, *, download=False):
    actor(conn, session)
    file_column = ", d.original_file" if download else ""
    document = conn.execute(
        AUTHORIZED + f"""SELECT a.id, a.title, a.source, a.version, d.original_file IS NOT NULL AS has_original
                                {file_column}
                         FROM authorized a JOIN documents d ON d.id = a.id WHERE a.id = %(document_id)s""",
        scope(request, conn, session.user_id) | {"document_id": document_id},
    ).fetchone()
    if not document:
        audit(conn, "document.unavailable", session.user_id)
        conn.commit()
        raise HTTPException(404, "Source unavailable.")
    if version is not None and document["version"] != version:
        raise HTTPException(409, "This document has changed. Open its latest preview before downloading.")
    return document


def load_indexed_text(conn, document_id):
    return conn.execute(
        """SELECT id, page, content FROM document_chunks WHERE document_id = %s ORDER BY chunk_index""",
        (document_id,),
    ).fetchall()


def download_name(document):
    if document["has_original"]:
        return document["title"]
    return f"{PurePosixPath(document['title']).stem}-indexed.txt"


def export_indexed_text(chunks):
    pages = []
    previous = None
    previous_page = None
    for chunk in chunks:
        current = chunk["content"].split()
        tokens = current
        page = chunk["page"]
        if previous is None or page != previous_page:
            pages.append(f"Page {page}\n" if page else "")
        elif len(previous) >= OVERLAP and previous[-OVERLAP:] == tokens[:OVERLAP]:
            pages[-1] += " "
            tokens = tokens[OVERLAP:]
        else:
            pages[-1] += "\n\n"
        pages[-1] += " ".join(tokens)
        previous, previous_page = current, page
    return ("\n\n".join(pages) + "\n").encode()


@router.get("/{document_id}/preview")
def preview_document(
    request: Request, document_id: UUID, version: Annotated[int | None, Query(ge=1, lt=2**31)] = None,
    chunk_id: Annotated[int | None, Query(ge=1, lt=2**63)] = None,
    session=Depends(identity), conn=Depends(database, scope="function"),
):
    document = get_readable_document(request, conn, session, document_id, version)
    chunks = load_indexed_text(conn, document_id)
    passage = None
    if chunk_id is not None:
        passage = next((chunk for chunk in chunks if chunk["id"] == chunk_id), None)
        if passage is None:
            raise HTTPException(404, "Cited passage unavailable. Open the document from the library for its latest version.")
    audit(conn, "document.previewed", session.user_id, document_id=str(document_id))
    return document | {"summary": document_overview(chunks), "filename": download_name(document), "passage": passage}


@router.get("/{document_id}/download")
def download_document(
    request: Request, document_id: UUID, version: DocumentVersion,
    session=Depends(identity), conn=Depends(database, scope="function"),
):
    document = get_readable_document(request, conn, session, document_id, version, download=True)
    data = document["original_file"]
    if data is None:
        data = export_indexed_text(load_indexed_text(conn, document_id))
    filename = download_name(document)
    audit(conn, "document.downloaded", session.user_id, document_id=str(document_id), version=version)
    return Response(
        bytes(data), media_type="application/pdf" if filename.lower().endswith(".pdf") else "text/plain",
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(filename, safe='')}",
                 "X-Content-Type-Options": "nosniff"},
    )


@router.post("/upload", status_code=201)
def upload(
    request: Request, file: UploadFile = File(...), session=Depends(identity), conn=Depends(database, scope="function"),
):
    actor(conn, session, admin=True)
    user_id = session.user_id
    conn.commit()
    title = display_title(file.filename or "")
    data = file.file.read(MAX_BYTES + 1)
    rows = prepare_document(request.app.state.settings.embedding_mode, data, title)
    actor(conn, session, admin=True, write=True)
    document = conn.execute(
        """INSERT INTO documents (title, owner_id, original_file) VALUES (%s, %s, %s)
           RETURNING id, title, source, created_at""",
        (title, user_id, data),
    ).fetchone()
    save_chunks(conn, document["id"], rows)
    audit(conn, "document.upload", user_id, document_id=str(document["id"]), chunks=len(rows))
    return document | {"chunk_count": len(rows)}


@router.put("/{document_id}/file")
def replace_file(
    request: Request, document_id: UUID, version: Annotated[int, Form(ge=1, lt=2**31)],
    file: UploadFile = File(...), session=Depends(identity), conn=Depends(database, scope="function"),
):
    actor(conn, session, admin=True)
    confirm_version(conn, document_id, version)
    conn.commit()
    title = display_title(file.filename or "")
    data = file.file.read(MAX_BYTES + 1)
    rows = prepare_document(request.app.state.settings.embedding_mode, data, title)
    actor(conn, session, admin=True, write=True)
    confirm_version(conn, document_id, version)
    document = conn.execute(
        """UPDATE documents SET title = %s, original_file = %s, version = version + 1, updated_at = now()
           WHERE id = %s RETURNING id, title, version, updated_at""",
        (title, data, document_id),
    ).fetchone()
    removed = remove_document_history(conn, document_id)
    conn.execute("DELETE FROM document_chunks WHERE document_id = %s", (document_id,))
    save_chunks(conn, document_id, rows)
    audit(conn, "document.replaced", session.user_id, document_id=str(document_id),
          version=document["version"], removed_history=removed)
    return document | {"chunk_count": len(rows)}


def confirm_version(conn, document_id, version):
    row = conn.execute(
        "SELECT version FROM documents WHERE id = %s AND source = 'upload'", (document_id,),
    ).fetchone()
    if not row:
        raise HTTPException(404, "Uploaded document unavailable.")
    if row["version"] != version:
        raise HTTPException(409, "This document has changed. Refresh the library and try again.")


@router.delete("/{document_id}", status_code=204)
def delete_document(
    document_id: UUID, version: Annotated[int, Query(ge=1, lt=2**31)],
    session=Depends(identity), conn=Depends(database, scope="function"),
):
    actor(conn, session, admin=True, write=True)
    confirm_version(conn, document_id, version)
    removed = remove_document_history(conn, document_id)
    conn.execute("DELETE FROM documents WHERE id = %s", (document_id,))
    audit(conn, "document.removed", session.user_id, document_id=str(document_id), removed_history=removed)

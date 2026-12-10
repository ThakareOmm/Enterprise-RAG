import re

import httpx
from cryptography.fernet import InvalidToken
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse
from psycopg.errors import UniqueViolation
from pydantic import BaseModel, Field

from .. import drive
from ..db import audit, remove_document_history
from ..dependencies import actor, database, identity
from ..ingestion import MAX_BYTES, display_title, prepare_document, save_chunks
from ..security import Session

router = APIRouter(prefix="/drive", tags=["Google Drive"])


def services(request):
    return request.app.state.settings, request.app.state.http


@router.get("/status")
def status(request: Request, session=Depends(identity), conn=Depends(database, scope="function")):
    actor(conn, session)
    user_id = session.user_id
    settings, _ = services(request)
    account = conn.execute("SELECT email FROM drive_accounts WHERE user_id = %s", (user_id,)).fetchone()
    return {"enabled": drive.enabled(settings), "email": account["email"] if account else None}


@router.post("/connect")
def connect(request: Request, session=Depends(identity), conn=Depends(database, scope="function")):
    actor(conn, session, write=True)
    settings, _ = services(request)
    if not drive.enabled(settings):
        raise HTTPException(503, "Google Drive is unavailable.")
    return {"url": drive.authorization(settings, conn, session)}


@router.get("/callback", include_in_schema=False)
def callback(request: Request, state: str = "", code: str = "", conn=Depends(database, scope="function")):
    settings, client = services(request)
    failure = RedirectResponse("/?drive=error", status_code=303)
    if not drive.enabled(settings) or not re.fullmatch(r"[A-Za-z0-9_-]{43}", state):
        return failure
    row = conn.execute(
        """DELETE FROM drive_states WHERE state = %s AND expires_at > now()
           RETURNING user_id, verifier, session_id""",
        (state,),
    ).fetchone()
    conn.commit()
    if not row or not code or len(code) > 4096:
        return failure
    try:
        profile, token = drive.exchange(settings, client, code, row["verifier"])
        user = actor(conn, Session(row["user_id"], row["session_id"]), write=True)
        if profile.get("email_verified") is not True or profile.get("email", "").lower() != user["email"]:
            audit(conn, "drive.connect_denied", user["id"])
            return failure
        conn.execute(
            """INSERT INTO drive_accounts (user_id, subject, email, encrypted_token) VALUES (%s, %s, %s, %s)
               ON CONFLICT (user_id) DO UPDATE SET subject = excluded.subject, email = excluded.email,
                    encrypted_token = excluded.encrypted_token, generation = gen_random_uuid()""",
            (user["id"], profile["sub"], user["email"], token),
        )
        audit(conn, "drive.connected", user["id"])
    except (httpx.HTTPError, KeyError, ValueError, TypeError, HTTPException, UniqueViolation):
        conn.rollback()
        return failure
    return RedirectResponse("/?drive=connected", status_code=303)


@router.delete("/connection", status_code=204)
def disconnect(session=Depends(identity), conn=Depends(database, scope="function")):
    actor(conn, session, write=True)
    user_id = session.user_id
    conn.execute("DELETE FROM drive_states WHERE user_id = %s", (user_id,))
    conn.execute("DELETE FROM drive_accounts WHERE user_id = %s", (user_id,))
    audit(conn, "drive.disconnected", user_id)


class FileSelection(BaseModel):
    file_id: str = Field(pattern=r"^[A-Za-z0-9_-]{1,150}$")


def metadata(client, url, headers):
    response = client.get(
        url, params={"fields": drive.FILE_FIELDS, "supportsAllDrives": "true"}, headers=headers, timeout=6,
    )
    response.raise_for_status()
    file = response.json()
    if not drive.readable(file):
        raise HTTPException(422, "Use a downloadable Google Doc, PDF, or TXT file.")
    return file


@router.post("/sync")
def sync(body: FileSelection, request: Request, session=Depends(identity), conn=Depends(database, scope="function")):
    actor(conn, session, admin=True)
    user_id = session.user_id
    settings, client = services(request)
    account = conn.execute(
        "SELECT generation FROM drive_accounts WHERE user_id = %s", (user_id,),
    ).fetchone()
    conn.commit()
    if not account or not drive.enabled(settings):
        raise HTTPException(409, "Connect your Google account first.")
    url = f"{drive.FILES_URL}/{body.file_id}"
    try:
        token = drive.account_token(settings, client, conn, user_id)
        conn.commit()
        if not token:
            raise HTTPException(409, "Connect your Google account first.")
        headers = drive.auth_header(token)
        file = metadata(client, url, headers)
        extension = drive.MIME_NAMES[file["mimeType"]]
        title = display_title(file["name"]) or "Drive document"
        if not title.lower().endswith(extension):
            title = title[:200 - len(extension)] + extension
        params = {"alt": "media", "supportsAllDrives": "true"}
        if file["mimeType"] == "application/vnd.google-apps.document":
            url_download, params = url + "/export", {"mimeType": "text/plain"}
        else:
            url_download = url
        data = bytearray()
        with client.stream("GET", url_download, params=params, headers=headers, timeout=10) as response:
            response.raise_for_status()
            for block in response.iter_bytes():
                data.extend(block)
                if len(data) > MAX_BYTES:
                    raise HTTPException(422, "Drive files must be at most 10 MB.")
        rows = prepare_document(settings.embedding_mode, bytes(data), title)
        actor(conn, session, admin=True, write=True)
        current = conn.execute("SELECT generation FROM drive_accounts WHERE user_id = %s", (user_id,)).fetchone()
        if current != account or metadata(client, url, headers)["version"] != file["version"]:
            raise HTTPException(409, "The Drive account or file changed during sync. Try again.")
    except (httpx.HTTPError, InvalidToken, KeyError, ValueError, TypeError):
        raise HTTPException(502, "Drive could not read the file with your current account.") from None
    original = bytes(data)
    doc = conn.execute(
        """INSERT INTO documents (source, external_id, title, source_version, original_file)
           VALUES ('drive', %s, %s, %s, %s)
           ON CONFLICT (source, external_id) DO UPDATE SET title = excluded.title,
                   original_file = excluded.original_file, source_version = excluded.source_version,
                   version = documents.version + 1, updated_at = now()
           WHERE documents.source_version IS DISTINCT FROM excluded.source_version
           RETURNING id""",
        (body.file_id, title, str(file["version"]), original),
    ).fetchone()
    if doc:
        remove_document_history(conn, doc["id"])
        conn.execute("DELETE FROM document_chunks WHERE document_id = %s", (doc["id"],))
        save_chunks(conn, doc["id"], rows)
        audit(conn, "drive.synced", user_id, chunks=len(rows))
    else:
        conn.execute(
            """UPDATE documents SET original_file = %s, version = version + 1, updated_at = now()
               WHERE source = 'drive' AND external_id = %s AND source_version = %s AND original_file IS NULL""",
            (original, body.file_id, str(file["version"])),
        )
    return {"updated": bool(doc), "title": title}

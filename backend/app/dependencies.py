from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from psycopg.types.json import Jsonb

from .db import audit, lock_policy
from .drive import visible_files
from .security import token_session, unauthorized

bearer = HTTPBearer(auto_error=False)


def database(request: Request):
    with request.app.state.pool.connection(timeout=4) as conn:
        yield conn


def identity(request: Request, credentials: HTTPAuthorizationCredentials | None = Depends(bearer)):
    settings = request.app.state.settings
    if credentials:
        return token_session(settings.jwt_secret, credentials.credentials)
    token = request.cookies.get(settings.session_cookie, "")
    if token and request.method not in {"GET", "HEAD", "OPTIONS"} and request.headers.get("X-Grove-Browser") != "1":
        raise HTTPException(403, "The request requires a same-origin workspace client.")
    return token_session(settings.jwt_secret, token)


def actor(conn, session, *, admin=False, write=False):
    lock_policy(conn, shared=not write)
    user = conn.execute(
        """SELECT id, email, ARRAY(SELECT role FROM user_roles WHERE user_id = users.id ORDER BY role) AS roles
           FROM users WHERE id = %s AND active AND EXISTS (
               SELECT 1 FROM auth_sessions s WHERE s.id = %s AND s.user_id = users.id
               AND s.expires_at > clock_timestamp()
           )""", (session.user_id, session.id),
    ).fetchone()
    if not user:
        raise unauthorized()
    if admin and "Admin" not in user["roles"]:
        # Commit the denial record before propagating the HTTP error.
        audit(conn, "admin.denied", session.user_id)
        conn.commit()
        raise HTTPException(403, "Administrator access is required.")
    return user


def scope(request, conn, user_id):
    files = visible_files(request.app.state.settings, request.app.state.http, conn, user_id)
    return {"user_id": user_id, "live_drive": Jsonb(files)}

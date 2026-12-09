from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from psycopg.types.json import Jsonb

from .db import lock_policy
from .drive import visible_files
from .security import token_user

bearer = HTTPBearer(auto_error=False)


def database(request: Request):
    with request.app.state.pool.connection() as conn:
        yield conn


def identity(request: Request, credentials: HTTPAuthorizationCredentials | None = Depends(bearer)):
    return token_user(request.app.state.settings.jwt_secret, credentials.credentials if credentials else "")


def actor(conn, user_id, *, admin=False, write=False):
    lock_policy(conn, shared=not write)
    user = conn.execute(
        """SELECT id, email, ARRAY(SELECT role FROM user_roles WHERE user_id = users.id ORDER BY role) AS roles
           FROM users WHERE id = %s AND active""", (user_id,),
    ).fetchone()
    if not user:
        raise HTTPException(401, "Sign in to continue.")
    if admin and "Admin" not in user["roles"]:
        # Commit the denial record before propagating the HTTP error.
        from .db import audit

        audit(conn, "admin.denied", user_id)
        conn.commit()
        raise HTTPException(403, "Administrator access is required.")
    return user


def scope(request, conn, user_id):
    files = visible_files(request.app.state.settings, request.app.state.http, conn, user_id)
    return {"user_id": user_id, "live_drive": Jsonb(files)}

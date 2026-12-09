from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field

from ..db import audit, lock_policy
from ..dependencies import actor, database, identity
from ..security import PASSWORDS, SESSION_TTL, Session, issue_token, valid_password

router = APIRouter(prefix="/auth", tags=["Authentication"])


class Credentials(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(max_length=256)


class PasswordChange(BaseModel):
    current_password: str = Field(max_length=256)
    new_password: str = Field(min_length=12, max_length=256)


@router.post("/login")
def login(body: Credentials, request: Request, response: Response, conn=Depends(database, scope="function")):
    email = body.email.strip().lower()
    user = None
    if chr(0) not in email:
        user = conn.execute(
            "SELECT id, password_hash FROM users WHERE email = %s", (email,),
        ).fetchone()
    conn.commit()
    authenticated = valid_password(user["password_hash"] if user else None, body.password)
    if authenticated:
        lock_policy(conn)
        authenticated = conn.execute(
            "SELECT 1 FROM users WHERE id = %s AND active AND password_hash = %s",
            (user["id"], user["password_hash"]),
        ).fetchone() is not None
    if not authenticated:
        audit(conn, "auth.login_failed")
        conn.commit()
        raise HTTPException(401, "Invalid email or password.")
    user_id = user["id"]
    conn.execute("DELETE FROM auth_sessions WHERE user_id = %s AND expires_at <= now()", (user_id,))
    session = conn.execute(
        "INSERT INTO auth_sessions (user_id, expires_at) VALUES (%s, now() + %s) RETURNING id",
        (user_id, SESSION_TTL),
    ).fetchone()
    audit(conn, "auth.login", user_id)
    settings = request.app.state.settings
    token = issue_token(settings.jwt_secret, Session(user_id, session["id"]))
    if request.headers.get("X-Grove-Browser") == "1":
        response.set_cookie(
            settings.session_cookie, token, max_age=int(SESSION_TTL.total_seconds()), secure=settings.production,
            httponly=True, samesite="lax", path="/",
        )
        return {"signed_in": True}
    return {"access_token": token, "token_type": "bearer"}


@router.get("/me")
def me(session=Depends(identity), conn=Depends(database, scope="function")):
    return actor(conn, session)


@router.post("/logout", status_code=204)
def logout(request: Request, response: Response, session=Depends(identity), conn=Depends(database, scope="function")):
    actor(conn, session, write=True)
    conn.execute("DELETE FROM auth_sessions WHERE id = %s", (session.id,))
    audit(conn, "auth.logout", session.user_id)
    settings = request.app.state.settings
    response.delete_cookie(settings.session_cookie, secure=settings.production, httponly=True, samesite="lax")


@router.post("/password", status_code=204)
def change_password(
    body: PasswordChange, request: Request, response: Response, session=Depends(identity),
    conn=Depends(database, scope="function"),
):
    actor(conn, session)
    stored = conn.execute("SELECT password_hash FROM users WHERE id = %s", (session.user_id,)).fetchone()
    conn.commit()
    if not valid_password(stored["password_hash"], body.current_password):
        audit(conn, "auth.password_denied", session.user_id)
        conn.commit()
        raise HTTPException(400, "The current password is incorrect.")
    if body.current_password == body.new_password:
        raise HTTPException(422, "Choose a different password.")
    new_hash = PASSWORDS.hash(body.new_password)
    actor(conn, session, write=True)
    updated = conn.execute(
        "UPDATE users SET password_hash = %s WHERE id = %s AND password_hash = %s",
        (new_hash, session.user_id, stored["password_hash"]),
    ).rowcount
    if not updated:
        raise HTTPException(409, "The account credentials changed. Sign in again.")
    conn.execute("DELETE FROM auth_sessions WHERE user_id = %s", (session.user_id,))
    audit(conn, "auth.password_changed", session.user_id)
    settings = request.app.state.settings
    response.delete_cookie(settings.session_cookie, secure=settings.production, httponly=True, samesite="lax")

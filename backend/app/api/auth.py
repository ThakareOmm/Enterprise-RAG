from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from ..db import audit
from ..dependencies import actor, database, identity
from ..security import issue_token, valid_password

router = APIRouter(prefix="/auth", tags=["Authentication"])


class Credentials(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(max_length=256)


@router.post("/login")
def login(body: Credentials, request: Request, conn=Depends(database, scope="function")):
    email = body.email.strip().lower()
    user = None
    if chr(0) not in email:
        user = conn.execute(
            "SELECT id, password_hash, active FROM users WHERE email = %s", (email,),
        ).fetchone()
    if not valid_password(user["password_hash"] if user else None, body.password) or not user["active"]:
        audit(conn, "auth.login_failed")
        conn.commit()
        raise HTTPException(401, "Invalid email or password.")
    audit(conn, "auth.login", user["id"])
    return {"access_token": issue_token(request.app.state.settings.jwt_secret, user["id"]), "token_type": "bearer"}


@router.get("/me")
def me(user_id=Depends(identity), conn=Depends(database, scope="function")):
    return actor(conn, user_id)

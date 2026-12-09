from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from uuid import UUID

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
from fastapi import HTTPException

PASSWORDS = PasswordHasher()
DUMMY_HASH = PASSWORDS.hash("unused-password-for-timing")
ISSUER = "knowledge-assistant"
SESSION_TTL = timedelta(hours=1)


@dataclass(frozen=True)
class Session:
    user_id: int
    id: UUID


def unauthorized():
    return HTTPException(401, "Sign in to continue.", headers={"WWW-Authenticate": "Bearer"})


def issue_token(secret, session):
    now = datetime.now(timezone.utc)
    return jwt.encode(
        {
            "sub": str(session.user_id), "jti": str(session.id), "iat": now,
            "exp": now + SESSION_TTL, "iss": ISSUER,
        },
        secret,
        algorithm="HS256",
    )


def token_session(secret, token):
    try:
        claims = jwt.decode(
            token, secret, algorithms=["HS256"], issuer=ISSUER,
            options={"require": ["sub", "jti", "iat", "exp", "iss"]},
        )
        user_id = int(claims["sub"])
        if not 0 < user_id < 2**63:
            raise ValueError()
        return Session(user_id, UUID(claims["jti"]))
    except (jwt.InvalidTokenError, ValueError, TypeError):
        raise unauthorized() from None


def valid_password(password_hash, password):
    try:
        return PASSWORDS.verify(password_hash or DUMMY_HASH, password) and bool(password_hash)
    except VerificationError:
        return False

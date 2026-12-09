from datetime import datetime, timedelta, timezone

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
from fastapi import HTTPException

PASSWORDS = PasswordHasher()
DUMMY_HASH = PASSWORDS.hash("unused-password-for-timing")
ISSUER = "knowledge-assistant"


def issue_token(secret, user_id):
    now = datetime.now(timezone.utc)
    return jwt.encode(
        {"sub": str(user_id), "iat": now, "exp": now + timedelta(hours=1), "iss": ISSUER},
        secret,
        algorithm="HS256",
    )


def token_user(secret, token):
    try:
        claims = jwt.decode(
            token, secret, algorithms=["HS256"], issuer=ISSUER,
            options={"require": ["sub", "iat", "exp", "iss"]},
        )
        user_id = int(claims["sub"])
        if not 0 < user_id < 2**63:
            raise ValueError()
        return user_id
    except (jwt.InvalidTokenError, ValueError, TypeError):
        raise HTTPException(401, "Sign in to continue.", headers={"WWW-Authenticate": "Bearer"}) from None


def valid_password(password_hash, password):
    try:
        return PASSWORDS.verify(password_hash or DUMMY_HASH, password) and bool(password_hash)
    except VerificationError:
        return False

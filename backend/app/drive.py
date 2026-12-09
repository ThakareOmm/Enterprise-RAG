import base64
import hashlib
import secrets
from urllib.parse import urlencode

import httpx
from cryptography.fernet import Fernet, InvalidToken

from .db import audit

TOKEN_URL = "https://oauth2.googleapis.com/token"
FILES_URL = "https://www.googleapis.com/drive/v3/files"
USERINFO_URL = "https://openidconnect.googleapis.com/v1/userinfo"
AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
SCOPES = "openid email https://www.googleapis.com/auth/drive.readonly"
FILE_FIELDS = "id,name,mimeType,version,trashed,capabilities(canDownload)"
MIME_NAMES = {
    "application/pdf": ".pdf", "text/plain": ".txt",
    "application/vnd.google-apps.document": ".txt",
}


def enabled(settings):
    return bool(settings.google_client_id and settings.google_client_secret and settings.google_redirect_uri)


def cipher(settings):
    key = hashlib.sha256(("drive-refresh:" + settings.jwt_secret).encode()).digest()
    return Fernet(base64.urlsafe_b64encode(key))


def refresh(client, settings, encrypted_token):
    token = cipher(settings).decrypt(encrypted_token.encode()).decode()
    response = client.post(
        TOKEN_URL,
        data={
            "client_id": settings.google_client_id, "client_secret": settings.google_client_secret,
            "grant_type": "refresh_token", "refresh_token": token,
        },
        timeout=4,
    )
    response.raise_for_status()
    return response.json()["access_token"]


def account_token(settings, client, conn, user_id):
    if not enabled(settings):
        return None
    account = conn.execute(
        "SELECT encrypted_token FROM drive_accounts WHERE user_id = %s", (user_id,),
    ).fetchone()
    return refresh(client, settings, account["encrypted_token"]) if account else None


def authorization(settings, conn, session):
    state, verifier = secrets.token_urlsafe(32), secrets.token_urlsafe(48)
    conn.execute("DELETE FROM drive_states WHERE expires_at < now() OR user_id = %s", (session.user_id,))
    conn.execute(
        """INSERT INTO drive_states (state, user_id, expires_at, verifier, session_id)
           VALUES (%s, %s, now() + interval '8 minutes', %s, %s)""",
        (state, session.user_id, verifier, session.id),
    )
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    return AUTH_URL + "?" + urlencode({
        "response_type": "code", "client_id": settings.google_client_id, "redirect_uri": settings.google_redirect_uri,
        "scope": SCOPES, "access_type": "offline", "prompt": "consent select_account", "state": state,
        "code_challenge": challenge, "code_challenge_method": "S256",
    })


def exchange(settings, client, code, verifier):
    tokens = client.post(
        TOKEN_URL, timeout=5,
        data={
            "code": code, "code_verifier": verifier, "client_id": settings.google_client_id,
            "client_secret": settings.google_client_secret, "redirect_uri": settings.google_redirect_uri,
            "grant_type": "authorization_code",
        },
    )
    tokens.raise_for_status()
    data = tokens.json()
    profile = client.get(USERINFO_URL, headers=auth_header(data["access_token"]), timeout=4)
    profile.raise_for_status()
    return profile.json(), cipher(settings).encrypt(data["refresh_token"].encode()).decode()


def auth_header(token):
    return {"Authorization": f"Bearer {token}"}


def readable(file):
    return (
        not file.get("trashed")
        and file.get("mimeType") in MIME_NAMES
        and file.get("capabilities", {}).get("canDownload") is True
        and bool(file.get("version"))
    )


def visible_files(settings, client, conn, user_id):
    if not enabled(settings) or not conn.execute("SELECT 1 FROM documents WHERE source = 'drive' LIMIT 1").fetchone():
        return {}
    try:
        token = account_token(settings, client, conn, user_id)
        if not token:
            return {}
        files = {}
        params = {
            "q": "trashed = false", "fields": f"nextPageToken,files({FILE_FIELDS})",
            "pageSize": 100, "includeItemsFromAllDrives": "true", "supportsAllDrives": "true",
            "corpora": "user",
        }
        for _ in range(3):
            response = client.get(FILES_URL, headers=auth_header(token), params=params, timeout=4)
            response.raise_for_status()
            payload = response.json()
            for file in payload.get("files", []):
                if readable(file):
                    files[file["id"]] = str(file["version"])
            if not payload.get("nextPageToken"):
                break
            params["pageToken"] = payload["nextPageToken"]
        return files
    except (httpx.HTTPError, ValueError, KeyError, TypeError, InvalidToken):
        audit(conn, "drive.check_unavailable", user_id)
        return {}

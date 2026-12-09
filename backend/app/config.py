import os
from dataclasses import dataclass
from urllib.parse import urlsplit


@dataclass(frozen=True)
class Settings:
    jwt_secret: str
    bootstrap_email: str
    bootstrap_password: str
    demo_password: str
    embedding_mode: str
    min_similarity: float
    llm_base_url: str
    llm_api_key: str
    llm_model: str
    google_client_id: str
    google_client_secret: str
    google_redirect_uri: str
    production: bool = False
    migrate_on_start: bool = True

    @property
    def session_cookie(self):
        return "__Host-grove-session" if self.production else "grove-session"

    @classmethod
    def from_env(cls):
        mode = os.getenv("APP_MODE", "development")
        run_migrations = os.getenv("MIGRATE_ON_START", "true")
        if mode not in {"development", "production"} or run_migrations not in {"true", "false"}:
            raise ValueError("Invalid APP_MODE or MIGRATE_ON_START.")
        embedding_mode = os.getenv("EMBEDDING_MODE", "semantic")
        default_minimum = "0.20" if embedding_mode == "demo" else "0.32"
        values = cls(
            os.getenv("JWT_SECRET", ""),
            os.getenv("BOOTSTRAP_ADMIN_EMAIL", "").strip().lower(),
            os.getenv("BOOTSTRAP_ADMIN_PASSWORD", ""),
            os.getenv("DEMO_PASSWORD", ""),
            embedding_mode,
            float(os.getenv("MIN_SIMILARITY") or default_minimum),
            os.getenv("LLM_BASE_URL", "").rstrip("/"),
            os.getenv("LLM_API_KEY", ""),
            os.getenv("LLM_MODEL", ""),
            os.getenv("GOOGLE_CLIENT_ID", ""),
            os.getenv("GOOGLE_CLIENT_SECRET", ""),
            os.getenv("GOOGLE_REDIRECT_URI", ""),
            mode == "production",
            run_migrations == "true",
        )
        if len(values.jwt_secret) < 32 or values.jwt_secret.startswith("replace_"):
            raise ValueError("Set JWT_SECRET to at least 32 random characters.")
        if values.bootstrap_password and (
            "@" not in values.bootstrap_email
            or len(values.bootstrap_password) < 12
            or values.bootstrap_password.startswith("replace_")
        ):
            raise ValueError("Set a bootstrap email and a unique admin password of at least 12 characters.")
        if values.demo_password and (
            len(values.demo_password) < 12 or values.demo_password == values.bootstrap_password
        ):
            raise ValueError("DEMO_PASSWORD must be at least 12 characters and differ from the admin password.")
        if values.embedding_mode not in {"semantic", "demo"} or not 0 < values.min_similarity < 1:
            raise ValueError("Invalid EMBEDDING_MODE or MIN_SIMILARITY.")
        if bool(values.llm_base_url) != bool(values.llm_model):
            raise ValueError("Set both LLM_BASE_URL and LLM_MODEL to enable model answers.")
        if (values.google_client_id or values.google_client_secret) and not all(
            (values.google_client_id, values.google_client_secret, values.google_redirect_uri)
        ):
            raise ValueError("Set Google client ID, client secret, and callback URI together.")
        if values.production:
            if values.demo_password or values.embedding_mode != "semantic":
                raise ValueError("Production requires semantic embeddings and disables demo accounts.")
            for url in (values.llm_base_url, values.google_redirect_uri if values.google_client_id else ""):
                if url and (urlsplit(url).scheme != "https" or not urlsplit(url).hostname):
                    raise ValueError("Production requires HTTPS for the LLM endpoint and Google redirect URI.")
        return values

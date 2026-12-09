import os
from dataclasses import dataclass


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

    @classmethod
    def from_env(cls):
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
        )
        if len(values.jwt_secret) < 32 or values.jwt_secret.startswith("replace_"):
            raise ValueError("Set JWT_SECRET to at least 32 random characters.")
        if (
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
        if any((values.google_client_id, values.google_client_secret, values.google_redirect_uri)) and (
            (values.google_client_id or values.google_client_secret)
            and not all((values.google_client_id, values.google_client_secret, values.google_redirect_uri))
        ):
            raise ValueError("Set Google client ID, client secret, and callback URI together.")
        return values

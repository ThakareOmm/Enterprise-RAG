from dataclasses import replace
import json
from uuid import uuid4

import httpx
import jwt
import pymupdf
import pytest
from fastapi import HTTPException

from app.config import Settings
from app.embeddings import demo_vector
from app.ingestion import chunk_pages, prepare_document
from app.rag import NO_EVIDENCE, answer
from app.security import Session, issue_token, token_session

TEST_SETTINGS = Settings(
    "a-test-only-secret-of-sufficient-length", "amit@example.test", "test-only-admin-password",
    "test-only-demo-password", "demo", 0.20, "", "", "", "", "", "",
)


def test_production_settings_require_https_and_disable_demo(monkeypatch):
    monkeypatch.setenv("APP_MODE", "production")
    monkeypatch.setenv("JWT_SECRET", TEST_SETTINGS.jwt_secret)
    monkeypatch.setenv("BOOTSTRAP_ADMIN_PASSWORD", "")
    monkeypatch.setenv("EMBEDDING_MODE", "semantic")
    monkeypatch.setenv("DEMO_PASSWORD", "")
    monkeypatch.setenv("LLM_BASE_URL", "https://models.example.test/v1")
    monkeypatch.setenv("LLM_MODEL", "approved-model")
    monkeypatch.setenv("GOOGLE_CLIENT_ID", "")
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", "")
    settings = Settings.from_env()
    assert settings.session_cookie == "__Host-grove-session"
    monkeypatch.setenv("LLM_BASE_URL", "http://models.example.test/v1")
    with pytest.raises(ValueError, match="requires HTTPS"):
        Settings.from_env()
    monkeypatch.setenv("DEMO_PASSWORD", TEST_SETTINGS.demo_password)
    with pytest.raises(ValueError, match="disables demo accounts"):
        Settings.from_env()


def test_pdf_ingestion_retains_page():
    with pymupdf.open() as pdf:
        pdf.new_page().insert_text((40, 40), "First page contains the introduction.")
        pdf.new_page().insert_text((40, 40), "Second page contains the policy.")
        content = pdf.tobytes()
    rows = prepare_document("demo", content, "policy.pdf")
    assert [row[0] for row in rows] == [1, 2]
    assert rows[1][1] == "Second page contains the policy."
    assert len(json.loads(rows[1][2])) == 384


def test_ingestion_rejects_empty_pdf_and_invalid_text():
    with pymupdf.open() as pdf:
        pdf.new_page()
        with pytest.raises(HTTPException) as blank:
            prepare_document("demo", pdf.tobytes(), "blank.pdf")
    assert blank.value.status_code == 422
    with pytest.raises(HTTPException) as encoded:
        prepare_document("demo", bytes([255]), "invalid.txt")
    assert encoded.value.status_code == 422


def test_long_pages_are_split_with_overlap_without_short_duplicate():
    tokens = [str(index) for index in range(200)]
    chunks = chunk_pages([(7, " ".join(tokens))])
    assert [page for page, _ in chunks] == [7, 7]
    assert chunks[0][1].split()[-20:] == chunks[1][1].split()[:20]


def test_signed_token_and_forged_identity():
    identity = Session(15, uuid4())
    token = issue_token(TEST_SETTINGS.jwt_secret, identity)
    assert token_session(TEST_SETTINGS.jwt_secret, token) == identity
    forged = jwt.encode({"sub": "1", "roles": ["Admin"]}, "other-secret-0123456789-9876543210", algorithm="HS256")
    with pytest.raises(HTTPException) as failure:
        token_session(TEST_SETTINGS.jwt_secret, forged)
    assert failure.value.status_code == 401


def test_demo_embedding_is_stable_normalized_and_handles_stop_words():
    vector = demo_vector("database backup")
    assert vector == demo_vector("The DATABASE backup")
    assert sum(value**2 for value in vector) == pytest.approx(1)
    assert not any(demo_vector("What is the"))


def test_model_output_cannot_add_fabricated_text_or_citations():
    rows = [{
        "id": 18, "document_id": "source-id", "content": "The employee portal is Grove.",
        "title": "Portal", "page": 1, "source": "upload", "similarity": 0.95,
    }]
    settings = replace(TEST_SETTINGS, llm_base_url="https://model.example.test/v1", llm_model="demo")

    def provider(request):
        payload = json.loads(request.content)
        assert json.loads(payload["messages"][1]["content"])["passages"] == [
            {"id": 1, "text": rows[0]["content"]},
        ]
        return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps({"evidence": [
            {"id": 2, "quote": "The restricted salary is a secret."},
            {"id": 1, "quote": "The employee portal is Birch."},
            {"id": 1, "quote": "The employee portal is Grove."},
        ]})}}]})

    with httpx.Client(transport=httpx.MockTransport(provider)) as client:
        result, outcome = answer(settings, "Which employee portal is used?", rows, client)
        assert result["answer"] == "The employee portal is Grove. [1]"
        assert result["citations"][0]["chunk_id"] == 18
        assert outcome == "answered"
        assert answer(settings, "Show the salary.", [], client) == (
            {"answer": NO_EVIDENCE, "citations": []}, "insufficient_evidence",
        )

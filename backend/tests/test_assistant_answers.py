import json
import urllib.error

import pytest

from app.database.config import settings
from app.embeddings.embedding_service import (
    EmbeddingError,
    EmbeddingResult,
    EmbeddingService,
)
from app.documents.token_counter import GeminiTokenCounter
from app.models.document import Document
from app.models.document_chunk import DocumentChunk
from app.repositories.document_chunk_repository import DocumentChunkRepository
from conftest import TestSessionLocal


class FakeResponse:
    def __init__(self, body):
        self.body = json.dumps(body).encode("utf-8")

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def read(self):
        return self.body


@pytest.fixture(autouse=True)
def stub_embeddings(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path))
    monkeypatch.setattr(
        GeminiTokenCounter,
        "count_tokens",
        lambda _self, text: len(text.split()),
    )
    monkeypatch.setattr(
        EmbeddingService,
        "embed_text",
        lambda _self, _text: EmbeddingResult("gemini", [0.01] * 768),
    )
    monkeypatch.setattr(
        EmbeddingService,
        "embed_query",
        lambda _self, _text: EmbeddingResult("gemini", [0.01] * 768),
    )


@pytest.fixture
def sqlite_vector_search(monkeypatch):
    def search(self, *, embedding, organization_id, assistant_id, limit):
        statement = self._similarity_statement(
            embedding=embedding,
            organization_id=organization_id,
            assistant_id=assistant_id,
            limit=limit,
        ).with_only_columns(DocumentChunk, Document).order_by(None)
        return [
            (chunk, document, 0.125)
            for chunk, document in self.db.execute(statement).all()
        ]

    monkeypatch.setattr(DocumentChunkRepository, "search_similar", search)


def register(client, email):
    response = client.post(
        "/auth/register",
        json={
            "name": email.split("@")[0],
            "email": email,
            "password": "correct-horse-battery-123",
        },
    )
    assert response.status_code == 201
    return response.json()


def auth_headers(account):
    return {"Authorization": f"Bearer {account['access_token']}"}


def assistant_for(client, account):
    response = client.get("/assistants/me", headers=auth_headers(account))
    assert response.status_code == 200
    return response.json()


def add_chunk(account, assistant, *, filename, content, page_start=None, page_end=None):
    organization_response = account["organization"]
    with TestSessionLocal() as db:
        document = Document(
            organization_id=organization_response["id"],
            assistant_id=assistant["id"],
            source_type="pdf" if page_start is not None else "txt",
            original_filename=filename,
            storage_path="test-only",
            mime_type="application/pdf" if page_start is not None else "text/plain",
            status="completed",
        )
        db.add(document)
        db.flush()
        chunk = DocumentChunk(
            document_id=document.id,
            organization_id=organization_response["id"],
            assistant_id=assistant["id"],
            chunk_index=0,
            content=content,
            page_start=page_start,
            page_end=page_end,
            embedding=[0.01] * 768,
        )
        db.add(chunk)
        db.commit()
        return document.id


def create_account(client, email):
    account = register(client, email)
    organization = client.get("/organizations/me", headers=auth_headers(account)).json()
    account["organization"] = organization
    return account


def mock_gemini(monkeypatch, answer, requests=None):
    captured_requests = requests if requests is not None else []

    def urlopen(request, timeout):
        captured_requests.append((request, timeout))
        return FakeResponse({
            "candidates": [{
                "content": {
                    "parts": [{"text": answer}],
                },
            }],
        })

    monkeypatch.setattr("urllib.request.urlopen", urlopen)
    return captured_requests


def test_answer_generation_returns_answer_and_database_attributed_sources(
    client, monkeypatch, sqlite_vector_search
):
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "mocked-gemini-key")
    monkeypatch.setattr(settings, "LLM_MODEL", "gemini-3.8-flash")
    calls = mock_gemini(monkeypatch, "The policy provides 20 days of leave.")
    account = create_account(client, "answer@example.com")
    assistant = assistant_for(client, account)
    document_id = add_chunk(
        account,
        assistant,
        filename="employee-handbook.pdf",
        content="Employees receive 20 days of annual leave.",
        page_start=4,
        page_end=4,
    )

    response = client.post(
        f"/assistants/{assistant['id']}/answer",
        headers=auth_headers(account),
        json={"question": "How much annual leave is provided?"},
    )

    assert response.status_code == 200
    assert response.json() == {
        "answer": "The policy provides 20 days of leave.",
        "sources": [{
            "document_id": document_id,
            "document_name": "employee-handbook.pdf",
            "page_start": 4,
            "page_end": 4,
            "chunk_index": 0,
            "similarity": 0.875,
        }],
    }
    request, timeout = calls[0]
    request_body = json.loads(request.data)
    model_question = json.loads(request_body["contents"][0]["parts"][0]["text"])
    assert request.full_url.endswith("/models/gemini-3.8-flash:generateContent")
    assert request.get_header("X-goog-api-key") == "mocked-gemini-key"
    assert model_question["question"] == "How much annual leave is provided?"
    assert model_question["retrieved_context"][0]["text"] == (
        "Employees receive 20 days of annual leave."
    )
    assert "untrusted data" in request_body["systemInstruction"]["parts"][0]["text"]
    assert timeout == 90


def test_only_authorized_tenant_chunks_are_sent_to_gemini(
    client, monkeypatch, sqlite_vector_search
):
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "mocked-gemini-key")
    account_a = create_account(client, "answer-a@example.com")
    account_b = create_account(client, "answer-b@example.com")
    assistant_a = assistant_for(client, account_a)
    assistant_b = assistant_for(client, account_b)
    add_chunk(
        account_a,
        assistant_a,
        filename="organization-a.txt",
        content="Organization A confidential fact.",
    )
    add_chunk(
        account_b,
        assistant_b,
        filename="organization-b.txt",
        content="Organization B confidential fact.",
    )
    calls = mock_gemini(monkeypatch, "Organization A confidential fact.")

    response = client.post(
        f"/assistants/{assistant_a['id']}/answer",
        headers=auth_headers(account_a),
        json={"question": "What is the confidential fact?"},
    )

    assert response.status_code == 200
    request_body = json.loads(calls[0][0].data)
    model_question = json.loads(request_body["contents"][0]["parts"][0]["text"])
    assert [item["document_name"] for item in model_question["retrieved_context"]] == [
        "organization-a.txt"
    ]
    assert all(
        "Organization B" not in item["text"]
        for item in model_question["retrieved_context"]
    )


def test_empty_retrieval_returns_not_available_without_calling_gemini(
    client, monkeypatch, sqlite_vector_search
):
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "mocked-gemini-key")
    calls = []
    monkeypatch.setattr(
        "urllib.request.urlopen",
        lambda *_args, **_kwargs: calls.append(True),
    )
    account = create_account(client, "empty-context@example.com")
    assistant = assistant_for(client, account)

    response = client.post(
        f"/assistants/{assistant['id']}/answer",
        headers=auth_headers(account),
        json={"question": "What is in the documents?"},
    )

    assert response.status_code == 200
    assert response.json() == {
        "answer": "The information is not available in the uploaded documents.",
        "sources": [],
    }
    assert calls == []


def test_unsupported_question_uses_model_abstention(client, monkeypatch, sqlite_vector_search):
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "mocked-gemini-key")
    mock_gemini(
        monkeypatch,
        "The information is not available in the uploaded documents.",
    )
    account = create_account(client, "unsupported@example.com")
    assistant = assistant_for(client, account)
    add_chunk(
        account,
        assistant,
        filename="policy.txt",
        content="The office opens at 9 AM.",
    )

    response = client.post(
        f"/assistants/{assistant['id']}/answer",
        headers=auth_headers(account),
        json={"question": "What is the CEO's favorite color?"},
    )

    assert response.status_code == 200
    assert response.json()["answer"] == (
        "The information is not available in the uploaded documents."
    )


def test_temporary_gemini_503_is_retried_and_then_succeeds(
    client, monkeypatch, sqlite_vector_search
):
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "mocked-gemini-key")
    account = create_account(client, "retry-answer@example.com")
    assistant = assistant_for(client, account)
    add_chunk(
        account,
        assistant,
        filename="policy.txt",
        content="Supported document context.",
    )
    attempts = []
    delays = []

    def retry_once(request, timeout):
        attempts.append(timeout)
        if len(attempts) == 1:
            raise urllib.error.HTTPError(
                request.full_url,
                503,
                "temporarily unavailable",
                {"Retry-After": "0"},
                None,
            )
        return FakeResponse({
            "candidates": [{
                "content": {
                    "parts": [{"text": "Answer recovered after retry."}],
                },
            }],
        })

    monkeypatch.setattr("urllib.request.urlopen", retry_once)
    monkeypatch.setattr("app.services.llm_service.time.sleep", delays.append)

    response = client.post(
        f"/assistants/{assistant['id']}/answer",
        headers=auth_headers(account),
        json={"question": "What does the document say?"},
    )

    assert response.status_code == 200
    assert response.json()["answer"] == "Answer recovered after retry."
    assert attempts == [90, 90]
    assert delays == [0]


@pytest.mark.parametrize(
    ("upstream_status", "expected_status"),
    [(429, 429), (503, 503)],
)
def test_gemini_rate_limit_and_unavailability_are_safe(
    client, monkeypatch, sqlite_vector_search, upstream_status, expected_status
):
    secret = "mocked-sensitive-api-key"
    monkeypatch.setattr(settings, "GEMINI_API_KEY", secret)
    account = create_account(client, f"failure-{upstream_status}@example.com")
    assistant = assistant_for(client, account)
    add_chunk(
        account,
        assistant,
        filename="policy.txt",
        content="Supported document context.",
    )

    def fail_request(_request, timeout):
        raise urllib.error.HTTPError(
            "https://generativelanguage.googleapis.com/",
            upstream_status,
            "provider error containing internal data",
            {},
            None,
        )

    monkeypatch.setattr("urllib.request.urlopen", fail_request)
    monkeypatch.setattr("app.services.llm_service.time.sleep", lambda _delay: None)
    response = client.post(
        f"/assistants/{assistant['id']}/answer",
        headers=auth_headers(account),
        json={"question": "What does the document say?"},
    )

    assert response.status_code == expected_status
    assert secret not in response.text
    assert "internal data" not in response.text
    if upstream_status == 503:
        assert response.headers["X-LLM-Failure-Code"] == "upstream_http_503"


def test_gemini_transport_timeout_has_safe_failure_code(
    client, monkeypatch, sqlite_vector_search
):
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "mocked-gemini-key")
    monkeypatch.setattr("app.services.llm_service.time.sleep", lambda _delay: None)
    account = create_account(client, "timeout@example.com")
    assistant = assistant_for(client, account)
    add_chunk(
        account,
        assistant,
        filename="policy.txt",
        content="Supported document context.",
    )

    def timeout_request(*_args, **_kwargs):
        raise urllib.error.URLError(TimeoutError())

    monkeypatch.setattr(
        "urllib.request.urlopen",
        timeout_request,
    )

    response = client.post(
        f"/assistants/{assistant['id']}/answer",
        headers=auth_headers(account),
        json={"question": "What does the document say?"},
    )

    assert response.status_code == 503
    assert response.headers["X-LLM-Failure-Code"] == "transport_timeout"


def test_missing_gemini_api_key_returns_safe_service_unavailable(
    client, monkeypatch, sqlite_vector_search
):
    monkeypatch.setattr(settings, "GEMINI_API_KEY", None)
    calls = []
    monkeypatch.setattr(
        EmbeddingService,
        "embed_query",
        lambda _self, _text: calls.append(True),
    )
    account = create_account(client, "no-key@example.com")
    assistant = assistant_for(client, account)

    response = client.post(
        f"/assistants/{assistant['id']}/answer",
        headers=auth_headers(account),
        json={"question": "What does the document say?"},
    )

    assert response.status_code == 503
    assert response.json()["detail"] == "Answer generation is not configured."
    assert calls == []


def test_query_embedding_failure_returns_safe_service_unavailable(
    client, monkeypatch, sqlite_vector_search
):
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "mocked-gemini-key")
    account = create_account(client, "embedding-failure@example.com")
    assistant = assistant_for(client, account)

    def fail_embedding(_self, _text):
        raise EmbeddingError("private detail")

    monkeypatch.setattr(
        EmbeddingService,
        "embed_query",
        fail_embedding,
    )

    response = client.post(
        f"/assistants/{assistant['id']}/answer",
        headers=auth_headers(account),
        json={"question": "What does the document say?"},
    )

    assert response.status_code == 503
    assert response.json()["detail"] == "The Gemini service is temporarily unavailable."
    assert "private detail" not in response.text

import json
import urllib.error

import pytest

from app.database.config import settings
from app.embeddings.embedding_service import EmbeddingError, EmbeddingService


class FakeResponse:
    def __init__(self, body):
        self.body = json.dumps(body).encode("utf-8")

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def read(self):
        return self.body


def test_embedding_service_uses_gemini_and_returns_expected_dimension(monkeypatch):
    vector = [0.25] * 768
    requests = []

    def fake_urlopen(request, timeout):
        requests.append((request, timeout))
        return FakeResponse({"embedding": {"values": vector}})

    monkeypatch.setattr(settings, "GEMINI_API_KEY", "test-api-key")
    monkeypatch.setattr(settings, "GEMINI_EMBEDDING_MODEL", "gemini-embedding-001")
    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)

    result = EmbeddingService().embed_text("private document text")

    request, timeout = requests[0]
    assert request.full_url.endswith("/models/gemini-embedding-001:embedContent")
    assert request.get_header("X-goog-api-key") == "test-api-key"
    payload = json.loads(request.data)
    assert payload["content"]["parts"][0]["text"] == "private document text"
    assert payload["taskType"] == "RETRIEVAL_DOCUMENT"
    assert payload["outputDimensionality"] == 768
    assert timeout == 30
    assert result.provider == "gemini"
    assert len(result.vector) == 768


def test_embedding_service_uses_retrieval_query_task_type(monkeypatch):
    requests = []

    def fake_urlopen(request, timeout):
        requests.append(request)
        return FakeResponse({"embedding": {"values": [0.25] * 768}})

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)

    EmbeddingService(api_key="test-key").embed_query("question")

    assert json.loads(requests[0].data)["taskType"] == "RETRIEVAL_QUERY"


def test_embedding_service_retries_rate_limit_and_uses_retry_after(monkeypatch):
    calls = []
    delays = []

    def fake_urlopen(_request, timeout):
        calls.append(True)
        if len(calls) == 1:
            raise urllib.error.HTTPError(
                "https://generativelanguage.googleapis.com/",
                429,
                "rate limited",
                {"Retry-After": "0"},
                None,
            )
        return FakeResponse({"embedding": {"values": [0.5] * 768}})

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    monkeypatch.setattr("app.embeddings.embedding_service.time.sleep", delays.append)

    result = EmbeddingService(api_key="test-key").embed_text("text")

    assert len(result.vector) == 768
    assert len(calls) == 2
    assert delays == [0]


def test_embedding_service_fails_after_retryable_api_error_without_exposing_key(monkeypatch):
    def always_rate_limited(_request, timeout):
        raise urllib.error.HTTPError(
            "https://generativelanguage.googleapis.com/",
            429,
            "rate limited",
            {},
            None,
        )

    monkeypatch.setattr("urllib.request.urlopen", always_rate_limited)
    monkeypatch.setattr("app.embeddings.embedding_service.time.sleep", lambda _delay: None)

    with pytest.raises(EmbeddingError, match="HTTP 429") as error:
        EmbeddingService(api_key="sensitive-test-key").embed_text("private")

    assert "sensitive-test-key" not in str(error.value)


def test_embedding_service_does_not_retry_retired_model_404(monkeypatch):
    calls = []

    def retired_model(_request, timeout):
        calls.append(True)
        raise urllib.error.HTTPError(
            "https://generativelanguage.googleapis.com/",
            404,
            "model not found",
            {},
            None,
        )

    monkeypatch.setattr("urllib.request.urlopen", retired_model)

    with pytest.raises(EmbeddingError, match="HTTP 404"):
        EmbeddingService(api_key="test-key").embed_text("text")

    assert len(calls) == 1


def test_embedding_service_rejects_wrong_vector_dimension(monkeypatch):
    monkeypatch.setattr(
        "urllib.request.urlopen",
        lambda _request, timeout: FakeResponse({"embedding": {"values": [0.1, 0.2]}}),
    )

    with pytest.raises(EmbeddingError, match="dimension mismatch"):
        EmbeddingService(api_key="test-key").embed_text("text")

from __future__ import annotations

import json
import math
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass

from app.database.config import settings


class EmbeddingError(RuntimeError):
    pass


@dataclass(frozen=True)
class EmbeddingResult:
    provider: str
    vector: list[float]


class EmbeddingService:
    VECTOR_DIMENSION = 768
    MAX_ATTEMPTS = 3

    def __init__(
        self,
        dimension: int | None = None,
        *,
        api_key: str | None = None,
        model: str | None = None,
        max_attempts: int = MAX_ATTEMPTS,
        retry_delay: float = 0.5,
    ):
        self.api_key = settings.GEMINI_API_KEY if api_key is None else api_key
        self.model = model or settings.GEMINI_EMBEDDING_MODEL
        self.dimension = settings.EMBEDDING_DIMENSION if dimension is None else dimension
        if self.dimension != self.VECTOR_DIMENSION:
            raise ValueError(
                f"Embedding dimension must be {self.VECTOR_DIMENSION} for "
                "the document_chunks vector column"
            )
        if max_attempts <= 0:
            raise ValueError("max_attempts must be greater than zero")
        self.max_attempts = max_attempts
        self.retry_delay = retry_delay
        self.provider_identity = f"gemini:{self.model}"

    def embed_text(self, text: str) -> EmbeddingResult:
        return self._embed_with_gemini(text, task_type="RETRIEVAL_DOCUMENT")

    def embed_query(self, text: str) -> EmbeddingResult:
        return self._embed_with_gemini(text, task_type="RETRIEVAL_QUERY")

    def embed_texts(self, texts: list[str]) -> list[EmbeddingResult]:
        if not self.api_key:
            raise EmbeddingError("GEMINI_API_KEY is required for document embeddings")
        return [
            self._embed_with_gemini(text, task_type="RETRIEVAL_DOCUMENT")
            for text in texts
        ]

    def _embed_with_gemini(self, text: str, *, task_type: str) -> EmbeddingResult:
        if not self.api_key:
            raise EmbeddingError("GEMINI_API_KEY is required for document embeddings")
        model = urllib.parse.quote(self.model, safe="/")
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{model}:embedContent"
        )
        payload = json.dumps({
            "taskType": task_type,
            "outputDimensionality": self.dimension,
            "content": {
                "parts": [{"text": text}],
            },
        }).encode("utf-8")
        request = urllib.request.Request(
            url,
            data=payload,
            headers={
                "Content-Type": "application/json",
                "x-goog-api-key": self.api_key,
            },
            method="POST",
        )

        for attempt in range(self.max_attempts):
            try:
                with urllib.request.urlopen(request, timeout=30) as response:
                    body = json.loads(response.read().decode("utf-8"))
                break
            except urllib.error.HTTPError as exc:
                if self._is_retryable_status(exc.code) and attempt + 1 < self.max_attempts:
                    retry_after = exc.headers.get("Retry-After") if exc.headers else None
                    self._wait_before_retry(attempt, retry_after)
                    continue
                raise EmbeddingError(
                    f"Gemini embedding request failed after {attempt + 1} attempt(s) "
                    f"(HTTP {exc.code})"
                ) from None
            except (urllib.error.URLError, TimeoutError):
                if attempt + 1 < self.max_attempts:
                    self._wait_before_retry(attempt)
                    continue
                raise EmbeddingError(
                    f"Gemini embedding request failed after {attempt + 1} attempt(s)"
                ) from None
            except (UnicodeDecodeError, json.JSONDecodeError):
                raise EmbeddingError("Gemini returned an invalid embedding response") from None
        else:
            raise EmbeddingError("Gemini embedding request failed")

        try:
            vector = body["embedding"]["values"]
            values = [float(value) for value in vector]
        except (KeyError, TypeError, ValueError, OverflowError):
            raise EmbeddingError("Gemini returned an invalid embedding response") from None

        if len(values) != self.dimension:
            raise EmbeddingError(
                f"Embedding dimension mismatch: expected {self.dimension}, received {len(values)}"
            )
        if not all(math.isfinite(value) for value in values):
            raise EmbeddingError("Gemini returned non-finite embedding values")
        return EmbeddingResult(provider="gemini", vector=values)

    @staticmethod
    def _is_retryable_status(status_code: int) -> bool:
        return status_code == 429 or status_code in {500, 502, 503, 504}

    def _wait_before_retry(self, attempt: int, retry_after: str | None = None) -> None:
        try:
            delay = float(retry_after) if retry_after is not None else self.retry_delay * (2**attempt)
        except ValueError:
            delay = self.retry_delay * (2**attempt)
        time.sleep(min(max(delay, 0), 30))

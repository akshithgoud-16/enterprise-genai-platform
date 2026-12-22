from __future__ import annotations

import json
import urllib.error
import urllib.request
from dataclasses import dataclass

from app.database.config import settings


@dataclass(frozen=True)
class EmbeddingResult:
    provider: str
    vector: list[float]


class EmbeddingService:
    def __init__(self, dimension: int | None = None):
        self.dimension = dimension or settings.EMBEDDING_DIMENSION

    def embed_text(self, text: str) -> EmbeddingResult:
        return self.embed_texts([text])[0]

    def embed_texts(self, texts: list[str]) -> list[EmbeddingResult]:
        if not settings.GEMINI_API_KEY:
            raise RuntimeError("GEMINI_API_KEY is required for real document embeddings")
        return [self._embed_with_gemini(text) for text in texts]

    def _embed_with_gemini(self, text: str) -> EmbeddingResult:
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{settings.GEMINI_EMBEDDING_MODEL}:embedContent?key={settings.GEMINI_API_KEY}"
        )
        payload = json.dumps({
            "content": {
                "parts": [{"text": text}],
            },
        }).encode("utf-8")
        request = urllib.request.Request(
            url,
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )

        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                body = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            raise RuntimeError(f"Gemini embedding request failed: {exc.code}") from exc

        vector = body["embedding"]["values"]
        if len(vector) != self.dimension:
            raise RuntimeError(
                f"Embedding dimension mismatch: expected {self.dimension}, received {len(vector)}"
            )
        return EmbeddingResult(provider="gemini", vector=[float(value) for value in vector])

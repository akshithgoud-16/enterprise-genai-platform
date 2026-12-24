from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request

from app.database.config import settings


class GeminiTokenCounter:
    """Counts text with the configured Gemini tokenizer model's countTokens endpoint."""

    def __init__(self, model: str | None = None, api_key: str | None = None):
        self.model = model or settings.GEMINI_TOKENIZER_MODEL
        self.api_key = api_key if api_key is not None else settings.GEMINI_API_KEY
        self._counts: dict[str, int] = {}

    def count_tokens(self, text: str) -> int:
        if not text:
            return 0
        if text in self._counts:
            return self._counts[text]
        if not self.api_key:
            raise RuntimeError("GEMINI_API_KEY is required for Gemini token counting")

        model = urllib.parse.quote(self.model, safe="/")
        url = (
            "https://generativelanguage.googleapis.com/v1beta/models/"
            f"{model}:countTokens?key={urllib.parse.quote(self.api_key)}"
        )
        payload = json.dumps({
            "contents": [{"parts": [{"text": text}]}],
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
            token_count = body["totalTokens"]
            if not isinstance(token_count, int) or token_count < 0:
                raise ValueError("Invalid totalTokens response")
        except urllib.error.HTTPError as exc:
            raise RuntimeError(
                f"Gemini token counting failed for model {self.model}: HTTP {exc.code}"
            ) from exc
        except (urllib.error.URLError, TimeoutError, KeyError, TypeError, ValueError) as exc:
            raise RuntimeError(
                f"Gemini token counting failed for model {self.model}"
            ) from exc

        self._counts[text] = token_count
        return token_count

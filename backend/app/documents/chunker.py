from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class ChunkingConfig:
    chunk_size: int = 1000
    chunk_overlap: int = 150


class TextChunker:
    def __init__(self, config: ChunkingConfig | None = None):
        self.config = config or ChunkingConfig()

    def chunk_text(self, text: str) -> list[str]:
        normalized_text = re.sub(r"\s+", " ", text).strip()
        if not normalized_text:
            return []

        sentences = re.split(r"(?<=[.!?])\s+", normalized_text)
        chunks: list[str] = []
        current_chunk = ""

        for sentence in sentences:
            sentence = sentence.strip()
            if not sentence:
                continue

            if not current_chunk:
                current_chunk = sentence
                continue

            if len(current_chunk) + 1 + len(sentence) <= self.config.chunk_size:
                current_chunk = f"{current_chunk} {sentence}"
                continue

            chunks.append(current_chunk)
            overlap_text = current_chunk[-self.config.chunk_overlap :].strip()
            current_chunk = f"{overlap_text} {sentence}".strip() if overlap_text else sentence

        if current_chunk:
            chunks.append(current_chunk)

        return chunks

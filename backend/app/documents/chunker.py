from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Protocol

from app.database.config import settings
from app.documents.token_counter import GeminiTokenCounter


class TokenCounter(Protocol):
    def count_tokens(self, text: str) -> int: ...


@dataclass(frozen=True)
class ChunkingConfig:
    chunk_size: int = settings.CHUNK_SIZE_TOKENS
    chunk_overlap: int = settings.CHUNK_OVERLAP_TOKENS

    def __post_init__(self) -> None:
        if self.chunk_size <= 0:
            raise ValueError("chunk_size must be greater than zero")
        if self.chunk_overlap < 0 or self.chunk_overlap >= self.chunk_size:
            raise ValueError("chunk_overlap must be non-negative and smaller than chunk_size")


@dataclass(frozen=True)
class TextChunk:
    content: str
    token_count: int
    page_start: int | None
    page_end: int | None
    section: str | None


@dataclass(frozen=True)
class _Piece:
    text: str
    separator: str
    page_number: int | None
    section: str | None
    starts_section: bool = False


_SENTENCE_BOUNDARY = re.compile(r"(?<=[.!?])\s+")
_PARAGRAPH_BOUNDARY = re.compile(r"\n\s*\n+")
_TEXT_HEADING = re.compile(
    r"^\s*(?:#{1,6}\s+\S.*|(?:\d+(?:\.\d+)*[.)]?\s+\S.*)|[A-Z][A-Z0-9 ,:'\"()&/-]{2,})\s*$"
)


class TextChunker:
    """Structure-aware chunker whose size decisions use model-reported tokens."""

    def __init__(
        self,
        config: ChunkingConfig | None = None,
        token_counter: TokenCounter | None = None,
    ):
        self.config = config or ChunkingConfig()
        self.token_counter = token_counter or GeminiTokenCounter()

    def chunk_text(self, text: str) -> list[str]:
        return [
            chunk.content
            for chunk in self.chunk_document(text)
        ]

    def chunk_document(
        self,
        text: str,
        extraction_metadata: dict | None = None,
        source_type: str | None = None,
    ) -> list[TextChunk]:
        pieces = self._pieces(text, extraction_metadata or {}, source_type)
        if not pieces:
            return []

        chunks: list[TextChunk] = []
        current_text = ""
        current_section: str | None = None
        current_page_start: int | None = None
        current_page_end: int | None = None

        def append_current() -> None:
            nonlocal current_text, current_page_start, current_page_end
            if current_text:
                token_count = self.token_counter.count_tokens(current_text)
                chunks.append(
                    TextChunk(
                        content=current_text,
                        token_count=token_count,
                        page_start=current_page_start,
                        page_end=current_page_end,
                        section=current_section,
                    )
                )
            current_text = ""
            current_page_start = None
            current_page_end = None

        def add_page(page_number: int | None) -> None:
            nonlocal current_page_start, current_page_end
            if page_number is not None:
                current_page_start = (
                    page_number if current_page_start is None
                    else min(current_page_start, page_number)
                )
                current_page_end = (
                    page_number if current_page_end is None
                    else max(current_page_end, page_number)
                )

        for piece in pieces:
            if piece.starts_section:
                append_current()
                current_section = piece.section

            separator = piece.separator if current_text else ""
            candidate = f"{current_text}{separator}{piece.text}"
            if current_text and self.token_counter.count_tokens(candidate) > self.config.chunk_size:
                append_current()
                if not piece.starts_section and current_section == piece.section:
                    current_text, current_page_start, current_page_end = self._overlap(
                        chunks[-1],
                        piece.section,
                    )
                    separator = " "
                    candidate = f"{current_text}{separator}{piece.text}"
                    while (
                        current_text
                        and self.token_counter.count_tokens(candidate) > self.config.chunk_size
                    ):
                        current_text, current_page_start, current_page_end = self._shorten_overlap(
                            current_text,
                            current_page_start,
                            current_page_end,
                        )
                        candidate = f"{current_text} {piece.text}" if current_text else piece.text
                else:
                    candidate = piece.text
                separator = " " if current_text else ""

            current_text = f"{current_text}{separator}{piece.text}"
            add_page(piece.page_number)

        append_current()
        return chunks

    def _pieces(
        self,
        text: str,
        metadata: dict,
        source_type: str | None,
    ) -> list[_Piece]:
        if not text.strip():
            return []

        raw_blocks: list[tuple[str, int | None, str | None, bool]] = []
        pages = metadata.get("pages")
        blocks = metadata.get("blocks")
        if source_type == "pdf" and isinstance(pages, list):
            section: str | None = None
            for page in pages:
                for paragraph in self._paragraphs(str(page.get("text", ""))):
                    is_heading = bool(_TEXT_HEADING.match(paragraph))
                    if is_heading:
                        section = paragraph.lstrip("# ").strip()
                    raw_blocks.append(
                        (paragraph, page.get("page_number"), section, is_heading)
                    )
        elif source_type == "docx" and isinstance(blocks, list):
            section: str | None = None
            for block in blocks:
                content = str(block.get("text", "")).strip()
                if block.get("type") == "table" and content:
                    content = f"Table {block.get('table_index', '')}:\n{content}".strip()
                if not content:
                    continue
                style = str(block.get("style", ""))
                is_heading = bool(block.get("is_heading")) or style.lower().startswith("heading")
                if is_heading:
                    section = content
                for paragraph in self._paragraphs(content):
                    raw_blocks.append((paragraph, None, section, is_heading))
                    is_heading = False
        else:
            section = None
            for paragraph in self._paragraphs(text):
                is_heading = bool(_TEXT_HEADING.match(paragraph))
                if is_heading:
                    section = paragraph.lstrip("# ").strip()
                raw_blocks.append((paragraph, None, section, is_heading))

        pieces: list[_Piece] = []
        for block_text, page_number, section, starts_section in raw_blocks:
            sentences = [sentence.strip() for sentence in _SENTENCE_BOUNDARY.split(block_text) if sentence.strip()]
            if not sentences:
                continue
            block_starts_section = starts_section
            for sentence_index, sentence in enumerate(sentences):
                sentence_separator = "\n\n" if sentence_index == 0 else " "
                sentence_parts = self._split_oversized(sentence)
                for part_index, part in enumerate(sentence_parts):
                    separator = sentence_separator if part_index == 0 else " "
                    pieces.append(
                        _Piece(
                            text=part,
                            separator=separator,
                            page_number=page_number,
                            section=section,
                            starts_section=block_starts_section,
                        )
                    )
                    block_starts_section = False
        return pieces

    @staticmethod
    def _paragraphs(text: str) -> list[str]:
        return [part.strip() for part in _PARAGRAPH_BOUNDARY.split(text) if part.strip()]

    def _split_oversized(self, sentence: str) -> list[str]:
        if self.token_counter.count_tokens(sentence) <= self.config.chunk_size:
            return [sentence]

        words = sentence.split()
        if len(words) < 2:
            raise ValueError(
                "A single tokenized word exceeds the configured chunk size and cannot be split safely"
            )
        result: list[str] = []
        current = ""
        piece_limit = max(1, self.config.chunk_size - self.config.chunk_overlap)
        for word in words:
            if self.token_counter.count_tokens(word) > self.config.chunk_size:
                raise ValueError(
                    "A single tokenized word exceeds the configured chunk size and cannot be split safely"
                )
            candidate = f"{current} {word}".strip()
            if current and self.token_counter.count_tokens(candidate) > piece_limit:
                result.append(current)
                current = word
            else:
                current = candidate
        if current:
            result.append(current)
        return result

    def _overlap(
        self,
        chunk: TextChunk,
        section: str | None,
    ) -> tuple[str, int | None, int | None]:
        if self.config.chunk_overlap == 0 or chunk.section != section:
            return "", None, None
        words = chunk.content.split()
        lower = 0
        upper = len(words)
        suffix_length = 0
        while lower <= upper:
            candidate_length = (lower + upper) // 2
            candidate = " ".join(words[-candidate_length:]) if candidate_length else ""
            if self.token_counter.count_tokens(candidate) <= self.config.chunk_overlap:
                suffix_length = candidate_length
                lower = candidate_length + 1
            else:
                upper = candidate_length - 1
        suffix = words[-suffix_length:] if suffix_length else []
        return (
            " ".join(suffix),
            chunk.page_end if suffix else None,
            chunk.page_end if suffix else None,
        )

    def _shorten_overlap(
        self,
        overlap: str,
        page_start: int | None,
        page_end: int | None,
    ) -> tuple[str, int | None, int | None]:
        words = overlap.split()
        shortened = " ".join(words[1:])
        return (
            shortened,
            page_start if shortened else None,
            page_end if shortened else None,
        )

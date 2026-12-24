import json

import pytest

from app.documents.chunker import ChunkingConfig, TextChunker
from app.documents.token_counter import GeminiTokenCounter
from app.database.config import settings


class WordTokenCounter:
    def count_tokens(self, text: str) -> int:
        return len(text.split())


def test_short_document_is_returned_as_one_chunk():
    chunker = TextChunker(token_counter=WordTokenCounter())

    chunks = chunker.chunk_document("A short extracted document.")

    assert len(chunks) == 1
    assert chunks[0].content == "A short extracted document."
    assert chunks[0].token_count == 4
    assert chunks[0].page_start is None
    assert chunks[0].section is None


def test_paragraph_and_heading_boundaries_are_preserved():
    text = "# Overview\n\nFirst paragraph.\n\nSecond paragraph."
    chunker = TextChunker(
        ChunkingConfig(chunk_size=10, chunk_overlap=0),
        WordTokenCounter(),
    )

    chunks = chunker.chunk_document(text, source_type="txt")

    assert len(chunks) == 1
    assert "# Overview\n\nFirst paragraph.\n\nSecond paragraph." == chunks[0].content
    assert chunks[0].section == "Overview"


def test_long_sentences_are_split_recursively_without_exceeding_limit():
    chunker = TextChunker(
        ChunkingConfig(chunk_size=5, chunk_overlap=0),
        WordTokenCounter(),
    )

    chunks = chunker.chunk_document(
        "one two three four five six seven eight nine ten eleven twelve."
    )

    assert len(chunks) == 3
    assert all(chunk.token_count <= 5 for chunk in chunks)
    assert " ".join(chunk.content for chunk in chunks) == (
        "one two three four five six seven eight nine ten eleven twelve."
    )


def test_short_sentences_remain_whole_when_chunks_overflow():
    chunker = TextChunker(
        ChunkingConfig(chunk_size=4, chunk_overlap=0),
        WordTokenCounter(),
    )

    chunks = chunker.chunk_document("one two. three four. five six.")

    assert [chunk.content for chunk in chunks] == [
        "one two. three four.",
        "five six.",
    ]


def test_overlap_is_word_boundary_aligned_and_within_token_target():
    chunker = TextChunker(
        ChunkingConfig(chunk_size=6, chunk_overlap=2),
        WordTokenCounter(),
    )

    chunks = chunker.chunk_document(
        "one two three four five six seven eight nine ten eleven twelve"
    )

    assert len(chunks) > 1
    assert all(chunk.token_count <= 6 for chunk in chunks)
    for previous, following in zip(chunks, chunks[1:]):
        previous_words = previous.content.split()
        following_words = following.content.split()
        assert previous_words[-2:] == following_words[:2]


def test_pdf_page_range_and_docx_heading_metadata_are_preserved():
    chunker = TextChunker(
        ChunkingConfig(chunk_size=20, chunk_overlap=0),
        WordTokenCounter(),
    )
    pdf_chunks = chunker.chunk_document(
        "Page one text.\n\nPage two text.",
        {
            "pages": [
                {"page_number": 1, "text": "Page one text."},
                {"page_number": 2, "text": "Page two text."},
            ],
        },
        "pdf",
    )
    docx_chunks = chunker.chunk_document(
        "Heading\n\nBody paragraph.",
        {
            "blocks": [
                {"type": "paragraph", "style": "Heading 1", "text": "Heading"},
                {"type": "paragraph", "style": "Normal", "text": "Body paragraph."},
            ],
        },
        "docx",
    )

    assert pdf_chunks[0].page_start == 1
    assert pdf_chunks[0].page_end == 2
    assert docx_chunks[0].section == "Heading"
    assert "Heading" in docx_chunks[0].content


def test_empty_document_produces_no_chunks():
    chunker = TextChunker(token_counter=WordTokenCounter())

    assert chunker.chunk_document(" \n\n\t") == []


def test_single_word_larger_than_limit_fails_instead_of_exceeding_size():
    class OversizedWordCounter:
        def count_tokens(self, text: str) -> int:
            return 10 if text == "oversized" else len(text.split())

    chunker = TextChunker(
        ChunkingConfig(chunk_size=5, chunk_overlap=1),
        OversizedWordCounter(),
    )

    with pytest.raises(ValueError, match="single tokenized word"):
        chunker.chunk_document("oversized")


def test_gemini_counter_uses_configured_tokenizer_model_and_caches(monkeypatch):
    class Response:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def read(self):
            return json.dumps({"totalTokens": 3}).encode()

    requests = []

    def fake_urlopen(request, timeout):
        requests.append((request, timeout))
        return Response()

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    monkeypatch.setattr(settings, "GEMINI_TOKENIZER_MODEL", "gemini-3.8-flash")
    counter = GeminiTokenCounter(api_key="test-key")

    assert counter.count_tokens("some model text") == 3
    assert counter.count_tokens("some model text") == 3
    assert len(requests) == 1
    assert "gemini-3.8-flash:countTokens" in requests[0][0].full_url


def test_gemini_counter_requires_key():
    with pytest.raises(RuntimeError, match="GEMINI_API_KEY"):
        GeminiTokenCounter(api_key="").count_tokens("text")

from io import BytesIO

import pymupdf
import pytest
from docx import Document as DocxDocument

from app.models.document import Document
from app.models.document_chunk import DocumentChunk
from app.models.user import User
from app.embeddings.embedding_service import EmbeddingResult, EmbeddingService
from conftest import TestSessionLocal


@pytest.fixture(autouse=True)
def stub_gemini_token_count(monkeypatch):
    from app.documents.token_counter import GeminiTokenCounter

    monkeypatch.setattr(
        GeminiTokenCounter,
        "count_tokens",
        lambda _self, text: len(text.split()),
    )


@pytest.fixture(autouse=True)
def stub_document_embeddings(monkeypatch):
    monkeypatch.setattr(
        EmbeddingService,
        "embed_text",
        lambda _self, _text: EmbeddingResult("gemini", [0.01] * 768),
    )


def register(client, email="person@example.com", name="Test Person"):
    return client.post(
        "/auth/register",
        json={"name": name, "email": email, "password": "correct-horse-battery-123"},
    )


def auth_headers(response):
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def test_register_creates_user_organization_and_assistant(client):
    response = register(client)

    assert response.status_code == 201
    assert response.json()["user"]["email"] == "person@example.com"
    assert "password_hash" not in response.json()["user"]

    headers = auth_headers(response)
    user_response = client.get("/auth/me", headers=headers)
    organization_response = client.get("/organizations/me", headers=headers)
    assistant_response = client.get("/assistants/me", headers=headers)

    assert user_response.status_code == 200
    assert organization_response.status_code == 200
    assert assistant_response.status_code == 200
    assert assistant_response.json()["organization_id"] == organization_response.json()["id"]

    db = TestSessionLocal()
    try:
        user = db.query(User).filter_by(email="person@example.com").one()
        assert user.password_hash != "correct-horse-battery-123"
        assert user.password_hash.startswith("$argon2")
    finally:
        db.close()


def test_duplicate_registration_is_rejected(client):
    assert register(client).status_code == 201
    response = register(client, email="PERSON@example.com")
    assert response.status_code == 409


def test_login_returns_access_token(client):
    register(client)
    response = client.post(
        "/auth/login",
        data={"username": "person@example.com", "password": "correct-horse-battery-123"},
    )

    assert response.status_code == 200
    assert response.json()["token_type"] == "bearer"
    assert response.json()["user"]["email"] == "person@example.com"


def test_invalid_login_is_rejected(client):
    response = client.post(
        "/auth/login",
        data={"username": "person@example.com", "password": "wrong-password"},
    )
    assert response.status_code == 401


@pytest.mark.parametrize("path", ["/auth/me", "/organizations/me", "/assistants/me", "/documents"])
def test_private_endpoints_require_token(client, path):
    assert client.get(path).status_code == 401


@pytest.mark.parametrize(
    ("filename", "content", "content_type"),
    [
        ("guide.txt", b"UTF-8 business document", "text/plain"),
        ("guide.pdf", None, "application/pdf"),
        ("guide.docx", None, "application/vnd.openxmlformats-officedocument.wordprocessingml.document"),
    ],
)
def test_authenticated_upload_extracts_allowed_types(client, filename, content, content_type, tmp_path, monkeypatch):
    from app.database.config import settings

    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path))
    account = register(client)
    expected_text = "UTF-8 business document"
    expected_type = filename.rsplit(".", 1)[-1]
    if filename.endswith(".pdf"):
        pdf = pymupdf.open()
        page = pdf.new_page()
        page.insert_text((72, 72), "PDF extracted text")
        content = pdf.tobytes()
        pdf.close()
        expected_text = "PDF extracted text"
    elif filename.endswith(".docx"):
        docx = DocxDocument()
        docx.add_paragraph("DOCX extracted text", style="Heading 1")
        table = docx.add_table(rows=2, cols=2)
        table.cell(0, 0).text = "Topic"
        table.cell(0, 1).text = "Details"
        table.cell(1, 0).text = "Budget"
        table.cell(1, 1).text = "Approved"
        archive_bytes = BytesIO()
        docx.save(archive_bytes)
        content = archive_bytes.getvalue()
        expected_text = (
            "DOCX extracted text\n\n"
            "Table 1:\nTopic | Details\nBudget | Approved"
        )

    response = client.post(
        "/documents/upload",
        headers=auth_headers(account),
        files={"file": (filename, content, content_type)},
    )

    assert response.status_code == 201
    document = response.json()["document"]
    assert document["status"] == "completed"
    assert document["original_filename"] == filename
    assert "storage_path" not in document
    with TestSessionLocal() as db:
        stored_document = db.get(Document, document["id"])
        assert stored_document is not None
        assert stored_document.extracted_text == expected_text
        assert stored_document.extraction_metadata["file_type"] == expected_type
        assert stored_document.extraction_metadata["filename"] == filename
        assert stored_document.processing_error is None
        chunks = (
            db.query(DocumentChunk)
            .filter_by(document_id=stored_document.id)
            .order_by(DocumentChunk.chunk_index)
            .all()
        )
        assert len(chunks) == 1
        assert chunks[0].organization_id == stored_document.organization_id
        assert chunks[0].assistant_id == stored_document.assistant_id
        assert chunks[0].chunk_index == 0
        assert chunks[0].token_count == len(chunks[0].content.split())
        if expected_type == "pdf":
            assert stored_document.extraction_metadata["page_count"] == 1
            assert stored_document.extraction_metadata["pages"][0]["page_number"] == 1
            assert (chunks[0].page_start, chunks[0].page_end) == (1, 1)
        elif expected_type == "docx":
            assert [block["type"] for block in stored_document.extraction_metadata["blocks"]] == [
                "paragraph",
                "table",
            ]
            assert chunks[0].section == "DOCX extracted text"
        else:
            assert stored_document.extraction_metadata["encoding"] == "utf-8"
    assert len(client.get("/documents", headers=auth_headers(account)).json()) == 1


def test_upload_records_extraction_failure_without_losing_document(client, tmp_path, monkeypatch):
    from app.database.config import settings

    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path))
    account = register(client)
    pdf = pymupdf.open()
    page = pdf.new_page()
    image = pymupdf.Pixmap(pymupdf.csRGB, (0, 0, 80, 80), 0)
    image.clear_with(255)
    page.insert_image(page.rect, pixmap=image)
    content = pdf.tobytes()
    pdf.close()

    response = client.post(
        "/documents/upload",
        headers=auth_headers(account),
        files={"file": ("scanned.pdf", content, "application/pdf")},
    )

    assert response.status_code == 201
    uploaded = response.json()["document"]
    assert uploaded["status"] == "failed"
    assert "OCR is required" in uploaded["processing_error"]
    with TestSessionLocal() as db:
        stored_document = db.get(Document, uploaded["id"])
        assert stored_document is not None
        assert stored_document.extracted_text is None
        assert stored_document.extraction_metadata is None


def test_chunking_failure_marks_document_failed_and_clears_chunks(
    client,
    tmp_path,
    monkeypatch,
):
    from app.database.config import settings
    from app.documents.token_counter import GeminiTokenCounter

    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path))

    def fail_count(_self, _text):
        raise RuntimeError("token counter unavailable")

    monkeypatch.setattr(GeminiTokenCounter, "count_tokens", fail_count)
    account = register(client)
    response = client.post(
        "/documents/upload",
        headers=auth_headers(account),
        files={"file": ("unavailable.txt", b"valid extracted text", "text/plain")},
    )

    assert response.status_code == 201
    uploaded = response.json()["document"]
    assert uploaded["status"] == "failed"
    assert "token counter unavailable" in uploaded["processing_error"]
    with TestSessionLocal() as db:
        assert db.query(DocumentChunk).filter_by(document_id=uploaded["id"]).count() == 0


def test_reprocessing_replaces_chunks_without_duplicates(client, tmp_path, monkeypatch):
    from app.database.config import settings
    from app.services.rag_ingestion_service import RAGIngestionService

    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path))
    account = register(client)
    response = client.post(
        "/documents/upload",
        headers=auth_headers(account),
        files={"file": ("repeat.txt", b"repeatable document text", "text/plain")},
    )
    document_id = response.json()["document"]["id"]

    with TestSessionLocal() as db:
        RAGIngestionService(db).process_document(document_id)
        chunks = (
            db.query(DocumentChunk)
            .filter_by(document_id=document_id)
            .order_by(DocumentChunk.chunk_index)
            .all()
        )

    assert [chunk.chunk_index for chunk in chunks] == [0]
    assert chunks[0].content == "repeatable document text"


def test_upload_embeds_and_persists_chunks_and_reprocessing_reuses_vectors(
    client,
    tmp_path,
    monkeypatch,
):
    from app.database.config import settings
    from app.services.rag_ingestion_service import RAGIngestionService

    calls = []

    def embed_text(_self, text):
        calls.append(text)
        return EmbeddingResult("gemini", [0.02] * 768)

    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path))
    monkeypatch.setattr(EmbeddingService, "embed_text", embed_text)
    account = register(client)
    response = client.post(
        "/documents/upload",
        headers=auth_headers(account),
        files={"file": ("vector.txt", b"embedding persistence document", "text/plain")},
    )

    assert response.status_code == 201
    document_id = response.json()["document"]["id"]
    assert response.json()["document"]["status"] == "completed"
    assert calls == ["embedding persistence document"]
    with TestSessionLocal() as db:
        chunk = db.query(DocumentChunk).filter_by(document_id=document_id).one()
        assert len(chunk.embedding) == 768
        assert chunk.embedding_provider == "gemini:gemini-embedding-001"
        RAGIngestionService(db).process_document(document_id)
        chunks = db.query(DocumentChunk).filter_by(document_id=document_id).all()

    assert calls == ["embedding persistence document"]
    assert len(chunks) == 1
    assert len(chunks[0].embedding) == 768


def test_partial_embedding_failure_keeps_successful_vectors_for_retry(
    client,
    tmp_path,
    monkeypatch,
):
    from app.database.config import settings
    from app.embeddings.embedding_service import EmbeddingError
    from app.services.rag_ingestion_service import RAGIngestionService

    calls = []

    def embed_text(_self, text):
        calls.append(text)
        if len(calls) == 2:
            raise EmbeddingError("Gemini embedding request failed")
        return EmbeddingResult("gemini", [0.03] * 768)

    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path))
    monkeypatch.setattr(EmbeddingService, "embed_text", embed_text)
    account = register(client)
    content = " ".join(f"word{index}" for index in range(450)).encode()
    response = client.post(
        "/documents/upload",
        headers=auth_headers(account),
        files={"file": ("partial.txt", content, "text/plain")},
    )

    assert response.status_code == 201
    document_id = response.json()["document"]["id"]
    assert response.json()["document"]["status"] == "failed"
    with TestSessionLocal() as db:
        saved = db.query(DocumentChunk).filter_by(document_id=document_id).all()
        assert len(saved) == 1
        assert len(saved[0].embedding) == 768
        RAGIngestionService(db).process_document(document_id)
        document = db.get(Document, document_id)
        chunks = (
            db.query(DocumentChunk)
            .filter_by(document_id=document_id)
            .order_by(DocumentChunk.chunk_index)
            .all()
        )

    assert document.status == "completed"
    assert [chunk.chunk_index for chunk in chunks] == [0, 1]
    assert all(len(chunk.embedding) == 768 for chunk in chunks)
    assert len(calls) == 3


def test_failed_reprocessing_removes_stale_chunks(client, tmp_path, monkeypatch):
    from app.database.config import settings
    from app.documents.token_counter import GeminiTokenCounter
    from app.services.rag_ingestion_service import RAGIngestionService

    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path))
    account = register(client)
    response = client.post(
        "/documents/upload",
        headers=auth_headers(account),
        files={"file": ("repeat.txt", b"repeatable document text", "text/plain")},
    )
    document_id = response.json()["document"]["id"]

    def fail_count(_self, _text):
        raise RuntimeError("token counter unavailable")

    monkeypatch.setattr(GeminiTokenCounter, "count_tokens", fail_count)
    with TestSessionLocal() as db:
        RAGIngestionService(db).process_document(document_id)
        document = db.get(Document, document_id)
        chunk_count = db.query(DocumentChunk).filter_by(document_id=document_id).count()

    assert document.status == "failed"
    assert chunk_count == 0


def test_upload_requires_authentication(client):
    response = client.post(
        "/documents/upload",
        files={"file": ("guide.txt", b"private", "text/plain")},
    )
    assert response.status_code == 401


def test_users_only_list_their_documents_and_cannot_choose_another_assistant(client, tmp_path, monkeypatch):
    from app.database.config import settings

    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path))
    first_account = register(client, "first@example.com", "First User")
    second_account = register(client, "second@example.com", "Second User")
    first_assistant = client.get("/assistants/me", headers=auth_headers(first_account)).json()

    first_upload = client.post(
        "/documents/upload",
        headers=auth_headers(first_account),
        files={"file": ("first.txt", b"first tenant", "text/plain")},
    )
    second_upload = client.post(
        "/documents/upload",
        headers=auth_headers(second_account),
        data={"assistant_id": first_assistant["id"]},
        files={"file": ("second.txt", b"second tenant", "text/plain")},
    )

    assert first_upload.status_code == 201
    assert second_upload.status_code == 201
    assert second_upload.json()["document"]["assistant_id"] != first_assistant["id"]
    with TestSessionLocal() as db:
        first_chunks = (
            db.query(DocumentChunk)
            .filter_by(document_id=first_upload.json()["document"]["id"])
            .all()
        )
        second_chunks = (
            db.query(DocumentChunk)
            .filter_by(document_id=second_upload.json()["document"]["id"])
            .all()
        )
        assert len(first_chunks) == len(second_chunks) == 1
        assert first_chunks[0].organization_id != second_chunks[0].organization_id
        assert first_chunks[0].assistant_id == first_assistant["id"]
        assert second_chunks[0].assistant_id == second_upload.json()["document"]["assistant_id"]
    assert [item["original_filename"] for item in client.get(
        "/documents", headers=auth_headers(first_account)
    ).json()] == ["first.txt"]
    assert [item["original_filename"] for item in client.get(
        "/documents", headers=auth_headers(second_account)
    ).json()] == ["second.txt"]


def test_invalid_upload_is_rejected(client):
    account = register(client)
    response = client.post(
        "/documents/upload",
        headers=auth_headers(account),
        files={"file": ("fake.pdf", b"not a PDF", "application/pdf")},
    )
    assert response.status_code == 400


def test_upload_size_limit_is_enforced(client, tmp_path, monkeypatch):
    from app.database.config import settings

    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path))
    monkeypatch.setattr(settings, "MAX_UPLOAD_SIZE_BYTES", 4)
    account = register(client)
    response = client.post(
        "/documents/upload",
        headers=auth_headers(account),
        files={"file": ("too-large.txt", b"12345", "text/plain")},
    )

    assert response.status_code == 413
    assert list(tmp_path.rglob("*")) == []


def test_upload_removes_file_when_database_persistence_fails(client, tmp_path, monkeypatch):
    from app.database.config import settings
    from app.repositories.document_repository import DocumentRepository

    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path))
    account = register(client)

    def fail_create(*args, **kwargs):
        raise RuntimeError("simulated database failure")

    monkeypatch.setattr(DocumentRepository, "create", fail_create)
    response = client.post(
        "/documents/upload",
        headers=auth_headers(account),
        files={"file": ("will-fail.txt", b"valid text", "text/plain")},
    )

    assert response.status_code == 500
    assert not [path for path in tmp_path.rglob("*") if path.is_file()]
    assert client.get("/documents", headers=auth_headers(account)).json() == []


def test_openapi_documents_auth_and_upload_contract(client):
    schema = client.get("/openapi.json").json()

    assert "/auth/register" in schema["paths"]
    assert "/auth/login" in schema["paths"]
    assert "/auth/me" in schema["paths"]
    assert "/organizations/me" in schema["paths"]
    assert "/assistants/me" in schema["paths"]
    assert "/documents/upload" in schema["paths"]
    assert "/documents" in schema["paths"]
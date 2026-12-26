import pytest
from sqlalchemy.dialects import postgresql

from app.database.config import settings
from app.embeddings.embedding_service import EmbeddingResult, EmbeddingService
from app.models.assistant import Assistant
from app.models.document import Document
from app.models.document_chunk import DocumentChunk
from app.models.organization import Organization
from app.repositories.document_chunk_repository import DocumentChunkRepository
from conftest import TestSessionLocal


@pytest.fixture(autouse=True)
def stub_embeddings(monkeypatch, tmp_path):
    from app.documents.token_counter import GeminiTokenCounter

    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path))
    monkeypatch.setattr(GeminiTokenCounter, "count_tokens", lambda _self, text: len(text.split()))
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
            (chunk, document, 0.0)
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


def upload_text(client, account, text):
    response = client.post(
        "/documents/upload",
        headers=auth_headers(account),
        files={"file": ("tenant.txt", text.encode(), "text/plain")},
    )
    assert response.status_code == 201
    return response.json()["document"]


def test_organization_a_retrieval_never_returns_organization_b_chunks(
    client, sqlite_vector_search
):
    account_a = register(client, "org-a@example.com")
    account_b = register(client, "org-b@example.com")
    document_a = upload_text(client, account_a, "confidential organization A content")
    upload_text(client, account_b, "confidential organization B content")
    assistant_a = client.get("/assistants/me", headers=auth_headers(account_a)).json()

    response = client.post(
        f"/assistants/{assistant_a['id']}/query",
        headers=auth_headers(account_a),
        json={"question": "confidential content"},
    )

    assert response.status_code == 200
    assert [chunk["content"] for chunk in response.json()["chunks"]] == [
        "confidential organization A content"
    ]
    assert all(
        chunk["document_id"] == document_a["id"]
        for chunk in response.json()["chunks"]
    )


def test_assistant_a_retrieval_never_returns_assistant_b_chunks(
    client, sqlite_vector_search
):
    account_a = register(client, "assistant-a@example.com")
    account_b = register(client, "assistant-b@example.com")
    document_a = upload_text(client, account_a, "assistant A private content")
    document_b = upload_text(client, account_b, "assistant B private content")
    assistant_a = client.get("/assistants/me", headers=auth_headers(account_a)).json()

    response = client.post(
        f"/assistants/{assistant_a['id']}/query",
        headers=auth_headers(account_a),
        json={"question": "private content"},
    )

    assert response.status_code == 200
    returned_ids = {chunk["document_id"] for chunk in response.json()["chunks"]}
    assert returned_ids == {document_a["id"]}
    assert document_b["id"] not in returned_ids


def test_user_cannot_query_another_organizations_assistant(client):
    account_a = register(client, "owner-a@example.com")
    account_b = register(client, "owner-b@example.com")
    assistant_b = client.get("/assistants/me", headers=auth_headers(account_b)).json()

    response = client.post(
        f"/assistants/{assistant_b['id']}/query",
        headers=auth_headers(account_a),
        json={"question": "private content"},
    )

    assert response.status_code == 404


def test_request_tenant_id_manipulation_is_rejected(client):
    account_a = register(client, "tamper-a@example.com")
    account_b = register(client, "tamper-b@example.com")
    assistant_a = client.get("/assistants/me", headers=auth_headers(account_a)).json()
    assistant_b = client.get("/assistants/me", headers=auth_headers(account_b)).json()
    organization_b = client.get("/organizations/me", headers=auth_headers(account_b)).json()

    response = client.post(
        f"/assistants/{assistant_a['id']}/query",
        headers=auth_headers(account_a),
        json={
            "question": "private content",
            "assistant_id": assistant_b["id"],
            "organization_id": organization_b["id"],
        },
    )

    assert response.status_code == 422


def test_missing_or_invalid_tenant_context_fails_without_querying(client, monkeypatch):
    account = register(client, "missing-org@example.com")
    assistant = client.get("/assistants/me", headers=auth_headers(account)).json()
    calls = []
    monkeypatch.setattr(
        EmbeddingService,
        "embed_query",
        lambda _self, _text: calls.append(True),
    )

    with TestSessionLocal() as db:
        organization = db.query(Organization).filter_by(user_id=account["user"]["id"]).one()
        db.delete(organization)
        db.commit()

    missing_organization = client.post(
        f"/assistants/{assistant['id']}/query",
        headers=auth_headers(account),
        json={"question": "private content"},
    )
    invalid_assistant = client.post(
        "/assistants/999999/query",
        headers=auth_headers(account),
        json={"question": "private content"},
    )

    assert missing_organization.status_code == 404
    assert invalid_assistant.status_code == 404
    assert calls == []


def test_deleted_assistant_cannot_retrieve_its_knowledge_base(client, monkeypatch):
    account = register(client, "deleted-assistant@example.com")
    assistant = client.get("/assistants/me", headers=auth_headers(account)).json()
    calls = []
    monkeypatch.setattr(
        EmbeddingService,
        "embed_query",
        lambda _self, _text: calls.append(True),
    )

    with TestSessionLocal() as db:
        db.delete(db.get(Assistant, assistant["id"]))
        db.commit()

    response = client.post(
        f"/assistants/{assistant['id']}/query",
        headers=auth_headers(account),
        json={"question": "private content"},
    )

    assert response.status_code == 404
    assert calls == []


def test_postgres_vector_search_scopes_chunks_and_documents_before_rank_and_limit():
    statement = DocumentChunkRepository._similarity_statement(
        embedding=[0.01] * 768,
        organization_id=17,
        assistant_id=23,
        limit=5,
    )
    sql = str(statement.compile(dialect=postgresql.dialect()))
    where_start = sql.index("WHERE")
    order_start = sql.index("ORDER BY")
    limit_start = sql.index("LIMIT")
    scoped_predicates = sql[where_start:order_start]

    assert "document_chunks.organization_id =" in scoped_predicates
    assert "document_chunks.assistant_id =" in scoped_predicates
    assert "documents.organization_id =" in scoped_predicates
    assert "documents.assistant_id =" in scoped_predicates
    assert " <=> " in sql[order_start:limit_start]
    assert order_start < limit_start


@pytest.mark.parametrize("organization_id,assistant_id", [(0, 1), (1, 0), (None, 1), (1, None)])
def test_vector_search_rejects_missing_or_invalid_scope(organization_id, assistant_id):
    with pytest.raises(ValueError):
        DocumentChunkRepository._similarity_statement(
            embedding=[0.01] * 768,
            organization_id=organization_id,
            assistant_id=assistant_id,
            limit=5,
        )

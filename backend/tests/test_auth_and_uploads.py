from io import BytesIO
from zipfile import ZIP_DEFLATED, ZipFile

import pytest

from app.models.user import User
from conftest import TestSessionLocal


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
        ("guide.pdf", b"%PDF-1.7\nminimal test PDF", "application/pdf"),
        ("guide.docx", None, "application/vnd.openxmlformats-officedocument.wordprocessingml.document"),
    ],
)
def test_authenticated_upload_supports_allowed_types(client, filename, content, content_type, tmp_path, monkeypatch):
    from app.database.config import settings

    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path))
    account = register(client)
    if filename.endswith(".docx"):
        archive_bytes = BytesIO()
        with ZipFile(archive_bytes, "w", ZIP_DEFLATED) as archive:
            archive.writestr("word/document.xml", "<document/>")
        content = archive_bytes.getvalue()

    response = client.post(
        "/documents/upload",
        headers=auth_headers(account),
        files={"file": (filename, content, content_type)},
    )

    assert response.status_code == 201
    document = response.json()["document"]
    assert document["status"] == "pending_ingestion"
    assert document["original_filename"] == filename
    assert "storage_path" not in document
    assert len(client.get("/documents", headers=auth_headers(account)).json()) == 1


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
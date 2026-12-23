# Enterprise GenAI Platform

FastAPI backend foundation for account registration, tenant-owned organization and assistant records, and authenticated document uploads. Uploading a valid PDF, DOCX, or TXT file stores its extracted text and extraction metadata. Chunking and embedding remain separate from the upload endpoint.

## Requirements

- Python 3.13
- PostgreSQL with the pgvector extension available

## Setup

From the repository root in PowerShell:

```powershell
cd backend
py -3.13 -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

Create a PostgreSQL database and ensure the database role can use pgvector. Migration `20261222_0005` enables the `vector` extension if needed; a database administrator can enable it first with `CREATE EXTENSION vector;`.

Create `backend/.env` with values for your local environment (do not commit secrets):

```dotenv
DATABASE_URL=postgresql+psycopg2://USER:PASSWORD@localhost:5432/enterprise_genai
JWT_SECRET_KEY=REPLACE_WITH_A_RANDOM_SECRET_OF_AT_LEAST_32_CHARACTERS
JWT_ACCESS_TOKEN_EXPIRE_MINUTES=60
UPLOAD_DIR=uploads
MAX_UPLOAD_SIZE_BYTES=10485760
GEMINI_API_KEY=
GEMINI_EMBEDDING_MODEL=text-embedding-004
EMBEDDING_DIMENSION=768
```

Generate a signing secret locally with:

```powershell
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

`DATABASE_URL` and `JWT_SECRET_KEY` are required. The JWT secret must be at least 32 characters. `GEMINI_API_KEY` is only needed when the separate, not-upload-wired ingestion service is explicitly run.

## Migrations

Run the account/API schema migration from the `backend` directory:

```powershell
python -m alembic upgrade 20261222_0005
```

This adds nullable `users.name` and a one-assistant-per-organization constraint while retaining existing records. If existing organizations have multiple assistants, PostgreSQL rejects the constraint and rolls back rather than deleting or modifying records; resolve those duplicates deliberately before retrying.

The document extraction metadata migration can be applied independently with `python -m alembic upgrade 20261223_0007`; it does not require the pgvector server extension. After installing pgvector on the PostgreSQL server, apply all remaining migrations with `python -m alembic upgrade head`. This adds the nullable 768-dimension embedding column and merges the migration branches while keeping existing rows. The Python `pgvector` package alone does not install the PostgreSQL server extension.

## Start the API

From `backend`:

```powershell
python -m uvicorn app.main:app --reload
```

Open `http://127.0.0.1:8000/docs` for Swagger UI.

## Register, log in, and upload

1. In Swagger, call `POST /auth/register` with `name`, `email`, and a password of at least 12 characters. Registration also creates the user's organization and assistant.
2. Click **Authorize** in Swagger. The OAuth2 login form uses the email address in its **username** field and the account password in **password**. Submit to obtain and apply the bearer token.
3. Call `GET /auth/me`, `GET /organizations/me`, and `GET /assistants/me` to inspect the authenticated account's records.
4. Call `POST /documents/upload` with one PDF, DOCX, or UTF-8 TXT file. The API selects the caller's assistant automatically; no user, organization, or assistant ID is accepted for routing.
5. Call `GET /documents` to list only that user's documents. Successful uploads return status `completed` after extraction; extraction failures return the stored document with status `failed` and a safe error message.

Uploads are limited by `MAX_UPLOAD_SIZE_BYTES` (10 MiB by default). File extension and basic file structure are checked before storage. Extraction runs synchronously during upload and can increase upload response time. The extracted text and metadata are stored internally for later processing; they are not included in the document API response. Extraction success does not mean the document has been chunked or indexed.

## Document text extraction

The reusable extraction service in `backend/app/documents/text_extractor.py` supports PDF, DOCX, and TXT files. It validates each file against its extension and extracts PDF pages with PyMuPDF, DOCX paragraphs and tables with `python-docx`, and text files with Python's built-in decoding support (UTF-8, BOM-marked UTF-16, and Windows-1252 fallback). Extraction results include the text and format-specific metadata; PDF page text and DOCX block positions are retained for downstream processing.

Scanned/image-only PDFs require OCR and are marked as failed with a clear error; OCR is not implemented. Empty, encrypted, corrupted, and unsupported documents also produce clear extraction errors. Extraction results are stored on upload and reused by the existing RAG ingestion service, avoiding a second extraction. Chunking and embeddings remain separate steps.

Run the extraction tests from `backend`:

```powershell
python -m pytest tests/test_text_extractor.py
```

## Tests

From `backend`:

```powershell
python -m pytest
```

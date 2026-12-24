# Enterprise GenAI Platform

FastAPI backend foundation for account registration, tenant-owned organization and assistant records, authenticated document uploads, text extraction, and structure-aware chunking. Uploading a valid PDF, DOCX, or TXT file stores its extracted text, extraction metadata, and generated chunks. Embeddings, vector storage, retrieval, and generation are not part of the upload pipeline.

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
GEMINI_TOKENIZER_MODEL=gemini-3.8-flash
EMBEDDING_DIMENSION=768
CHUNK_SIZE_TOKENS=400
CHUNK_OVERLAP_TOKENS=60
```

Generate a signing secret locally with:

```powershell
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

`DATABASE_URL` and `JWT_SECRET_KEY` are required. The JWT secret must be at least 32 characters. Successful upload processing also requires `GEMINI_API_KEY`: the chunker sends candidate chunk text to the Gemini `countTokens` endpoint using `GEMINI_TOKENIZER_MODEL` (default `gemini-3.8-flash`). `text-embedding-004` does not expose this endpoint, so tokenizer-model counts are an explicit approximation for the embedding model. Token counting failures are surfaced as document processing failures.

`CHUNK_SIZE_TOKENS` and `CHUNK_OVERLAP_TOKENS` default to 400 and 60, measured using `GEMINI_TOKENIZER_MODEL`. The overlap is selected from word-boundary-aligned suffixes and can be slightly below 60 tokens because the Gemini endpoint returns a count, not token boundaries. The chunker verifies each final chunk against the tokenizer model's count and never emits a chunk over the configured size.

## Migrations

Run the account/API schema migration from the `backend` directory:

```powershell
python -m alembic upgrade 20261222_0005
```

This adds nullable `users.name` and a one-assistant-per-organization constraint while retaining existing records. If existing organizations have multiple assistants, PostgreSQL rejects the constraint and rolls back rather than deleting or modifying records; resolve those duplicates deliberately before retrying.

The document extraction metadata migration can be applied independently with `python -m alembic upgrade 20261223_0007`; it does not require the pgvector server extension. After installing pgvector on the PostgreSQL server, apply all remaining migrations with `python -m alembic upgrade head`. This adds the nullable 768-dimension embedding column and merges the migration branches while keeping existing rows. The Python `pgvector` package alone does not install the PostgreSQL server extension. The chunk metadata migration backfills organization and assistant IDs from each existing document; legacy chunks retain a null token count because their original tokenization is unknown.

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
5. Call `GET /documents` to list only that user's documents. Successful uploads return status `completed` after extraction and chunking; extraction or chunking failures return the stored document with status `failed` and an error message.

Uploads are limited by `MAX_UPLOAD_SIZE_BYTES` (10 MiB by default). File extension and basic file structure are checked before storage. Extraction and chunking run synchronously during upload and can increase upload response time. The extracted text, metadata, and chunks are stored internally; they are not included in the document API response. `completed` means extraction and chunk persistence both succeeded; either stage failing results in `failed` and leaves no stale chunks.

## Document text extraction

The reusable extraction service in `backend/app/documents/text_extractor.py` supports PDF, DOCX, and TXT files. It validates each file against its extension and extracts PDF pages with PyMuPDF, DOCX paragraphs and tables with `python-docx`, and text files with Python's built-in decoding support (UTF-8, BOM-marked UTF-16, and Windows-1252 fallback). Extraction results include the text and format-specific metadata; PDF page text and DOCX block positions and paragraph styles are retained for chunking.

Scanned/image-only PDFs require OCR and are marked as failed with a clear error; OCR is not implemented. Empty, encrypted, corrupted, and unsupported documents also produce clear extraction errors. The chunker groups paragraphs within sections where possible, splits oversized content at sentence and then word boundaries, and preserves PDF page ranges and available headings. Reprocessing replaces the document's prior chunks. No embeddings or vector writes occur in this stage.

The Gemini token counter is isolated in `backend/app/documents/token_counter.py`. Automated tests mock its HTTP endpoint and verify that the configured tokenizer model is selected; they do not make a live model call. The counter model is intentionally separate from the embedding model because the configured `text-embedding-004` endpoint returns 404 for `countTokens`. Counts therefore match the tokenizer model, not necessarily the embedding model. If the configured counter model rejects the `countTokens` request, the document is marked failed rather than silently falling back to character counts.

Run the backend tests from `backend`:

```powershell
python -m pytest
```

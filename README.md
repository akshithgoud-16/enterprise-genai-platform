# Enterprise GenAI Platform

FastAPI backend for account registration, tenant-owned organization and assistant records, authenticated document uploads, text extraction, structure-aware chunking, Gemini-backed vector storage, and authenticated assistant-scoped vector retrieval. Uploading a valid PDF, DOCX, or TXT file stores its extracted text, extraction metadata, chunks, and 768-dimensional embeddings in PostgreSQL with pgvector. Text generation is not implemented.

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
GEMINI_EMBEDDING_MODEL=gemini-embedding-001
GEMINI_TOKENIZER_MODEL=gemini-3.8-flash
LLM_PROVIDER=gemini
LLM_MODEL=gemini-3.8-flash
EMBEDDING_DIMENSION=768
CHUNK_SIZE_TOKENS=400
CHUNK_OVERLAP_TOKENS=60
```

Generate a signing secret locally with:

```powershell
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

`DATABASE_URL` and `JWT_SECRET_KEY` are required. The JWT secret must be at least 32 characters. Successful upload processing and answer generation require `GEMINI_API_KEY`. The chunker sends candidate chunk text to the Gemini `countTokens` endpoint using `GEMINI_TOKENIZER_MODEL` (default `gemini-3.8-flash`). Token counts therefore come from the tokenizer model and are an approximation for the embedding model. Token counting and embedding failures are surfaced as document processing failures. `LLM_PROVIDER` and `LLM_MODEL` configure answer generation (defaults: `gemini` and `gemini-3.8-flash`).

`CHUNK_SIZE_TOKENS` and `CHUNK_OVERLAP_TOKENS` default to 400 and 60, measured using `GEMINI_TOKENIZER_MODEL`. The overlap is selected from word-boundary-aligned suffixes and can be slightly below 60 tokens because the Gemini endpoint returns a count, not token boundaries. The chunker verifies each final chunk against the tokenizer model's count and never emits a chunk over the configured size.

## Migrations

From the `backend` directory, apply all migrations, including the pgvector embedding column and the unique document/chunk position constraint:

```powershell
python -m alembic upgrade head
```

Migration `20261222_0006` creates the nullable `VECTOR(768)` embedding column and enables the PostgreSQL `vector` extension; migration `20261225_0010` prevents duplicate chunk positions within a document. The migrations retain existing chunks. The chunk metadata migration backfills organization and assistant IDs from each document; legacy chunks retain a null token count and null embedding until reprocessed. The Python `pgvector` package does not install the PostgreSQL server extension.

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
4. Call `POST /documents/upload` with one PDF, DOCX, or UTF-8 TXT file. The API selects the caller's assistant automatically; no user, organization, or assistant ID is accepted for routing. Extraction, chunking, Gemini embedding, and vector persistence run synchronously before the response is returned.
5. Call `GET /documents` to list only that user's documents. Successful uploads return status `completed` after extraction, chunking, embedding generation, and vector persistence; any processing failure returns the stored document with status `failed` and an error message.
6. Call `POST /assistants/{assistant_id}/query` with `{"question":"...","limit":5}` to retrieve the most similar chunks. The authenticated user's organization and assistant ownership are resolved on the backend; request-supplied tenant IDs are rejected. The PostgreSQL vector query constrains both the chunk and its document to that organization and assistant before ranking and limiting results.
7. Call `POST /assistants/{assistant_id}/answer` with the same request body to generate an answer from only those retrieved chunks. The response includes source metadata (document name, page range when available, chunk index, and similarity). If retrieval returns no chunks, the API reports that the information is not available in uploaded documents without calling Gemini.

Uploads are limited by `MAX_UPLOAD_SIZE_BYTES` (10 MiB by default). File extension and basic file structure are checked before storage. Processing is synchronous during upload and can increase response time. The extracted text, metadata, chunks, and embeddings are stored internally; they are not included in the document API response. Successfully persisted embeddings from a partially failed embedding run are retained and reused on a retry.

To verify stored vectors in PostgreSQL, run:

```sql
SELECT document_id, chunk_index, vector_dims(embedding) AS dimensions
FROM document_chunks
WHERE embedding IS NOT NULL
ORDER BY document_id, chunk_index;
```

Each stored vector should report `768` dimensions.

## Document text extraction

The reusable extraction service in `backend/app/documents/text_extractor.py` supports PDF, DOCX, and TXT files. It validates each file against its extension and extracts PDF pages with PyMuPDF, DOCX paragraphs and tables with `python-docx`, and text files with Python's built-in decoding support (UTF-8, BOM-marked UTF-16, and Windows-1252 fallback). Extraction results include the text and format-specific metadata; PDF page text and DOCX block positions and paragraph styles are retained for chunking.

Scanned/image-only PDFs require OCR and are marked as failed with a clear error; OCR is not implemented. Empty, encrypted, corrupted, and unsupported documents also produce clear extraction errors. The chunker groups paragraphs within sections where possible, splits oversized content at sentence and then word boundaries, and preserves PDF page ranges and available headings. Document and query embeddings are generated by the separate `backend/app/embeddings/embedding_service.py` service through Google's Gemini `embedContent` API using `gemini-embedding-001` by default, with retrieval-document and retrieval-query task types respectively and a 768-dimensional output. `text-embedding-004` was shut down on January 14, 2026. This text-only model remains available and supports the existing 768-dimensional schema. Transient network errors, HTTP 429 responses, and server errors are retried up to three attempts with backoff. Embeddings are written alongside each chunk. Reprocessing reuses vectors for unchanged chunk text and model, while a unique database constraint prevents duplicate chunk positions.

The Gemini token counter is isolated in `backend/app/documents/token_counter.py`. Automated tests mock both token counting and embedding HTTP calls; they do not require a real API key or make live model calls. Counts match the tokenizer model, not necessarily the embedding model. If token counting or embedding fails, the document is marked failed rather than silently falling back. If a database already contains vectors from `text-embedding-004`, reprocess those documents so the new model replaces the old embeddings before using them together.

Run the backend tests from `backend`:

```powershell
python -m pytest
```

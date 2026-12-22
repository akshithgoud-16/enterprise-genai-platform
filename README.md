# Enterprise GenAI Platform

FastAPI backend foundation for account registration, tenant-owned organization and assistant records, and authenticated document uploads. Uploaded files are stored with status `pending_ingestion`; extraction, chunking, and embedding are not run by the upload endpoint.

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

After installing the pgvector extension on the PostgreSQL server, apply the vector-storage migration with `python -m alembic upgrade head`. This adds a nullable 768-dimension embedding column and keeps the existing chunk rows. The Python `pgvector` package alone does not install the PostgreSQL server extension.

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
5. Call `GET /documents` to list only that user's documents.

Uploads are limited by `MAX_UPLOAD_SIZE_BYTES` (10 MiB by default). File extension and basic file structure are checked before storage. Successful uploads return `pending_ingestion`, not `ready` or `indexed`, because the upload endpoint does not run the full RAG ingestion pipeline.

## Tests

From `backend`:

```powershell
python -m pytest
```

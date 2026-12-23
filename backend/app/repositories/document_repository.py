from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.document import Document


class DocumentRepository:
    def __init__(self, db: Session):
        self.db = db

    def create(
        self,
        *,
        organization_id: int,
        assistant_id: int,
        source_type: str,
        original_filename: str,
        storage_path: str,
        mime_type: str | None,
    ) -> Document:
        document = Document(
            organization_id=organization_id,
            assistant_id=assistant_id,
            source_type=source_type,
            original_filename=original_filename,
            storage_path=storage_path,
            mime_type=mime_type,
            status="pending_ingestion",
        )
        self.db.add(document)
        self.db.flush()
        return document

    def get_by_id(self, document_id: int) -> Document | None:
        return self.db.get(Document, document_id)

    def list_by_assistant_id(self, assistant_id: int) -> list[Document]:
        statement = (
            select(Document)
            .where(Document.assistant_id == assistant_id)
            .order_by(Document.created_at.desc(), Document.id.desc())
        )
        return list(self.db.scalars(statement).all())

    def update_status(
        self,
        document: Document,
        *,
        status: str,
        extracted_text: str | None = None,
        extraction_metadata: dict[str, Any] | None = None,
        processing_error: str | None = None,
    ) -> Document:
        document.status = status
        document.extracted_text = extracted_text
        document.extraction_metadata = extraction_metadata
        document.processing_error = processing_error
        self.db.flush()
        return document

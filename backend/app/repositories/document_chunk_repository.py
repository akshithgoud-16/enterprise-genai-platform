from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models.document_chunk import DocumentChunk


class DocumentChunkRepository:
    def __init__(self, db: Session):
        self.db = db

    def create(
        self,
        *,
        document_id: int,
        organization_id: int,
        assistant_id: int,
        chunk_index: int,
        content: str,
        token_count: int,
        page_start: int | None,
        page_end: int | None,
        section: str | None,
        vector_point_id: str | None = None,
        embedding_provider: str | None = None,
        embedding: list[float] | None = None,
    ) -> DocumentChunk:
        chunk = DocumentChunk(
            document_id=document_id,
            organization_id=organization_id,
            assistant_id=assistant_id,
            chunk_index=chunk_index,
            content=content,
            token_count=token_count,
            page_start=page_start,
            page_end=page_end,
            section=section,
            vector_point_id=vector_point_id,
            embedding_provider=embedding_provider,
            embedding=embedding,
        )
        self.db.add(chunk)
        self.db.flush()
        return chunk

    def list_for_document(self, document_id: int) -> list[DocumentChunk]:
        statement = (
            select(DocumentChunk)
            .where(DocumentChunk.document_id == document_id)
            .order_by(DocumentChunk.chunk_index)
        )
        return list(self.db.scalars(statement).all())

    def delete_for_document(self, document_id: int) -> None:
        self.db.execute(
            delete(DocumentChunk).where(DocumentChunk.document_id == document_id)
        )

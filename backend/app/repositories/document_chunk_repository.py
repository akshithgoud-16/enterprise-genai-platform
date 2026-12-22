from sqlalchemy.orm import Session

from app.models.document_chunk import DocumentChunk


class DocumentChunkRepository:
    def __init__(self, db: Session):
        self.db = db

    def create(
        self,
        *,
        document_id: int,
        chunk_index: int,
        content: str,
        vector_point_id: str | None,
        embedding_provider: str,
        embedding: list[float] | None = None,
    ) -> DocumentChunk:
        chunk = DocumentChunk(
            document_id=document_id,
            chunk_index=chunk_index,
            content=content,
            vector_point_id=vector_point_id,
            embedding_provider=embedding_provider,
            embedding=embedding,
        )
        self.db.add(chunk)
        self.db.flush()
        return chunk

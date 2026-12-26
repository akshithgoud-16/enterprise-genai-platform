from sqlalchemy.orm import Session

from app.embeddings.embedding_service import EmbeddingService
from app.repositories.document_chunk_repository import DocumentChunkRepository
from app.schemas.assistant import RetrievedChunk


class AssistantRetrievalService:
    def __init__(
        self,
        db: Session,
        embedding_service: EmbeddingService | None = None,
    ):
        self.embedding_service = embedding_service or EmbeddingService()
        self.document_chunks = DocumentChunkRepository(db)

    def retrieve(
        self,
        *,
        question: str,
        organization_id: int,
        assistant_id: int,
        limit: int,
    ) -> list[RetrievedChunk]:
        if (
            not isinstance(organization_id, int)
            or organization_id <= 0
            or not isinstance(assistant_id, int)
            or assistant_id <= 0
        ):
            raise ValueError("A valid organization and assistant scope is required")

        query_embedding = self.embedding_service.embed_query(question).vector
        matches = self.document_chunks.search_similar(
            embedding=query_embedding,
            organization_id=organization_id,
            assistant_id=assistant_id,
            limit=limit,
        )
        return [
            RetrievedChunk(
                content=chunk.content,
                document_id=chunk.document_id,
                document_name=document.original_filename,
                page_start=chunk.page_start,
                page_end=chunk.page_end,
                chunk_index=chunk.chunk_index,
                similarity=1.0 - distance,
            )
            for chunk, document, distance in matches
        ]

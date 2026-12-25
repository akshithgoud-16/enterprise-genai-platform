from sqlalchemy.orm import Session

from app.documents.chunker import TextChunk
from app.embeddings.embedding_service import EmbeddingService
from app.models.document import Document
from app.repositories.document_chunk_repository import DocumentChunkRepository


class ChunkEmbeddingService:
    def __init__(
        self,
        db: Session,
        embedding_service: EmbeddingService | None = None,
    ):
        self.db = db
        self.document_chunk_repository = DocumentChunkRepository(db)
        self.embedding_service = embedding_service or EmbeddingService()

    def store_chunks(self, document: Document, chunks: list[TextChunk]) -> None:
        existing_chunks = self.document_chunk_repository.list_for_document(document.id)
        existing_by_content = {
            chunk.content: chunk.embedding
            for chunk in existing_chunks
            if (
                chunk.embedding is not None
                and chunk.embedding_provider == self.embedding_service.provider_identity
            )
        }
        desired = {index: chunk.content for index, chunk in enumerate(chunks)}

        for existing in existing_chunks:
            if (
                desired.get(existing.chunk_index) != existing.content
                or existing.embedding is None
                or existing.embedding_provider != self.embedding_service.provider_identity
            ):
                self.db.delete(existing)
        self.db.commit()

        current_by_index = {
            chunk.chunk_index: chunk
            for chunk in self.document_chunk_repository.list_for_document(document.id)
        }
        vectors_by_content = dict(existing_by_content)

        for chunk_index, chunk in enumerate(chunks):
            current = current_by_index.get(chunk_index)
            if current is not None:
                current.token_count = chunk.token_count
                current.page_start = chunk.page_start
                current.page_end = chunk.page_end
                current.section = chunk.section
                self.db.commit()
                continue

            vector = vectors_by_content.get(chunk.content)
            if vector is None:
                result = self.embedding_service.embed_text(chunk.content)
                vector = result.vector
                vectors_by_content[chunk.content] = vector

            self.document_chunk_repository.create(
                document_id=document.id,
                organization_id=document.organization_id,
                assistant_id=document.assistant_id,
                chunk_index=chunk_index,
                content=chunk.content,
                token_count=chunk.token_count,
                page_start=chunk.page_start,
                page_end=chunk.page_end,
                section=chunk.section,
                embedding=vector,
                embedding_provider=self.embedding_service.provider_identity,
            )
            self.db.commit()

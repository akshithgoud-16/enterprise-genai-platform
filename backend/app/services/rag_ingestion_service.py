from __future__ import annotations

from sqlalchemy.orm import Session

from app.documents.chunker import TextChunker
from app.documents.text_extractor import TextExtractor
from app.embeddings.embedding_service import EmbeddingService
from app.models.document import Document
from app.repositories.document_chunk_repository import DocumentChunkRepository
from app.repositories.document_repository import DocumentRepository


class RAGIngestionService:
    def __init__(self, db: Session):
        self.db = db
        self.document_repository = DocumentRepository(db)
        self.document_chunk_repository = DocumentChunkRepository(db)
        self.text_extractor = TextExtractor()
        self.chunker = TextChunker()
        self.embedding_service = EmbeddingService()

    def process_document(self, document_id: int) -> None:
        document = self.document_repository.get_by_id(document_id)
        if document is None:
            return

        try:
            self.document_repository.update_status(
                document,
                status="processing",
                extracted_text=document.extracted_text,
                extraction_metadata=document.extraction_metadata,
            )
            self.db.commit()

            extracted_text = self._extract_text(document)
            chunks = self.chunker.chunk_text(extracted_text)
            if not chunks:
                raise ValueError("No chunks were produced from the document text")

            embeddings = self.embedding_service.embed_texts(chunks)
            for chunk_index, (chunk_text, embedding) in enumerate(zip(chunks, embeddings)):
                self.document_chunk_repository.create(
                    document_id=document.id,
                    chunk_index=chunk_index,
                    content=chunk_text,
                    vector_point_id=None,
                    embedding_provider=embedding.provider,
                    embedding=embedding.vector,
                )

            self.document_repository.update_status(
                document,
                status="indexed",
                extracted_text=extracted_text,
                extraction_metadata=document.extraction_metadata,
                processing_error=None,
            )
            self.db.commit()

        except Exception as exc:
            self.db.rollback()
            document = self.document_repository.get_by_id(document_id)
            if document is None:
                return

            self.document_repository.update_status(
                document,
                status="failed",
                extracted_text=document.extracted_text,
                extraction_metadata=document.extraction_metadata,
                processing_error=str(exc),
            )
            self.db.commit()

    def _extract_text(self, document: Document) -> str:
        if document.extracted_text is not None:
            return document.extracted_text
        return self.text_extractor.extract(document.storage_path, document.source_type).text

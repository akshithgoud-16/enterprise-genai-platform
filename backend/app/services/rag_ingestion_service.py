from __future__ import annotations

from sqlalchemy.orm import Session

from app.documents.chunker import TextChunker
from app.documents.text_extractor import TextExtractor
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
            self.document_chunk_repository.delete_for_document(document.id)
            chunks = self.chunker.chunk_document(
                extracted_text,
                document.extraction_metadata,
                document.source_type,
            )
            if not chunks:
                raise ValueError("No chunks were produced from the document text")

            for chunk_index, chunk in enumerate(chunks):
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
                )

            self.document_repository.update_status(
                document,
                status="completed",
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

            self.document_chunk_repository.delete_for_document(document_id)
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

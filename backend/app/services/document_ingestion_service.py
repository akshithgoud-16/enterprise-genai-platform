import logging
from pathlib import Path
from io import BytesIO
from zipfile import BadZipFile, ZipFile
from uuid import uuid4

from fastapi import UploadFile
from sqlalchemy.orm import Session

from app.database.config import settings
from app.documents.text_extractor import DocumentExtractionError, TextExtractor
from app.documents.chunker import TextChunker
from app.models.user import User
from app.repositories.assistant_repository import AssistantRepository
from app.repositories.document_chunk_repository import DocumentChunkRepository
from app.repositories.document_repository import DocumentRepository
from app.repositories.organization_repository import OrganizationRepository

logger = logging.getLogger(__name__)


class DocumentUploadError(ValueError):
    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.status_code = status_code


class DocumentIngestionService:
    def __init__(self, db: Session, upload_root: Path | None = None):
        self.db = db
        self.upload_root = upload_root or Path(settings.UPLOAD_DIR)
        self.assistant_repository = AssistantRepository(db)
        self.document_repository = DocumentRepository(db)
        self.organization_repository = OrganizationRepository(db)
        self.text_extractor = TextExtractor()
        self.chunker = TextChunker()
        self.document_chunk_repository = DocumentChunkRepository(db)

    def create_document(self, *, user: User, file: UploadFile):
        organization = self.organization_repository.get_by_user_id(user.id)
        if organization is None:
            raise DocumentUploadError("Organization not found for this account", 409)

        assistant = self.assistant_repository.get_by_organization_id(organization.id)
        if assistant is None:
            raise DocumentUploadError("Assistant not found for this account", 409)

        original_filename = Path(file.filename or "").name
        suffix = Path(original_filename).suffix.lower()
        source_types = {".pdf": "pdf", ".docx": "docx", ".txt": "txt"}
        if suffix not in source_types:
            raise DocumentUploadError("Only PDF, DOCX, and TXT files are supported", 415)
        if not original_filename or len(original_filename) > 255:
            raise DocumentUploadError("Filename must be between 1 and 255 characters")

        if file.size is not None and file.size > settings.MAX_UPLOAD_SIZE_BYTES:
            raise DocumentUploadError("File exceeds the configured upload limit", 413)
        file_bytes = file.file.read(settings.MAX_UPLOAD_SIZE_BYTES + 1)
        if len(file_bytes) > settings.MAX_UPLOAD_SIZE_BYTES:
            raise DocumentUploadError("File exceeds the configured upload limit", 413)
        self._validate_file_contents(suffix, file_bytes)

        storage_directory = (
            self.upload_root
            / f"organization_{organization.id}"
            / f"assistant_{assistant.id}"
        )
        storage_directory.mkdir(parents=True, exist_ok=True)
        storage_path = storage_directory / f"{uuid4().hex}{suffix}"

        file_created = False
        try:
            with storage_path.open("xb") as stored_file:
                file_created = True
                stored_file.write(file_bytes)
            document = self.document_repository.create(
                organization_id=organization.id,
                assistant_id=assistant.id,
                source_type=source_types[suffix],
                original_filename=original_filename,
                storage_path=str(storage_path.resolve()),
                mime_type=file.content_type,
            )
            document.status = "processing"
            self.db.commit()
        except Exception:
            self.db.rollback()
            if file_created:
                try:
                    storage_path.unlink(missing_ok=True)
                except OSError:
                    pass
            raise

        self.db.refresh(document)
        document_id = document.id

        try:
            extraction = self.text_extractor.extract(
                storage_path,
                document.source_type,
            )
        except DocumentExtractionError as exc:
            self._mark_failed(document_id, str(exc))
        except Exception:
            self.db.rollback()
            logger.exception("Unexpected extraction failure for document %s", document_id)
            self._mark_failed(document_id, "Document extraction failed unexpectedly.")
        else:
            extraction_metadata = {
                **extraction.metadata,
                "filename": original_filename,
            }
            try:
                self.document_chunk_repository.delete_for_document(document.id)
                chunks = self.chunker.chunk_document(
                    extraction.text,
                    extraction_metadata,
                    document.source_type,
                )
                if not chunks:
                    raise ValueError("No chunks were produced from the extracted document text")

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
                    extracted_text=extraction.text,
                    extraction_metadata=extraction_metadata,
                    processing_error=None,
                )
                self.db.commit()
            except Exception as exc:
                self.db.rollback()
                logger.exception("Chunking failed for document %s", document_id)
                self._mark_failed(
                    document_id,
                    f"Document chunking failed: {exc}",
                    extracted_text=extraction.text,
                    extraction_metadata=extraction_metadata,
                )
        self.db.refresh(document)
        return document

    def _mark_failed(
        self,
        document_id: int,
        message: str,
        *,
        extracted_text: str | None = None,
        extraction_metadata: dict | None = None,
    ) -> None:
        document = self.document_repository.get_by_id(document_id)
        if document is None:
            raise RuntimeError("Uploaded document disappeared during processing.")
        self.document_chunk_repository.delete_for_document(document_id)
        self.document_repository.update_status(
            document,
            status="failed",
            extracted_text=extracted_text,
            extraction_metadata=extraction_metadata,
            processing_error=message,
        )
        self.db.commit()

    @staticmethod
    def _validate_file_contents(suffix: str, file_bytes: bytes) -> None:
        if not file_bytes:
            raise DocumentUploadError("The uploaded file is empty")
        if suffix == ".pdf" and b"%PDF-" not in file_bytes[:1024]:
            raise DocumentUploadError("The uploaded file is not a valid PDF")
        if suffix == ".docx":
            try:
                with ZipFile(BytesIO(file_bytes)) as archive:
                    entries = archive.infolist()
                    uncompressed_size = sum(entry.file_size for entry in entries)
                    if (
                        "word/document.xml" not in archive.namelist()
                        or uncompressed_size > settings.MAX_UPLOAD_SIZE_BYTES * 10
                    ):
                        raise DocumentUploadError("The uploaded file is not a valid DOCX document")
            except BadZipFile as exc:
                raise DocumentUploadError("The uploaded file is not a valid DOCX document") from exc

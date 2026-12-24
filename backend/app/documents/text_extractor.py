from __future__ import annotations

import codecs
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol


class DocumentExtractionError(RuntimeError):
    """Base exception for expected document extraction failures."""


class UnsupportedDocumentTypeError(DocumentExtractionError):
    pass


class CorruptedDocumentError(DocumentExtractionError):
    pass


class EmptyDocumentError(DocumentExtractionError):
    pass


class PasswordProtectedDocumentError(DocumentExtractionError):
    pass


class OCRRequiredError(DocumentExtractionError):
    pass


@dataclass(frozen=True)
class DocumentExtractionResult:
    text: str
    metadata: dict[str, Any]


class _FileExtractor(Protocol):
    file_type: str
    extraction_method: str

    def extract(self, path: Path) -> DocumentExtractionResult: ...


def _result(
    path: Path,
    file_type: str,
    extraction_method: str,
    text: str,
    **metadata: Any,
) -> DocumentExtractionResult:
    return DocumentExtractionResult(
        text=text,
        metadata={
            "filename": path.name,
            "file_type": file_type,
            "extraction_method": extraction_method,
            **metadata,
        },
    )


class _PdfExtractor:
    file_type = "pdf"
    extraction_method = "pymupdf"

    def extract(self, path: Path) -> DocumentExtractionResult:
        try:
            import pymupdf
        except ImportError as exc:
            raise DocumentExtractionError("PDF extraction requires PyMuPDF.") from exc

        try:
            document = pymupdf.open(path)
        except (pymupdf.FileDataError, pymupdf.EmptyFileError, OSError, RuntimeError, ValueError):
            raise CorruptedDocumentError("The PDF file is invalid or corrupted.") from None

        try:
            with document:
                if document.needs_pass:
                    raise PasswordProtectedDocumentError("The PDF is password-protected.")
                if not document.page_count:
                    raise EmptyDocumentError("The PDF contains no pages.")

                pages: list[dict[str, Any]] = []
                contains_images = False
                for page_number, page in enumerate(document, start=1):
                    page_text = page.get_text("text", sort=True).strip()
                    pages.append({"page_number": page_number, "text": page_text})
                    contains_images = contains_images or bool(page.get_images(full=True))
        except DocumentExtractionError:
            raise
        except (pymupdf.FileDataError, OSError, RuntimeError, ValueError):
            raise CorruptedDocumentError("Text could not be extracted from the PDF.") from None

        text = "\n\n".join(page["text"] for page in pages if page["text"])
        if not text:
            if contains_images:
                raise OCRRequiredError(
                    "This PDF contains images but no extractable text. OCR is required."
                )
            raise EmptyDocumentError("The PDF contains no extractable text.")

        return _result(
            path,
            self.file_type,
            self.extraction_method,
            text,
            page_count=len(pages),
            pages=pages,
        )


class _DocxExtractor:
    file_type = "docx"
    extraction_method = "python-docx"

    def extract(self, path: Path) -> DocumentExtractionResult:
        try:
            from docx import Document
            from docx.document import Document as DocumentType
            from docx.table import Table
            from docx.text.paragraph import Paragraph
            from lxml.etree import XMLSyntaxError
            from docx.opc.exceptions import PackageNotFoundError
        except ImportError as exc:
            raise DocumentExtractionError("DOCX extraction requires python-docx.") from exc

        try:
            with zipfile.ZipFile(path) as archive:
                entries = set(archive.namelist())
                if (
                    "[Content_Types].xml" not in entries
                    or "word/document.xml" not in entries
                    or archive.testzip() is not None
                ):
                    raise CorruptedDocumentError("The DOCX file is invalid or corrupted.")
            document: DocumentType = Document(path)
            blocks: list[dict[str, Any]] = []
            text_blocks: list[str] = []
            paragraph_index = 0
            table_index = 0

            for block_index, block in enumerate(document.iter_inner_content()):
                if isinstance(block, Paragraph):
                    paragraph_index += 1
                    paragraph_text = block.text.strip()
                    if paragraph_text:
                        blocks.append(
                            {
                                "position": block_index,
                                "type": "paragraph",
                                "paragraph_index": paragraph_index,
                                "style": block.style.name,
                                "text": paragraph_text,
                            }
                        )
                        text_blocks.append(paragraph_text)
                elif isinstance(block, Table):
                    table_index += 1
                    rows = [
                        [cell.text.strip() for cell in row.cells]
                        for row in block.rows
                    ]
                    table_text = "\n".join(
                        " | ".join(cell for cell in row)
                        for row in rows
                        if any(row)
                    )
                    if table_text:
                        blocks.append(
                            {
                                "position": block_index,
                                "type": "table",
                                "table_index": table_index,
                                "rows": rows,
                                "text": table_text,
                            }
                        )
                        text_blocks.append(f"Table {table_index}:\n{table_text}")
        except CorruptedDocumentError:
            raise
        except (
            zipfile.BadZipFile,
            PackageNotFoundError,
            XMLSyntaxError,
            KeyError,
            OSError,
            ValueError,
        ) as exc:
            raise CorruptedDocumentError("The DOCX file is invalid or corrupted.") from None

        text = "\n\n".join(text_blocks)
        if not text:
            raise EmptyDocumentError("The DOCX document contains no text.")

        return _result(
            path,
            self.file_type,
            self.extraction_method,
            text,
            blocks=blocks,
        )


class _TxtExtractor:
    file_type = "txt"
    extraction_method = "python-text"

    def extract(self, path: Path) -> DocumentExtractionResult:
        try:
            content = path.read_bytes()
        except OSError:
            raise DocumentExtractionError("The TXT file could not be read.") from None

        encoding = self._detect_encoding(content)
        try:
            text = content.decode(encoding).replace("\r\n", "\n").replace("\r", "\n")
        except UnicodeDecodeError:
            raise DocumentExtractionError(
                "The TXT file encoding is unsupported. Use UTF-8 or a common Windows encoding."
            ) from None

        if "\0" in text:
            raise DocumentExtractionError("The TXT file contains binary data, not supported text.")
        text = text.strip()
        if not text:
            raise EmptyDocumentError("The TXT file contains no text.")

        return _result(path, self.file_type, self.extraction_method, text, encoding=encoding)

    @staticmethod
    def _detect_encoding(content: bytes) -> str:
        if content.startswith(codecs.BOM_UTF8):
            return "utf-8-sig"
        if content.startswith(codecs.BOM_UTF16_LE) or content.startswith(codecs.BOM_UTF16_BE):
            return "utf-16"
        try:
            content.decode("utf-8")
            return "utf-8"
        except UnicodeDecodeError:
            return "cp1252"


class TextExtractor:
    """Identify, validate, and extract supported document formats."""

    _extractors: dict[str, _FileExtractor] = {
        "pdf": _PdfExtractor(),
        "docx": _DocxExtractor(),
        "txt": _TxtExtractor(),
    }
    _extension_types = {".pdf": "pdf", ".docx": "docx", ".txt": "txt"}

    def extract(
        self,
        storage_path: str | Path,
        source_type: str | None = None,
    ) -> DocumentExtractionResult:
        path = Path(storage_path)
        file_type = self._identify_file_type(path, source_type)
        return self._extractors[file_type].extract(path)

    def _identify_file_type(self, path: Path, source_type: str | None) -> str:
        extension_type = self._extension_types.get(path.suffix.lower())
        normalized_source_type = (source_type or "").lower().strip()
        if normalized_source_type == "text":
            normalized_source_type = "txt"

        if extension_type is None:
            raise UnsupportedDocumentTypeError(
                f"Unsupported document extension: {path.suffix or '(none)'}."
            )
        if normalized_source_type and normalized_source_type != extension_type:
            raise UnsupportedDocumentTypeError(
                "The document type does not match its filename extension."
            )

        try:
            with path.open("rb") as file:
                header = file.read(1024)
        except OSError:
            raise DocumentExtractionError("The document file could not be read.") from None

        if extension_type == "pdf":
            if b"%PDF-" not in header:
                raise CorruptedDocumentError("The PDF file is invalid or corrupted.")
        elif extension_type == "docx":
            if not zipfile.is_zipfile(path):
                raise CorruptedDocumentError("The DOCX file is invalid or corrupted.")
            try:
                with zipfile.ZipFile(path) as archive:
                    entries = set(archive.namelist())
            except (OSError, zipfile.BadZipFile):
                raise CorruptedDocumentError("The DOCX file is invalid or corrupted.") from None
            if "[Content_Types].xml" not in entries or "word/document.xml" not in entries:
                raise CorruptedDocumentError("The DOCX file is invalid or corrupted.")
        elif header.startswith(b"%PDF-") or zipfile.is_zipfile(path):
            raise UnsupportedDocumentTypeError(
                "The document content does not match its TXT extension."
            )

        return extension_type

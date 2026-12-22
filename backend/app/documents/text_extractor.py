from __future__ import annotations

from pathlib import Path


class DocumentExtractionError(RuntimeError):
    pass


class TextExtractor:
    def extract(self, storage_path: str, source_type: str) -> str:
        path = Path(storage_path)
        suffix = path.suffix.lower()
        normalized_source_type = source_type.lower().strip()

        if normalized_source_type in {"txt", "text"} or suffix == ".txt":
            return path.read_text(encoding="utf-8", errors="ignore")

        if normalized_source_type in {"pdf"} or suffix == ".pdf":
            return self._extract_pdf(path)

        if normalized_source_type in {"docx"} or suffix == ".docx":
            return self._extract_docx(path)

        raise DocumentExtractionError(f"Unsupported document type: {source_type}")

    def _extract_pdf(self, path: Path) -> str:
        try:
            from pypdf import PdfReader
        except ImportError as exc:
            raise DocumentExtractionError("PDF extraction requires pypdf to be installed") from exc

        reader = PdfReader(str(path))
        pages = [page.extract_text() or "" for page in reader.pages]
        text = "\n".join(page.strip() for page in pages if page.strip())
        if not text.strip():
            raise DocumentExtractionError("No text could be extracted from the PDF")
        return text

    def _extract_docx(self, path: Path) -> str:
        try:
            from docx import Document
        except ImportError as exc:
            raise DocumentExtractionError("DOCX extraction requires python-docx to be installed") from exc

        document = Document(str(path))
        paragraphs = [paragraph.text.strip() for paragraph in document.paragraphs if paragraph.text.strip()]
        text = "\n".join(paragraphs)
        if not text.strip():
            raise DocumentExtractionError("No text could be extracted from the DOCX file")
        return text

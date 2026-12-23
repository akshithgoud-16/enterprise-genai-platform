from pathlib import Path

import pymupdf
import pytest
from docx import Document

from app.documents.text_extractor import (
    CorruptedDocumentError,
    DocumentExtractionError,
    EmptyDocumentError,
    OCRRequiredError,
    PasswordProtectedDocumentError,
    TextExtractor,
    UnsupportedDocumentTypeError,
)


@pytest.fixture
def extractor():
    return TextExtractor()


def create_pdf(path: Path, page_texts: list[str]) -> None:
    document = pymupdf.open()
    for text in page_texts:
        page = document.new_page()
        if text:
            page.insert_text((72, 72), text)
    document.save(path)
    document.close()


def test_extract_pdf_text_and_page_metadata(tmp_path, extractor):
    path = tmp_path / "guide.pdf"
    create_pdf(path, ["First page content.", "Second page content."])

    result = extractor.extract(path)

    assert result.text == "First page content.\n\nSecond page content."
    assert result.metadata["filename"] == "guide.pdf"
    assert result.metadata["file_type"] == "pdf"
    assert result.metadata["extraction_method"] == "pymupdf"
    assert result.metadata["page_count"] == 2
    assert result.metadata["pages"] == [
        {"page_number": 1, "text": "First page content."},
        {"page_number": 2, "text": "Second page content."},
    ]


def test_extract_multipage_pdf_preserves_blank_page_boundary(tmp_path, extractor):
    path = tmp_path / "multipage.pdf"
    create_pdf(path, ["Page one.", "", "Page three."])

    result = extractor.extract(path)

    assert result.metadata["page_count"] == 3
    assert [page["page_number"] for page in result.metadata["pages"]] == [1, 2, 3]
    assert result.metadata["pages"][1]["text"] == ""
    assert "Page one." in result.text
    assert "Page three." in result.text


def test_empty_pdf_raises_clear_error(tmp_path, extractor):
    path = tmp_path / "empty.pdf"
    create_pdf(path, [""])

    with pytest.raises(EmptyDocumentError, match="no extractable text"):
        extractor.extract(path)


def test_corrupted_pdf_is_rejected(tmp_path, extractor):
    path = tmp_path / "corrupted.pdf"
    path.write_bytes(b"%PDF-1.7\nnot a valid PDF")

    with pytest.raises(CorruptedDocumentError, match="invalid or corrupted"):
        extractor.extract(path)


def test_password_protected_pdf_is_rejected(tmp_path, extractor):
    path = tmp_path / "locked.pdf"
    document = pymupdf.open()
    page = document.new_page()
    page.insert_text((72, 72), "Protected content.")
    document.save(
        path,
        encryption=pymupdf.PDF_ENCRYPT_AES_256,
        owner_pw="owner-password",
        user_pw="user-password",
    )
    document.close()

    with pytest.raises(PasswordProtectedDocumentError, match="password-protected"):
        extractor.extract(path)


def test_scanned_pdf_requires_ocr(tmp_path, extractor):
    path = tmp_path / "scan.pdf"
    image_path = tmp_path / "page.png"
    image = pymupdf.Pixmap(pymupdf.csRGB, (0, 0, 80, 80), 0)
    image.clear_with(255)
    image.save(image_path)
    document = pymupdf.open()
    page = document.new_page()
    page.insert_image(page.rect, filename=str(image_path))
    document.save(path)
    document.close()

    with pytest.raises(OCRRequiredError, match="OCR is required"):
        extractor.extract(path)


def test_extract_docx_paragraphs_in_document_order(tmp_path, extractor):
    path = tmp_path / "guide.docx"
    document = Document()
    document.add_paragraph("Opening paragraph.")
    table = document.add_table(rows=1, cols=1)
    table.cell(0, 0).text = "Table content."
    document.add_paragraph("Closing paragraph.")
    document.save(path)

    result = extractor.extract(path, "docx")

    assert result.text.index("Opening paragraph.") < result.text.index("Table 1:")
    assert result.text.index("Table 1:") < result.text.index("Closing paragraph.")
    assert result.metadata["file_type"] == "docx"
    assert [block["type"] for block in result.metadata["blocks"]] == [
        "paragraph",
        "table",
        "paragraph",
    ]


def test_extract_docx_table_rows(tmp_path, extractor):
    path = tmp_path / "table.docx"
    document = Document()
    table = document.add_table(rows=2, cols=2)
    table.cell(0, 0).text = "Name"
    table.cell(0, 1).text = "Department"
    table.cell(1, 0).text = "Avery"
    table.cell(1, 1).text = "Research"
    document.save(path)

    result = extractor.extract(path)

    table_block = result.metadata["blocks"][0]
    assert table_block["type"] == "table"
    assert table_block["rows"] == [
        ["Name", "Department"],
        ["Avery", "Research"],
    ]
    assert "Name | Department" in result.text
    assert "Avery | Research" in result.text


def test_empty_docx_raises_clear_error(tmp_path, extractor):
    path = tmp_path / "empty.docx"
    Document().save(path)

    with pytest.raises(EmptyDocumentError, match="contains no text"):
        extractor.extract(path)


def test_corrupted_docx_is_rejected(tmp_path, extractor):
    path = tmp_path / "corrupted.docx"
    path.write_bytes(b"not a zip archive")

    with pytest.raises(CorruptedDocumentError, match="invalid or corrupted"):
        extractor.extract(path)


def test_extract_utf8_txt_preserves_paragraph_boundaries(tmp_path, extractor):
    path = tmp_path / "notes.txt"
    path.write_text("First paragraph.\n\nSecond paragraph.", encoding="utf-8")

    result = extractor.extract(path, "txt")

    assert result.text == "First paragraph.\n\nSecond paragraph."
    assert result.metadata["encoding"] == "utf-8"
    assert result.metadata["file_type"] == "txt"


def test_extract_utf8_bom_txt(tmp_path, extractor):
    path = tmp_path / "bom.txt"
    path.write_bytes(b"\xef\xbb\xbfHello with BOM.")

    result = extractor.extract(path)

    assert result.text == "Hello with BOM."
    assert result.metadata["encoding"] == "utf-8-sig"


def test_extract_common_windows_encoding(tmp_path, extractor):
    path = tmp_path / "windows.txt"
    path.write_bytes("caf\u00e9".encode("cp1252"))

    result = extractor.extract(path)

    assert result.text == "caf\u00e9"
    assert result.metadata["encoding"] == "cp1252"


def test_invalid_txt_encoding_fails_explicitly(tmp_path, extractor):
    path = tmp_path / "invalid.txt"
    path.write_bytes(b"\x81")

    with pytest.raises(DocumentExtractionError, match="encoding is unsupported"):
        extractor.extract(path)


def test_empty_txt_raises_clear_error(tmp_path, extractor):
    path = tmp_path / "empty.txt"
    path.write_text(" \n\t", encoding="utf-8")

    with pytest.raises(EmptyDocumentError, match="contains no text"):
        extractor.extract(path)


def test_unsupported_extension_is_rejected(tmp_path, extractor):
    path = tmp_path / "notes.csv"
    path.write_text("one,two", encoding="utf-8")

    with pytest.raises(UnsupportedDocumentTypeError, match="Unsupported document extension"):
        extractor.extract(path)


def test_mismatched_content_and_extension_is_rejected(tmp_path, extractor):
    path = tmp_path / "not-text.txt"
    path.write_bytes(b"%PDF-1.7\n")

    with pytest.raises(UnsupportedDocumentTypeError, match="does not match"):
        extractor.extract(path)

"""PDF text extraction for narrative adventures."""

from __future__ import annotations

from io import BytesIO
import subprocess

from pypdf import PdfReader
from pypdf.errors import PdfReadError

from quest.pdf_map_renderer import MAX_PAGES, render_pdf_pages


def _usable_native_text(text: str) -> bool:
    characters = [character for character in text if not character.isspace()]
    if not characters:
        return False
    damaged = sum(character == "\ufffd" or not character.isprintable() for character in characters)
    readable = sum(character.isalnum() for character in characters)
    return damaged * 10 < len(characters) and readable * 4 >= len(characters)


def extract_pdf_pages(pdf_data: bytes, *, language: str = "eng") -> list[dict[str, str | int]]:
    """Extract native or local OCR text with page-level provenance."""
    if not isinstance(pdf_data, bytes):
        raise TypeError("PDF data must be bytes")
    if not isinstance(language, str) or not language.strip():
        raise ValueError("OCR language must not be empty")
    try:
        reader = PdfReader(BytesIO(pdf_data))
        if reader.is_encrypted:
            raise ValueError("Encrypted adventure PDFs are not supported")
        if len(reader.pages) > MAX_PAGES:
            raise ValueError(f"Adventure PDFs must have at most {MAX_PAGES} pages")
        native = [(page.extract_text() or "").strip() for page in reader.pages]
    except PdfReadError as error:
        raise ValueError("Unable to read adventure PDF") from error

    needs_ocr = [not _usable_native_text(text) for text in native]
    rendered = iter(render_pdf_pages(pdf_data)) if any(needs_ocr) else None
    pages = []
    for index, text in enumerate(native):
        rendered_page = next(rendered) if rendered is not None else None
        method = "native"
        error = ""
        if needs_ocr[index]:
            method = "ocr"
            try:
                result = subprocess.run(
                    ["tesseract", "stdin", "stdout", "-l", language],
                    input=rendered_page.png, capture_output=True, timeout=120, check=False,
                )
                if result.returncode:
                    error = result.stderr.decode("utf-8", errors="replace").strip() or "OCR failed"
                else:
                    ocr_text = result.stdout.decode("utf-8", errors="replace").strip()
                    if text and not ocr_text:
                        error = "OCR returned no text for a page with suspect native text"
                    else:
                        text = ocr_text
            except FileNotFoundError:
                error = "Local OCR engine tesseract is not installed"
            except subprocess.TimeoutExpired:
                error = "Local OCR timed out"
            except OSError as failure:
                error = f"Local OCR could not be started: {failure}"
            if error and text:
                method = "native"
        pages.append({"page": index + 1, "method": method, "text": text, "error": error})
    return pages


def extract_pdf_text(pdf_data: bytes) -> str:
    """Extract page text in document order from PDF bytes."""
    if not isinstance(pdf_data, bytes):
        raise TypeError("PDF data must be bytes")

    try:
        reader = PdfReader(BytesIO(pdf_data))
        if reader.is_encrypted:
            raise ValueError("Encrypted adventure PDFs are not supported")

        return "\n".join(
            text
            for page in reader.pages
            if (text := page.extract_text())
        ).strip()
    except PdfReadError as error:
        raise ValueError("Unable to read adventure PDF") from error

"""Bounded rendering of PDF pages for local map analysis."""

from __future__ import annotations

import math
from collections.abc import Iterator
from contextlib import closing
from dataclasses import dataclass
from io import BytesIO

import pypdfium2 as pdfium
from pypdf import PdfReader
from pypdf.errors import PdfReadError
from pypdf.generic import ContentStream


MAX_PDF_BYTES = 8 * 1024 * 1024
MAX_PAGES = 100
MAX_PAGE_EDGE = 2048
MAX_PAGE_PIXELS = 2_000_000
RENDER_SCALE = 2.0
_VISUAL_OPERATORS = frozenset({
    b"Do", b"BI", b"INLINE IMAGE", b"S", b"s", b"f", b"F", b"f*", b"B", b"B*",
    b"b", b"b*", b"sh",
})


@dataclass(frozen=True)
class RenderedPage:
    page_number: int
    width: int
    height: int
    png: bytes


def pages_with_visual_content(pdf_data: bytes) -> set[int]:
    """Return page numbers with painted image, shading, or vector-path content."""
    if not isinstance(pdf_data, bytes):
        raise TypeError("PDF data must be bytes")
    if len(pdf_data) > MAX_PDF_BYTES:
        raise ValueError("Adventure PDFs must be 8 MiB or smaller")
    try:
        reader = PdfReader(BytesIO(pdf_data), strict=False)
        if reader.is_encrypted:
            raise ValueError("Unable to render adventure PDF")
        if len(reader.pages) > MAX_PAGES:
            raise ValueError(f"Adventure PDFs must have at most {MAX_PAGES} pages")
    except PdfReadError as error:
        raise ValueError("Unable to render adventure PDF") from error
    pages = set()
    for page_number, page in enumerate(reader.pages, start=1):
        contents = page.get_contents()
        if contents is None:
            continue
        if any(operator in _VISUAL_OPERATORS for _, operator in ContentStream(contents, reader).operations):
            pages.add(page_number)
    return pages


def _render_scale(width: float, height: float) -> float:
    if not math.isfinite(width) or not math.isfinite(height) or width <= 0 or height <= 0:
        raise ValueError("PDF page dimensions must be finite and positive")

    low, high = 0.0, RENDER_SCALE
    for _ in range(60):
        scale = (low + high) / 2
        pixel_width = math.ceil(width * scale)
        pixel_height = math.ceil(height * scale)
        if (
            pixel_width <= MAX_PAGE_EDGE
            and pixel_height <= MAX_PAGE_EDGE
            and pixel_width * pixel_height <= MAX_PAGE_PIXELS
        ):
            low = scale
        else:
            high = scale
    if low <= 0:
        raise ValueError("PDF page cannot be rendered within image limits")
    return low


def render_pdf_pages(pdf_data: bytes) -> Iterator[RenderedPage]:
    """Render bounded pages in document order as PNG candidates for analysis."""
    if not isinstance(pdf_data, bytes):
        raise TypeError("PDF data must be bytes")
    if len(pdf_data) > MAX_PDF_BYTES:
        raise ValueError("Adventure PDFs must be 8 MiB or smaller")

    try:
        with pdfium.PdfDocument(pdf_data) as document:
            if len(document) > MAX_PAGES:
                raise ValueError(f"Adventure PDFs must have at most {MAX_PAGES} pages")
            for index in range(len(document)):
                with closing(document[index]) as page:
                    scale = _render_scale(*page.get_size())
                    with closing(page.render(scale=scale, may_draw_forms=False, limit_image_cache=True)) as bitmap:
                        with bitmap.to_pil() as image:
                            output = BytesIO()
                            image.save(output, format="PNG")
                            rendered = RenderedPage(index + 1, image.width, image.height, output.getvalue())
                yield rendered
    except pdfium.PdfiumError as error:
        raise ValueError("Unable to render adventure PDF") from error

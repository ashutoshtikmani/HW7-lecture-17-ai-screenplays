"""Rasterize a PDF slide deck to PNGs (slide_001.png, …) using PyMuPDF."""

from __future__ import annotations

from pathlib import Path

import fitz  # PyMuPDF


def rasterize_pdf_to_pngs(
    pdf_path: Path,
    out_dir: Path,
    *,
    max_width_px: int = 1600,
) -> int:
    """
    Write ``slide_{i:03d}.png`` for each page. Returns slide count.
    """
    pdf_path = pdf_path.resolve()
    out_dir = out_dir.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    doc = fitz.open(pdf_path)
    try:
        count = len(doc)
        if count < 1:
            raise ValueError(f"No pages in PDF: {pdf_path}")
        for i in range(count):
            page = doc[i]
            rect = page.rect
            scale = min(max_width_px / rect.width, max_width_px / rect.height, 3.0)
            mat = fitz.Matrix(scale, scale)
            pix = page.get_pixmap(matrix=mat, alpha=False)
            out_path = out_dir / f"slide_{i + 1:03d}.png"
            pix.save(out_path.as_posix())
    finally:
        doc.close()
    return count

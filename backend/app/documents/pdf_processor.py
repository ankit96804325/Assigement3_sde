import json
import os
import shutil
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

import fitz  # PyMuPDF
import pdfplumber
from PIL import Image
import pytesseract

from app.core.config import settings


class TesseractNotAvailableError(RuntimeError):
    """Raised when a scanned PDF page requires OCR but Tesseract is not installed."""


def find_tesseract_executable() -> Optional[str]:
    """Detect Tesseract OCR executable on Windows/Linux."""
    if settings.TESSERACT_PATH:
        p = Path(settings.TESSERACT_PATH)
        if p.exists():
            return str(p)

    which_path = shutil.which("tesseract")
    if which_path:
        return which_path

    candidates = [
        r"C:\Program Files\Tesseract-OCR\tesseract.exe",
        r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
        os.path.expandvars(r"%LOCALAPPDATA%\Programs\Tesseract-OCR\tesseract.exe"),
    ]
    for c in candidates:
        if c and Path(c).exists():
            return c
    return None


@dataclass
class ExtractedPage:
    page_number: int  # 1-based
    raw_text: str
    ocr_text: Optional[str]
    is_scanned: bool
    width: float
    height: float
    text_blocks: List[Dict[str, Any]] = field(default_factory=list)
    tables: List[Dict[str, Any]] = field(default_factory=list)

    @property
    def effective_text(self) -> str:
        if self.is_scanned and self.ocr_text:
            return self.ocr_text
        return self.raw_text


def _clean_cell(cell: Any) -> str:
    if cell is None:
        return ""
    return " ".join(str(cell).split()).strip()


def _extract_tables_pdfplumber(pdf_path: Path) -> Dict[int, List[Dict[str, Any]]]:
    """Extract tables per 1-based page number using pdfplumber."""
    tables_by_page: Dict[int, List[Dict[str, Any]]] = {}
    with pdfplumber.open(str(pdf_path)) as pdf:
        for idx, page in enumerate(pdf.pages, start=1):
            raw_tables = page.extract_tables() or []
            parsed_tables: List[Dict[str, Any]] = []
            for t_idx, table in enumerate(raw_tables):
                cleaned_rows = [[_clean_cell(c) for c in row] for row in table if row and any(_clean_cell(c) for c in row)]
                if len(cleaned_rows) < 2:
                    continue
                headers = cleaned_rows[0]
                rows = cleaned_rows[1:]
                # Build markdown-style text representation keeping headers with rows
                lines = [" | ".join(headers), " | ".join(["---"] * len(headers))]
                for r in rows:
                    padded = r + [""] * (len(headers) - len(r))
                    lines.append(" | ".join(padded[: len(headers)]))
                parsed_tables.append(
                    {
                        "table_index": t_idx,
                        "headers": headers,
                        "rows": rows,
                        "text": "\n".join(lines),
                    }
                )
            if parsed_tables:
                tables_by_page[idx] = parsed_tables
    return tables_by_page


def _run_ocr_on_page(page: fitz.Page, dpi: int = 200) -> tuple[str, List[Dict[str, Any]]]:
    """Render a PyMuPDF page to an image and run Tesseract OCR with bounding boxes."""
    tess_cmd = find_tesseract_executable()
    if not tess_cmd:
        raise TesseractNotAvailableError(
            "Tesseract OCR is required to process scanned PDF pages, but Tesseract executable was not found. "
            "Install Tesseract OCR and set TESSERACT_PATH in .env."
        )
    pytesseract.pytesseract.tesseract_cmd = tess_cmd

    zoom = dpi / 72.0
    mat = fitz.Matrix(zoom, zoom)
    pix = page.get_pixmap(matrix=mat, alpha=False)
    img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)

    data = pytesseract.image_to_data(img, output_type=pytesseract.Output.DICT)
    scale = 1.0 / zoom

    # Group words into lines using (block_num, par_num, line_num)
    lines: Dict[tuple, Dict[str, Any]] = {}
    n = len(data.get("text", []))
    for i in range(n):
        word = (data["text"][i] or "").strip()
        if not word:
            continue
        key = (data["block_num"][i], data["par_num"][i], data["line_num"][i])
        x0 = float(data["left"][i]) * scale
        y0 = float(data["top"][i]) * scale
        x1 = x0 + float(data["width"][i]) * scale
        y1 = y0 + float(data["height"][i]) * scale

        if key not in lines:
            lines[key] = {"words": [word], "bbox": [x0, y0, x1, y1]}
        else:
            lines[key]["words"].append(word)
            b = lines[key]["bbox"]
            b[0] = min(b[0], x0)
            b[1] = min(b[1], y0)
            b[2] = max(b[2], x1)
            b[3] = max(b[3], y1)

    blocks: List[Dict[str, Any]] = []
    full_lines: List[str] = []
    for line_info in lines.values():
        line_text = " ".join(line_info["words"])
        full_lines.append(line_text)
        blocks.append(
            {
                "text": line_text,
                "bbox": [round(v, 2) for v in line_info["bbox"]],
                "source": "ocr",
            }
        )

    return "\n".join(full_lines), blocks


def extract_pdf(pdf_path: Path, run_ocr: bool = True) -> List[ExtractedPage]:
    """Extract text, bounding boxes, tables, and OCR content from a PDF file.
    Preserves exact 1-based PDF page numbers.
    """
    if not pdf_path.exists():
        raise FileNotFoundError(f"PDF file not found: {pdf_path}")

    tables_by_page = _extract_tables_pdfplumber(pdf_path)
    extracted_pages: List[ExtractedPage] = []

    doc = fitz.open(str(pdf_path))
    try:
        for idx in range(len(doc)):
            page_num = idx + 1  # 1-based
            page = doc[idx]
            rect = page.rect
            width = float(rect.width)
            height = float(rect.height)

            raw_text = page.get_text("text") or ""
            raw_blocks = page.get_text("blocks") or []
            text_blocks: List[Dict[str, Any]] = []
            for b in raw_blocks:
                # block tuple: (x0, y0, x1, y1, text, block_no, block_type)
                if len(b) >= 7 and b[6] == 0 and str(b[4]).strip():
                    text_blocks.append(
                        {
                            "text": str(b[4]).strip(),
                            "bbox": [round(float(b[0]), 2), round(float(b[1]), 2), round(float(b[2]), 2), round(float(b[3]), 2)],
                            "source": "pymupdf",
                        }
                    )

            has_images = len(page.get_images(full=True)) > 0
            is_scanned = len(raw_text.strip()) < 30 and has_images
            ocr_text: Optional[str] = None

            if is_scanned and run_ocr:
                ocr_text, ocr_blocks = _run_ocr_on_page(page)
                if ocr_blocks:
                    text_blocks = ocr_blocks

            extracted_pages.append(
                ExtractedPage(
                    page_number=page_num,
                    raw_text=raw_text.strip(),
                    ocr_text=ocr_text.strip() if ocr_text else None,
                    is_scanned=is_scanned,
                    width=width,
                    height=height,
                    text_blocks=text_blocks,
                    tables=tables_by_page.get(page_num, []),
                )
            )
    finally:
        doc.close()

    return extracted_pages

import json
import re
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

from app.core.config import settings
from app.documents.pdf_processor import ExtractedPage

# Matches numbered clauses at start of line, e.g.:
# "4.12.3 Compaction Requirements" or "Clause 13.3: Payment Terms" or "13.3 Extension of Time"
CLAUSE_PATTERN = re.compile(
    r"^(?:Clause\s+|Section\s+)?(\d+(?:\.\d+){1,4})\b[:.\s-]*(.*)$",
    re.IGNORECASE,
)


@dataclass
class ChunkData:
    chunk_id: str
    page_number: int
    chunk_index: int
    clause_number: Optional[str]
    clause_heading: Optional[str]
    chunk_type: str  # text, table, ocr
    content: str
    table_json: Optional[str]
    bbox_json: Optional[str]


def _find_bbox_for_text(snippet: str, text_blocks: List[Dict[str, Any]]) -> Optional[List[float]]:
    """Find a combined bounding box for blocks overlapping with the snippet."""
    if not text_blocks or not snippet:
        return None
    snippet_lower = snippet.lower()
    words = [w for w in re.findall(r"\w+", snippet_lower) if len(w) > 3][:12]
    if not words:
        return text_blocks[0].get("bbox") if text_blocks else None

    matched_boxes: List[List[float]] = []
    for blk in text_blocks:
        blk_text = (blk.get("text") or "").lower()
        if any(w in blk_text for w in words):
            bbox = blk.get("bbox")
            if bbox and len(bbox) == 4:
                matched_boxes.append(bbox)

    if not matched_boxes:
        return text_blocks[0].get("bbox") if text_blocks else None

    x0 = min(b[0] for b in matched_boxes)
    y0 = min(b[1] for b in matched_boxes)
    x1 = max(b[2] for b in matched_boxes)
    y1 = max(b[3] for b in matched_boxes)
    return [round(x0, 2), round(y0, 2), round(x1, 2), round(y1, 2)]


def _split_long_text(text: str, max_chars: int, overlap: int) -> List[str]:
    """Split long text on sentence/paragraph boundaries with overlap."""
    text = text.strip()
    if len(text) <= max_chars:
        return [text] if text else []

    chunks: List[str] = []
    start = 0
    n = len(text)
    while start < n:
        end = min(start + max_chars, n)
        if end < n:
            # Try to break at paragraph or sentence boundary
            para_break = text.rfind("\n\n", start + max_chars // 2, end)
            line_break = text.rfind("\n", start + max_chars // 2, end)
            sent_break = text.rfind(". ", start + max_chars // 2, end)
            if para_break != -1:
                end = para_break + 2
            elif line_break != -1:
                end = line_break + 1
            elif sent_break != -1:
                end = sent_break + 2
        piece = text[start:end].strip()
        if piece:
            chunks.append(piece)
        if end >= n:
            break
        start = max(end - overlap, start + 1)
    return chunks


def chunk_extracted_pages(
    document_id: int,
    version_id: int,
    pages: List[ExtractedPage],
    max_chars: Optional[int] = None,
    overlap_chars: Optional[int] = None,
) -> List[ChunkData]:
    """Create clause-aware, table-preserving chunks with deterministic IDs."""
    max_c = max_chars or settings.CHUNK_SIZE_CHARS
    overlap_c = overlap_chars or settings.CHUNK_OVERLAP_CHARS

    all_chunks: List[ChunkData] = []

    for page in pages:
        chunk_idx = 0
        base_type = "ocr" if page.is_scanned else "text"

        # 1. Emit table chunks intact (headers + all rows together)
        for tbl in page.tables:
            tbl_text = tbl.get("text", "").strip()
            if not tbl_text:
                continue
            bbox = _find_bbox_for_text(tbl_text[:120], page.text_blocks)
            cid = f"doc{document_id}_v{version_id}_p{page.page_number}_c{chunk_idx}"
            all_chunks.append(
                ChunkData(
                    chunk_id=cid,
                    page_number=page.page_number,
                    chunk_index=chunk_idx,
                    clause_number=None,
                    clause_heading="Extracted Table",
                    chunk_type="table",
                    content=tbl_text,
                    table_json=json.dumps({"headers": tbl["headers"], "rows": tbl["rows"]}),
                    bbox_json=json.dumps(bbox) if bbox else None,
                )
            )
            chunk_idx += 1

        # 2. Split page text into clause-aware sections
        text = page.effective_text
        if not text:
            continue

        lines = text.splitlines()
        sections: List[Dict[str, Any]] = []
        current_clause: Optional[str] = None
        current_heading: Optional[str] = None
        current_lines: List[str] = []

        for line in lines:
            stripped = line.strip()
            m = CLAUSE_PATTERN.match(stripped)
            if m:
                if current_lines:
                    sections.append(
                        {
                            "clause_number": current_clause,
                            "clause_heading": current_heading,
                            "text": "\n".join(current_lines).strip(),
                        }
                    )
                current_clause = m.group(1)
                current_heading = m.group(2).strip()[:200] if m.group(2) else None
                current_lines = [stripped]
            else:
                current_lines.append(line)

        if current_lines:
            sections.append(
                {
                    "clause_number": current_clause,
                    "clause_heading": current_heading,
                    "text": "\n".join(current_lines).strip(),
                }
            )

        # 3. Emit chunks for each section (keeping short clauses intact)
        for sec in sections:
            sec_text = sec["text"]
            if not sec_text:
                continue
            pieces = _split_long_text(sec_text, max_c, overlap_c)
            for piece in pieces:
                bbox = _find_bbox_for_text(piece[:160], page.text_blocks)
                cid = f"doc{document_id}_v{version_id}_p{page.page_number}_c{chunk_idx}"
                all_chunks.append(
                    ChunkData(
                        chunk_id=cid,
                        page_number=page.page_number,
                        chunk_index=chunk_idx,
                        clause_number=sec["clause_number"],
                        clause_heading=sec["clause_heading"],
                        chunk_type=base_type,
                        content=piece,
                        table_json=None,
                        bbox_json=json.dumps(bbox) if bbox else None,
                    )
                )
                chunk_idx += 1

    return all_chunks

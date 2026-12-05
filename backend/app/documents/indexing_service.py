import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import ensure_fts5_table
from app.documents.chunker import chunk_extracted_pages
from app.documents.pdf_processor import extract_pdf
from app.models.models import (
    Document,
    DocumentChunk,
    DocumentPage,
    DocumentVersion,
    Package,
)
from app.rag.vector_store import delete_version_from_chroma, upsert_chunks_to_chroma

logger = logging.getLogger(__name__)


def process_document_version(db: Session, version_id: int) -> None:
    """Process a DocumentVersion end-to-end:
    1. Extract text/bboxes/tables/OCR from PDF
    2. Save extracted text & OCR artifacts locally
    3. Save DocumentPage rows
    4. Chunk content deterministically & save DocumentChunk rows
    5. Upsert embeddings into ChromaDB (staged as active=True only after previous version removed)
    6. Update FTS5 index
    7. Atomically activate this version and deactivate older versions of the same document
    """
    version = db.query(DocumentVersion).filter(DocumentVersion.id == version_id).first()
    if not version:
        raise ValueError(f"DocumentVersion {version_id} not found")

    document = db.query(Document).filter(Document.id == version.document_id).first()
    if not document:
        raise ValueError(f"Document {version.document_id} not found")

    package = db.query(Package).filter(Package.id == document.package_id).first()
    package_name = package.name if package else "Unknown"

    pdf_path = Path(version.file_path)
    if not pdf_path.is_absolute():
        pdf_path = (settings.storage_path.parent / pdf_path).resolve()

    # Step 5-9: PDF extraction + OCR + Tables
    extracted_pages = extract_pdf(pdf_path, run_ocr=True)
    version.page_count = len(extracted_pages)

    # Save extracted text & OCR JSON locally
    ext_file = settings.extracted_text_dir / f"doc_{document.id}_v{version.id}.json"
    ext_payload = [
        {
            "page_number": p.page_number,
            "is_scanned": p.is_scanned,
            "raw_text": p.raw_text,
            "ocr_text": p.ocr_text,
            "tables": p.tables,
        }
        for p in extracted_pages
    ]
    ext_file.write_text(json.dumps(ext_payload, indent=2), encoding="utf-8")

    for p in extracted_pages:
        if p.is_scanned and p.ocr_text:
            ocr_file = settings.ocr_dir / f"doc_{document.id}_v{version.id}_p{p.page_number}.txt"
            ocr_file.write_text(p.ocr_text, encoding="utf-8")

    # Clear any partial pages/chunks from a previous failed attempt on THIS version_id
    db.query(DocumentChunk).filter(DocumentChunk.version_id == version.id).delete()
    db.query(DocumentPage).filter(DocumentPage.version_id == version.id).delete()
    db.flush()

    for p in extracted_pages:
        db.add(
            DocumentPage(
                version_id=version.id,
                page_number=p.page_number,
                raw_text=p.raw_text,
                ocr_text=p.ocr_text,
                is_scanned=p.is_scanned,
                width=p.width,
                height=p.height,
                text_blocks_json=json.dumps(p.text_blocks),
                tables_json=json.dumps(p.tables),
            )
        )

    # Step 10-11: Clause-aware & table-preserving chunking
    chunks = chunk_extracted_pages(document.id, version.id, extracted_pages)

    chroma_records: List[Dict[str, Any]] = []
    for c in chunks:
        db.add(
            DocumentChunk(
                id=c.chunk_id,
                document_id=document.id,
                version_id=version.id,
                package_id=document.package_id,
                page_number=c.page_number,
                chunk_index=c.chunk_index,
                clause_number=c.clause_number,
                clause_heading=c.clause_heading,
                chunk_type=c.chunk_type,
                content=c.content,
                table_json=c.table_json,
                bbox_json=c.bbox_json,
                char_count=len(c.content),
            )
        )
        chroma_records.append(
            {
                "id": c.chunk_id,
                "content": c.content,
                "metadata": {
                    "document_id": int(document.id),
                    "version_id": int(version.id),
                    "document_name": document.name,
                    "document_type": document.document_type,
                    "package_id": int(document.package_id),
                    "package_name": package_name,
                    "page_number": int(c.page_number),
                    "clause_number": c.clause_number or "",
                    "clause_heading": c.clause_heading or "",
                    "chunk_type": c.chunk_type,
                    "is_active": True,
                    "issue_date": document.issue_date.isoformat() if document.issue_date else "",
                    "effective_date": document.effective_date.isoformat() if document.effective_date else "",
                    "authority_rank": int(document.authority_rank),
                },
            }
        )

    # Step 12-13: Store embeddings in ChromaDB (after removing any old-version embeddings)
    old_versions = (
        db.query(DocumentVersion)
        .filter(
            DocumentVersion.document_id == document.id,
            DocumentVersion.id != version.id,
            DocumentVersion.is_active == True,  # noqa: E712
        )
        .all()
    )

    upsert_chunks_to_chroma(chroma_records)

    # Step 14: Update FTS5 index if available
    if ensure_fts5_table(db):
        # Remove old version rows from FTS5
        for ov in old_versions:
            db.execute(text("DELETE FROM document_chunks_fts WHERE version_id = :vid"), {"vid": ov.id})
        db.execute(text("DELETE FROM document_chunks_fts WHERE version_id = :vid"), {"vid": version.id})
        for c in chunks:
            db.execute(
                text(
                    """
                    INSERT INTO document_chunks_fts
                    (chunk_id, document_id, version_id, package_id, clause_number, clause_heading, content)
                    VALUES (:cid, :did, :vid, :pid, :cnum, :chead, :content)
                    """
                ),
                {
                    "cid": c.chunk_id,
                    "did": document.id,
                    "vid": version.id,
                    "pid": document.package_id,
                    "cnum": c.clause_number or "",
                    "chead": c.clause_heading or "",
                    "content": c.content,
                },
            )

    # Step 15: Atomically deactivate old versions and activate new version
    for ov in old_versions:
        ov.is_active = False
        delete_version_from_chroma(ov.id)

    version.is_active = True
    version.status = "READY"
    version.error_message = None
    version.activated_at = datetime.now(timezone.utc)
    db.commit()
    logger.info(
        "Successfully indexed Document %s (version_id=%s, pages=%s, chunks=%s)",
        document.name,
        version.id,
        version.page_count,
        len(chunks),
    )

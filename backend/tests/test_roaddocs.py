import asyncio
import json
import sys
from datetime import date, datetime, timezone
from pathlib import Path
from unittest.mock import patch

import fitz
import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import settings
from app.core.database import Base, SessionLocal, engine, ensure_fts5_table
from app.core.security import hash_password
from app.documents.chunker import chunk_extracted_pages
from app.documents.indexing_service import process_document_version
from app.documents.pdf_processor import TesseractNotAvailableError, extract_pdf
from app.models.models import (
    Document,
    DocumentAmendment,
    DocumentChunk,
    DocumentVersion,
    IndexingJob,
    Package,
    SystemSetting,
    User,
    UserPackage,
)
from app.rag.pipeline import prepare_rag_context, run_rag_chat
from app.rag.vector_store import delete_version_from_chroma, get_chroma_collection
from app.security.auth import get_authorized_package_ids
from app.services.seed_data import DEMO_PASSWORDS, initialize_system
from app.worker.worker import claim_next_job, process_single_job, recover_unfinished_jobs
from main import app


@pytest.fixture(scope="module")
def client_and_db():
    # Initialize clean test DB & sample data
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    ensure_fts5_table(db)
    initialize_system()

    # Force mock LLM for deterministic automated tests
    row = db.query(SystemSetting).filter(SystemSetting.key == "llm_provider").first()
    if row:
        row.value = "mock"
    else:
        db.add(SystemSetting(key="llm_provider", value="mock"))
    db.commit()

    # Index all queued sample documents (except OCR if tesseract isn't installed)
    jobs = db.query(IndexingJob).filter(IndexingJob.status == "QUEUED").all()
    for job in jobs:
        ver = db.query(DocumentVersion).filter(DocumentVersion.id == job.version_id).first()
        doc = db.query(Document).filter(Document.id == job.document_id).first()
        if doc and "OCR_Scanned" in doc.name:
            # Test OCR separately with mock
            continue
        process_document_version(db, ver.id)
        job.status = "READY"
        job.finished_at = datetime.now(timezone.utc)
    db.commit()

    client = TestClient(app)
    yield client, db
    db.close()


def _login(client: TestClient, email: str) -> str:
    resp = client.post("/api/auth/login", json={"email": email, "password": DEMO_PASSWORDS[email]})
    assert resp.status_code == 200, resp.text
    return resp.json()["access_token"]


def test_pdf_extraction_and_page_numbers(client_and_db, tmp_path):
    pdf_path = tmp_path / "pages_test.pdf"
    doc = fitz.open()
    for i in range(1, 4):
        p = doc.new_page()
        p.insert_text((50, 60), f"4.1.{i} Page {i} Specification\nContent on page {i}.")
    doc.save(str(pdf_path))
    doc.close()

    pages = extract_pdf(pdf_path, run_ocr=False)
    assert len(pages) == 3
    assert [p.page_number for p in pages] == [1, 2, 3]
    assert "Page 2 Specification" in pages[1].raw_text


def test_ocr_processing_and_missing_tesseract_error(client_and_db, tmp_path):
    _, db = client_and_db
    ocr_doc = db.query(Document).filter(Document.name == "OCR_Scanned_Site_Memo_Demo.pdf").first()
    assert ocr_doc is not None
    ver = db.query(DocumentVersion).filter(DocumentVersion.document_id == ocr_doc.id).first()
    pdf_path = Path(ver.file_path)

    # 1. Verify clear error when Tesseract is missing
    with patch("app.documents.pdf_processor.find_tesseract_executable", return_value=None):
        with pytest.raises(TesseractNotAvailableError):
            extract_pdf(pdf_path, run_ocr=True)

    # 2. Verify OCR extraction with mocked pytesseract output
    fake_ocr_dict = {
        "text": ["Clause", "9.1.4", "Proof", "rolling", "rut", "depth", "12", "mm"],
        "block_num": [1] * 8,
        "par_num": [1] * 8,
        "line_num": [1] * 8,
        "left": [50 + i * 40 for i in range(8)],
        "top": [100] * 8,
        "width": [35] * 8,
        "height": [20] * 8,
    }
    with patch("app.documents.pdf_processor.find_tesseract_executable", return_value="tesseract"), patch(
        "app.documents.pdf_processor.pytesseract.image_to_data", return_value=fake_ocr_dict
    ):
        pages = extract_pdf(pdf_path, run_ocr=True)
        assert len(pages) == 2
        assert pages[1].is_scanned is True
        assert "12 mm" in (pages[1].ocr_text or "")


def test_table_extraction_and_chunk_preservation(client_and_db):
    _, db = client_and_db
    tech_doc = db.query(Document).filter(Document.name == "Technical_Specifications_Demo.pdf").first()
    ver = db.query(DocumentVersion).filter(DocumentVersion.document_id == tech_doc.id, DocumentVersion.is_active == True).first()
    table_chunks = (
        db.query(DocumentChunk)
        .filter(DocumentChunk.version_id == ver.id, DocumentChunk.chunk_type == "table")
        .all()
    )
    assert len(table_chunks) >= 1
    tbl = json.loads(table_chunks[0].table_json)
    assert "Testing Frequency" in tbl["headers"]
    assert any("DBM" in row[0] for row in tbl["rows"])


def test_duplicate_safe_indexing(client_and_db):
    _, db = client_and_db
    doc = db.query(Document).filter(Document.name == "Contract_Conditions_Demo.pdf").first()
    ver = db.query(DocumentVersion).filter(DocumentVersion.document_id == doc.id, DocumentVersion.is_active == True).first()
    count_before = db.query(DocumentChunk).filter(DocumentChunk.version_id == ver.id).count()
    # Re-run indexing on the same version
    process_document_version(db, ver.id)
    count_after = db.query(DocumentChunk).filter(DocumentChunk.version_id == ver.id).count()
    assert count_before == count_after


def test_package_authorization_and_restricted_exclusion(client_and_db):
    client, db = client_and_db
    eng1 = db.query(User).filter(User.email == "engineer1@roaddocs.local").first()
    pkg_ids = get_authorized_package_ids(db, eng1)
    pkg2 = db.query(Package).filter(Package.name == "Package 2").first()
    assert pkg2.id not in pkg_ids

    # Engineer 1 asks about Kumbharwadi Bridge Pier P4 (only in Package 2 restricted minutes!)
    ctx = prepare_rag_context(
        db=db,
        user=eng1,
        question="What pile diameter is required for Kumbharwadi Bridge Pier P4?",
        history=[],
    )
    # Must NOT retrieve any Package 2 chunk or send it to LLM
    for block in ctx.context_blocks:
        assert "Kumbharwadi" not in block["content"]
    for cit in ctx.citations:
        assert cit.package_name != "Package 2"

    # Unauthorized direct PDF access must return 403
    pkg2_doc = db.query(Document).filter(Document.name == "Package2_Restricted_Minutes_Demo.pdf").first()
    tok1 = _login(client, "engineer1@roaddocs.local")
    res = client.get(f"/api/documents/{pkg2_doc.id}/pdf", headers={"Authorization": f"Bearer {tok1}"})
    assert res.status_code == 403


def test_amendment_resolution_and_effective_date(client_and_db):
    _, db = client_and_db
    eng1 = db.query(User).filter(User.email == "engineer1@roaddocs.local").first()

    # Latest circular wins (Circular 01 amends Clause 4.12.3 effective 2026-09-01)
    answer, ctx = asyncio.run(
        run_rag_chat(
            db=db,
            user=eng1,
            question="What is the testing frequency for GSB under Clause 4.12.3?",
            history=[],
        )
    )
    assert ctx.has_answer is True
    assert "500 sqm" in answer
    assert any(c.document_name == "Circular_01_Demo.pdf" and c.is_amendment for c in ctx.citations)


def test_variant_a_exact_clause_retrieval(client_and_db):
    _, db = client_and_db
    eng1 = db.query(User).filter(User.email == "engineer1@roaddocs.local").first()
    answer, ctx = asyncio.run(
        run_rag_chat(
            db=db,
            user=eng1,
            question="What does clause 14.1 say?",
            history=[],
            variant_override="A",
        )
    )
    assert ctx.variant == "A"
    assert "Performance Bank Guarantee" in answer
    assert any(c.document_name == "Contract_Conditions_Demo.pdf" and c.page_number == 2 for c in ctx.citations)


def test_variant_b_table_reasoning(client_and_db):
    _, db = client_and_db
    eng1 = db.query(User).filter(User.email == "engineer1@roaddocs.local").first()
    answer, ctx = asyncio.run(
        run_rag_chat(
            db=db,
            user=eng1,
            question="What is the testing frequency for DBM in the table?",
            history=[],
            variant_override="B",
        )
    )
    assert ctx.variant == "B"
    assert "700 tonnes" in answer
    assert any(c.document_name == "Technical_Specifications_Demo.pdf" and c.page_number == 3 for c in ctx.citations)


def test_variant_c_historical_as_on_date(client_and_db):
    _, db = client_and_db
    eng1 = db.query(User).filter(User.email == "engineer1@roaddocs.local").first()
    # Before 2026-09-01, Circular 01 (effective 2026-09-01) must NOT apply!
    answer, ctx = asyncio.run(
        run_rag_chat(
            db=db,
            user=eng1,
            question="What is the testing frequency for GSB under Clause 4.12.3?",
            history=[],
            as_on_date=date(2026, 6, 1),
            variant_override="C",
        )
    )
    assert ctx.variant == "C"
    assert all(c.document_name != "Circular_01_Demo.pdf" for c in ctx.citations)
    assert "1000 sqm" in answer


def test_variant_d_conflicting_documents(client_and_db, tmp_path):
    _, db = client_and_db
    all_pkg = db.query(Package).filter(Package.name == "ALL").first()
    admin = db.query(User).filter(User.role == "ADMIN").first()

    # Create two equal-authority documents with conflicting clause 99.1 values
    for idx, val in enumerate(["250 mm", "320 mm"], start=1):
        p = tmp_path / f"conflict_{idx}.pdf"
        doc_pdf = fitz.open()
        pg = doc_pdf.new_page()
        pg.insert_text((50, 60), f"99.1 Shoulder Width Requirement\nMinimum paved shoulder width shall be {val}.")
        doc_pdf.save(str(p))
        doc_pdf.close()

        d = Document(
            name=f"Conflict_Doc_{idx}.pdf",
            document_type="Technical Specifications",
            package_id=all_pkg.id,
            issue_date=date(2026, 5, idx),
            effective_date=date(2026, 5, idx),
            authority_rank=5,
            is_active=True,
            created_by=admin.id,
        )
        db.add(d)
        db.flush()
        v = DocumentVersion(
            document_id=d.id,
            version_number=1,
            version_label="1.0",
            file_name=p.name,
            file_path=str(p),
            file_size=p.stat().st_size,
            status="QUEUED",
            is_active=False,
        )
        db.add(v)
        db.flush()
        process_document_version(db, v.id)

    answer, ctx = asyncio.run(
        run_rag_chat(
            db=db,
            user=admin,
            question="What is the minimum paved shoulder width under Clause 99.1?",
            history=[],
            variant_override="D",
        )
    )
    assert ctx.variant == "D"
    assert "conflict" in answer.lower()
    assert "250 mm" in answer and "320 mm" in answer


def test_no_answer_behavior(client_and_db):
    _, db = client_and_db
    eng1 = db.query(User).filter(User.email == "engineer1@roaddocs.local").first()
    answer, ctx = asyncio.run(
        run_rag_chat(
            db=db,
            user=eng1,
            question="What is the lunar gravity specification for Mars rovers?",
            history=[],
        )
    )
    assert ctx.has_answer is False
    assert "not found" in answer.lower()


def test_document_replacement_excludes_old_version(client_and_db, tmp_path):
    _, db = client_and_db
    all_pkg = db.query(Package).filter(Package.name == "ALL").first()
    admin = db.query(User).filter(User.role == "ADMIN").first()

    # v1
    p1 = tmp_path / "replace_v1.pdf"
    d1 = fitz.open()
    d1.new_page().insert_text((50, 60), "77.1 Guardrail Height\nUniqueTokenOldGuardrailHeight is 700 mm.")
    d1.save(str(p1))
    d1.close()

    doc = Document(
        name="Replaceable_Spec.pdf",
        document_type="Technical Specifications",
        package_id=all_pkg.id,
        authority_rank=1,
        is_active=True,
        created_by=admin.id,
    )
    db.add(doc)
    db.flush()
    v1 = DocumentVersion(
        document_id=doc.id,
        version_number=1,
        version_label="1.0",
        file_name=p1.name,
        file_path=str(p1),
        file_size=p1.stat().st_size,
        status="QUEUED",
        is_active=False,
    )
    db.add(v1)
    db.flush()
    process_document_version(db, v1.id)

    # v2 replacement
    p2 = tmp_path / "replace_v2.pdf"
    d2 = fitz.open()
    d2.new_page().insert_text((50, 60), "77.1 Guardrail Height\nUniqueTokenNewGuardrailHeight is 850 mm.")
    d2.save(str(p2))
    d2.close()

    v2 = DocumentVersion(
        document_id=doc.id,
        version_number=2,
        version_label="2.0",
        file_name=p2.name,
        file_path=str(p2),
        file_size=p2.stat().st_size,
        status="QUEUED",
        is_active=False,
    )
    db.add(v2)
    db.flush()
    process_document_version(db, v2.id)

    db.refresh(v1)
    db.refresh(v2)
    assert v1.is_active is False
    assert v2.is_active is True

    # Search must NEVER return old v1 text
    ans, ctx = asyncio.run(
        run_rag_chat(
            db=db,
            user=admin,
            question="What is UniqueTokenOldGuardrailHeight?",
            history=[],
        )
    )
    assert "UniqueTokenOldGuardrailHeight" not in ans
    for cit in ctx.citations:
        assert cit.version_id != v1.id


def test_followup_questions_and_worker_recovery(client_and_db):
    _, db = client_and_db
    eng1 = db.query(User).filter(User.email == "engineer1@roaddocs.local").first()

    # Follow-up question
    history = [
        {"role": "user", "content": "What is the testing frequency for WMM in the table?"},
        {"role": "assistant", "content": "1 per 1000 sqm."},
    ]
    ans, ctx = asyncio.run(
        run_rag_chat(db=db, user=eng1, question="And for DBM?", history=history)
    )
    assert ctx.has_answer is True
    assert "700 tonnes" in ans

    # Worker crash recovery test
    doc = db.query(Document).first()
    ver = db.query(DocumentVersion).filter(DocumentVersion.document_id == doc.id).first()
    stuck_job = IndexingJob(document_id=doc.id, version_id=ver.id, status="PROCESSING", worker_id="dead-worker")
    db.add(stuck_job)
    db.commit()

    recovered = recover_unfinished_jobs(db)
    assert recovered >= 1
    db.refresh(stuck_job)
    assert stuck_job.status == "QUEUED"
    db.delete(stuck_job)
    db.commit()

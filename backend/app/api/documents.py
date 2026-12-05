import hashlib
import json
import uuid
from datetime import date, datetime, timezone
from pathlib import Path
from typing import List, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import check_fts5_available, get_db
from app.models.models import (
    Document,
    DocumentAmendment,
    DocumentPage,
    DocumentVersion,
    IndexingJob,
    Package,
    User,
)
from app.rag.vector_store import delete_version_from_chroma
from app.schemas.schemas import (
    AmendmentOut,
    DocumentOut,
    DocumentUpdateRequest,
    DocumentVersionOut,
    IndexingJobOut,
    PackageOut,
)
from app.security.auth import (
    can_access_document,
    get_authorized_package_ids,
    get_current_user,
    log_audit,
    require_admin,
)

router = APIRouter(prefix="/api", tags=["Documents"])


def _parse_date(val: Optional[str]) -> Optional[date]:
    if not val or not val.strip():
        return None
    try:
        return date.fromisoformat(val.strip())
    except ValueError:
        raise HTTPException(status_code=400, detail=f"Invalid date format (expected YYYY-MM-DD): {val}")


def _to_document_out(db: Session, doc: Document) -> DocumentOut:
    pkg = db.query(Package).filter(Package.id == doc.package_id).first()
    versions = (
        db.query(DocumentVersion)
        .filter(DocumentVersion.document_id == doc.id)
        .order_by(DocumentVersion.version_number.desc())
        .all()
    )
    active_ver = next((v for v in versions if v.is_active), None)
    latest_ver = versions[0] if versions else None
    amendments = (
        db.query(DocumentAmendment)
        .filter(DocumentAmendment.circular_document_id == doc.id)
        .all()
    )
    return DocumentOut(
        id=doc.id,
        name=doc.name,
        document_type=doc.document_type,
        description=doc.description,
        package_id=doc.package_id,
        package_name=pkg.name if pkg else "Unknown",
        issue_date=doc.issue_date,
        effective_date=doc.effective_date,
        authority_rank=doc.authority_rank,
        is_active=doc.is_active,
        is_demo=doc.is_demo,
        created_at=doc.created_at,
        updated_at=doc.updated_at,
        active_version=DocumentVersionOut.model_validate(active_ver) if active_ver else None,
        latest_version=DocumentVersionOut.model_validate(latest_ver) if latest_ver else None,
        versions=[DocumentVersionOut.model_validate(v) for v in versions],
        amendments_made=[AmendmentOut.model_validate(a) for a in amendments],
    )


@router.get("/packages", response_model=List[PackageOut])
def list_packages(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    allowed_ids = get_authorized_package_ids(db, current_user)
    pkgs = db.query(Package).filter(Package.id.in_(allowed_ids)).order_by(Package.id.asc()).all()
    return [PackageOut.model_validate(p) for p in pkgs]


@router.post("/documents/upload", response_model=DocumentOut, status_code=status.HTTP_201_CREATED)
async def upload_document(
    file: UploadFile = File(...),
    name: str = Form(...),
    document_type: str = Form(...),
    package_name: str = Form(...),
    description: Optional[str] = Form(default=None),
    issue_date: Optional[str] = Form(default=None),
    effective_date: Optional[str] = Form(default=None),
    version_label: str = Form(default="1.0"),
    authority_rank: int = Form(default=1),
    # Circular-specific optional fields
    target_document_name: Optional[str] = Form(default=None),
    target_document_id: Optional[int] = Form(default=None),
    amended_clause_number: Optional[str] = Form(default=None),
    amendment_effective_date: Optional[str] = Form(default=None),
    amendment_description: Optional[str] = Form(default=None),
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    if not file.filename or not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files are supported.")

    pkg = db.query(Package).filter(Package.name == package_name).first()
    if not pkg:
        raise HTTPException(status_code=400, detail=f"Unknown package: {package_name}")

    content_bytes = await file.read()
    if not content_bytes:
        raise HTTPException(status_code=400, detail="Uploaded PDF file is empty.")

    settings.ensure_directories()
    unique_name = f"{uuid.uuid4().hex}_{Path(file.filename).name}"
    dest_path = settings.documents_dir / unique_name
    dest_path.write_bytes(content_bytes)
    file_hash = hashlib.sha256(content_bytes).hexdigest()

    doc = Document(
        name=name.strip(),
        document_type=document_type.strip(),
        description=description,
        package_id=pkg.id,
        issue_date=_parse_date(issue_date),
        effective_date=_parse_date(effective_date),
        authority_rank=authority_rank,
        is_active=True,
        is_demo=False,
        created_by=current_user.id,
    )
    db.add(doc)
    db.flush()

    ver = DocumentVersion(
        document_id=doc.id,
        version_number=1,
        version_label=version_label,
        file_name=Path(file.filename).name,
        file_path=str(dest_path),
        file_size=len(content_bytes),
        file_hash=file_hash,
        status="QUEUED",
        is_active=False,
        uploaded_by=current_user.id,
    )
    db.add(ver)
    db.flush()

    if document_type.strip().lower() == "circular" and amended_clause_number:
        eff_dt = _parse_date(amendment_effective_date) or _parse_date(effective_date) or date.today()
        resolved_target_id = target_document_id
        if not resolved_target_id and target_document_name:
            t_doc = db.query(Document).filter(Document.name == target_document_name).first()
            if t_doc:
                resolved_target_id = t_doc.id
        db.add(
            DocumentAmendment(
                circular_document_id=doc.id,
                target_document_id=resolved_target_id,
                target_document_name=target_document_name,
                amended_clause_number=amended_clause_number.strip(),
                amendment_effective_date=eff_dt,
                amendment_description=amendment_description or f"Amends Clause {amended_clause_number}",
                supersedes_previous=True,
            )
        )

    job = IndexingJob(
        document_id=doc.id,
        version_id=ver.id,
        status="QUEUED",
        max_retries=settings.WORKER_MAX_RETRIES,
    )
    db.add(job)
    db.commit()
    db.refresh(doc)

    log_audit(db, current_user.id, "UPLOAD_DOCUMENT", "document", str(doc.id), f"Name: {doc.name}")
    return _to_document_out(db, doc)


@router.get("/documents", response_model=List[DocumentOut])
def list_documents(
    search: Optional[str] = Query(default=None),
    document_type: Optional[str] = Query(default=None),
    package_name: Optional[str] = Query(default=None),
    status_filter: Optional[str] = Query(default=None, alias="status"),
    include_inactive: bool = Query(default=False),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    allowed_pkg_ids = get_authorized_package_ids(db, current_user)
    q = db.query(Document).filter(Document.package_id.in_(allowed_pkg_ids))
    if not include_inactive or current_user.role != "ADMIN":
        q = q.filter(Document.is_active == True)  # noqa: E712
    if search:
        q = q.filter(Document.name.ilike(f"%{search.strip()}%"))
    if document_type:
        q = q.filter(Document.document_type == document_type)
    if package_name:
        pkg = db.query(Package).filter(Package.name == package_name).first()
        if pkg:
            q = q.filter(Document.package_id == pkg.id)

    docs = q.order_by(Document.updated_at.desc()).all()
    results = [_to_document_out(db, d) for d in docs]

    if status_filter:
        results = [
            r for r in results
            if r.latest_version and r.latest_version.status.upper() == status_filter.upper()
        ]
    return results


@router.get("/documents/jobs/list", response_model=List[IndexingJobOut])
def list_indexing_jobs(
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    rows = (
        db.query(IndexingJob, Document.name, DocumentVersion.version_label)
        .join(Document, Document.id == IndexingJob.document_id)
        .join(DocumentVersion, DocumentVersion.id == IndexingJob.version_id)
        .order_by(IndexingJob.created_at.desc())
        .limit(100)
        .all()
    )
    return [
        IndexingJobOut(
            id=job.id,
            document_id=job.document_id,
            document_name=doc_name,
            version_id=job.version_id,
            version_label=ver_label,
            status=job.status,
            attempts=job.attempts,
            max_retries=job.max_retries,
            error_message=job.error_message,
            started_at=job.started_at,
            finished_at=job.finished_at,
            created_at=job.created_at,
        )
        for job, doc_name, ver_label in rows
    ]


@router.post("/documents/jobs/{job_id}/retry")
def retry_indexing_job(
    job_id: int,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    job = db.query(IndexingJob).filter(IndexingJob.id == job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail="Indexing job not found")
    job.status = "QUEUED"
    job.attempts = 0
    job.error_message = None
    ver = db.query(DocumentVersion).filter(DocumentVersion.id == job.version_id).first()
    if ver:
        ver.status = "QUEUED"
        ver.error_message = None
    db.commit()
    return {"message": "Job re-queued for processing", "job_id": job.id}


@router.get("/documents/{doc_id}", response_model=DocumentOut)
def get_document(
    doc_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    doc = db.query(Document).filter(Document.id == doc_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    if not can_access_document(db, current_user, doc):
        raise HTTPException(status_code=403, detail="You are not authorized to access this document.")
    return _to_document_out(db, doc)


@router.put("/documents/{doc_id}", response_model=DocumentOut)
def update_document(
    doc_id: int,
    payload: DocumentUpdateRequest,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    doc = db.query(Document).filter(Document.id == doc_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    for field, val in payload.model_dump(exclude_unset=True).items():
        setattr(doc, field, val)
    db.commit()
    db.refresh(doc)
    log_audit(db, current_user.id, "UPDATE_DOCUMENT", "document", str(doc.id))
    return _to_document_out(db, doc)


@router.post("/documents/{doc_id}/replace", response_model=DocumentOut)
async def replace_document(
    doc_id: int,
    file: UploadFile = File(...),
    version_label: Optional[str] = Form(default=None),
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    doc = db.query(Document).filter(Document.id == doc_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    if not file.filename or not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files are supported.")

    content_bytes = await file.read()
    if not content_bytes:
        raise HTTPException(status_code=400, detail="Uploaded PDF file is empty.")

    latest_ver = (
        db.query(DocumentVersion)
        .filter(DocumentVersion.document_id == doc.id)
        .order_by(DocumentVersion.version_number.desc())
        .first()
    )
    next_num = (latest_ver.version_number + 1) if latest_ver else 1
    lbl = version_label or f"{next_num}.0"

    unique_name = f"{uuid.uuid4().hex}_{Path(file.filename).name}"
    dest_path = settings.documents_dir / unique_name
    dest_path.write_bytes(content_bytes)

    # Stage new version with is_active=False until worker finishes indexing!
    new_ver = DocumentVersion(
        document_id=doc.id,
        version_number=next_num,
        version_label=lbl,
        file_name=Path(file.filename).name,
        file_path=str(dest_path),
        file_size=len(content_bytes),
        file_hash=hashlib.sha256(content_bytes).hexdigest(),
        status="QUEUED",
        is_active=False,
        uploaded_by=current_user.id,
    )
    db.add(new_ver)
    db.flush()

    db.add(
        IndexingJob(
            document_id=doc.id,
            version_id=new_ver.id,
            status="QUEUED",
            max_retries=settings.WORKER_MAX_RETRIES,
        )
    )
    db.commit()
    log_audit(db, current_user.id, "REPLACE_DOCUMENT", "document", str(doc.id), f"New version {lbl}")
    return _to_document_out(db, doc)


@router.get("/documents/{doc_id}/status")
def get_document_status(
    doc_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    doc = db.query(Document).filter(Document.id == doc_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    if not can_access_document(db, current_user, doc):
        raise HTTPException(status_code=403, detail="Access denied")

    latest_ver = (
        db.query(DocumentVersion)
        .filter(DocumentVersion.document_id == doc.id)
        .order_by(DocumentVersion.version_number.desc())
        .first()
    )
    return {
        "document_id": doc.id,
        "document_name": doc.name,
        "status": latest_ver.status if latest_ver else "UNKNOWN",
        "error_message": latest_ver.error_message if latest_ver else None,
        "version_label": latest_ver.version_label if latest_ver else None,
        "page_count": latest_ver.page_count if latest_ver else 0,
    }


@router.delete("/documents/{doc_id}")
def deactivate_document(
    doc_id: int,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    doc = db.query(Document).filter(Document.id == doc_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    doc.is_active = False
    versions = db.query(DocumentVersion).filter(DocumentVersion.document_id == doc.id).all()
    for v in versions:
        v.is_active = False
        delete_version_from_chroma(v.id)
        if check_fts5_available(db):
            db.execute(text("DELETE FROM document_chunks_fts WHERE version_id = :vid"), {"vid": v.id})
    db.commit()
    log_audit(db, current_user.id, "DEACTIVATE_DOCUMENT", "document", str(doc.id))
    return {"message": f"Document '{doc.name}' deactivated and removed from active search index."}


@router.get("/documents/{doc_id}/pdf")
def download_or_view_pdf(
    doc_id: int,
    version_id: Optional[int] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    doc = db.query(Document).filter(Document.id == doc_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    if not can_access_document(db, current_user, doc):
        raise HTTPException(status_code=403, detail="You are not authorized to view this PDF.")

    if version_id:
        ver = db.query(DocumentVersion).filter(DocumentVersion.id == version_id, DocumentVersion.document_id == doc.id).first()
    else:
        ver = (
            db.query(DocumentVersion)
            .filter(DocumentVersion.document_id == doc.id, DocumentVersion.is_active == True)  # noqa: E712
            .first()
        )
        if not ver:
            ver = (
                db.query(DocumentVersion)
                .filter(DocumentVersion.document_id == doc.id)
                .order_by(DocumentVersion.version_number.desc())
                .first()
            )
    if not ver:
        raise HTTPException(status_code=404, detail="No PDF version found for this document")

    pdf_path = Path(ver.file_path)
    if not pdf_path.exists():
        raise HTTPException(status_code=404, detail="PDF file missing on disk")

    return FileResponse(
        path=str(pdf_path),
        media_type="application/pdf",
        filename=ver.file_name,
        headers={"Content-Disposition": f'inline; filename="{ver.file_name}"'},
    )


@router.get("/documents/{doc_id}/pages/{page_number}")
def get_document_page_info(
    doc_id: int,
    page_number: int,
    version_id: Optional[int] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    doc = db.query(Document).filter(Document.id == doc_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    if not can_access_document(db, current_user, doc):
        raise HTTPException(status_code=403, detail="Access denied")

    if version_id:
        ver = db.query(DocumentVersion).filter(DocumentVersion.id == version_id, DocumentVersion.document_id == doc.id).first()
    else:
        ver = (
            db.query(DocumentVersion)
            .filter(DocumentVersion.document_id == doc.id, DocumentVersion.is_active == True)  # noqa: E712
            .first()
        )
    if not ver:
        raise HTTPException(status_code=404, detail="Active document version not found")

    page = (
        db.query(DocumentPage)
        .filter(DocumentPage.version_id == ver.id, DocumentPage.page_number == page_number)
        .first()
    )
    if not page:
        raise HTTPException(status_code=404, detail=f"Page {page_number} not found")

    return {
        "document_id": doc.id,
        "document_name": doc.name,
        "version_id": ver.id,
        "page_number": page.page_number,
        "page_count": ver.page_count,
        "is_scanned": page.is_scanned,
        "width": page.width,
        "height": page.height,
        "text": page.ocr_text if page.is_scanned and page.ocr_text else page.raw_text,
        "text_blocks": json.loads(page.text_blocks_json) if page.text_blocks_json else [],
        "tables": json.loads(page.tables_json) if page.tables_json else [],
    }

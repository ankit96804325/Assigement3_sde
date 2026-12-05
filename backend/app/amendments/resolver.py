from dataclasses import dataclass, field
from datetime import date
from typing import List, Optional, Set

from sqlalchemy.orm import Session

from app.models.models import Document, DocumentAmendment, DocumentChunk, DocumentPage, DocumentVersion, Package
from app.rag.retriever import RetrievedChunk, _hydrate_chunk, extract_clause_numbers


@dataclass
class AmendmentNotice:
    clause_number: str
    circular_document_id: int
    circular_name: str
    effective_date: date
    description: str
    is_latest: bool
    target_document_name: Optional[str] = None


@dataclass
class AmendmentResolutionResult:
    chunks: List[RetrievedChunk]
    notices: List[AmendmentNotice] = field(default_factory=list)
    amended_clauses: Set[str] = field(default_factory=set)


def resolve_amendments(
    db: Session,
    query: str,
    retrieved_chunks: List[RetrievedChunk],
    authorized_package_ids: List[int],
    as_on_date: Optional[date] = None,
) -> AmendmentResolutionResult:
    """Resolve circular amendments for any clauses in the query or retrieved chunks.
    - Respects authorized_package_ids (never leaks restricted circulars).
    - Respects as_on_date (excludes future-effective amendments).
    - Marks superseded original clauses and injects latest applicable circular chunks.
    """
    if not authorized_package_ids:
        return AmendmentResolutionResult(chunks=retrieved_chunks)

    clauses: Set[str] = set(extract_clause_numbers(query))
    for ch in retrieved_chunks:
        if ch.clause_number:
            clauses.add(ch.clause_number)

    if not clauses:
        return AmendmentResolutionResult(chunks=retrieved_chunks)

    # Query authorized active circulars that amend any of these clauses
    amend_q = (
        db.query(DocumentAmendment, Document)
        .join(Document, Document.id == DocumentAmendment.circular_document_id)
        .filter(
            DocumentAmendment.amended_clause_number.in_(list(clauses)),
            Document.is_active == True,  # noqa: E712
            Document.package_id.in_(authorized_package_ids),
        )
    )
    if as_on_date is not None:
        amend_q = amend_q.filter(DocumentAmendment.amendment_effective_date <= as_on_date)

    amend_rows = amend_q.order_by(DocumentAmendment.amendment_effective_date.asc()).all()
    if not amend_rows:
        return AmendmentResolutionResult(chunks=retrieved_chunks)

    # Group by clause_number to find latest effective amendment per clause
    by_clause: dict[str, list[tuple[DocumentAmendment, Document]]] = {}
    for amend, circ_doc in amend_rows:
        by_clause.setdefault(amend.amended_clause_number, []).append((amend, circ_doc))

    notices: List[AmendmentNotice] = []
    amended_clauses: Set[str] = set()
    existing_ids = {c.chunk_id for c in retrieved_chunks}
    augmented_chunks = list(retrieved_chunks)

    for clause_num, entries in by_clause.items():
        amended_clauses.add(clause_num)
        latest_amend, latest_doc = entries[-1]

        for idx, (amend, circ_doc) in enumerate(entries):
            is_latest = idx == len(entries) - 1
            notices.append(
                AmendmentNotice(
                    clause_number=clause_num,
                    circular_document_id=circ_doc.id,
                    circular_name=circ_doc.name,
                    effective_date=amend.amendment_effective_date,
                    description=amend.amendment_description,
                    is_latest=is_latest,
                    target_document_name=amend.target_document_name,
                )
            )

        # Ensure chunks from the latest applicable circular are included in retrieved chunks
        circ_chunks = (
            db.query(DocumentChunk, Document, Package.name, DocumentPage)
            .join(DocumentVersion, DocumentVersion.id == DocumentChunk.version_id)
            .join(Document, Document.id == DocumentChunk.document_id)
            .join(Package, Package.id == Document.package_id)
            .outerjoin(
                DocumentPage,
                (DocumentPage.version_id == DocumentChunk.version_id)
                & (DocumentPage.page_number == DocumentChunk.page_number),
            )
            .filter(
                Document.id == latest_doc.id,
                DocumentVersion.is_active == True,  # noqa: E712
                Document.is_active == True,  # noqa: E712
                Document.package_id.in_(authorized_package_ids),
            )
            .all()
        )
        for chunk, doc, pkg_name, page in circ_chunks:
            if clause_num in chunk.content or chunk.clause_number == clause_num:
                if chunk.id not in existing_ids:
                    hydrated = _hydrate_chunk(db, chunk, doc, pkg_name, page, score=0.98)
                    hydrated.is_amendment = True
                    augmented_chunks.insert(0, hydrated)
                    existing_ids.add(chunk.id)

    # Mark original non-circular chunks for amended clauses as superseded
    for ch in augmented_chunks:
        if not ch.is_amendment and ch.clause_number in amended_clauses:
            ch.is_superseded = True

    return AmendmentResolutionResult(
        chunks=augmented_chunks,
        notices=notices,
        amended_clauses=amended_clauses,
    )

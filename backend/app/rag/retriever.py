import json
import re
from dataclasses import dataclass
from datetime import date
from typing import Any, Dict, List, Optional

from sqlalchemy import or_, text
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import check_fts5_available
from app.models.models import Document, DocumentChunk, DocumentPage, DocumentVersion, Package
from app.rag.vector_store import query_chroma

CLAUSE_QUERY_RE = re.compile(r"\b(?:clause|section|cl\.?)\s*(\d+(?:\.\d+){1,4})\b|\b(\d+\.\d+(?:\.\d+){0,3})\b", re.IGNORECASE)


@dataclass
class RetrievedChunk:
    chunk_id: str
    document_id: int
    version_id: int
    document_name: str
    document_type: str
    package_id: int
    package_name: str
    page_number: int
    clause_number: Optional[str]
    clause_heading: Optional[str]
    chunk_type: str
    content: str
    table_json: Optional[str]
    bbox: Optional[List[float]]
    page_width: Optional[float]
    page_height: Optional[float]
    issue_date: Optional[date]
    effective_date: Optional[date]
    authority_rank: int
    score: float
    is_amendment: bool = False
    is_superseded: bool = False


def extract_clause_numbers(query: str) -> List[str]:
    matches = CLAUSE_QUERY_RE.findall(query)
    clauses: List[str] = []
    for g1, g2 in matches:
        val = g1 or g2
        if val and val not in clauses:
            clauses.append(val)
    return clauses


def _is_effective_as_on(doc: Document, as_on_date: Optional[date]) -> bool:
    if as_on_date is None:
        return True
    eff = doc.effective_date or doc.issue_date
    if eff and eff > as_on_date:
        return False
    return True


def _hydrate_chunk(
    db: Session,
    chunk: DocumentChunk,
    doc: Document,
    pkg_name: str,
    page: Optional[DocumentPage],
    score: float,
) -> RetrievedChunk:
    bbox = None
    if chunk.bbox_json:
        try:
            bbox = json.loads(chunk.bbox_json)
        except Exception:
            bbox = None

    return RetrievedChunk(
        chunk_id=chunk.id,
        document_id=doc.id,
        version_id=chunk.version_id,
        document_name=doc.name,
        document_type=doc.document_type,
        package_id=doc.package_id,
        package_name=pkg_name,
        page_number=chunk.page_number,
        clause_number=chunk.clause_number,
        clause_heading=chunk.clause_heading,
        chunk_type=chunk.chunk_type,
        content=chunk.content,
        table_json=chunk.table_json,
        bbox=bbox,
        page_width=page.width if page else 595.0,
        page_height=page.height if page else 842.0,
        issue_date=doc.issue_date,
        effective_date=doc.effective_date,
        authority_rank=doc.authority_rank,
        score=score,
        is_amendment=(doc.document_type.lower() == "circular"),
    )


def _keyword_search_sqlite(
    db: Session,
    query: str,
    authorized_package_ids: List[int],
    limit: int = 10,
    as_on_date: Optional[date] = None,
) -> Dict[str, float]:
    """Search authorized active chunks using FTS5 if available, otherwise LIKE fallback."""
    if not authorized_package_ids:
        return {}

    tokens = [t for t in re.findall(r"[A-Za-z0-9.]+", query) if len(t) >= 2]
    if not tokens:
        return {}

    scores: Dict[str, float] = {}
    use_fts = check_fts5_available(db)

    if use_fts:
        # Build safe FTS5 OR query
        fts_terms = " OR ".join(f'"{t.replace(chr(34), "")}"' for t in tokens[:10])
        try:
            pkg_placeholders = ", ".join(str(int(pid)) for pid in authorized_package_ids)
            sql = text(
                f"""
                SELECT f.chunk_id, bm25(document_chunks_fts) AS rank
                FROM document_chunks_fts f
                JOIN document_versions v ON v.id = f.version_id
                JOIN documents d ON d.id = f.document_id
                WHERE document_chunks_fts MATCH :q
                  AND v.is_active = 1
                  AND d.is_active = 1
                  AND f.package_id IN ({pkg_placeholders})
                ORDER BY rank ASC
                LIMIT :lim
                """
            )
            rows = db.execute(sql, {"q": fts_terms, "lim": limit}).fetchall()
            for idx, (cid, rank) in enumerate(rows):
                # bm25 is negative in SQLite FTS5 (more negative = better)
                scores[cid] = max(0.25, 0.95 - idx * 0.07)
            if scores:
                return scores
        except Exception:
            pass

    # Fallback LIKE search (also strictly filtered by active version & authorized packages)
    q_filter = (
        db.query(DocumentChunk.id, DocumentChunk.content)
        .join(DocumentVersion, DocumentVersion.id == DocumentChunk.version_id)
        .join(Document, Document.id == DocumentChunk.document_id)
        .filter(
            DocumentVersion.is_active == True,  # noqa: E712
            Document.is_active == True,  # noqa: E712
            Document.package_id.in_(authorized_package_ids),
        )
    )
    if as_on_date is not None:
        q_filter = q_filter.filter(
            or_(
                Document.effective_date <= as_on_date,
                Document.effective_date.is_(None),
            )
        )

    like_clauses = [DocumentChunk.content.ilike(f"%{t}%") for t in tokens[:6]]
    rows = q_filter.filter(or_(*like_clauses)).limit(limit * 2).all()

    for cid, content in rows:
        content_lower = content.lower()
        hits = sum(1 for t in tokens if t.lower() in content_lower)
        if hits > 0:
            scores[cid] = min(0.95, 0.3 + 0.12 * hits)
    return scores


def exact_clause_lookup(
    db: Session,
    clause_numbers: List[str],
    authorized_package_ids: List[int],
    as_on_date: Optional[date] = None,
) -> List[RetrievedChunk]:
    """Direct SQL lookup for exact clause numbers across authorized active documents."""
    if not clause_numbers or not authorized_package_ids:
        return []

    rows = (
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
            DocumentVersion.is_active == True,  # noqa: E712
            Document.is_active == True,  # noqa: E712
            Document.package_id.in_(authorized_package_ids),
            or_(
                DocumentChunk.clause_number.in_(clause_numbers),
                *[DocumentChunk.content.ilike(f"%{c}%") for c in clause_numbers],
            ),
        )
        .all()
    )

    results: List[RetrievedChunk] = []
    for chunk, doc, pkg_name, page in rows:
        if not _is_effective_as_on(doc, as_on_date):
            continue
        exact_match = chunk.clause_number in clause_numbers
        score = 1.0 if exact_match else 0.85
        results.append(_hydrate_chunk(db, chunk, doc, pkg_name, page, score))

    results.sort(key=lambda r: r.score, reverse=True)
    return results


def hybrid_retrieve(
    db: Session,
    query: str,
    authorized_package_ids: List[int],
    top_k: Optional[int] = None,
    score_threshold: Optional[float] = None,
    as_on_date: Optional[date] = None,
) -> List[RetrievedChunk]:
    """Perform hybrid retrieval (ChromaDB semantic + SQLite FTS5/LIKE + exact clause lookup)
    with strict pre-retrieval package & active-version authorization.
    """
    if not authorized_package_ids:
        return []

    k = top_k or settings.RETRIEVAL_TOP_K
    threshold = score_threshold if score_threshold is not None else settings.RETRIEVAL_SCORE_THRESHOLD

    # 1. Exact clause lookup
    clause_nums = extract_clause_numbers(query)
    exact_hits = exact_clause_lookup(db, clause_nums, authorized_package_ids, as_on_date=as_on_date)
    score_map: Dict[str, float] = {h.chunk_id: h.score for h in exact_hits}
    hydrated_map: Dict[str, RetrievedChunk] = {h.chunk_id: h for h in exact_hits}

    # 2. ChromaDB semantic search (strictly filtered by is_active=True & authorized_package_ids)
    vec_hits = query_chroma(query, authorized_package_ids=authorized_package_ids, top_k=k * 2)
    for vh in vec_hits:
        cid = vh["chunk_id"]
        vscore = float(vh["vector_score"])
        score_map[cid] = max(score_map.get(cid, 0.0), vscore)

    # 3. SQLite keyword search (strictly filtered by active version & authorized_package_ids)
    kw_scores = _keyword_search_sqlite(
        db, query, authorized_package_ids=authorized_package_ids, limit=k * 2, as_on_date=as_on_date
    )
    for cid, kscore in kw_scores.items():
        if cid in score_map:
            # Boost chunks found by both semantic and keyword search
            score_map[cid] = min(1.0, max(score_map[cid], kscore) + 0.1)
        else:
            score_map[cid] = kscore

    # Hydrate any remaining chunk IDs from SQLite, enforcing active + authorized + as_on_date
    missing_ids = [cid for cid in score_map.keys() if cid not in hydrated_map]
    if missing_ids:
        rows = (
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
                DocumentChunk.id.in_(missing_ids),
                DocumentVersion.is_active == True,  # noqa: E712
                Document.is_active == True,  # noqa: E712
                Document.package_id.in_(authorized_package_ids),
            )
            .all()
        )
        for chunk, doc, pkg_name, page in rows:
            if not _is_effective_as_on(doc, as_on_date):
                continue
            hydrated_map[chunk.id] = _hydrate_chunk(
                db, chunk, doc, pkg_name, page, score_map.get(chunk.id, 0.0)
            )

    # Filter by threshold and sort
    final_results = [
        item
        for item in hydrated_map.values()
        if item.score >= threshold
    ]
    final_results.sort(key=lambda r: r.score, reverse=True)
    return final_results[:k]

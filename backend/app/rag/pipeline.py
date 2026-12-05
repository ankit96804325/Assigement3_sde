import json
from dataclasses import dataclass
from datetime import date
from typing import Dict, List, Optional

from sqlalchemy.orm import Session

from app.amendments.resolver import resolve_amendments
from app.core.config import settings
from app.models.models import ChatMessage, SystemSetting, User
from app.rag.llm_provider import generate_answer, stream_answer
from app.rag.retriever import RetrievedChunk, hybrid_retrieve
from app.schemas.schemas import CitationOut
from app.security.auth import get_authorized_package_ids
from app.variants.handlers import apply_variant_logic


def get_runtime_config(db: Session) -> Dict[str, str]:
    rows = {r.key: r.value for r in db.query(SystemSetting).all()}
    return {
        "llm_provider": rows.get("llm_provider", settings.LLM_PROVIDER),
        "llm_model": rows.get("llm_model", settings.LLM_MODEL),
        "llm_api_key": rows.get("llm_api_key", settings.LLM_API_KEY),
        "llm_base_url": rows.get("llm_base_url", settings.LLM_BASE_URL),
        "ollama_base_url": rows.get("ollama_base_url", settings.OLLAMA_BASE_URL),
        "assignment_variant": rows.get("assignment_variant", settings.ASSIGNMENT_VARIANT),
        "retrieval_top_k": rows.get("retrieval_top_k", str(settings.RETRIEVAL_TOP_K)),
        "retrieval_score_threshold": rows.get("retrieval_score_threshold", str(settings.RETRIEVAL_SCORE_THRESHOLD)),
    }


def _chunks_to_citations(chunks: List[RetrievedChunk]) -> List[CitationOut]:
    citations: List[CitationOut] = []
    seen = set()
    for ch in chunks:
        key = (ch.document_id, ch.page_number, ch.clause_number or "", ch.content[:60])
        if key in seen:
            continue
        seen.add(key)
        citations.append(
            CitationOut(
                document_id=ch.document_id,
                version_id=ch.version_id,
                document_name=ch.document_name,
                document_type=ch.document_type,
                package_name=ch.package_name,
                page_number=ch.page_number,
                clause_number=ch.clause_number,
                clause_heading=ch.clause_heading,
                passage=ch.content[:500],
                score=round(ch.score, 4),
                bbox=ch.bbox,
                page_width=ch.page_width,
                page_height=ch.page_height,
                is_amendment=ch.is_amendment,
                is_superseded=ch.is_superseded,
                effective_date=ch.effective_date.isoformat() if ch.effective_date else None,
            )
        )
    return citations


def _chunks_to_context_blocks(chunks: List[RetrievedChunk]) -> List[Dict[str, str]]:
    blocks: List[Dict[str, str]] = []
    for ch in chunks:
        blocks.append(
            {
                "document_name": ch.document_name,
                "document_type": ch.document_type,
                "page_number": str(ch.page_number),
                "clause_number": ch.clause_number or "",
                "effective_date": ch.effective_date.isoformat() if ch.effective_date else "",
                "is_amendment": str(ch.is_amendment),
                "is_superseded": str(ch.is_superseded),
                "content": ch.content,
            }
        )
    return blocks


def _expand_followup_query(question: str, history: List[Dict[str, str]]) -> str:
    """If the user asks a short follow-up like 'And for DBM?', combine with the previous user turn for retrieval."""
    q_stripped = question.strip()
    if len(q_stripped.split()) <= 6 and history:
        prev_users = [h["content"] for h in history if h["role"] == "user"]
        if prev_users:
            return f"{prev_users[-1]} {q_stripped}"
    return q_stripped


@dataclass
class PreparedRAGContext:
    variant: str
    has_answer: bool
    citations: List[CitationOut]
    context_blocks: List[Dict[str, str]]
    extra_instructions: str
    no_answer_message: Optional[str]
    runtime_cfg: Dict[str, str]


def prepare_rag_context(
    db: Session,
    user: User,
    question: str,
    history: List[Dict[str, str]],
    as_on_date: Optional[date] = None,
    variant_override: Optional[str] = None,
) -> PreparedRAGContext:
    cfg = get_runtime_config(db)
    variant = (variant_override or cfg["assignment_variant"] or "A").upper()
    top_k = int(cfg["retrieval_top_k"])
    threshold = float(cfg["retrieval_score_threshold"])

    # CRITICAL: Fresh package authorization check on every single question & follow-up
    authorized_pkg_ids = get_authorized_package_ids(db, user)
    retrieval_query = _expand_followup_query(question, history)

    chunks = hybrid_retrieve(
        db=db,
        query=retrieval_query,
        authorized_package_ids=authorized_pkg_ids,
        top_k=top_k,
        score_threshold=threshold,
        as_on_date=as_on_date,
    )

    if not chunks:
        # Check for closest low-score authorized passages (below threshold) to show as context
        closest = hybrid_retrieve(
            db=db,
            query=retrieval_query,
            authorized_package_ids=authorized_pkg_ids,
            top_k=3,
            score_threshold=0.05,
            as_on_date=as_on_date,
        )
        return PreparedRAGContext(
            variant=variant,
            has_answer=False,
            citations=_chunks_to_citations(closest),
            context_blocks=[],
            extra_instructions="",
            no_answer_message=(
                "The requested information was not found in the authorized project documents "
                "available to your account. No unverified or external answer was generated."
            ),
            runtime_cfg=cfg,
        )

    # Resolve circular amendments
    amend_res = resolve_amendments(
        db=db,
        query=retrieval_query,
        retrieved_chunks=chunks,
        authorized_package_ids=authorized_pkg_ids,
        as_on_date=as_on_date,
    )

    # Apply Variant A / B / C / D rules
    final_chunks, directive = apply_variant_logic(
        db=db,
        variant=variant,
        query=retrieval_query,
        chunks=amend_res.chunks,
        amendment_result=amend_res,
        authorized_package_ids=authorized_pkg_ids,
        as_on_date=as_on_date,
    )

    citations = _chunks_to_citations(final_chunks[:top_k])
    context_blocks = _chunks_to_context_blocks(final_chunks[:top_k])

    return PreparedRAGContext(
        variant=variant,
        has_answer=True,
        citations=citations,
        context_blocks=context_blocks,
        extra_instructions=directive.extra_instructions,
        no_answer_message=None,
        runtime_cfg=cfg,
    )


async def run_rag_chat(
    db: Session,
    user: User,
    question: str,
    history: List[Dict[str, str]],
    as_on_date: Optional[date] = None,
    variant_override: Optional[str] = None,
) -> tuple[str, PreparedRAGContext]:
    ctx = prepare_rag_context(db, user, question, history, as_on_date, variant_override)
    if not ctx.has_answer:
        return ctx.no_answer_message or "Information not found.", ctx

    cfg = ctx.runtime_cfg
    answer = await generate_answer(
        provider=cfg["llm_provider"],
        model=cfg["llm_model"],
        api_key=cfg["llm_api_key"],
        base_url=cfg["llm_base_url"],
        ollama_url=cfg["ollama_base_url"],
        question=question,
        context_blocks=ctx.context_blocks,
        history=history,
        extra_instructions=ctx.extra_instructions,
    )
    return answer, ctx

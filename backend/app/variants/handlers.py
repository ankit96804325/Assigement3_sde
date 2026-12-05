import json
import re
from dataclasses import dataclass, field
from datetime import date
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.amendments.resolver import AmendmentResolutionResult
from app.rag.retriever import RetrievedChunk, exact_clause_lookup, extract_clause_numbers


@dataclass
class VariantDirective:
    variant: str
    extra_instructions: str = ""
    exact_clause_text: Optional[str] = None
    table_matches: List[Dict[str, Any]] = field(default_factory=list)
    conflict_pairs: List[Dict[str, Any]] = field(default_factory=list)
    as_on_date_str: Optional[str] = None


def _extract_table_matches(query: str, chunks: List[RetrievedChunk]) -> List[Dict[str, Any]]:
    """Variant B helper: parse table_json and find matching rows & columns."""
    q_tokens = {t.lower() for t in re.findall(r"[A-Za-z0-9.%/-]+", query) if len(t) >= 2}
    matches: List[Dict[str, Any]] = []

    for ch in chunks:
        if ch.chunk_type != "table" or not ch.table_json:
            continue
        try:
            tdata = json.loads(ch.table_json)
        except Exception:
            continue
        headers: List[str] = tdata.get("headers", [])
        rows: List[List[str]] = tdata.get("rows", [])
        scored_rows = []
        for r in rows:
            row_str = " ".join(r).lower()
            overlap = sum(1 for tok in q_tokens if tok in row_str)
            if overlap > 0:
                scored_rows.append((overlap, r))
        scored_rows.sort(key=lambda x: x[0], reverse=True)
        top_rows = [r for _, r in scored_rows[:3]] if scored_rows else rows[:3]
        matches.append(
            {
                "document_name": ch.document_name,
                "page_number": ch.page_number,
                "headers": headers,
                "matched_rows": top_rows,
            }
        )
    return matches


def _detect_conflicts(
    chunks: List[RetrievedChunk],
    amendment_result: AmendmentResolutionResult,
) -> List[Dict[str, Any]]:
    """Variant D helper: detect two active chunks of equal authority_rank that disagree
    on numeric/technical requirements without one amending the other.
    """
    conflicts: List[Dict[str, Any]] = []
    # Group non-amendment chunks by authority_rank
    non_amend = [c for c in chunks if not c.is_amendment and not c.is_superseded]
    for i in range(len(non_amend)):
        for j in range(i + 1, len(non_amend)):
            a, b = non_amend[i], non_amend[j]
            if a.document_id == b.document_id:
                continue
            if a.authority_rank != b.authority_rank:
                continue
            # Check if they share a clause number or key technical term, but state different numbers
            same_clause = a.clause_number and b.clause_number and a.clause_number == b.clause_number
            nums_a = set(re.findall(r"\b\d+(?:\.\d+)?\s*(?:mm|%|MPa|kN|days|hours|nos|m2|m3)?\b", a.content))
            nums_b = set(re.findall(r"\b\d+(?:\.\d+)?\s*(?:mm|%|MPa|kN|days|hours|nos|m2|m3)?\b", b.content))
            if (same_clause or len(set(a.content.lower().split()) & set(b.content.lower().split())) >= 6) and nums_a != nums_b:
                conflicts.append(
                    {
                        "doc_a": a.document_name,
                        "date_a": str(a.effective_date or a.issue_date or "Unknown"),
                        "page_a": a.page_number,
                        "statement_a": a.content[:400],
                        "doc_b": b.document_name,
                        "date_b": str(b.effective_date or b.issue_date or "Unknown"),
                        "page_b": b.page_number,
                        "statement_b": b.content[:400],
                    }
                )
    return conflicts[:2]


def apply_variant_logic(
    db: Session,
    variant: str,
    query: str,
    chunks: List[RetrievedChunk],
    amendment_result: AmendmentResolutionResult,
    authorized_package_ids: List[int],
    as_on_date: Optional[date] = None,
) -> tuple[List[RetrievedChunk], VariantDirective]:
    v = (variant or "A").upper()
    directive = VariantDirective(variant=v)

    if v == "A":
        # VARIANT A: Exact Clause Retrieval
        clause_nums = extract_clause_numbers(query)
        if clause_nums:
            exact_hits = exact_clause_lookup(db, clause_nums, authorized_package_ids, as_on_date=as_on_date)
            if exact_hits:
                existing_ids = {c.chunk_id for c in chunks}
                for eh in reversed(exact_hits):
                    if eh.chunk_id not in existing_ids:
                        chunks.insert(0, eh)
                        existing_ids.add(eh.chunk_id)
                primary = next((c for c in chunks if c.clause_number in clause_nums and not c.is_superseded), exact_hits[0])
                directive.exact_clause_text = primary.content
                directive.extra_instructions = (
                    "VARIANT A (EXACT CLAUSE RETRIEVAL): The user is asking about a specific clause. "
                    "Quote the exact clause text word-for-word without paraphrasing, and provide its exact document name and page number."
                )

    elif v == "B":
        # VARIANT B: Table Reasoning
        table_matches = _extract_table_matches(query, chunks)
        directive.table_matches = table_matches
        if table_matches:
            directive.extra_instructions = (
                "VARIANT B (TABLE REASONING): Extract the exact value from the matching table row and column. "
                "Display the relevant table row with its column headers clearly, and cite the source PDF page. "
                "Never mix values across different rows or columns."
            )

    elif v == "C":
        # VARIANT C: Historical As-On Date
        if as_on_date:
            directive.as_on_date_str = as_on_date.isoformat()
            directive.extra_instructions = (
                f"VARIANT C (HISTORICAL AS-ON DATE: {as_on_date.isoformat()}): "
                f"Only rules and amendments effective on or before {as_on_date.isoformat()} are included. "
                "State clearly which rules applied as of that date and cite the historical source documents."
            )

    elif v == "D":
        # VARIANT D: Conflicting Documents
        conflicts = _detect_conflicts(chunks, amendment_result)
        directive.conflict_pairs = conflicts
        if conflicts:
            directive.extra_instructions = (
                "VARIANT D (CONFLICTING DOCUMENTS): Two documents of equal authority rank disagree and neither amends the other. "
                "Present BOTH statements, BOTH document names, their dates, and page citations, and explicitly explain that a conflict exists. "
                "Do NOT independently declare one document correct."
            )

    return chunks, directive

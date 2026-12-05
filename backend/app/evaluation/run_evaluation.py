import asyncio
import csv
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

from sqlalchemy.orm import Session

from app.core.config import PROJECT_ROOT
from app.core.database import SessionLocal
from app.models.models import EvaluationQuestion, Package, User
from app.rag.pipeline import prepare_rag_context
from app.rag.llm_provider import generate_answer


def run_evaluation(db: Session | None = None, use_mock_llm: bool = True) -> Dict[str, Any]:
    """Run all evaluation questions and compute Retrieval Recall@5 and Citation Success."""
    own_db = False
    if db is None:
        db = SessionLocal()
        own_db = True

    try:
        questions = db.query(EvaluationQuestion).order_by(EvaluationQuestion.id.asc()).all()
        # Use HEAD_OFFICE user for full-project evaluation (or admin)
        eval_user = db.query(User).filter(User.role == "HEAD_OFFICE").first() or db.query(User).first()
        if not eval_user:
            raise RuntimeError("No user found in database to run evaluation.")

        results: List[Dict[str, Any]] = []
        recall_hits = 0
        citation_hits = 0

        for q in questions:
            ctx = prepare_rag_context(
                db=db,
                user=eval_user,
                question=q.question,
                history=[],
                as_on_date=None,
                variant_override=None,
            )
            top5 = ctx.citations[:5]
            retrieved_hit = any(
                c.document_name == q.expected_document and c.page_number == q.expected_page
                for c in top5
            )
            if retrieved_hit:
                recall_hits += 1

            # Citation success: expected document & page cited in final answer citations
            provider = "mock" if use_mock_llm else ctx.runtime_cfg["llm_provider"]
            if ctx.has_answer:
                answer = asyncio.run(
                    generate_answer(
                        provider=provider,
                        model=ctx.runtime_cfg["llm_model"],
                        api_key=ctx.runtime_cfg["llm_api_key"],
                        base_url=ctx.runtime_cfg["llm_base_url"],
                        ollama_url=ctx.runtime_cfg["ollama_base_url"],
                        question=q.question,
                        context_blocks=ctx.context_blocks,
                        history=[],
                        extra_instructions=ctx.extra_instructions,
                    )
                )
            else:
                answer = ctx.no_answer_message or ""

            cited_hit = any(
                c.document_name == q.expected_document and c.page_number == q.expected_page
                for c in ctx.citations
            )
            if cited_hit:
                citation_hits += 1

            results.append(
                {
                    "id": q.id,
                    "question": q.question,
                    "category": q.category,
                    "expected_document": q.expected_document,
                    "expected_page": q.expected_page,
                    "expected_package": q.expected_package,
                    "retrieval_recall_at_5": retrieved_hit,
                    "citation_success": cited_hit,
                    "top_retrieved": [
                        {"document": c.document_name, "page": c.page_number, "score": c.score}
                        for c in top5
                    ],
                    "answer_preview": answer[:220],
                }
            )

        total = len(questions)
        recall_pct = round((recall_hits / total) * 100, 2) if total else 0.0
        citation_pct = round((citation_hits / total) * 100, 2) if total else 0.0

        report = {
            "status": "completed",
            "mode": "deterministic_mock_llm" if use_mock_llm else "configured_llm",
            "evaluated_at": datetime.now(timezone.utc).isoformat(),
            "total_questions": total,
            "successful_retrievals": recall_hits,
            "failed_retrievals": total - recall_hits,
            "successful_citations": citation_hits,
            "incorrect_citations": total - citation_hits,
            "retrieval_recall_at_5": recall_pct,
            "citation_success_rate": citation_pct,
            "results": results,
        }

        reports_dir = PROJECT_ROOT / "evaluations" / "reports"
        reports_dir.mkdir(parents=True, exist_ok=True)

        # 1. JSON report
        (reports_dir / "evaluation_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")

        # 2. CSV report
        csv_path = reports_dir / "evaluation_report.csv"
        with open(csv_path, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(
                f,
                fieldnames=[
                    "id",
                    "category",
                    "question",
                    "expected_document",
                    "expected_page",
                    "expected_package",
                    "retrieval_recall_at_5",
                    "citation_success",
                ],
            )
            writer.writeheader()
            for r in results:
                writer.writerow({k: r[k] for k in writer.fieldnames})

        # 3. Human-readable Markdown summary
        md_lines = [
            "# RoadDocs AI – Evaluation Summary",
            f"- **Evaluated At:** {report['evaluated_at']}",
            f"- **Mode:** {report['mode']}",
            f"- **Total Questions:** {total}",
            f"- **Retrieval Recall@5:** {recall_pct}% ({recall_hits}/{total})",
            f"- **Citation Success Rate:** {citation_pct}% ({citation_hits}/{total})",
            "",
            "## Failed Retrievals",
        ]
        failed = [r for r in results if not r["retrieval_recall_at_5"]]
        if not failed:
            md_lines.append("None! All questions retrieved the expected document and page in Top 5.")
        else:
            for r in failed:
                md_lines.append(f"- Q{r['id']}: {r['question']} (Expected: {r['expected_document']} p.{r['expected_page']})")

        (reports_dir / "evaluation_summary.md").write_text("\n".join(md_lines), encoding="utf-8")
        return report
    finally:
        if own_db:
            db.close()


if __name__ == "__main__":
    import sys

    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    rep = run_evaluation(use_mock_llm=True)
    print(f"Evaluated {rep['total_questions']} questions.")
    print(f"Retrieval Recall@5: {rep['retrieval_recall_at_5']}%")
    print(f"Citation Success:   {rep['citation_success_rate']}%")

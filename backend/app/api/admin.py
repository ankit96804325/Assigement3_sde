import json
from collections import Counter
from pathlib import Path
from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.api.auth import build_user_out
from app.core.config import PROJECT_ROOT, settings
from app.core.database import get_db
from app.core.security import hash_password
from app.models.models import (
    ChatMessage,
    Conversation,
    Document,
    DocumentVersion,
    EvaluationQuestion,
    Feedback,
    IndexingJob,
    Package,
    SystemSetting,
    User,
    UserPackage,
)
from app.rag.pipeline import get_runtime_config
from app.schemas.schemas import (
    PackageAssignRequest,
    SystemSettingsOut,
    SystemSettingsUpdate,
    UserCreateRequest,
    UserOut,
)
from app.security.auth import log_audit, require_admin

router = APIRouter(prefix="/api/admin", tags=["Admin"])


@router.get("/dashboard")
def admin_dashboard(
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    total_questions = db.query(func.count(ChatMessage.id)).filter(ChatMessage.role == "user").scalar() or 0
    pos_feedback = db.query(func.count(Feedback.id)).filter(Feedback.rating > 0).scalar() or 0
    neg_feedback = db.query(func.count(Feedback.id)).filter(Feedback.rating < 0).scalar() or 0

    total_docs = db.query(func.count(Document.id)).filter(Document.is_active == True).scalar() or 0  # noqa: E712
    ready_docs = (
        db.query(func.count(DocumentVersion.id))
        .filter(DocumentVersion.is_active == True, DocumentVersion.status == "READY")  # noqa: E712
        .scalar()
        or 0
    )
    failed_jobs = db.query(func.count(IndexingJob.id)).filter(IndexingJob.status == "FAILED").scalar() or 0
    queued_jobs = db.query(func.count(IndexingJob.id)).filter(IndexingJob.status.in_(["QUEUED", "PROCESSING"])).scalar() or 0

    # Most accessed / cited documents from assistant messages
    doc_counter: Counter[str] = Counter()
    asst_msgs = db.query(ChatMessage.citations_json).filter(ChatMessage.role == "assistant").limit(200).all()
    for (cjson,) in asst_msgs:
        if not cjson:
            continue
        try:
            for c in json.loads(cjson):
                if c.get("document_name"):
                    doc_counter[c["document_name"]] += 1
        except Exception:
            pass

    recent_convs = (
        db.query(Conversation, User.email)
        .join(User, User.id == Conversation.user_id)
        .order_by(Conversation.updated_at.desc())
        .limit(10)
        .all()
    )

    return {
        "total_questions": total_questions,
        "positive_feedback": pos_feedback,
        "negative_feedback": neg_feedback,
        "total_documents": total_docs,
        "ready_documents": ready_docs,
        "failed_jobs": failed_jobs,
        "queued_jobs": queued_jobs,
        "most_accessed_documents": [{"name": k, "citations": v} for k, v in doc_counter.most_common(6)],
        "recent_conversations": [
            {
                "id": c.id,
                "title": c.title,
                "user_email": email,
                "updated_at": c.updated_at.isoformat(),
            }
            for c, email in recent_convs
        ],
    }


@router.get("/feedback")
def list_feedback(
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    rows = (
        db.query(Feedback, ChatMessage.content, User.email)
        .join(ChatMessage, ChatMessage.id == Feedback.message_id)
        .join(User, User.id == Feedback.user_id)
        .order_by(Feedback.created_at.desc())
        .limit(100)
        .all()
    )
    return [
        {
            "id": fb.id,
            "message_id": fb.message_id,
            "user_email": email,
            "rating": fb.rating,
            "comment": fb.comment,
            "answer_preview": msg_content[:250],
            "created_at": fb.created_at.isoformat(),
        }
        for fb, msg_content, email in rows
    ]


@router.get("/users", response_model=List[UserOut])
def list_users(
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    users = db.query(User).order_by(User.id.asc()).all()
    return [build_user_out(db, u) for u in users]


@router.post("/users", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def create_user(
    payload: UserCreateRequest,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    email = payload.email.strip().lower()
    if db.query(User).filter(User.email == email).first():
        raise HTTPException(status_code=400, detail="Email already exists")

    user = User(
        email=email,
        full_name=payload.full_name.strip(),
        hashed_password=hash_password(payload.password),
        role=payload.role,
        is_active=True,
    )
    db.add(user)
    db.flush()

    for pid in payload.package_ids:
        if db.query(Package).filter(Package.id == pid).first():
            db.add(UserPackage(user_id=user.id, package_id=pid))
    db.commit()
    db.refresh(user)
    log_audit(db, current_user.id, "CREATE_USER", "user", str(user.id), f"Role: {user.role}")
    return build_user_out(db, user)


@router.post("/packages/assign", response_model=UserOut)
def assign_packages(
    payload: PackageAssignRequest,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    user = db.query(User).filter(User.id == payload.user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    db.query(UserPackage).filter(UserPackage.user_id == user.id).delete()
    for pid in payload.package_ids:
        if db.query(Package).filter(Package.id == pid).first():
            db.add(UserPackage(user_id=user.id, package_id=pid))
    db.commit()
    log_audit(db, current_user.id, "ASSIGN_PACKAGES", "user", str(user.id), f"Packages: {payload.package_ids}")
    return build_user_out(db, user)


@router.get("/evaluation")
def get_evaluation_report(
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    report_file = PROJECT_ROOT / "evaluations" / "reports" / "evaluation_report.json"
    questions_count = db.query(func.count(EvaluationQuestion.id)).scalar() or 0
    if report_file.exists():
        data = json.loads(report_file.read_text(encoding="utf-8"))
        data["questions_in_db"] = questions_count
        return data
    return {
        "status": "not_run",
        "questions_in_db": questions_count,
        "total_questions": questions_count,
        "retrieval_recall_at_5": 0.0,
        "citation_success_rate": 0.0,
        "results": [],
    }


@router.post("/evaluation/run")
def trigger_evaluation(
    mode: str = "deterministic",
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    from app.evaluation.run_evaluation import run_evaluation

    report = run_evaluation(db=db, use_mock_llm=(mode == "deterministic"))
    log_audit(db, current_user.id, "RUN_EVALUATION", "evaluation", None, f"Mode: {mode}")
    return report


@router.get("/settings", response_model=SystemSettingsOut)
def get_settings(
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    cfg = get_runtime_config(db)
    return SystemSettingsOut(
        llm_provider=cfg["llm_provider"],
        llm_model=cfg["llm_model"],
        llm_base_url=cfg["llm_base_url"],
        ollama_base_url=cfg["ollama_base_url"],
        llm_api_key_set=bool(cfg["llm_api_key"]),
        assignment_variant=cfg["assignment_variant"],
        retrieval_top_k=int(cfg["retrieval_top_k"]),
        retrieval_score_threshold=float(cfg["retrieval_score_threshold"]),
        demo_mode=settings.DEMO_MODE,
    )


@router.put("/settings", response_model=SystemSettingsOut)
def update_settings(
    payload: SystemSettingsUpdate,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    updates = payload.model_dump(exclude_unset=True)
    for k, v in updates.items():
        if v is None:
            continue
        if k == "llm_api_key" and v == "":
            continue
        row = db.query(SystemSetting).filter(SystemSetting.key == k).first()
        if row:
            row.value = str(v)
        else:
            db.add(SystemSetting(key=k, value=str(v)))
    db.commit()
    log_audit(db, current_user.id, "UPDATE_SETTINGS", "settings", None, f"Keys: {list(updates.keys())}")
    return get_settings(current_user=current_user, db=db)

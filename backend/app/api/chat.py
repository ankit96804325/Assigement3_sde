import json
from datetime import datetime, timezone
from typing import List

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.models import ChatMessage, Conversation, Feedback, User
from app.rag.llm_provider import LLMConfigurationError, stream_answer
from app.rag.pipeline import prepare_rag_context, run_rag_chat
from app.schemas.schemas import (
    ChatMessageOut,
    ChatRequest,
    CitationOut,
    ConversationOut,
    FeedbackRequest,
)
from app.security.auth import get_current_user, log_audit

router = APIRouter(prefix="/api/chat", tags=["Chat"])


def _to_message_out(msg: ChatMessage) -> ChatMessageOut:
    cits: List[CitationOut] = []
    if msg.citations_json:
        try:
            raw = json.loads(msg.citations_json)
            cits = [CitationOut(**c) for c in raw]
        except Exception:
            cits = []
    return ChatMessageOut(
        id=msg.id,
        conversation_id=msg.conversation_id,
        role=msg.role,
        content=msg.content,
        citations=cits,
        variant_used=msg.variant_used,
        as_on_date=msg.as_on_date,
        has_answer=msg.has_answer,
        created_at=msg.created_at,
    )


@router.post("")
async def chat_endpoint(
    payload: ChatRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if payload.conversation_id:
        conv = (
            db.query(Conversation)
            .filter(Conversation.id == payload.conversation_id, Conversation.user_id == current_user.id)
            .first()
        )
        if not conv:
            raise HTTPException(status_code=404, detail="Conversation not found")
    else:
        title = payload.question.strip()[:80]
        conv = Conversation(
            user_id=current_user.id,
            title=title or "New Conversation",
            as_on_date=payload.as_on_date,
        )
        db.add(conv)
        db.flush()

    # Load prior conversation history (never used to bypass authorization!)
    prior_msgs = (
        db.query(ChatMessage)
        .filter(ChatMessage.conversation_id == conv.id)
        .order_by(ChatMessage.created_at.asc())
        .all()
    )
    history = [{"role": m.role, "content": m.content} for m in prior_msgs]

    user_msg = ChatMessage(
        conversation_id=conv.id,
        role="user",
        content=payload.question.strip(),
        as_on_date=payload.as_on_date,
    )
    db.add(user_msg)
    conv.updated_at = datetime.now(timezone.utc)
    db.commit()

    if not payload.stream:
        try:
            answer_text, ctx = await run_rag_chat(
                db=db,
                user=current_user,
                question=payload.question.strip(),
                history=history,
                as_on_date=payload.as_on_date,
                variant_override=payload.variant,
            )
        except LLMConfigurationError as exc:
            raise HTTPException(status_code=503, detail=str(exc))

        asst_msg = ChatMessage(
            conversation_id=conv.id,
            role="assistant",
            content=answer_text,
            citations_json=json.dumps([c.model_dump() for c in ctx.citations]),
            variant_used=ctx.variant,
            as_on_date=payload.as_on_date,
            has_answer=ctx.has_answer,
        )
        db.add(asst_msg)
        db.commit()
        db.refresh(asst_msg)
        log_audit(db, current_user.id, "CHAT_QUERY", "conversation", str(conv.id))
        return _to_message_out(asst_msg)

    # Streaming SSE mode
    ctx = prepare_rag_context(
        db=db,
        user=current_user,
        question=payload.question.strip(),
        history=history,
        as_on_date=payload.as_on_date,
        variant_override=payload.variant,
    )

    async def event_stream():
        meta_payload = {
            "conversation_id": conv.id,
            "variant_used": ctx.variant,
            "has_answer": ctx.has_answer,
            "citations": [c.model_dump() for c in ctx.citations],
        }
        yield f"event: metadata\ndata: {json.dumps(meta_payload)}\n\n"

        full_text_parts: List[str] = []
        if not ctx.has_answer:
            msg_text = ctx.no_answer_message or "Information not found."
            full_text_parts.append(msg_text)
            yield f"event: token\ndata: {json.dumps({'text': msg_text})}\n\n"
        else:
            cfg = ctx.runtime_cfg
            try:
                async for tok in stream_answer(
                    provider=cfg["llm_provider"],
                    model=cfg["llm_model"],
                    api_key=cfg["llm_api_key"],
                    base_url=cfg["llm_base_url"],
                    ollama_url=cfg["ollama_base_url"],
                    question=payload.question.strip(),
                    context_blocks=ctx.context_blocks,
                    history=history,
                    extra_instructions=ctx.extra_instructions,
                ):
                    full_text_parts.append(tok)
                    yield f"event: token\ndata: {json.dumps({'text': tok})}\n\n"
            except LLMConfigurationError as exc:
                yield f"event: error\ndata: {json.dumps({'error': str(exc)})}\n\n"
                return

        final_content = "".join(full_text_parts).strip()
        asst_msg = ChatMessage(
            conversation_id=conv.id,
            role="assistant",
            content=final_content,
            citations_json=json.dumps([c.model_dump() for c in ctx.citations]),
            variant_used=ctx.variant,
            as_on_date=payload.as_on_date,
            has_answer=ctx.has_answer,
        )
        db.add(asst_msg)
        db.commit()
        db.refresh(asst_msg)
        log_audit(db, current_user.id, "CHAT_QUERY", "conversation", str(conv.id))
        yield f"event: done\ndata: {json.dumps({'message_id': asst_msg.id, 'conversation_id': conv.id})}\n\n"

    return StreamingResponse(event_stream(), media_type="text/event-stream")


@router.get("/conversations", response_model=List[ConversationOut])
def list_conversations(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    convs = (
        db.query(Conversation)
        .filter(Conversation.user_id == current_user.id)
        .order_by(Conversation.updated_at.desc())
        .limit(50)
        .all()
    )
    return [
        ConversationOut(
            id=c.id,
            title=c.title,
            as_on_date=c.as_on_date,
            created_at=c.created_at,
            updated_at=c.updated_at,
            messages=[],
        )
        for c in convs
    ]


@router.get("/conversations/{conv_id}", response_model=ConversationOut)
def get_conversation(
    conv_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    conv = (
        db.query(Conversation)
        .filter(Conversation.id == conv_id, Conversation.user_id == current_user.id)
        .first()
    )
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found")
    msgs = (
        db.query(ChatMessage)
        .filter(ChatMessage.conversation_id == conv.id)
        .order_by(ChatMessage.created_at.asc())
        .all()
    )
    return ConversationOut(
        id=conv.id,
        title=conv.title,
        as_on_date=conv.as_on_date,
        created_at=conv.created_at,
        updated_at=conv.updated_at,
        messages=[_to_message_out(m) for m in msgs],
    )


@router.delete("/conversations/{conv_id}")
def delete_conversation(
    conv_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    conv = (
        db.query(Conversation)
        .filter(Conversation.id == conv_id, Conversation.user_id == current_user.id)
        .first()
    )
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found")
    db.delete(conv)
    db.commit()
    return {"message": "Conversation deleted"}


@router.post("/feedback")
def submit_feedback(
    payload: FeedbackRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    msg = db.query(ChatMessage).filter(ChatMessage.id == payload.message_id).first()
    if not msg:
        raise HTTPException(status_code=404, detail="Chat message not found")
    conv = db.query(Conversation).filter(Conversation.id == msg.conversation_id).first()
    if not conv or conv.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="Access denied")

    existing = (
        db.query(Feedback)
        .filter(Feedback.message_id == msg.id, Feedback.user_id == current_user.id)
        .first()
    )
    if existing:
        existing.rating = payload.rating
        existing.comment = payload.comment
    else:
        db.add(
            Feedback(
                message_id=msg.id,
                user_id=current_user.id,
                rating=payload.rating,
                comment=payload.comment,
            )
        )
    db.commit()
    return {"message": "Feedback recorded"}

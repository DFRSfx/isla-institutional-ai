import json
import os
from collections.abc import Iterator
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import StreamingResponse
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from datetime import UTC, datetime

from app.agent.graph import AgentOrchestrator
from app.agent.llm_client import OpenAICompatibleLLMClient
from app.api.deps import get_current_user
from app.core.permissions import can_view_all_researchers
from app.database.session import get_db
from app.models.conversation import Conversation, Message
from app.models.user import User
from app.schemas import (
    ChatRequest,
    ChatResponse,
    ConversationResponse,
    ConversationUpdateRequest,
    MessageFeedbackRequest,
    MessageResponse,
    ReportBundleResponse,
)
from app.services.audit import record_audit_log
from app.services.observability import get_metrics_snapshot

router = APIRouter(tags=["agent"])


MODEL_TIER_PRESETS: dict[str, tuple[str, float]] = {
    "fast": ("qwen2.5:7b", 45.0),
    "balanced": ("hf.co/unsloth/Qwen3.5-9B-GGUF:Q4_K_M", 90.0),
    "accurate": ("hf.co/bartowski/Qwen2.5-14B-Instruct-GGUF:IQ4_XS", 180.0),
}

CLOUD_MODEL_NAME = "deepseek/deepseek-v4.1-flash-1214"
CLOUD_BASE_URL = "https://openrouter.ai/api/v1"


def get_orchestrator() -> AgentOrchestrator:
    return AgentOrchestrator()


def _resolve_orchestrator_for_tier(
    orchestrator: AgentOrchestrator,
    model_tier: str | None,
) -> AgentOrchestrator:
    if not model_tier:
        return orchestrator
    llm_client = getattr(orchestrator, "llm_client", None)
    if not isinstance(llm_client, OpenAICompatibleLLMClient):
        return orchestrator

    if model_tier == "cloud":
        api_key = (os.getenv("OPENROUTER_API_KEY") or "").strip()
        if not api_key:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="OPENROUTER_API_KEY não está configurada no servidor para usar o modelo DeepSeek (externo).",
            )
        updated_settings = llm_client.settings.model_copy(
            update={
                "llm_provider": "openai_compatible",
                "llm_base_url": CLOUD_BASE_URL,
                "llm_model": CLOUD_MODEL_NAME,
                "llm_api_key": api_key,
                "llm_allow_external_endpoints": True,
                "llm_timeout_seconds": max(llm_client.settings.llm_timeout_seconds, 60.0),
            }
        )
        return AgentOrchestrator(
            reports_dir=orchestrator.reports_dir,
            llm_client=OpenAICompatibleLLMClient(settings=updated_settings),
        )

    if model_tier not in MODEL_TIER_PRESETS:
        return orchestrator
    if llm_client.settings.llm_provider != "openai_compatible":
        return orchestrator
    model_name, min_timeout = MODEL_TIER_PRESETS[model_tier]
    updated_settings = llm_client.settings.model_copy(
        update={
            "llm_model": model_name,
            "llm_timeout_seconds": max(llm_client.settings.llm_timeout_seconds, min_timeout),
        }
    )
    return AgentOrchestrator(
        reports_dir=orchestrator.reports_dir,
        llm_client=OpenAICompatibleLLMClient(settings=updated_settings),
    )


@router.post("/chat", response_model=ChatResponse)
def chat(
    payload: ChatRequest,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    orchestrator: AgentOrchestrator = Depends(get_orchestrator),
) -> ChatResponse:
    active_orchestrator = _resolve_orchestrator_for_tier(orchestrator, payload.model_tier)
    result = active_orchestrator.handle_message(
        db,
        user=user,
        message_text=payload.message,
        conversation_id=payload.conversation_id,
        ip_address=request.client.host if request.client else None,
    )
    return ChatResponse(
        conversation_id=result.conversation_id,
        message_id=result.message_id,
        answer=result.answer,
        needs_clarification=result.needs_clarification,
        plan=result.plan,
        tool_calls=result.tool_calls,
        sources=result.sources,
        report_bundle=(
            ReportBundleResponse(**result.report_bundle) if result.report_bundle else None
        ),
        analytics_summary=result.analytics_summary,
    )


@router.post("/chat/stream")
def chat_stream(
    payload: ChatRequest,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    orchestrator: AgentOrchestrator = Depends(get_orchestrator),
) -> StreamingResponse:
    ip = request.client.host if request.client else None
    active_orchestrator = _resolve_orchestrator_for_tier(orchestrator, payload.model_tier)

    def event_generator() -> Iterator[str]:
        for evt in active_orchestrator.handle_message_stream(
            db,
            user=user,
            message_text=payload.message,
            conversation_id=payload.conversation_id,
            ip_address=ip,
        ):
            name = evt["event"]
            data = json.dumps(evt["data"], ensure_ascii=False, default=str)
            yield f"event: {name}\ndata: {data}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.get("/conversations", response_model=list[ConversationResponse])
def list_conversations(
    include_archived: bool = False,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ConversationResponse]:
    stmt = select(Conversation).where(Conversation.user_id == user.id)
    if not include_archived:
        stmt = stmt.where(Conversation.is_archived.is_(False))
    convs = db.scalars(
        stmt.order_by(desc(Conversation.is_pinned), desc(Conversation.updated_at)).limit(100)
    ).all()
    return [ConversationResponse.model_validate(c) for c in convs]


@router.get("/conversations/search")
def search_conversations(
    q: str,
    limit: int = 20,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict[str, object]]:
    term = (q or "").strip()
    if not term:
        return []
    bounded = max(1, min(int(limit), 50))
    pattern = f"%{term}%"
    term_lower = term.lower()

    # Procura no título OU no conteúdo de qualquer mensagem pertencente ao utilizador
    msg_sub = (
        select(Message.conversation_id)
        .where(Message.content.ilike(pattern))
        .distinct()
    )
    convs = db.scalars(
        select(Conversation)
        .where(
            Conversation.user_id == user.id,
            (Conversation.title.ilike(pattern) | Conversation.id.in_(msg_sub)),
        )
        .order_by(desc(Conversation.is_pinned), desc(Conversation.updated_at))
        .limit(bounded)
    ).all()

    results: list[dict[str, object]] = []
    for c in convs:
        title_hit = term_lower in (c.title or "").lower()
        snippet: str | None = None
        match_source = "title" if title_hit else "message"
        msg = db.scalar(
            select(Message)
            .where(Message.conversation_id == c.id, Message.content.ilike(pattern))
            .order_by(desc(Message.created_at))
            .limit(1)
        )
        if msg is not None and msg.content:
            raw = " ".join(msg.content.split())
            idx = raw.lower().find(term_lower)
            if idx >= 0:
                start = max(0, idx - 38)
                end = min(len(raw), idx + len(term) + 64)
                prefix = "…" if start > 0 else ""
                suffix = "…" if end < len(raw) else ""
                snippet = f"{prefix}{raw[start:end]}{suffix}"
                if not title_hit:
                    match_source = "message"
        results.append(
            {
                "id": str(c.id),
                "title": c.title,
                "is_pinned": c.is_pinned,
                "is_archived": c.is_archived,
                "updated_at": c.updated_at.isoformat() if c.updated_at else None,
                "match_source": match_source,
                "snippet": snippet,
            }
        )
    return results


@router.get("/conversations/{conversation_id}/messages", response_model=list[MessageResponse])
def list_conversation_messages(
    conversation_id: UUID,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[MessageResponse]:
    conv = db.scalar(
        select(Conversation).where(
            Conversation.id == conversation_id,
            Conversation.user_id == user.id,
        )
    )
    if conv is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversação não encontrada.",
        )
    msgs = db.scalars(
        select(Message)
        .where(Message.conversation_id == conv.id)
        .order_by(Message.created_at)
    ).all()

    out: list[MessageResponse] = []
    for m in msgs:
        restored_bundle: ReportBundleResponse | None = None
        for tc in reversed(m.tool_calls_json or []):
            if isinstance(tc, dict) and isinstance(tc.get("report_bundle"), dict):
                restored_bundle = ReportBundleResponse(**tc["report_bundle"])
                break
        item = MessageResponse.model_validate(m)
        item.report_bundle = restored_bundle
        out.append(item)
    return out


@router.delete("/conversations/{conversation_id}")
def delete_conversation(
    conversation_id: UUID,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    conv = db.scalar(
        select(Conversation).where(
            Conversation.id == conversation_id,
            Conversation.user_id == user.id,
        )
    )
    if conv is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversação não encontrada.",
        )

    title = conv.title
    db.delete(conv)
    record_audit_log(
        db,
        action="conversation.delete",
        resource_type="conversation",
        resource_id=str(conversation_id),
        user_id=user.id,
        user_role=user.role,
        status="success",
        details={"title": title},
        ip_address=request.client.host if request.client else None,
    )
    db.commit()
    return {"status": "deleted", "conversation_id": str(conversation_id)}


@router.patch("/conversations/{conversation_id}", response_model=ConversationResponse)
def update_conversation(
    conversation_id: UUID,
    payload: ConversationUpdateRequest,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ConversationResponse:
    conv = db.scalar(
        select(Conversation).where(
            Conversation.id == conversation_id,
            Conversation.user_id == user.id,
        )
    )
    if conv is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversação não encontrada.",
        )

    changes: dict[str, object] = {}
    if payload.title is not None:
        cleaned = payload.title.strip()
        if not cleaned:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="O título da conversação não pode estar vazio.",
            )
        conv.title = cleaned[:255]
        changes["title"] = conv.title
    if payload.is_pinned is not None:
        conv.is_pinned = payload.is_pinned
        changes["is_pinned"] = conv.is_pinned
    if payload.is_archived is not None:
        conv.is_archived = payload.is_archived
        if conv.is_archived:
            conv.is_pinned = False
        changes["is_archived"] = conv.is_archived

    if changes:
        record_audit_log(
            db,
            action="conversation.update",
            resource_type="conversation",
            resource_id=str(conversation_id),
            user_id=user.id,
            user_role=user.role,
            status="success",
            details=changes,
            ip_address=request.client.host if request.client else None,
        )
        db.commit()
        db.refresh(conv)

    return ConversationResponse.model_validate(conv)


@router.post("/messages/{message_id}/feedback", response_model=MessageResponse)
def submit_message_feedback(
    message_id: UUID,
    payload: MessageFeedbackRequest,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MessageResponse:
    msg = db.scalar(
        select(Message)
        .join(Conversation, Message.conversation_id == Conversation.id)
        .where(Message.id == message_id, Conversation.user_id == user.id)
    )
    if msg is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Mensagem não encontrada.",
        )
    if msg.role != "assistant":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Apenas respostas do assistente podem receber feedback.",
        )

    msg.feedback_rating = payload.rating
    msg.feedback_reason = (payload.reason or "").strip() or None
    msg.feedback_at = datetime.now(UTC)
    record_audit_log(
        db,
        action="agent.message.feedback",
        resource_type="message",
        resource_id=str(msg.id),
        user_id=user.id,
        user_role=user.role,
        status="success",
        details={
            "rating": msg.feedback_rating,
            "has_reason": bool(msg.feedback_reason),
            "reason_preview": (msg.feedback_reason or "")[:160],
        },
        ip_address=request.client.host if request.client else None,
    )
    db.commit()
    db.refresh(msg)
    return MessageResponse.model_validate(msg)


@router.get("/metrics/production")
def production_metrics(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    if not can_view_all_researchers(user.role):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Apenas Administradores ou Direção podem consultar métricas de produção.",
        )
    return get_metrics_snapshot(db)


@router.get("/feedback/summary")
def feedback_summary(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    if not can_view_all_researchers(user.role):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Apenas Administradores ou Direção podem consultar o resumo de feedback.",
        )
    rows = db.scalars(
        select(Message)
        .where(Message.feedback_rating.is_not(None))
        .order_by(desc(Message.feedback_at))
        .limit(100)
    ).all()
    up_count = sum(1 for r in rows if r.feedback_rating == "up")
    down_count = sum(1 for r in rows if r.feedback_rating == "down")
    return {
        "total": len(rows),
        "up": up_count,
        "down": down_count,
        "recent_negative": [
            {
                "message_id": str(r.id),
                "conversation_id": str(r.conversation_id),
                "reason": r.feedback_reason,
                "feedback_at": r.feedback_at.isoformat() if r.feedback_at else None,
                "answer_preview": r.content[:200],
            }
            for r in rows
            if r.feedback_rating == "down"
        ][:20],
    }

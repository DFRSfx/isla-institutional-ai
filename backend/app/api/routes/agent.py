import json
from collections.abc import Iterator
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import StreamingResponse
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.agent.graph import AgentOrchestrator
from app.agent.llm_client import OpenAICompatibleLLMClient
from app.api.deps import get_current_user
from app.database.session import get_db
from app.models.conversation import Conversation, Message
from app.models.user import User
from app.schemas import (
    ChatRequest,
    ChatResponse,
    ConversationResponse,
    ConversationUpdateRequest,
    MessageResponse,
    ReportBundleResponse,
)
from app.services.audit import record_audit_log

router = APIRouter(tags=["agent"])


MODEL_TIER_PRESETS: dict[str, tuple[str, float]] = {
    "fast": ("qwen2.5:7b", 45.0),
    "balanced": ("hf.co/unsloth/Qwen3.5-9B-GGUF:Q4_K_M", 90.0),
    "accurate": ("hf.co/bartowski/Qwen2.5-14B-Instruct-GGUF:IQ4_XS", 180.0),
}


def get_orchestrator() -> AgentOrchestrator:
    return AgentOrchestrator()


def _resolve_orchestrator_for_tier(
    orchestrator: AgentOrchestrator,
    model_tier: str | None,
) -> AgentOrchestrator:
    if not model_tier or model_tier not in MODEL_TIER_PRESETS:
        return orchestrator
    llm_client = getattr(orchestrator, "llm_client", None)
    if not isinstance(llm_client, OpenAICompatibleLLMClient):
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

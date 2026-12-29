"""Dispatch triage and grounded RAG assistant endpoints."""

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.api.deps import require_roles
from app.core.config import Settings, get_settings
from app.db.models import User, UserRole
from app.db.session import get_db
from app.domain.ai_provider import (
    LLMProvider,
    LocalGroundedProvider,
    OpenAICompatibleProvider,
)
from app.domain.dispatch_advisor import DispatchAdvisor, RuleBasedDispatchAdvisor
from app.schemas.shipment import (
    AssistantAskRequest,
    AssistantAskResponse,
    CitationResponse,
    ToolCallResponse,
    TriageResponse,
)
from app.services.assistant_service import ask_dispatch_assistant, stream_assistant_events
from app.services.shipment_service import build_shipment_snapshot, get_shipment_with_events

router = APIRouter(prefix="/assistant", tags=["Dispatch Assistant"])


def get_dispatch_advisor() -> DispatchAdvisor:
    return RuleBasedDispatchAdvisor()


def get_llm_provider(settings: Settings = Depends(get_settings)) -> LLMProvider:
    if (
        settings.llm_provider == "openai_compatible"
        and settings.llm_api_base_url
        and settings.llm_model
    ):
        return OpenAICompatibleProvider(
            base_url=settings.llm_api_base_url,
            model=settings.llm_model,
            api_key=settings.llm_api_key,
        )
    return LocalGroundedProvider()


@router.get("/triage/{shipment_id}", response_model=TriageResponse)
def triage_shipment(
    shipment_id: str,
    _current_user: User = Depends(require_roles(UserRole.DISPATCHER, UserRole.ADMIN)),
    db: Session = Depends(get_db),
    advisor: DispatchAdvisor = Depends(get_dispatch_advisor),
) -> TriageResponse:
    shipment = get_shipment_with_events(db, shipment_id)
    recommendation = advisor.evaluate(build_shipment_snapshot(shipment))
    return TriageResponse(
        tracking_number=recommendation.tracking_number,
        risk_level=recommendation.risk_level,
        reason_codes=recommendation.reason_codes,
        recommended_action=recommendation.recommended_action,
        engine=recommendation.engine,
        hours_to_sla=recommendation.hours_to_sla,
    )


@router.post("/ask", response_model=AssistantAskResponse)
def ask_assistant(
    payload: AssistantAskRequest,
    _current_user: User = Depends(require_roles(UserRole.DISPATCHER, UserRole.ADMIN)),
    db: Session = Depends(get_db),
    advisor: DispatchAdvisor = Depends(get_dispatch_advisor),
    provider: LLMProvider = Depends(get_llm_provider),
) -> AssistantAskResponse:
    result = ask_dispatch_assistant(
        db,
        question=payload.question,
        shipment_id=payload.shipment_id,
        top_k=payload.top_k,
        provider=provider,
        advisor=advisor,
    )
    return AssistantAskResponse(
        answer=result.answer,
        citations=[
            CitationResponse(
                citation=c.citation,
                title=c.title,
                section=c.section,
                score=c.score,
            )
            for c in result.citations
        ],
        tool_calls=[
            ToolCallResponse(tool=t.tool, arguments=t.arguments, result=t.result)
            for t in result.tool_calls
        ],
        engine=result.engine,
        abstained=result.abstained,
    )


@router.post("/ask/stream")
def ask_assistant_stream(
    payload: AssistantAskRequest,
    _current_user: User = Depends(require_roles(UserRole.DISPATCHER, UserRole.ADMIN)),
    db: Session = Depends(get_db),
    advisor: DispatchAdvisor = Depends(get_dispatch_advisor),
    provider: LLMProvider = Depends(get_llm_provider),
) -> StreamingResponse:
    result = ask_dispatch_assistant(
        db,
        question=payload.question,
        shipment_id=payload.shipment_id,
        top_k=payload.top_k,
        provider=provider,
        advisor=advisor,
    )
    return StreamingResponse(
        stream_assistant_events(result),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )

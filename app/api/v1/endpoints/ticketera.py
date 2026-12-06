"""
Demo ticketera: espejo de /health y /chat/* bajo /ticketera.

El front solo cambia su URL base (.../api/v1 → .../api/v1/ticketera). La lógica
(cuota, rollback, SSE, errores, log) es la de chat.py; aquí solo cambia el agente.
"""
from typing import Optional

from fastapi import APIRouter
from fastapi.responses import StreamingResponse

from app.api.dependencies import LogUsageServiceDep, QuotaServiceDep, TicketeraServiceDep
from app.api.v1.endpoints import chat, health
from app.schemas.chat import HealthResponse, HistoryResponse, MessageRequest, MessageResponse

router = APIRouter()

router.add_api_route("/health", health.health_check, response_model=HealthResponse, summary="Health check (demo ticketera)")


@router.post("/chat/message", response_model=MessageResponse, summary="Demo ticketera: respuesta completa")
async def send_message(
    request: MessageRequest,
    service: TicketeraServiceDep,
    quota: QuotaServiceDep,
    log_svc: LogUsageServiceDep,
) -> MessageResponse:
    return await chat.send_message(request, service, quota, log_svc)


@router.post("/chat/stream", summary="Demo ticketera: respuesta en streaming (SSE)")
async def stream_message(
    request: MessageRequest,
    service: TicketeraServiceDep,
    quota: QuotaServiceDep,
    log_svc: LogUsageServiceDep,
) -> StreamingResponse:
    return await chat.stream_message(request, service, quota, log_svc)


@router.get("/chat/history", response_model=HistoryResponse, summary="Demo ticketera: historial")
async def get_history(
    service: TicketeraServiceDep,
    quota: QuotaServiceDep,
    user_id: Optional[str] = None,
    thread_id: Optional[str] = None,
    thread_name: Optional[str] = None,
) -> HistoryResponse:
    return await chat.get_history(service, quota, user_id, thread_id, thread_name)

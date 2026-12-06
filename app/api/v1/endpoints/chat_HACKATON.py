"""Chat — HACKATON (copia de chat.py sin cuota ni log de uso, que dependían de Azure SQL).

/stream emite eventos SSE: start, tool (nombre de la tool en curso), token (texto en vivo), end, error.
"""
import json
from typing import AsyncGenerator, Optional

from fastapi import APIRouter, HTTPException, status
from fastapi.responses import StreamingResponse

from app.api.dependencies_HACKATON import ServiceDep
from app.core.constants import ERROR_MESSAGES, ErrorCode
from app.schemas.chat import (
    ChatMessage,
    HistoryResponse,
    MessageRequest,
    MessageResponse,
    StreamChunk,
)

router = APIRouter()

_THREAD_DOC = """
**Estrategia de persistencia (Thread ID):**
- **user_id** (Recomendado): thread determinístico por `user_id + fecha` (un thread por usuario por día).
- **thread_id**: ID explícito del thread si ya lo tienes.
- **thread_name**: nombre del thread para crear/continuar conversaciones nombradas.

**Ejemplo:**
```json
{
  "message": "¿Cuánto vendí esta semana?",
  "user_id": "almacen-dona-juana"
}
```
"""


@router.post(
    "/message",
    response_model=MessageResponse,
    tags=["chat"],
    summary="Send a message and get complete response",
    description="Envía un mensaje al asistente Payku y espera la respuesta completa.\n" + _THREAD_DOC,
)
async def send_message(request: MessageRequest, service: ServiceDep) -> MessageResponse:
    try:
        thread_id = await service.resolve_thread_id(
            thread_id=request.thread_id,
            thread_name=request.thread_name,
            user_id=request.user_id,
        )
        response = await service.process_message(request.message, thread_id)
        return MessageResponse(content=response, thread_id=thread_id)
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "error_code": ErrorCode.AGENT_ERROR,
                "message": ERROR_MESSAGES[ErrorCode.AGENT_ERROR],
                "details": str(e),
            },
        )


@router.post(
    "/stream",
    tags=["chat"],
    summary="Send a message and get streaming response",
    description="Envía un mensaje y recibe la respuesta en streaming (Server-Sent Events).\n" + _THREAD_DOC,
)
async def stream_message(request: MessageRequest, service: ServiceDep) -> StreamingResponse:
    async def event_generator() -> AsyncGenerator[str, None]:
        try:
            thread_id = await service.resolve_thread_id(
                thread_id=request.thread_id,
                thread_name=request.thread_name,
                user_id=request.user_id,
            )
            yield f"data: {StreamChunk(type='start', thread_id=thread_id).model_dump_json()}\n\n"
            async for ev in service.stream_message(request.message, thread_id):
                # "tool" no está en StreamChunk (schema original): se arma el JSON a mano
                yield f"data: {json.dumps(ev, ensure_ascii=False)}\n\n"
            yield f"data: {StreamChunk(type='end', thread_id=thread_id).model_dump_json()}\n\n"
        except Exception as e:
            yield f"data: {StreamChunk(type='error', error=str(e)).model_dump_json()}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.get(
    "/history",
    response_model=HistoryResponse,
    tags=["chat"],
    summary="Get conversation history",
    description="Historial del thread activo (por `user_id`, `thread_id` o `thread_name`).",
)
async def get_history(
    service: ServiceDep,
    user_id: Optional[str] = None,
    thread_id: Optional[str] = None,
    thread_name: Optional[str] = None,
) -> HistoryResponse:
    try:
        final_thread_id = await service.resolve_thread_id(
            thread_id=thread_id,
            thread_name=thread_name,
            user_id=user_id,
        )
        history = await service.get_thread_history(final_thread_id)
        return HistoryResponse(
            messages=[ChatMessage(**msg) for msg in history],
            thread_id=final_thread_id,
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "error_code": ErrorCode.INTERNAL_ERROR,
                "message": "Error retrieving history",
                "details": str(e),
            },
        )

import asyncio
from typing import AsyncGenerator, Optional

from fastapi import APIRouter, HTTPException, status
from fastapi.responses import StreamingResponse

from app.api.dependencies import LogUsageServiceDep, QuotaServiceDep, ServiceDep
from app.core.constants import ERROR_MESSAGES, ErrorCode
from app.core.exceptions import QuotaExceededException
from app.schemas.chat import (
    ChatMessage,
    HistoryResponse,
    MessageRequest,
    MessageResponse,
    StreamChunk,
)

router = APIRouter()


@router.post(
    "/message",
    response_model=MessageResponse,
    tags=["chat"],
    summary="Send a message and get complete response",
    description="""
Sends a message to the chatbot and waits for the complete response.

**Estrategia de persistencia (Thread ID):**
- **user_id** (Recomendado): Envía el email u otro identificador único del usuario.
  El sistema generará automáticamente un thread_id determinístico basado en `user_id + fecha actual`.
  Esto permite que el usuario recupere su conversación al recargar la página el mismo día.
  Cada día se crea automáticamente un nuevo thread.

- **thread_id**: ID explícito del thread si ya lo tienes.

- **thread_name**: Nombre del thread para crear/continuar conversaciones nombradas.

**Ejemplo de uso con user_id:**
```json
{
  "message": "¿Cuántas alertas se generaron hoy?",
  "user_id": "sebastian@infostore.com"
}
```
""",
)
async def send_message(
    request: MessageRequest,
    service: ServiceDep,
    quota: QuotaServiceDep,
    log_svc: LogUsageServiceDep,
) -> MessageResponse:
    try:
        await asyncio.to_thread(quota.validate_and_reserve)
    except QuotaExceededException as e:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail={
                "error_code": ErrorCode.QUOTA_EXCEEDED,
                "message": ERROR_MESSAGES[ErrorCode.QUOTA_EXCEEDED],
                "Interacciones_Restantes": e.Interacciones_Restantes,
            },
        )

    try:
        thread_id = await service.resolve_thread_id(
            thread_id=request.thread_id,
            thread_name=request.thread_name,
            user_id=request.user_id,
        )
        response = await service.process_message(request.message, thread_id)
        await asyncio.to_thread(log_svc.log_usage, request.user_id or "FALLO AL REGISTRAR")
        return MessageResponse(content=response, thread_id=thread_id)
    except Exception as e:
        await asyncio.to_thread(quota.rollback)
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
    description="""
Sends a message to the chatbot and streams the response in real-time using Server-Sent Events (SSE).

**Estrategia de persistencia (Thread ID):**
- **user_id** (Recomendado): Envía el email u otro identificador único del usuario.
  El sistema generará automáticamente un thread_id determinístico basado en `user_id + fecha actual`.
  Esto permite que el usuario recupere su conversación al recargar la página el mismo día.
  Cada día se crea automáticamente un nuevo thread.

- **thread_id**: ID explícito del thread si ya lo tienes.

- **thread_name**: Nombre del thread para crear/continuar conversaciones nombradas.

**Ejemplo de uso con user_id:**
```json
{
  "message": "¿Cuántas alertas críticas hay?",
  "user_id": "maria@infostore.com"
}
```
""",
)
async def stream_message(
    request: MessageRequest,
    service: ServiceDep,
    quota: QuotaServiceDep,
    log_svc: LogUsageServiceDep,
) -> StreamingResponse:
    try:
        await asyncio.to_thread(quota.validate_and_reserve)
    except QuotaExceededException as e:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail={
                "error_code": ErrorCode.QUOTA_EXCEEDED,
                "message": ERROR_MESSAGES[ErrorCode.QUOTA_EXCEEDED],
                "Interacciones_Restantes": e.Interacciones_Restantes,
            },
        )

    quota_info = await asyncio.to_thread(quota.get_quota)
    interacciones_restantes = quota_info["Interacciones_Restantes"] if quota_info else None
    limite_interacciones = quota_info["Limite_Interacciones"] if quota_info else None

    async def event_generator() -> AsyncGenerator[str, None]:
        agent_failed = False
        try:
            thread_id = await service.resolve_thread_id(
                thread_id=request.thread_id,
                thread_name=request.thread_name,
                user_id=request.user_id,
            )

            yield f"data: {StreamChunk(type='start', thread_id=thread_id).model_dump_json()}\n\n"

            accumulated_content = ""
            async for content in service.stream_message(request.message, thread_id):
                if content and content not in accumulated_content:
                    accumulated_content += content
                    yield f"data: {StreamChunk(type='token', content=content, Interacciones_Restantes=interacciones_restantes, Limite_Interacciones=limite_interacciones).model_dump_json()}\n\n"

            await asyncio.to_thread(log_svc.log_usage, request.user_id or "FALLO AL REGISTRAR")
            yield f"data: {StreamChunk(type='end', thread_id=thread_id, Interacciones_Restantes=interacciones_restantes).model_dump_json()}\n\n"

        except Exception as e:
            agent_failed = True
            yield f"data: {StreamChunk(type='error', error=str(e)).model_dump_json()}\n\n"
        finally:
            if agent_failed:
                await asyncio.to_thread(quota.rollback)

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
    description="""
Retrieve chat history for a specific thread or user.

**Uso para persistencia:**
- Al cargar la página, llama a este endpoint con el `user_id`.
- El sistema resolverá el `thread_id` activo para hoy y devolverá los mensajes previos.
- También retorna la cuota disponible al momento de hacer la consulta.
""",
)
async def get_history(
    service: ServiceDep,
    quota: QuotaServiceDep,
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
        quota_info = await asyncio.to_thread(quota.get_quota)
        interacciones_restantes = quota_info["Interacciones_Restantes"] if quota_info else None
        limite_interacciones = quota_info["Limite_Interacciones"] if quota_info else None
        
        return HistoryResponse(
            messages=[ChatMessage(**msg) for msg in history],
            thread_id=final_thread_id,
            Interacciones_Restantes=interacciones_restantes,
            Limite_Interacciones=limite_interacciones,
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

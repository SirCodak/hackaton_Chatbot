"""Chat — HACKATON (copia de chat.py sin cuota ni log de uso, que dependían de Azure SQL).

/stream emite eventos SSE: start, tool (nombre de la tool en curso), token (texto en vivo), end, error.
"""
import asyncio
import json
from typing import AsyncGenerator, Literal, Optional

from fastapi import APIRouter, HTTPException, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from app.api.dependencies_HACKATON import ServiceDep
from app.services import acciones_HACKATON as acciones, voz_HACKATON
from app.services.agent import sdpay_HACKATON as sdpay
from app.core.constants import ERROR_MESSAGES, ErrorCode
from app.schemas.chat import (
    ChatMessage,
    HistoryResponse,
    MessageRequest,
    MessageResponse,
    StreamChunk,
)

router = APIRouter()


class MessageRequestSD(MessageRequest):
    """MessageRequest + token temporal de SD Pay (lo manda la app; el agente opera solo la cuenta de ese usuario)."""
    sdpay_token: Optional[str] = Field(None, max_length=1024, description="Token temporal de SD Pay (sdpt_...)")
_SSE_HEADERS = {"Cache-Control": "no-cache", "Connection": "keep-alive", "X-Accel-Buffering": "no"}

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
async def send_message(request: MessageRequestSD, service: ServiceDep) -> MessageResponse:
    sdpay.usar_token_chat(request.sdpay_token)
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
async def stream_message(request: MessageRequestSD, service: ServiceDep) -> StreamingResponse:
    async def event_generator() -> AsyncGenerator[str, None]:
        sdpay.usar_token_chat(request.sdpay_token)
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

    return StreamingResponse(event_generator(), media_type="text/event-stream", headers=_SSE_HEADERS)


class MessageVozRequest(MessageRequestSD):
    voz: Literal["rapida", "es"] = Field("rapida", description="rapida = suena antes y cuesta la mitad · es = mejor pronunciación")


@router.post(
    "/stream-voz",
    tags=["chat"],
    summary="Igual que /stream, pero además habla mientras responde",
    description=(
        "Mismos eventos SSE que `/stream` (start, tool, token, card, end, error) **más**:\n"
        "- `audio`: `{\"type\":\"audio\",\"audio\":\"<base64>\",\"sample_rate\":24000}`: PCM 16 bits mono little-endian, "
        "llega mientras el bot escribe; reproducir en orden, uno detrás de otro.\n"
        "- `audio_error`: la voz falló; el texto sigue normal.\n\n"
        "Usarlo solo si el usuario quiere que le lean la respuesta; si no, `/stream`.\n" + _THREAD_DOC
    ),
)
async def stream_message_voz(request: MessageVozRequest, service: ServiceDep) -> StreamingResponse:
    async def event_generator() -> AsyncGenerator[str, None]:
        sdpay.usar_token_chat(request.sdpay_token)
        try:
            thread_id = await service.resolve_thread_id(
                thread_id=request.thread_id,
                thread_name=request.thread_name,
                user_id=request.user_id,
            )
            yield f"data: {StreamChunk(type='start', thread_id=thread_id).model_dump_json()}\n\n"
            async for ev in voz_HACKATON.con_voz(service.stream_message(request.message, thread_id), request.voz):
                yield f"data: {json.dumps(ev, ensure_ascii=False)}\n\n"
            yield f"data: {StreamChunk(type='end', thread_id=thread_id).model_dump_json()}\n\n"
        except Exception as e:
            yield f"data: {StreamChunk(type='error', error=str(e)).model_dump_json()}\n\n"

    return StreamingResponse(event_generator(), media_type="text/event-stream", headers=_SSE_HEADERS)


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


# ── Tarjetas de acción (cobros que esperan confirmación) ──────────────────────

async def _accion(fn, *args) -> dict:
    """Corre una función de acciones_HACKATON y convierte {"error", "http_status"} en HTTPException."""
    r = await asyncio.to_thread(fn, *args)
    if "error" in r:
        raise HTTPException(status_code=r.get("http_status", 502), detail={k: v for k, v in r.items() if k != "http_status"})
    return r


class EditarAccion(BaseModel):
    monto: Optional[int] = Field(None, gt=0, le=99_999_999_999_999, description="Pesos chilenos (CLP), entero.")
    asunto: Optional[str] = Field(None, min_length=1, max_length=2000)


@router.get("/acciones/{id_accion}", tags=["chat"], summary="Estado de una tarjeta",
            description="Si el cobro ya fue confirmado, consulta a Payku si ya lo pagaron (estado `pagado`).")
async def ver_accion(id_accion: str) -> dict:
    return await _accion(acciones.ver, id_accion)


@router.patch("/acciones/{id_accion}", tags=["chat"], summary="Editar monto o asunto antes de confirmar")
async def editar_accion(id_accion: str, body: EditarAccion) -> dict:
    return await _accion(acciones.editar, id_accion, body.monto, body.asunto)


@router.post("/acciones/{id_accion}/confirmar", tags=["chat"], summary="Confirmar: crea el link de cobro en Payku",
             description="Idempotente: confirmar dos veces devuelve el mismo link.")
async def confirmar_accion(id_accion: str, service: ServiceDep) -> dict:
    ya_creado = (await _accion(acciones.ver, id_accion))["estado"] != "propuesta"
    card = await _accion(acciones.confirmar, id_accion)
    if not ya_creado and card["estado"] != "propuesta":
        c = card["campos"]
        await service.nota_al_agente(
            acciones.thread_de(id_accion),
            f"El usuario confirmó el cobro de {c['monto_fmt']} a {c['email']} ({c['asunto']}). "
            f"Link: {card['url']} · id de transacción: {card['transaccion']}. Está esperando que paguen.")
    return card


@router.post("/acciones/{id_accion}/rechazar", tags=["chat"], summary="Rechazar la propuesta")
async def rechazar_accion(id_accion: str, service: ServiceDep) -> dict:
    card = await _accion(acciones.rechazar, id_accion)
    await service.nota_al_agente(acciones.thread_de(id_accion), "El usuario rechazó la propuesta de cobro: no se creó nada.")
    return card

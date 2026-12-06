"""
Voz — HACKATON. ElevenLabs por REST, sin SDK. Opcionales: el chat funciona igual sin ellos.
- /transcribir: audio → texto (micrófono).
- /hablar: texto → audio mp3 en streaming (leer un texto ya completo).
- Hablar MIENTRAS el bot escribe: POST /chat/stream-voz (app/services/voz_HACKATON.py).
"""
from typing import Literal

import httpx
from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from app.core.config_HACKATON import settings
from app.services.voz_HACKATON import VOICE_SETTINGS, acepta_idioma, para_leer, voz_y_modelo

router = APIRouter()
_http = httpx.AsyncClient(timeout=60)  # compartido: keep-alive con ElevenLabs
MAX_BYTES = 10 * 1024 * 1024  # ~10 min de audio comprimido; más que eso no es un mensaje de chat


@router.post("/transcribir", summary="Audio → texto (ElevenLabs Scribe)")
async def transcribir(
    audio: UploadFile = File(..., description="webm, ogg, mp3, wav, m4a… (máx. 10 MB)"),
    idioma: str = Form("spa", description="ISO-639 (spa, eng…). Vacío = detectar solo."),
) -> dict:
    """Devuelve `{"texto": "...", "idioma": "spa"}`. Para usarlo en el chat, mandar `texto` a /chat/stream."""
    if not settings.ELEVENLABS_API_KEY:
        raise HTTPException(503, detail={"error": "Falta configurar ELEVENLABS_API_KEY en el .env"})
    data = await audio.read(MAX_BYTES + 1)
    if not data:
        raise HTTPException(422, detail={"error": "El audio está vacío"})
    if len(data) > MAX_BYTES:
        raise HTTPException(413, detail={"error": "El audio supera 10 MB"})
    form = {"model_id": settings.ELEVENLABS_STT_MODEL, "tag_audio_events": "false"}
    if idioma.strip():
        form["language_code"] = idioma.strip()
    try:
        r = await _http.post(
            "https://api.elevenlabs.io/v1/speech-to-text",
            headers={"xi-api-key": settings.ELEVENLABS_API_KEY},
            data=form,
            files={"file": (audio.filename or "audio.webm", data, audio.content_type or "application/octet-stream")},
        )
    except httpx.HTTPError as e:
        raise HTTPException(502, detail={"error": f"No se pudo conectar con ElevenLabs: {e}"})
    if r.status_code != 200:
        raise HTTPException(502, detail={"error": "ElevenLabs rechazó el audio", "elevenlabs_http": r.status_code, "detalle": r.text[:500]})
    j = r.json()
    return {"texto": (j.get("text") or "").strip(), "idioma": j.get("language_code")}


class HablarRequest(BaseModel):
    texto: str = Field(..., min_length=1, max_length=3000, examples=["Tienes $15.000 disponibles en tu wallet."])
    voz: Literal["es", "rapida"] = Field("rapida", description="es = mejor español · rapida = empieza a sonar antes y cuesta la mitad")


@router.post("/hablar", summary="Texto → voz (mp3 en streaming)",
             responses={200: {"content": {"audio/mpeg": {}}, "description": "Audio mp3 que se puede ir reproduciendo"}})
async def hablar(body: HablarRequest) -> StreamingResponse:
    """Devuelve audio/mpeg. Pensado para leer la respuesta de /chat: el front decide si lo llama o no."""
    if not settings.ELEVENLABS_API_KEY:
        raise HTTPException(503, detail={"error": "Falta configurar ELEVENLABS_API_KEY en el .env"})
    voz, modelo = voz_y_modelo(body.voz)
    payload = {"text": para_leer(body.texto), "model_id": modelo, "voice_settings": VOICE_SETTINGS}
    if acepta_idioma(modelo):
        payload["language_code"] = "es"
    req = _http.build_request(
        "POST", f"https://api.elevenlabs.io/v1/text-to-speech/{voz}/stream",
        params={"output_format": "mp3_44100_64"},
        headers={"xi-api-key": settings.ELEVENLABS_API_KEY},
        json=payload,
    )
    try:
        r = await _http.send(req, stream=True)
    except httpx.HTTPError as e:
        raise HTTPException(502, detail={"error": f"No se pudo conectar con ElevenLabs: {e}"})
    if r.status_code != 200:
        detalle = (await r.aread()).decode(errors="replace")[:500]
        await r.aclose()
        raise HTTPException(502, detail={"error": "ElevenLabs rechazó el texto", "elevenlabs_http": r.status_code, "detalle": detalle})

    async def audio():
        try:
            async for chunk in r.aiter_bytes():
                yield chunk
        finally:
            await r.aclose()

    return StreamingResponse(audio(), media_type="audio/mpeg")

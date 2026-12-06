"""
Voz del chatbot — HACKATON. ElevenLabs, sin SDK.

- para_leer(): deja el texto listo para decirse en voz alta en español de Chile. Los montos se escriben
  con palabras ($999.999.999 → "novecientos noventa y nueve millones … pesos"): ElevenLabs lee mal el punto
  de miles y su normalización no existe en los modelos flash. Hacerlo aquí es determinístico y gratis.
- Frases: junta los tokens del LLM en frases completas (la voz entona mejor y los montos no llegan partidos).
- sintetizar(): WebSocket stream-input de ElevenLabs: frases entran, audio PCM sale mientras el LLM escribe.
- con_voz(): mezcla los eventos del chat con eventos `audio` (lo usa POST /chat/stream-voz).

Tests sin red: python -m tests.test_voz_HACKATON
"""
from __future__ import annotations

import asyncio
import base64
import json
import re
from typing import AsyncIterator
from urllib.parse import urlencode

from websockets.asyncio.client import connect

from app.core.config_HACKATON import settings

SAMPLE_RATE = 24000  # PCM 16 bits mono little-endian: se reproduce sin cortes con Web Audio y no exige plan pago
VOICE_SETTINGS = {"stability": 0.6, "similarity_boost": 0.8, "style": 0.0, "use_speaker_boost": True, "speed": 1.0}


def voz_y_modelo(voz: str) -> tuple[str, str]:
    if voz == "es":
        return settings.ELEVENLABS_VOZ_ES, settings.ELEVENLABS_MODELO_ES
    return settings.ELEVENLABS_VOZ_RAPIDA, settings.ELEVENLABS_MODELO_RAPIDA


def acepta_idioma(modelo: str) -> bool:
    """language_code solo lo aceptan los modelos flash/turbo; en multilingual_v2 da error."""
    return "flash" in modelo or "turbo" in modelo


# ── Números a palabras (español) ──────────────────────────────────────────────

_U = ("cero uno dos tres cuatro cinco seis siete ocho nueve diez once doce trece catorce quince dieciséis "
      "diecisiete dieciocho diecinueve veinte veintiuno veintidós veintitrés veinticuatro veinticinco veintiséis "
      "veintisiete veintiocho veintinueve").split()
_D = {3: "treinta", 4: "cuarenta", 5: "cincuenta", 6: "sesenta", 7: "setenta", 8: "ochenta", 9: "noventa"}
_C = {1: "ciento", 2: "doscientos", 3: "trescientos", 4: "cuatrocientos", 5: "quinientos", 6: "seiscientos",
      7: "setecientos", 8: "ochocientos", 9: "novecientos"}
_MESES = ("enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre").split()


def _menor_mil(n: int) -> str:
    c, r = divmod(n, 100)
    partes = []
    if c:
        partes.append("cien" if n == 100 else _C[c])
    if r:
        d, u = divmod(r, 10)
        partes.append(_U[r] if r < 30 else _D[d] + (f" y {_U[u]}" if u else ""))
    return " ".join(partes)


def _apocope(s: str) -> str:
    """Delante de un sustantivo: veintiuno → veintiún, treinta y uno → treinta y un ("veintiún mil", "un peso")."""
    if s.endswith("veintiuno"):
        return s[:-9] + "veintiún"
    return s[:-3] + "un" if s.endswith("uno") else s


def numero(n: int) -> str:
    if n < 0:
        return "menos " + numero(-n)
    if n == 0:
        return "cero"
    partes = []
    for valor, uno, varios in ((10**12, "un billón", "billones"), (10**6, "un millón", "millones")):
        q, n = divmod(n, valor)
        if q:
            partes.append(uno if q == 1 else f"{_apocope(numero(q))} {varios}")
    q, n = divmod(n, 1000)
    if q:
        partes.append("mil" if q == 1 else f"{_apocope(_menor_mil(q))} mil")
    if n:
        partes.append(_menor_mil(n))
    return " ".join(partes)


def pesos(n: int) -> str:
    if n < 0:
        return "menos " + pesos(-n)
    if n == 1:
        return "un peso"
    de = " de" if n >= 10**6 and n % 10**6 == 0 else ""  # "un millón de pesos", pero "un millón quinientos mil pesos"
    return f"{_apocope(numero(n))}{de} pesos"


def _decimales(s: str) -> str:
    """Parte después de la coma: '5' → cinco, '25' → veinticinco, '05' / '125' → dígito a dígito."""
    return " ".join(_U[int(d)] for d in s) if s.startswith("0") or len(s) > 2 else numero(int(s))


# ── Texto → lo que se dice en voz alta ────────────────────────────────────────

_ENTERO = r"(?:\d{1,3}(?:\.\d{3})+|\d+)(?![\d.]\d)"  # 15.000 / 999.999.999 / 15000
_RE_LINK = re.compile(r"https?://\S+|www\.\S+")
_RE_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_RE_FECHA = re.compile(r"\b(\d{1,2})[-/](\d{1,2})[-/](\d{4})\b")
_RE_FECHA_ISO = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
_RE_PESOS = re.compile(rf"(?:(?<![\w])([-−]\s?))?(?:\$|\bCLP\s?\$?)\s?({_ENTERO})(?:\s?(?:CLP|pesos?)\b)?")
_RE_PESOS_SUFIJO = re.compile(rf"(?<![\w.,])({_ENTERO})\s?(?:CLP|pesos?)\b")
_RE_PORCIENTO = re.compile(rf"(?<![\w.,])({_ENTERO})(?:,(\d+))?\s?%")
_RE_MILES = re.compile(r"(?<![\w.,])(\d{1,3}(?:\.\d{3})+)(?:,(\d+))?(?![\w.,]?\d)")
_RE_DECIMAL = re.compile(r"(?<![\w.,])(\d+),(\d+)(?![\w,]?\d)")


def _entero(s: str) -> int:
    return int(s.replace(".", ""))


def _fecha(d: int, m: int, y: int) -> str | None:
    if not (1 <= m <= 12 and 1 <= d <= 31):
        return None
    return f"{'primero' if d == 1 else numero(d)} de {_MESES[m - 1]} de {numero(y)}"


def _email(m: re.Match) -> str:
    local, dominio = m.group(0).split("@", 1)
    return (local.replace(".", " punto ").replace("_", " guion bajo ") + " arroba "
            + dominio.replace(".", " punto "))


def para_leer(texto: str) -> str:
    t = _RE_LINK.sub("el link", texto)
    t = _RE_EMAIL.sub(_email, t)
    t = _RE_FECHA.sub(lambda m: _fecha(int(m[1]), int(m[2]), int(m[3])) or m[0], t)
    t = _RE_FECHA_ISO.sub(lambda m: _fecha(int(m[3]), int(m[2]), int(m[1])) or m[0], t)
    t = _RE_PESOS.sub(lambda m: ("menos " if m[1] else "") + pesos(_entero(m[2])), t)
    t = _RE_PESOS_SUFIJO.sub(lambda m: pesos(_entero(m[1])), t)
    t = _RE_PORCIENTO.sub(lambda m: numero(_entero(m[1])) + (f" coma {_decimales(m[2])}" if m[2] else "") + " por ciento", t)
    t = _RE_MILES.sub(lambda m: numero(_entero(m[1])) + (f" coma {_decimales(m[2])}" if m[2] else ""), t)
    t = _RE_DECIMAL.sub(lambda m: f"{numero(int(m[1]))} coma {_decimales(m[2])}", t)
    t = re.sub(r"(?m)^\s*(?:[-•*]|\d+[.)])\s+", "", t)  # viñetas y "1. " de listas
    t = re.sub(r"[*#`>|]+", "", t).replace("&", " y ")
    lineas = [l.strip() for l in t.splitlines() if l.strip()]
    if len(lineas) > 1:  # cada línea de una lista termina con pausa
        lineas = [l if l[-1] in ".!?:;," else l + "." for l in lineas]
    t = " ".join(lineas)
    return re.sub(r"\s{2,}", " ", t).strip()


# ── Tokens del LLM → frases ───────────────────────────────────────────────────

_RE_FIN = re.compile(r"[.!?…:;]+[\"'”)\]]*\s+|\n+")
_RE_LETRAS = re.compile(r"[^\W\d_]{2}")


class Frases:
    """Junta tokens y suelta frases completas. Un punto solo corta si va seguido de espacio,
    así "$15" + ".000" nunca se corta a la mitad. Una frase muy larga se corta en una coma para no hacer esperar."""

    LARGO_COMA = 110

    def __init__(self) -> None:
        self.buf = ""

    def agregar(self, token: str) -> list[str]:
        self.buf += token
        out, ini = [], 0
        for m in _RE_FIN.finditer(self.buf):
            if _RE_LETRAS.search(self.buf[ini:m.end()]):  # "1. " o "- " solos no son frase: se juntan con lo que sigue
                out.append(self.buf[ini:m.end()].strip())
                ini = m.end()
        resto = self.buf[ini:]
        if len(resto) >= self.LARGO_COMA and (c := resto.rfind(", ", 40)) > 0:
            out.append(resto[:c + 1].strip())
            ini += c + 2
        self.buf = self.buf[ini:]
        return out

    def cerrar(self) -> list[str]:
        resto, self.buf = self.buf.strip(), ""
        return [resto] if resto else []


# ── ElevenLabs stream-input (WebSocket) ───────────────────────────────────────

async def sintetizar(frases: AsyncIterator[str], voz: str = "rapida") -> AsyncIterator[bytes]:
    """Por cada frase que entra, ElevenLabs devuelve audio PCM al tiro. Todas van por la misma conexión,
    así la voz mantiene la entonación entre frases. Cada bloque devuelto trae muestras completas (bytes pares)."""
    if not settings.ELEVENLABS_API_KEY:
        raise RuntimeError("Falta configurar ELEVENLABS_API_KEY en el .env")
    voice_id, modelo = voz_y_modelo(voz)
    params = {"model_id": modelo, "output_format": f"pcm_{SAMPLE_RATE}", "inactivity_timeout": 60,
              "auto_mode": "true"}  # sin buffers de ElevenLabs: se le mandan frases completas
    if acepta_idioma(modelo):
        params["language_code"] = "es"
    url = f"wss://api.elevenlabs.io/v1/text-to-speech/{voice_id}/stream-input?{urlencode(params)}"

    async with connect(url, additional_headers={"xi-api-key": settings.ELEVENLABS_API_KEY}, open_timeout=10) as ws:
        await ws.send(json.dumps({"text": " ", "voice_settings": VOICE_SETTINGS}))

        async def enviar():
            async for frase in frases:
                if texto := para_leer(frase):
                    await ws.send(json.dumps({"text": texto + " "}))
            await ws.send(json.dumps({"text": ""}))  # fin: ElevenLabs genera lo que quede y cierra

        envio = asyncio.create_task(enviar())
        resto = b""
        try:
            async for raw in ws:
                data = json.loads(raw)
                if data.get("audio"):
                    pcm = resto + base64.b64decode(data["audio"])
                    corte = len(pcm) - len(pcm) % 2
                    pcm, resto = pcm[:corte], pcm[corte:]
                    if pcm:
                        yield pcm
                elif data.get("error") or (data.get("message") and not data.get("isFinal")):
                    raise RuntimeError(f"ElevenLabs: {data.get('message') or data.get('error')}")
                if data.get("isFinal"):
                    break
            if not envio.done():
                raise RuntimeError("ElevenLabs cerró la voz antes de terminar")
            envio.result()  # si el envío falló, que se sepa
        finally:
            envio.cancel()


async def con_voz(eventos: AsyncIterator[dict], voz: str = "rapida") -> AsyncIterator[dict]:
    """Deja pasar los eventos del chat tal cual y agrega {"type": "audio", "audio": <base64 PCM>, "sample_rate"}
    a medida que la voz se genera. Si la voz falla, emite {"type": "audio_error"} y el texto sigue igual."""
    salida: asyncio.Queue = asyncio.Queue()
    frases: asyncio.Queue = asyncio.Queue()
    fin = object()

    async def texto():
        corte = Frases()
        try:
            async for ev in eventos:
                await salida.put(ev)
                if ev.get("type") == "token":
                    for f in corte.agregar(ev.get("content") or ""):
                        frases.put_nowait(f)
            for f in corte.cerrar():
                frases.put_nowait(f)
        except Exception as e:
            await salida.put({"type": "error", "error": str(e)})
        finally:
            frases.put_nowait(None)
            await salida.put(fin)

    async def cola_frases():
        while (f := await frases.get()) is not None:
            yield f

    async def audio():
        try:
            async for pcm in sintetizar(cola_frases(), voz):
                await salida.put({"type": "audio", "audio": base64.b64encode(pcm).decode(), "sample_rate": SAMPLE_RATE})
        except Exception as e:
            await salida.put({"type": "audio_error", "error": str(e) or type(e).__name__})
        finally:
            await salida.put(fin)

    tareas = [asyncio.create_task(texto()), asyncio.create_task(audio())]
    try:
        vivas = len(tareas)
        while vivas:
            ev = await salida.get()
            if ev is fin:
                vivas -= 1
            else:
                yield ev
    finally:  # el cliente cortó: no seguir generando texto ni voz
        for t in tareas:
            t.cancel()

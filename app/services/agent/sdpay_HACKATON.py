"""
Cliente de la API de SD Pay + tools del agente — HACKATON.

Automatiza por MCP los flujos que hoy se hacen a mano en la app SD Pay:
escanear una boleta (foto), dividirla entre personas, crear cobros y ver quién pagó.

Regla de plata: todo cobro que crean estas tools queda en estado "propuesta".
No genera QR ni link de pago hasta que la persona lo confirma en la app (url_en_app).

Config (.env o variables del cliente MCP):
  SDPAY_API_URL=https://<dominio-sdpay>/api/v1   (local: http://127.0.0.1:8000/api/v1)
  SDPAY_API_KEY=sdp_...   (se crea en SD Pay → Perfil → Conectar asistente)

Las tools nunca lanzan excepciones: devuelven {"error": "...", "http_status": N} legible.
"""
from __future__ import annotations

import base64
import mimetypes
import os
import uuid
from contextvars import ContextVar
from pathlib import Path
from typing import Optional

import httpx

try:
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:  # pragma: no cover
    pass

MAX_FOTO_BYTES = 25 * 1024 * 1024

# Token temporal que manda la app SD Pay en cada mensaje del chat (identifica al usuario de esa conversación).
# None = modo MCP (usa SDPAY_API_KEY del entorno). Un string (aunque sea vacío) = modo chat: nunca usa la llave
# del entorno, para que un usuario jamás opere la cuenta de otro.
_token_chat: ContextVar[str | None] = ContextVar("sdpay_token_chat", default=None)


def usar_token_chat(token: str | None) -> None:
    """Lo llama el endpoint del chat antes de correr el agente."""
    _token_chat.set(token or "")
_http = httpx.Client(timeout=90)  # el OCR puede tardar


def _cfg() -> tuple[str, str]:
    chat = _token_chat.get()
    key = chat if chat is not None else os.environ.get("SDPAY_API_KEY", "").strip()
    return os.environ.get("SDPAY_API_URL", "").rstrip("/"), key


def _call(method: str, path: str, *, json: dict | None = None, params: dict | None = None) -> dict:
    base, key = _cfg()
    if _token_chat.get() is not None and not (base and key):
        return {"error": "Este chat no está conectado a SD Pay: ábrelo desde la app SD Pay.", "http_status": 503}
    if not base or not key:
        return {"error": "Falta configurar SDPAY_API_URL y SDPAY_API_KEY (la llave se crea en SD Pay → Perfil → Conectar asistente).",
                "http_status": 503}
    try:
        r = _http.request(method, f"{base}{path}", json=json, params=params,
                          headers={"Authorization": f"Bearer {key}", "Accept": "application/json"})
    except httpx.HTTPError as e:
        return {"error": f"No se pudo conectar con SD Pay: {e}", "http_status": 502}
    try:
        data = r.json()
    except ValueError:
        return {"error": f"SD Pay respondió algo que no es JSON (HTTP {r.status_code})", "http_status": 502}
    if r.status_code >= 400:
        out = data if isinstance(data, dict) else {"error": str(data)}
        out.setdefault("error", f"SD Pay rechazó la solicitud (HTTP {r.status_code})")
        out["http_status"] = r.status_code
        return out
    return data


# ── Tools ─────────────────────────────────────────────────────────────────────

def mi_cuenta_sdpay() -> dict:
    """Datos de la cuenta SD Pay conectada: alias, nombre, link del QR fijo y tope por cobro. Sin datos bancarios."""
    return _call("GET", "/yo/")


def contactos_sdpay(buscar: str = "") -> dict:
    """Contactos guardados en SD Pay: son la base de a quién se le cobra. Devuelve id, nombre, favorito y si tiene
    teléfono o correo (no los datos). Úsalo para confirmar a quién se refiere el usuario ("Beto" → "Roberto Muñoz")
    antes de crear o dividir un cobro. buscar: parte del nombre, opcional."""
    return _call("GET", "/contactos/", params={"q": buscar} if buscar else None)


def escanear_boleta(ruta_imagen: str = "", imagen_base64: str = "", mime: str = "image/jpeg") -> dict:
    """Lee una foto de boleta o cuenta con el OCR de SD Pay y devuelve los ítems numerados (indice, descripcion, monto_clp).
    Pasa ruta_imagen (archivo local .jpg/.png/.webp) o imagen_base64. Máximo 25 MB.
    Si responde reintentar_foto=true, pide otra foto siguiendo los consejos.
    Guarda `items` y `lectura` para llamar después a dividir_boleta."""
    if ruta_imagen:
        p = Path(ruta_imagen).expanduser()
        if not p.is_file():
            return {"error": f"No encuentro el archivo {p}", "http_status": 400}
        if p.stat().st_size > MAX_FOTO_BYTES:
            return {"error": "La foto pesa más de 25 MB.", "http_status": 413}
        imagen_base64 = base64.b64encode(p.read_bytes()).decode()
        mime = mimetypes.guess_type(p.name)[0] or mime
    if not imagen_base64:
        return {"error": "Pasa ruta_imagen o imagen_base64.", "http_status": 400}
    return _call("POST", "/boletas/escanear/", json={"imagen_base64": imagen_base64, "mime": mime})


def dividir_boleta(items: list[dict], personas: list[str], asignaciones: list[list[int]], concepto: str = "Boleta compartida",
                   yo_index: Optional[int] = None, propina_clp: int = 0, propina_modo: str = "ninguna",
                   contacto_ids: Optional[list] = None, lectura: Optional[dict] = None) -> dict:
    """Prepara un cobro dividido a partir de los ítems de escanear_boleta. Queda POR CONFIRMAR en la app.
    personas: nombres tal como los dice el usuario (incluye "Yo" si el dueño de la cuenta también consumió).
      SD Pay los busca en sus contactos y enlaza cada parte al contacto (para mandarle su link). Si un nombre calza
      con varios contactos, responde un error que lista las opciones: pregúntale al usuario cuál es.
    asignaciones: una lista por ítem, en el mismo orden de items, con los índices de personas que lo consumieron
      (ej. [[0], [1], [0, 1]] = ítem 0 a la persona 0, ítem 1 a la persona 1, ítem 2 compartido).
    yo_index: índice de la persona que es el dueño de la cuenta; su parte no se cobra.
    propina_modo: "ninguna", "igual" o "proporcional". contacto_ids: id de contacto por persona (o null), opcional.
    Devuelve url_en_app: la persona debe abrirla y tocar «Confirmar cobro»."""
    body = {"items": items, "personas": personas, "asignaciones": asignaciones, "concepto": concepto,
            "yo_index": yo_index, "propina_clp": propina_clp, "propina_modo": propina_modo,
            "contacto_ids": contacto_ids or [], "lectura": lectura or {}}
    return _call("POST", "/cobros/dividir-boleta/", json=body)


def crear_cobro_sdpay(concepto: str, monto_clp: int, personas: Optional[list[str]] = None,
                      minutos_vencimiento: int = 120) -> dict:
    """Prepara un cobro en SD Pay por monto_clp (pesos, entero, mínimo 500). Queda POR CONFIRMAR en la app.
    Si pasas 2 o más personas, el total se divide en partes iguales entre ellas. Los nombres se buscan en los
    contactos del usuario y cada parte queda enlazada a su contacto (es_contacto=true). Si un nombre es ambiguo,
    responde un error con las opciones: pregúntale al usuario cuál es.
    Devuelve url_en_app: la persona debe abrirla y tocar «Confirmar cobro» para que se genere el link de pago."""
    body = {"concepto": concepto, "monto_clp": int(monto_clp), "personas": personas or [],
            "minutos_vencimiento": minutos_vencimiento, "idempotency_key": uuid.uuid4().hex}
    return _call("POST", "/cobros/", json=body)


def ver_cobros_sdpay(estado: str = "abiertos", limite: int = 20) -> dict:
    """Lista cobros de SD Pay. estado: "abiertos" (por confirmar, por cobrar o parciales), "todos",
    o uno exacto: propuesta, pendiente, parcial, pagada, vencida, cancelada."""
    return _call("GET", "/cobros/", params={"estado": estado, "limite": limite})


def estado_cobro_sdpay(id_cobro: int) -> dict:
    """Detalle de un cobro de SD Pay: quién pagó y quién falta, montos e ítems. Incluye links de pago si ya está confirmado."""
    return _call("GET", f"/cobros/{int(id_cobro)}/")


def cancelar_cobro_sdpay(id_cobro: int) -> dict:
    """Cancela un cobro de SD Pay que aún no se paga entero: el link y el QR dejan de aceptar pagos. No se puede deshacer.
    Úsalo solo si la persona lo pidió explícitamente."""
    return _call("POST", f"/cobros/{int(id_cobro)}/cancelar/", json={})


FUNCIONES = [mi_cuenta_sdpay, contactos_sdpay, escanear_boleta, dividir_boleta, crear_cobro_sdpay,
             ver_cobros_sdpay, estado_cobro_sdpay, cancelar_cobro_sdpay]

# Agente del chat de la app: sin escanear (la foto la lee la app y manda los ítems) ni cancelar (eso se hace en la app).
FUNCIONES_AGENTE = [mi_cuenta_sdpay, contactos_sdpay, dividir_boleta, crear_cobro_sdpay, ver_cobros_sdpay, estado_cobro_sdpay]
TOOLS_COBRO = {"crear_cobro_sdpay", "dividir_boleta"}  # su resultado se muestra como tarjeta "por confirmar"


def tarjeta_cobro(resultado: dict) -> dict | None:
    """Evento para el front cuando el agente dejó un cobro por confirmar."""
    if not isinstance(resultado, dict) or resultado.get("estado") != "propuesta" or "id" not in resultado:
        return None
    return {k: resultado.get(k) for k in ("id", "concepto", "monto_total_clp", "url_en_app")} | {
        "personas": [{"nombre": p.get("nombre"), "monto_clp": p.get("monto_clp"), "es_contacto": p.get("es_contacto")}
                     for p in resultado.get("personas") or []]}

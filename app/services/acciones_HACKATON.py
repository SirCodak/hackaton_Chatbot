"""
Acciones con confirmación — HACKATON.

El agente NO crea cobros: `proponer_cobro` guarda una propuesta y devuelve una tarjeta. El cobro real
(`payku.crear_link_cobro`) solo corre cuando el usuario confirma por REST; el LLM no puede hacerlo.

Estados: propuesta → esperando_pago → pagado | fallido      (confirmar, luego Payku)
         propuesta → rechazado | expirado                    (el usuario o el tiempo)

Las funciones devuelven la tarjeta, o {"error", "http_status"} como las tools de payku_HACKATON.
"""
from __future__ import annotations

import re
import secrets
import threading
import time
from typing import Optional

from langchain_core.runnables import RunnableConfig

from app.services.agent import payku_HACKATON as payku

TTL = 600  # segundos que una propuesta espera confirmación
_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
# ponytail: dict en memoria + un lock global (se pierde al reiniciar, un solo worker); pasar a tabla en Supabase si hace falta.
_acciones: dict[str, dict] = {}
_lock = threading.Lock()


def _err(msg: str, status: int) -> dict:
    return {"error": msg, "http_status": status}


def _validar(email: str, monto: int, asunto: str) -> Optional[dict]:
    if not _EMAIL.match(email or "") or len(email) > 100:
        return _err("Email inválido", 422)
    if not isinstance(monto, int) or not 0 < monto <= 99_999_999_999_999:
        return _err("El monto debe ser un entero en pesos mayor a 0", 422)
    if not 1 <= len((asunto or "").strip()) <= 2000:
        return _err("El asunto no puede estar vacío", 422)
    return None


def _pesos(n: int) -> str:
    return "$" + f"{n:,}".replace(",", ".")


def _card(a: dict) -> dict:
    if a["estado"] == "propuesta" and time.time() > a["expira"]:
        a["estado"] = "expirado"
    pendiente = a["estado"] == "propuesta"
    return {
        "id": a["id"], "kind": "cobro", "estado": a["estado"],
        "titulo": f"Cobro a {a['email']}",
        "campos": {"email": a["email"], "monto": a["monto"], "monto_fmt": _pesos(a["monto"]), "asunto": a["asunto"]},
        "expira_en": max(0, int(a["expira"] - time.time())) if pendiente else 0,
        "acciones": ["confirmar", "editar", "rechazar"] if pendiente else [],
        "url": a.get("url"), "transaccion": a.get("transaccion"),
    }


def _get(id_: str) -> Optional[dict]:
    return _acciones.get(id_)


def thread_de(id_: str) -> Optional[str]:
    a = _get(id_)
    return a["thread_id"] if a else None


def crear(email: str, monto: int, asunto: str, thread_id: str = "") -> dict:
    email, asunto = (email or "").strip(), (asunto or "").strip()
    if e := _validar(email, monto, asunto):
        return e
    a = {"id": "acc_" + secrets.token_urlsafe(9), "email": email, "monto": monto, "asunto": asunto,
         "estado": "propuesta", "expira": time.time() + TTL, "thread_id": thread_id}
    with _lock:
        _acciones[a["id"]] = a
    return _card(a)


def ver(id_: str) -> dict:
    """Tarjeta actual. Si el link ya existe, consulta a Payku si ya pagaron."""
    a = _get(id_)
    if not a:
        return _err("No existe esa acción", 404)
    if a["estado"] == "esperando_pago":
        tx = payku.ver_transaccion(a["transaccion"])
        if "error" not in tx:  # si Payku falla, se deja como estaba y el front reintenta
            a["estado"] = {"success": "pagado", "rejected": "fallido"}.get(tx.get("estado"), "esperando_pago")
    return _card(a)


def editar(id_: str, monto: Optional[int] = None, asunto: Optional[str] = None) -> dict:
    with _lock:
        a = _get(id_)
        if not a:
            return _err("No existe esa acción", 404)
        if _card(a)["estado"] != "propuesta":
            return _err(f"La acción ya está {a['estado']}: no se puede editar", 409)
        nuevo_monto = a["monto"] if monto is None else monto
        nuevo_asunto = a["asunto"] if asunto is None else asunto.strip()
        if e := _validar(a["email"], nuevo_monto, nuevo_asunto):
            return e
        a.update(monto=nuevo_monto, asunto=nuevo_asunto, expira=time.time() + TTL)
        return _card(a)


def confirmar(id_: str) -> dict:
    with _lock:  # el lock cubre la llamada a Payku: un doble clic no crea dos links
        a = _get(id_)
        if not a:
            return _err("No existe esa acción", 404)
        estado = _card(a)["estado"]
        if estado in ("esperando_pago", "pagado", "fallido"):
            return _card(a)  # idempotente
        if estado != "propuesta":
            return _err(f"La acción ya está {estado}", 409)
        r = payku.crear_link_cobro(a["email"], a["monto"], a["asunto"])
        if "error" in r:
            return r  # sigue en propuesta: se puede reintentar
        a.update(estado="esperando_pago", url=r.get("url"), transaccion=r.get("id"))
        return _card(a)


def rechazar(id_: str) -> dict:
    with _lock:
        a = _get(id_)
        if not a:
            return _err("No existe esa acción", 404)
        if _card(a)["estado"] != "propuesta":
            return _err(f"La acción ya está {a['estado']}", 409)
        a["estado"] = "rechazado"
        return _card(a)


# ── Tool del agente ───────────────────────────────────────────────────────────

def proponer_cobro(email: str, monto: int, asunto: str, config: RunnableConfig) -> dict:
    """Prepara un cobro en CLP para que el usuario lo confirme en una tarjeta. NO crea el cobro ni el link:
    solo lo crea el usuario al apretar Confirmar. email: correo del pagador. monto: pesos chilenos, entero.
    asunto: motivo del cobro."""
    thread_id = (config.get("configurable") or {}).get("thread_id", "")
    card = crear(email, int(monto), asunto, thread_id)
    if "error" in card:
        return card
    return {"card": card, "nota": "La tarjeta ya se le muestra al usuario y falta su confirmación. "
                                   "No digas que el cobro está creado ni inventes un link."}

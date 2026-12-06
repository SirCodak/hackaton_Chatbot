"""
Cliente Payku (sandbox) + tools del agente — HACKATON.

Las mismas funciones se usan como tools de LangChain (TOOLS) y como tools MCP
(mcp_payku_HACKATON.py). Regla: las cuentas las hace Python; el LLM recibe
totales ya calculados + pocas filas, nunca cientos de transacciones crudas.

Las tools nunca lanzan excepciones: devuelven {"error": "...", "http_status": N} legible
(http_status lo usa la API REST en app/api/v1/endpoints/payku_HACKATON.py).
"""
from __future__ import annotations

import hashlib
import hmac
import time
from collections import defaultdict
from datetime import date, datetime, timedelta
from typing import Literal, Optional
from urllib.parse import quote, urlencode
from zoneinfo import ZoneInfo

import httpx
from langchain_core.tools import tool

from app.core.config_HACKATON import settings

PER_PAGE = 4000  # máximo que acepta Payku por página
_http = httpx.Client(timeout=20)  # cliente compartido: keep-alive, evita un handshake TLS en cada llamada
MAX_PAGES = 3  # ponytail: tope de 12.000 transacciones por consulta; subir si un comercio real lo supera


# ── Infra ─────────────────────────────────────────────────────────────────────

def sign(path: str, data: dict, private_token: str) -> str:
    """Header `Sign` igual que la colección Postman oficial de Payku.

    path: path *plantilla* con /api (ej. "/api/payoutv3/{identificadorPayout}").
    data: body del request; se excluyen objetos/arreglos y nulos. Body vacío → se firma solo el path.
    """
    pairs = urlencode({k: v for k, v in sorted(data.items()) if v is not None and not isinstance(v, (dict, list))})
    msg = quote(path, safe="") + ("&" + pairs if pairs else "")
    return hmac.new(private_token.encode(), msg.encode(), hashlib.sha256).hexdigest()


def _call(method: str, path: str, *, params: dict | None = None, body: dict | None = None,
          sign_path: str | None = None) -> dict:
    """Llama a Payku. sign_path=None → endpoint sin firma."""
    if not settings.PAYKU_PUBLIC_TOKEN:
        return {"error": "Falta configurar PAYKU_PUBLIC_TOKEN en el .env", "http_status": 503}
    headers = {"Authorization": f"Bearer {settings.PAYKU_PUBLIC_TOKEN}", "Accept": "application/json"}
    if sign_path:
        if not settings.PAYKU_PRIVATE_TOKEN:
            return {"error": "Falta configurar PAYKU_PRIVATE_TOKEN en el .env", "http_status": 503}
        headers["Sign"] = sign(sign_path, body or {}, settings.PAYKU_PRIVATE_TOKEN)
    try:
        r = _http.request(method, settings.PAYKU_BASE_URL.rstrip("/") + path,
                          params=params, json=body, headers=headers)
    except httpx.HTTPError as e:
        return {"error": f"No se pudo conectar con Payku: {e}", "http_status": 502}
    try:
        data = r.json()
    except ValueError:
        return {"error": f"Payku respondió algo que no es JSON (HTTP {r.status_code})", "http_status": 502}
    # Payku devuelve errores con HTTP 200 y status "failed": revisar ambos.
    failed = isinstance(data, dict) and data.get("status") == "failed"
    if failed and "no records" in str(data.get("message_error", "")):
        return {}  # "there are no records" no es un error: es un resultado vacío
    if failed and data.get("type") == "Not Found":
        return {"error": "No existe en Payku", "http_status": 404, "detalle": data}
    if r.status_code != 200 or failed:
        return {"error": "Payku rechazó la solicitud", "http_status": 502, "payku_http": r.status_code, "detalle": data}
    return data


def warmup() -> None:
    """Abre la conexión TLS con Payku de antemano (cualquier respuesta sirve)."""
    _http.head(settings.PAYKU_BASE_URL)


def hoy() -> date:
    return datetime.now(ZoneInfo(settings.PAYKU_TIMEZONE)).date()


def _rango(desde: str | None, hasta: str | None, dias_default: int) -> tuple[date, date]:
    try:
        h = date.fromisoformat(hasta) if hasta else hoy()
        d = date.fromisoformat(desde) if desde else h - timedelta(days=dias_default)
    except ValueError:
        raise ValueError("Fechas inválidas: usa el formato YYYY-MM-DD") from None
    if d > h:
        raise ValueError("La fecha 'desde' no puede ser posterior a 'hasta'")
    return d, h


def _monto(x) -> int:
    try:
        return int(float(x or 0))
    except (TypeError, ValueError):
        return 0


def _fila_tx(t: dict) -> dict:
    return {
        "id": t.get("id"), "fecha": t.get("created_at"), "email": t.get("email"),
        "monto": _monto(t.get("amount")), "estado": t.get("status"),
        "orden": t.get("order"), "asunto": t.get("subject"),
    }


# ── Agregaciones (puras, testeadas en tests/test_payku_HACKATON.py) ─────────────────

def resumir_transacciones(txs: list[dict]) -> dict:
    por_estado = defaultdict(lambda: {"cantidad": 0, "monto": 0})
    por_medio = defaultdict(lambda: {"cantidad": 0, "monto": 0})
    por_cliente = defaultdict(lambda: {"pagos": 0, "monto": 0})
    for t in txs:
        m, st = _monto(t.get("amount")), t.get("status") or "desconocido"
        por_estado[st]["cantidad"] += 1
        por_estado[st]["monto"] += m
        if st == "success":
            medio = (t.get("payment") or {}).get("media") or "desconocido"
            por_medio[medio]["cantidad"] += 1
            por_medio[medio]["monto"] += m
            cliente = t.get("email") or "sin email"
            por_cliente[cliente]["pagos"] += 1
            por_cliente[cliente]["monto"] += m

    ok = por_estado.get("success", {"cantidad": 0, "monto": 0})
    recientes = sorted(txs, key=lambda t: t.get("created_at") or "", reverse=True)
    top = sorted(por_cliente.items(), key=lambda kv: kv[1]["monto"], reverse=True)[:5]
    return {
        "transacciones": len(txs),
        "monto_cobrado": ok["monto"],
        "pagos_exitosos": ok["cantidad"],
        "ticket_promedio": round(ok["monto"] / ok["cantidad"]) if ok["cantidad"] else 0,
        "por_estado": dict(por_estado),
        "por_medio_pago": dict(por_medio),
        "top_clientes": [{"email": e, **v} for e, v in top],
        "sin_pagar": [_fila_tx(t) for t in recientes if t.get("status") != "success"][:10],
        "ultimas": [_fila_tx(t) for t in recientes[:5]],
    }


def resumir_movimientos(data: dict, cantidad: int) -> dict:
    movs = data.get("wallet_movements") or []
    ingresos = sum(_monto(m.get("amount")) for m in movs if m.get("income_expense") == "income")
    egresos = sum(_monto(m.get("amount")) for m in movs if m.get("income_expense") == "expense")
    recientes = sorted(movs, key=lambda m: m.get("created_at") or "", reverse=True)[:cantidad]
    return {
        "saldo_disponible": _monto(data.get("amount_available")),
        "moneda": data.get("currency", "CLP"),
        "movimientos": len(movs),
        "total_ingresos": ingresos,
        "total_egresos": egresos,
        "ultimos": [
            {
                "fecha": m.get("created_at"),
                "tipo": {"income": "ingreso", "expense": "egreso"}.get(m.get("income_expense"), m.get("income_expense")),
                "monto": _monto(m.get("amount")),
                "asunto": m.get("subject"),
                "orden": m.get("order"),
                "destinatario": (m.get("payout") or {}).get("accountbank_name"),
                "estado_payout": (m.get("payout") or {}).get("status"),
            }
            for m in recientes
        ],
    }


def resumir_conciliacion(data: dict) -> dict:
    concs = data.get("conciliation") or []
    bruto = comisiones = neto = 0
    por_estado = defaultdict(lambda: {"cantidad": 0, "monto": 0})
    por_fecha_deposito = defaultdict(int)
    for c in concs:
        txs = c.get("transaction") or []
        neto_c = sum(_monto(t.get("amount_deposit")) for t in txs)
        por_estado[c.get("status") or "desconocido"]["cantidad"] += 1
        por_estado[c.get("status") or "desconocido"]["monto"] += neto_c
        for t in txs:
            bruto += _monto(t.get("amount"))
            comisiones += _monto(t.get("fee"))
            neto += _monto(t.get("amount_deposit"))
            por_fecha_deposito[t.get("deposit_date") or "sin fecha"] += _monto(t.get("amount_deposit"))
    return {
        "liquidaciones": len(concs),
        "monto_bruto": bruto,
        "comisiones": comisiones,
        "monto_neto": neto,
        "por_estado": dict(por_estado),
        "depositos_por_fecha": dict(sorted(por_fecha_deposito.items())),
    }


# ── Tools ─────────────────────────────────────────────────────────────────────

def resumen_ventas(
    desde: Optional[str] = None,
    hasta: Optional[str] = None,
    estado: Optional[Literal["success", "pending", "rejected", "register"]] = None,
) -> dict:
    """Resumen de los cobros/ventas recibidos (PayIn) en un rango de fechas: total cobrado,
    cantidad y monto por estado, medios de pago, mejores clientes, cobros sin pagar y últimas transacciones.
    desde/hasta: YYYY-MM-DD (por defecto, los últimos 30 días hasta hoy).
    estado: filtra por estado (success = pagado, pending = pendiente, rejected = rechazado, register = creado sin pagar).
    Payku solo lista cobros con intento de pago: para ver un link recién creado y no pagado usa ver_transaccion."""
    try:
        d, h = _rango(desde, hasta, dias_default=30)
    except ValueError as e:
        return {"error": str(e), "http_status": 422}
    # El filtro por estado de Payku (?success=true) devuelve vacío en sandbox aunque haya pagos: se filtra aquí.
    params = {"date_init": d.isoformat(), "date_end": h.isoformat(), "per_page": PER_PAGE}
    txs: list[dict] = []
    for page in range(1, MAX_PAGES + 1):
        data = _call("GET", "/transaction", params={**params, "page": page})
        if "error" in data:
            return data
        batch = (data.get("transaction") or []) if isinstance(data, dict) else data
        txs += batch
        if len(batch) < PER_PAGE:
            break
    if estado:
        txs = [t for t in txs if t.get("status") == estado]
    return {"desde": d.isoformat(), "hasta": h.isoformat(), **resumir_transacciones(txs)}


def ver_transaccion(id_transaccion: str) -> dict:
    """Detalle y estado de un cobro/transacción puntual por su identificador de Payku (ej. trx3b4d77b43acd9a720).
    Sirve para responder '¿se pagó tal cobro?'."""
    data = _call("GET", f"/transaction/{quote(id_transaccion, safe='')}")
    if "error" in data:
        return data
    if not data:
        return {"error": f"No existe una transacción con id {id_transaccion}", "http_status": 404}
    pago = data.get("payment") if isinstance(data.get("payment"), dict) else {}  # sin pagar viene como []
    return {
        **_fila_tx(data),
        "id": data.get("id") or id_transaccion,  # sandbox: sin pagar viene id null
        "medio_pago": pago.get("media"),
        "fecha_pago": pago.get("end"),
        "fecha_deposito": pago.get("deposit_date"),
        "cuotas": pago.get("installments"),
        "ultimos_4_digitos": pago.get("last_4_digits"),
        "mensaje_banco": (data.get("gateway_response") or {}).get("message"),
        "anulacion": (data.get("nullify") or {}).get("status"),
    }


def saldo_wallet() -> dict:
    """Saldo disponible hoy en la billetera (wallet) Payku del usuario."""
    data = _call("GET", "/wallet", sign_path="/api/wallet")
    if "error" in data:
        return data
    return {"saldo_disponible": _monto(data.get("amount_available")), "moneda": data.get("currency", "CLP")}


def movimientos_wallet(cantidad: int = 10) -> dict:
    """Movimientos de la billetera Payku: saldo, total de ingresos y egresos, y los últimos `cantidad` movimientos
    (incluye pagos a terceros y su estado)."""
    data = _call("GET", "/wallet/list", params={"page": 1, "per_page": PER_PAGE}, sign_path="/api/wallet/list")
    if "error" in data:
        return data
    return resumir_movimientos(data, max(1, min(cantidad, 50)))


def ver_payout(id_payout: str) -> dict:
    """Estado de un pago/transferencia a terceros (payout) hecho desde la wallet, por su identificador.
    Estados: pending, processing, success, banking_error (rechazado por el banco), fraud_prevention."""
    data = _call("GET", f"/payoutv3/{quote(id_payout, safe='')}", sign_path="/api/payoutv3/{identificadorPayout}")
    if "error" in data:
        return data
    if not data:
        return {"error": f"No existe un payout con id {id_payout}", "http_status": 404}
    return data.get("payout", data)


def conciliacion(desde: Optional[str] = None, hasta: Optional[str] = None) -> dict:
    """Liquidaciones de Payku: cuánto se cobró (bruto), cuánto fue comisión, cuánto se deposita (neto)
    y en qué fechas. desde/hasta: YYYY-MM-DD (por defecto los últimos 7 días; máximo 30 días de rango)."""
    try:
        d, h = _rango(desde, hasta, dias_default=7)
    except ValueError as e:
        return {"error": str(e), "http_status": 422}
    h = min(h, hoy())
    nota = None
    if (h - d).days > 30:
        d, nota = h - timedelta(days=30), "Payku permite máximo 30 días; se usaron los últimos 30 del rango pedido."
    data = _call("POST", "/conciliation", body={"date_init": d.isoformat(), "date_end": h.isoformat()})
    if "error" in data:
        return data
    out = {"desde": d.isoformat(), "hasta": h.isoformat(), **resumir_conciliacion(data)}
    if nota:
        out["nota"] = nota
    return out


def crear_link_cobro(email: str, monto: int, asunto: str) -> dict:
    """Crea un link de pago (cobro) en CLP para enviarle a alguien. No mueve plata: el pagador decide pagar.
    email: correo del pagador. monto: pesos chilenos, entero. asunto: motivo del cobro."""
    if monto <= 0:
        return {"error": "El monto debe ser mayor a 0", "http_status": 422}
    orden = str(int(time.time() * 1000))
    data = _call("POST", "/transaction", body={
        "email": email, "order": orden, "subject": asunto[:2000], "amount": int(monto),
        "currency": "CLP", "payment": 99,  # 99 = todos los medios de pago
        "urlreturn": settings.PAYKU_URL_RETURN, "urlnotify": settings.PAYKU_URL_NOTIFY,
    })
    if "error" in data:
        return data
    return {"id": data.get("id"), "url": data.get("url"), "estado": data.get("status"),
            "orden": orden, "email": email, "monto": int(monto), "asunto": asunto}


FUNCIONES = [resumen_ventas, ver_transaccion, saldo_wallet, movimientos_wallet,
             ver_payout, conciliacion, crear_link_cobro]
TOOLS = [tool(f) for f in FUNCIONES]

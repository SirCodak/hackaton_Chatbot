"""
Endpoints REST de Payku — HACKATON. Uno por tool del agente, llamando a las mismas funciones
(app/services/agent/payku_HACKATON.py): el chat, el MCP y estos endpoints dan exactamente el mismo dato.
Solo sandbox. Requieren Authorization: Bearer <token>.
"""
import asyncio
from datetime import date
from typing import Literal, Optional

from fastapi import APIRouter, HTTPException, Path, Query, status
from pydantic import BaseModel, Field

from app.services.agent import payku_HACKATON as payku

_ERR = {"content": {"application/json": {"example": {"detail": {"error": "Payku rechazó la solicitud", "detalle": {}}}}}}
router = APIRouter(responses={
    401: {"description": "Falta el token o es inválido/expirado"},
    502: {"description": "Payku no respondió o rechazó la solicitud", **_ERR},
    503: {"description": "Falta configurar credenciales (Payku o auth) en el servidor"},
})

Estado = Literal["success", "pending", "rejected", "register"]


async def _run(fn, *args, **kwargs) -> dict:
    """Ejecuta la función Payku (sync) y convierte {"error", "http_status"} en un HTTPException."""
    result = await asyncio.to_thread(fn, *args, **kwargs)
    if isinstance(result, dict) and "error" in result:
        detail = {k: v for k, v in result.items() if k != "http_status"}
        raise HTTPException(status_code=result.get("http_status", 502), detail=detail)
    return result


def _iso(d: Optional[date]) -> Optional[str]:
    return d.isoformat() if d else None


@router.get("/ventas", summary="Resumen de ventas (cobros recibidos)")
async def ventas(
    desde: Optional[date] = Query(None, description="YYYY-MM-DD. Por defecto: hace 30 días."),
    hasta: Optional[date] = Query(None, description="YYYY-MM-DD. Por defecto: hoy."),
    estado: Optional[Estado] = Query(None, description="success = pagado, pending/register = pendiente, rejected = rechazado."),
) -> dict:
    """Total cobrado, ticket promedio, cantidad y monto por estado, por medio de pago, top clientes,
    cobros sin pagar y últimas transacciones. Payku solo lista cobros con intento de pago."""
    return await _run(payku.resumen_ventas, _iso(desde), _iso(hasta), estado)


@router.get("/transacciones/{id_transaccion}", summary="Detalle de una transacción", responses={404: {"description": "No existe"}})
async def transaccion(id_transaccion: str = Path(..., description="Id de Payku, ej. trx3b4d77b43acd9a720")) -> dict:
    """Estado, monto, medio de pago, fecha de pago y depósito de un cobro puntual."""
    return await _run(payku.ver_transaccion, id_transaccion)


@router.get("/wallet/saldo", summary="Saldo de la wallet")
async def saldo() -> dict:
    """Saldo disponible hoy en la billetera Payku."""
    return await _run(payku.saldo_wallet)


@router.get("/wallet/movimientos", summary="Movimientos de la wallet")
async def movimientos(cantidad: int = Query(10, ge=1, le=50, description="Cuántos movimientos recientes devolver.")) -> dict:
    """Saldo, total de ingresos y egresos, y los últimos movimientos (con destinatario y estado del payout)."""
    return await _run(payku.movimientos_wallet, cantidad)


@router.get("/payouts/{id_payout}", summary="Estado de un payout", responses={404: {"description": "No existe"}})
async def payout(id_payout: str = Path(..., description="Id del payout, ej. mor33e36b01e8a11b9ee")) -> dict:
    """Estado de un pago a terceros: pending, processing, success, banking_error, fraud_prevention (con motivo de rechazo)."""
    return await _run(payku.ver_payout, id_payout)


@router.get("/conciliacion", summary="Liquidaciones y comisiones")
async def conciliacion(
    desde: Optional[date] = Query(None, description="YYYY-MM-DD. Por defecto: hace 7 días."),
    hasta: Optional[date] = Query(None, description="YYYY-MM-DD. Por defecto: hoy. Rango máximo 30 días."),
) -> dict:
    """Monto bruto, comisiones, monto neto depositado y depósitos por fecha."""
    return await _run(payku.conciliacion, _iso(desde), _iso(hasta))


class CobroRequest(BaseModel):
    email: str = Field(..., pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$", max_length=100, examples=["juan@test.cl"])
    monto: int = Field(..., gt=0, le=99_999_999_999_999, description="Pesos chilenos (CLP), entero.", examples=[15000])
    asunto: str = Field(..., min_length=1, max_length=2000, examples=["Almuerzo"])


@router.post("/cobros", status_code=status.HTTP_201_CREATED, summary="Crear link de cobro")
async def crear_cobro(body: CobroRequest) -> dict:
    """Crea un link de pago en CLP para enviarle al pagador. No mueve plata hasta que la persona paga.
    En sandbox se paga con la VISA 4051 8856 0044 6623, CVV 123."""
    return await _run(payku.crear_link_cobro, body.email, body.monto, body.asunto)

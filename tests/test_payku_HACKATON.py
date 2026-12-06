"""Checks de la capa Payku sin red. Correr: python test_payku_HACKATON.py"""
import hashlib
import hmac
from datetime import timedelta

import app.services.agent.payku_HACKATON as p

# Firma: vector oficial de la doc (body con objeto anidado que se excluye).
doc_body = {
    "email": "johndoe@example.com", "name": "John Doe", "phone": "923122312", "address": "Moneda 101",
    "country": "Chile", "region": "Metropolitana", "city": "Santiago", "postal_code": "850000",
    "additional_parameters": {"parameter_1": "example"},
}
assert p.sign("/api/suclient", doc_body, "fe551abcef62fcf002dc598922e68f0a") == \
    "c9c86202b1246f6ebeb080d08b3b99a22d36d0e8cffb7fd4e65af0fea4dd12bb"
# Body vacío (GET firmados): como Postman, solo el path, sin "&".
assert p.sign("/api/wallet", {}, "k") == hmac.new(b"k", b"%2Fapi%2Fwallet", hashlib.sha256).hexdigest()

# Agregación de transacciones.
txs = [
    {"id": "1", "status": "success", "amount": 10000, "email": "a@x.cl", "created_at": "2026-12-01 10:00:00", "payment": {"media": "Webpay"}},
    {"id": "2", "status": "success", "amount": "5000", "email": "a@x.cl", "created_at": "2026-12-02 10:00:00", "payment": {"media": "Mach"}},
    {"id": "3", "status": "success", "amount": 20000, "email": "b@x.cl", "created_at": "2026-12-03 10:00:00", "payment": {"media": "Webpay"}},
    {"id": "4", "status": "pending", "amount": 7000, "email": "c@x.cl", "created_at": "2026-12-04 10:00:00"},
    {"id": "5", "status": "rejected", "amount": 3000, "email": "d@x.cl", "created_at": "2026-12-05 10:00:00"},
]
r = p.resumir_transacciones(txs)
assert r["transacciones"] == 5 and r["monto_cobrado"] == 35000 and r["pagos_exitosos"] == 3
assert r["ticket_promedio"] == 11667
assert r["por_estado"]["pending"] == {"cantidad": 1, "monto": 7000}
assert r["por_medio_pago"]["Webpay"] == {"cantidad": 2, "monto": 30000}
assert r["top_clientes"][0] == {"email": "b@x.cl", "pagos": 1, "monto": 20000}
assert [t["id"] for t in r["sin_pagar"]] == ["5", "4"]
assert r["ultimas"][0]["id"] == "5"
assert p.resumir_transacciones([])["ticket_promedio"] == 0

# Movimientos de wallet.
m = p.resumir_movimientos({"amount_available": 1766, "currency": "CLP", "wallet_movements": [
    {"income_expense": "income", "amount": "5000", "created_at": "2026-12-01"},
    {"income_expense": "expense", "amount": "3680", "created_at": "2026-12-02", "payout": {"accountbank_name": "Juan", "status": "pending"}},
]}, cantidad=1)
assert (m["saldo_disponible"], m["total_ingresos"], m["total_egresos"]) == (1766, 5000, 3680)
assert m["ultimos"] == [{"fecha": "2026-12-02", "tipo": "egreso", "monto": 3680, "asunto": None, "orden": None,
                         "destinatario": "Juan", "estado_payout": "pending"}]

# Conciliación: bruto, comisión y neto.
c = p.resumir_conciliacion({"conciliation": [{"status": "pending", "transaction": [
    {"amount": "250000", "fee": "15000", "amount_deposit": 235000, "deposit_date": "2026-12-10"},
    {"amount": "10000", "fee": "600", "amount_deposit": 9400, "deposit_date": "2026-12-09"},
]}]})
assert (c["monto_bruto"], c["comisiones"], c["monto_neto"]) == (260000, 15600, 244400)
assert list(c["depositos_por_fecha"]) == ["2026-12-09", "2026-12-10"]

# Rango de fechas.
d, h = p._rango(None, "2026-12-05", dias_default=30)
assert (h - d) == timedelta(days=30)
assert "error" in p.resumen_ventas(desde="05-12-2026")
assert "error" in p.conciliacion(desde="2026-12-05", hasta="2026-12-01")

# Sin tokens → error legible, sin lanzar.
p.settings.PAYKU_PUBLIC_TOKEN = ""
assert p.saldo_wallet() == {"error": "Falta configurar PAYKU_PUBLIC_TOKEN en el .env", "http_status": 503}

# Filtro por estado: se hace en Python (el de Payku no funciona en sandbox)
_call_real = p._call
p._call = lambda *a, **k: {"transaction": txs}
assert p.resumen_ventas(estado="pending")["transacciones"] == 1
assert p.resumen_ventas(estado="success")["monto_cobrado"] == 35000
p._call = _call_real

# ── Endpoints REST (sin red, sin auth) ────────────────────────────────────────
from fastapi.testclient import TestClient  # noqa: E402

import main_HACKATON  # noqa: E402
from app.core.security import require_token  # noqa: E402

main_HACKATON.app.dependency_overrides[require_token] = lambda: "test"
c = TestClient(main_HACKATON.app)
API = "/api/v1/payku"
llamadas = []
p.resumen_ventas = lambda *a: llamadas.append(a) or {"transacciones": 0}
p.ver_transaccion = lambda i: {"error": f"No existe una transacción con id {i}", "http_status": 404}
p.saldo_wallet = lambda: {"error": "Payku rechazó la solicitud", "http_status": 502, "detalle": {"x": 1}}
p.crear_link_cobro = lambda e, m, a: {"id": "trx1", "url": "https://x", "monto": m}

assert c.get(f"{API}/ventas?desde=2026-12-01&estado=success").status_code == 200
assert llamadas[-1] == ("2026-12-01", None, "success")             # fechas validadas y pasadas como ISO
assert c.get(f"{API}/ventas?desde=01-12-2026").status_code == 422   # FastAPI valida la fecha
assert c.get(f"{API}/ventas?estado=pagado").status_code == 422      # estado fuera del enum
r = c.get(f"{API}/transacciones/trx999")
assert r.status_code == 404 and "http_status" not in r.json()["detail"]
assert c.get(f"{API}/wallet/saldo").status_code == 502
assert c.get(f"{API}/wallet/movimientos?cantidad=0").status_code == 422
r = c.post(f"{API}/cobros", json={"email": "juan@test.cl", "monto": 15000, "asunto": "x"})
assert r.status_code == 201 and r.json()["id"] == "trx1"
assert c.post(f"{API}/cobros", json={"email": "juan@test.cl", "monto": 0, "asunto": "x"}).status_code == 422
assert c.post(f"{API}/cobros", json={"email": "no-es-email", "monto": 1, "asunto": "x"}).status_code == 422
main_HACKATON.app.dependency_overrides.clear()

print("ok")

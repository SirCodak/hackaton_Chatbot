"""Checks de las tarjetas de cobro sin red ni LLM. Correr: python -m tests.test_acciones_HACKATON"""
import time

import app.services.acciones_HACKATON as a
from app.services.agent import payku_HACKATON as p

creados = []
p.crear_link_cobro = lambda e, m, s: creados.append((e, m, s)) or {"id": "trx1", "url": "https://pago/1"}
estado_payku = {"estado": "pending"}
p.ver_transaccion = lambda i: {"id": i, **estado_payku}

# Propuesta: no toca Payku; valida.
c = a.crear("juan@test.cl", 15000, "Almuerzo", "thr1")
assert c["estado"] == "propuesta" and c["campos"]["monto_fmt"] == "$15.000" and not creados
assert c["acciones"] == ["confirmar", "editar", "rechazar"] and 0 < c["expira_en"] <= 600
assert a.crear("no-es-email", 1, "x")["http_status"] == 422
assert a.crear("juan@test.cl", 0, "x")["http_status"] == 422
assert a.crear("juan@test.cl", 5, "  ")["http_status"] == 422
assert a.ver("acc_nope")["http_status"] == 404

# Editar y confirmar: Payku recibe lo editado, una sola vez aunque se confirme dos veces.
e = a.editar(c["id"], monto=12000, asunto="Almuerzo + postre")
assert e["campos"]["monto"] == 12000 and a.editar(c["id"], monto=-1)["http_status"] == 422
ok = a.confirmar(c["id"])
assert ok["estado"] == "esperando_pago" and ok["url"] == "https://pago/1" and ok["acciones"] == []
assert creados == [("juan@test.cl", 12000, "Almuerzo + postre")]
assert a.confirmar(c["id"])["estado"] == "esperando_pago" and len(creados) == 1
assert a.editar(c["id"], monto=1)["http_status"] == 409 and a.rechazar(c["id"])["http_status"] == 409
assert a.thread_de(c["id"]) == "thr1"

# Esperando pago → pagado cuando Payku lo dice; si Payku falla, se queda esperando.
assert a.ver(c["id"])["estado"] == "esperando_pago"
estado_payku["estado"] = "success"
assert a.ver(c["id"])["estado"] == "pagado"

# Rechazar y expirar.
r = a.crear("ana@test.cl", 1000, "x")
assert a.rechazar(r["id"])["estado"] == "rechazado" and a.confirmar(r["id"])["http_status"] == 409
x = a.crear("ana@test.cl", 1000, "x")
a._acciones[x["id"]]["expira"] = time.time() - 1
assert a.ver(x["id"])["estado"] == "expirado" and a.confirmar(x["id"])["http_status"] == 409 and len(creados) == 1

# Payku falla al confirmar: sigue en propuesta y se puede reintentar.
p.crear_link_cobro = lambda e, m, s: {"error": "Payku rechazó la solicitud", "http_status": 502}
f = a.crear("ana@test.cl", 1000, "x")
assert a.confirmar(f["id"])["http_status"] == 502 and a.ver(f["id"])["estado"] == "propuesta"

# Tool del agente: devuelve {"card"} y guarda el thread; datos inválidos → error legible.
from langchain_core.tools import tool
t = tool(a.proponer_cobro)
assert "config" not in t.args  # el LLM no ve el parámetro de config
out = t.invoke({"email": "juan@test.cl", "monto": 15000, "asunto": "Almuerzo"}, config={"configurable": {"thread_id": "thr9"}})
assert out["card"]["estado"] == "propuesta" and a.thread_de(out["card"]["id"]) == "thr9"
assert "error" in t.invoke({"email": "x", "monto": 15000, "asunto": "Almuerzo"}, config={})

# REST.
from fastapi.testclient import TestClient
import main_HACKATON
from app.api.dependencies_HACKATON import get_service
from app.core.security import require_token

notas = []
class FakeService:
    async def nota_al_agente(self, thread_id, texto): notas.append((thread_id, texto))
main_HACKATON.app.dependency_overrides[require_token] = lambda: "test"
main_HACKATON.app.dependency_overrides[get_service] = lambda: FakeService()
c2 = TestClient(main_HACKATON.app)
API = "/api/v1/chat/acciones"
p.crear_link_cobro = lambda e, m, s: {"id": "trx2", "url": "https://pago/2"}
n = a.crear("juan@test.cl", 15000, "Almuerzo", "thr2")["id"]
assert c2.patch(f"{API}/{n}", json={"monto": 0}).status_code == 422
assert c2.patch(f"{API}/{n}", json={"monto": 9000}).json()["campos"]["monto"] == 9000
r = c2.post(f"{API}/{n}/confirmar")
assert r.status_code == 200 and r.json()["url"] == "https://pago/2" and len(notas) == 1 and "$9.000" in notas[0][1]
assert c2.post(f"{API}/{n}/confirmar").status_code == 200 and len(notas) == 1   # idempotente: no repite la nota
assert c2.post(f"{API}/{n}/rechazar").status_code == 409
assert c2.get(f"{API}/acc_nope").status_code == 404
m = a.crear("juan@test.cl", 500, "x", "thr3")["id"]
assert c2.post(f"{API}/{m}/rechazar").json()["estado"] == "rechazado" and notas[-1][0] == "thr3"
main_HACKATON.app.dependency_overrides.clear()

print("ok")

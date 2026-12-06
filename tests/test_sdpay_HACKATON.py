"""Checks del cliente SD Pay sin red. Correr: python tests/test_sdpay_HACKATON.py (o pytest)."""
import base64
import json
import os
import sys
import tempfile
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import app.services.agent.sdpay_HACKATON as s  # noqa: E402

llamadas = []


def handler(req: httpx.Request) -> httpx.Response:
    llamadas.append(req)
    if req.headers.get("Authorization") != "Bearer sdp_test":
        return httpx.Response(401, json={"error": "Llave inválida"})
    if req.url.path.endswith("/boletas/escanear/"):
        body = json.loads(req.content)
        return httpx.Response(200, json={"items": [{"indice": 0, "descripcion": "Shop", "monto_clp": 3000}],
                                         "recibido": base64.b64decode(body["imagen_base64"]).decode(), "mime": body["mime"]})
    if req.url.path.endswith("/cobros/") and req.method == "POST":
        return httpx.Response(201, json={"id": 7, "estado": "propuesta", **json.loads(req.content)})
    return httpx.Response(404, json={"error": "No existe ese cobro."})


def test_todo():
    s._http = httpx.Client(transport=httpx.MockTransport(handler))
    os.environ.update(SDPAY_API_URL="http://sdpay.test/api/v1/", SDPAY_API_KEY="")
    assert "SDPAY_API_KEY" in s.mi_cuenta_sdpay()["error"]

    os.environ["SDPAY_API_KEY"] = "sdp_test"
    with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as f:
        f.write(b"foto")
    r = s.escanear_boleta(ruta_imagen=f.name)
    assert r["recibido"] == "foto" and r["mime"] == "image/png", r
    assert str(llamadas[-1].url) == "http://sdpay.test/api/v1/boletas/escanear/"
    assert s.escanear_boleta(ruta_imagen="/no/existe.jpg")["http_status"] == 400

    r = s.crear_cobro_sdpay("Asado", 30000, ["Beto", "Caro"])
    assert r["estado"] == "propuesta" and r["monto_clp"] == 30000 and r["idempotency_key"]

    r = s.estado_cobro_sdpay(99)
    assert r["http_status"] == 404 and r["error"] == "No existe ese cobro."


def test_modo_chat_no_usa_la_llave_del_entorno():
    import contextvars
    s._http = httpx.Client(transport=httpx.MockTransport(handler))
    os.environ.update(SDPAY_API_URL="http://sdpay.test/api/v1", SDPAY_API_KEY="sdp_test")

    def en_chat(token):
        s.usar_token_chat(token)
        return s.crear_cobro_sdpay("Clase", 8000)

    # Sin token del chat: no cae a la llave del entorno (sería operar otra cuenta)
    r = contextvars.copy_context().run(en_chat, "")
    assert r["http_status"] == 503 and "no está conectado" in r["error"], r
    # Con token del chat: lo usa
    r = contextvars.copy_context().run(en_chat, "sdpt_otro")
    assert llamadas[-1].headers["Authorization"] == "Bearer sdpt_otro"
    # Fuera del chat (MCP) sigue usando SDPAY_API_KEY
    s.crear_cobro_sdpay("Clase", 8000)
    assert llamadas[-1].headers["Authorization"] == "Bearer sdp_test"


def test_tarjeta_cobro():
    t = s.tarjeta_cobro({"id": 3, "estado": "propuesta", "concepto": "Asado", "monto_total_clp": 20000, "url_en_app": "u",
                         "personas": [{"nombre": "Roberto Muñoz", "monto_clp": 10000, "estado": "pendiente", "es_contacto": True}]})
    assert t["id"] == 3 and t["personas"][0] == {"nombre": "Roberto Muñoz", "monto_clp": 10000, "es_contacto": True}
    assert s.tarjeta_cobro({"error": "x"}) is None


if __name__ == "__main__":
    test_todo()
    test_modo_chat_no_usa_la_llave_del_entorno()
    test_tarjeta_cobro()
    print("OK")

"""Checks de auth (app original y HACKATON), sin red ni LLM. Correr: python test_auth.py"""
import base64
import time

import jwt
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.config import settings

settings.AUTH_CLIENT_ID, settings.AUTH_CLIENT_SECRET = "cli", "s3cret"
settings.AUTH_JWT_SECRET, settings.AUTH_TOKEN_TTL_SECONDS = "x" * 40, 3600

import main_HACKATON  # noqa: E402  (TestClient sin `with` → no corre el lifespan: no arma el agente)
from app.services.agent import payku_HACKATON as payku  # noqa: E402

payku.saldo_wallet = lambda: {"saldo_disponible": 1, "moneda": "CLP"}  # sin red: solo se prueba la auth

c = TestClient(main_HACKATON.app)
TOKEN_URL = "/api/v1/auth/token"
PROTEGIDO = "/api/v1/payku/wallet/saldo"  # no depende del agente: 200 si la auth pasa
creds = {"grant_type": "client_credentials", "client_id": "cli", "client_secret": "s3cret"}


def code(r):
    return r.json()["detail"]["error_code"]


# Público
assert c.get("/api/v1/health").status_code == 200

# Sin token / credenciales malas / grant inválido
r = c.get(PROTEGIDO)
assert r.status_code == 401 and r.headers["www-authenticate"] == "Bearer" and code(r) == "UNAUTHORIZED"
assert c.post(TOKEN_URL, data={**creds, "client_secret": "mala"}).status_code == 401
assert c.post(TOKEN_URL, data={**creds, "client_id": "otro"}).status_code == 401
assert c.post(TOKEN_URL, data={**creds, "grant_type": "password"}).status_code == 400

# Token válido
r = c.post(TOKEN_URL, data=creds)
assert r.status_code == 200 and r.headers["cache-control"] == "no-store"
body = r.json()
assert body["token_type"] == "bearer" and body["expires_in"] == 3600
claims = jwt.decode(body["access_token"], settings.AUTH_JWT_SECRET, algorithms=["HS256"])
assert claims["sub"] == "cli" and claims["exp"] - claims["iat"] == 3600
assert c.get(PROTEGIDO, headers={"Authorization": f"Bearer {body['access_token']}"}).status_code == 200

# Lo que se pega a mano por error en Swagger también sirve
for h in [f"Bearer Bearer {body['access_token']}", f'Bearer "{body['access_token']}"', f"bearer {body['access_token']}"]:
    assert c.get(PROTEGIDO, headers={"Authorization": h}).status_code == 200, h

# Credenciales por Basic (como las manda Swagger en Authorize)
basic = base64.b64encode(b"cli:s3cret").decode()
r = c.post(TOKEN_URL, data={"grant_type": "client_credentials"}, headers={"Authorization": f"Basic {basic}"})
assert r.status_code == 200 and r.json()["access_token"]
bad = base64.b64encode(b"cli:mala").decode()
assert c.post(TOKEN_URL, data={"grant_type": "client_credentials"}, headers={"Authorization": f"Basic {bad}"}).status_code == 401
assert c.post(TOKEN_URL, data={"grant_type": "client_credentials"}).status_code == 401  # sin credenciales

# Swagger: esquema OAuth2 client credentials apuntando al endpoint de token, en todas las rutas protegidas
spec = c.get("/openapi.json").json()
assert spec["components"]["securitySchemes"]["ClientCredentials"]["flows"]["clientCredentials"]["tokenUrl"] == TOKEN_URL
for path, ops in spec["paths"].items():
    for op in ops.values():
        protegido = not (path.endswith("/health") or path.endswith("/auth/token"))
        assert (op.get("security") == [{"ClientCredentials": []}]) == protegido, path

# Tokens que deben rechazarse
now = int(time.time())
expirado = jwt.encode({"sub": "cli", "iat": now - 7200, "exp": now - 3600}, settings.AUTH_JWT_SECRET, algorithm="HS256")
otra_firma = jwt.encode({"sub": "cli", "iat": now, "exp": now + 60}, "y" * 40, algorithm="HS256")
sin_firma = jwt.encode({"sub": "cli", "iat": now, "exp": now + 60}, None, algorithm="none")
sin_exp = jwt.encode({"sub": "cli", "iat": now}, settings.AUTH_JWT_SECRET, algorithm="HS256")
for tok, esperado in [(expirado, "TOKEN_EXPIRED"), (otra_firma, "INVALID_TOKEN"),
                      (sin_firma, "INVALID_TOKEN"), (sin_exp, "INVALID_TOKEN"), ("basura", "INVALID_TOKEN")]:
    r = c.get(PROTEGIDO, headers={"Authorization": f"Bearer {tok}"})
    assert r.status_code == 401 and code(r) == esperado, (esperado, r.json())

# Chat y threads también protegidos
for path in ["/api/v1/threads/list", "/api/v1/chat/history"]:
    assert c.get(path).status_code == 401, path

# Falla cerrado: sin configurar o secreto corto → 503, nunca abierto
settings.AUTH_JWT_SECRET = ""
assert c.get(PROTEGIDO, headers={"Authorization": "Bearer x"}).status_code == 503
assert c.post(TOKEN_URL, data=creds).status_code == 503
settings.AUTH_JWT_SECRET = "corto"
assert c.post(TOKEN_URL, data=creds).status_code == 503
settings.AUTH_JWT_SECRET = "x" * 40

# App original: mismo router protegido
try:
    from app.api.v1.router import api_router as original
except Exception as e:  # depende de pymssql/Azure en import
    print(f"(app original no importable aquí: {e})")
else:
    from app.core.security import require_token

    # Toda ruta salvo /health y /auth/* lleva require_token (con token válido el original arma su agente SQL: no se prueba aquí)
    for route in original.routes:
        if route.path == "/health" or route.path.startswith("/auth"):
            continue
        assert any(d.call is require_token for d in route.dependant.dependencies), route.path
    o = FastAPI(); o.include_router(original, prefix="/api/v1")
    oc = TestClient(o)
    assert oc.get("/api/v1/health").status_code == 200
    for path in ["/api/v1/threads/list", "/api/v1/chat/history", "/api/v1/ticketera/health"]:
        assert oc.get(path).status_code == 401, path

print("ok")

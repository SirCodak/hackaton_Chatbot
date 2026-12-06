"""
Auth general de la API (proyecto original y HACKATON).

Estándar: OAuth2 client credentials → JWT HS256 de corta vida.
  1. POST /api/v1/auth/token  (form: grant_type=client_credentials, client_id, client_secret;
     o client_id/secret en Authorization: Basic, como lo manda Swagger)
     → {"access_token": "...", "token_type": "bearer", "expires_in": 3600}
  2. Resto de la API: header  Authorization: Bearer <access_token>
  3. Recargar = pedir otro token antes de que venza. Client credentials no usa refresh tokens
     (RFC 6749 §4.4.3): el cliente ya tiene su secreto.

Falla cerrado: sin AUTH_* configurado, todo endpoint protegido responde 503 (nunca queda abierto).
"""
from __future__ import annotations

import base64
import hmac
import time
from urllib.parse import unquote_plus

import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.openapi.models import OAuthFlowClientCredentials, OAuthFlows
from fastapi.security import OAuth2

from app.core.config import settings

ALGORITHM = "HS256"
TOKEN_URL = f"{settings.API_V1_PREFIX}/auth/token"

# Un solo esquema en /docs → Authorize: client_id + client_secret y Swagger pide el token solo.
# (Antes era HTTPBearer: había que copiar el token y pegarlo sin "Bearer ", y se fallaba fácil.)
# Las integraciones no cambian: siempre mandan  Authorization: Bearer <token>.
_oauth2 = OAuth2(
    flows=OAuthFlows(clientCredentials=OAuthFlowClientCredentials(tokenUrl=TOKEN_URL)),
    scheme_name="ClientCredentials",
    description="Ingresa client_id y client_secret; Swagger pide el token a /auth/token y lo envía como Bearer.",
    auto_error=False,  # para responder 401 + WWW-Authenticate con nuestro formato (no 403)
)


def _error(code: int, error_code: str, message: str) -> HTTPException:
    headers = {"WWW-Authenticate": "Bearer"} if code == status.HTTP_401_UNAUTHORIZED else None
    return HTTPException(code, detail={"error_code": error_code, "message": message}, headers=headers)


def _check_configured() -> None:
    if not (settings.AUTH_JWT_SECRET and settings.AUTH_CLIENT_ID and settings.AUTH_CLIENT_SECRET):
        raise _error(503, "AUTH_NOT_CONFIGURED", "Falta configurar AUTH_JWT_SECRET, AUTH_CLIENT_ID y AUTH_CLIENT_SECRET.")
    if len(settings.AUTH_JWT_SECRET) < 32:
        raise _error(503, "AUTH_NOT_CONFIGURED", "AUTH_JWT_SECRET debe tener al menos 32 caracteres.")


def client_from_basic(request: Request) -> tuple[str, str] | None:
    """Credenciales del cliente vía 'Authorization: Basic base64(id:secret)' (RFC 6749 §2.3.1).
    Swagger las manda así por defecto en el flujo client credentials."""
    scheme, _, value = request.headers.get("authorization", "").partition(" ")
    if scheme.lower() != "basic":
        return None
    try:
        client_id, sep, client_secret = base64.b64decode(value).decode().partition(":")
    except (ValueError, UnicodeDecodeError):
        return None
    return (unquote_plus(client_id), unquote_plus(client_secret)) if sep else None


def issue_token(client_id: str, client_secret: str) -> dict:
    _check_configured()
    # compare_digest en ambos (sin cortocircuito) para no filtrar por tiempo cuál de los dos falló
    ok_id = hmac.compare_digest(client_id.encode(), settings.AUTH_CLIENT_ID.encode())
    ok_secret = hmac.compare_digest(client_secret.encode(), settings.AUTH_CLIENT_SECRET.encode())
    if not (ok_id and ok_secret):
        raise _error(401, "INVALID_CLIENT", "Credenciales inválidas.")
    now = int(time.time())
    ttl = settings.AUTH_TOKEN_TTL_SECONDS
    token = jwt.encode({"sub": client_id, "iat": now, "exp": now + ttl}, settings.AUTH_JWT_SECRET, algorithm=ALGORITHM)
    return {"access_token": token, "token_type": "bearer", "expires_in": ttl}


def _parse_bearer(header: str | None) -> str | None:
    """'Bearer <token>' → token. Tolera lo que se pega a mano por error: 'Bearer Bearer x', comillas."""
    scheme, _, token = (header or "").partition(" ")
    if scheme.lower() != "bearer":
        return None
    token = token.strip().strip('"')
    if token.lower().startswith("bearer "):
        token = token[7:].strip().strip('"')
    return token or None


def require_token(header: str | None = Depends(_oauth2)) -> str:
    """Dependencia para routers protegidos. Devuelve el client_id (claim `sub`)."""
    _check_configured()
    token = _parse_bearer(header)
    if token is None:
        raise _error(401, "UNAUTHORIZED", "Falta el header Authorization: Bearer <token>.")
    try:
        claims = jwt.decode(
            token,
            settings.AUTH_JWT_SECRET,
            algorithms=[ALGORITHM],  # lista fija: bloquea alg=none y confusión de algoritmos
            options={"require": ["exp", "iat", "sub"]},
        )
    except jwt.ExpiredSignatureError:
        raise _error(401, "TOKEN_EXPIRED", "Token expirado: pide uno nuevo en /auth/token.")
    except jwt.InvalidTokenError:
        raise _error(401, "INVALID_TOKEN", "Token inválido.")
    return claims["sub"]

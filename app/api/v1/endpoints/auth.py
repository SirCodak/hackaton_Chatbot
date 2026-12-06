from typing import Optional

from fastapi import APIRouter, Form, HTTPException, Request, Response

from app.core.security import client_from_basic, issue_token

router = APIRouter()


@router.post(
    "/token",
    summary="Obtener access token (OAuth2 client credentials)",
    description="""
Intercambia `client_id` + `client_secret` por un JWT de corta vida (por defecto 1 hora).
Usarlo en el resto de la API como `Authorization: Bearer <access_token>`.
Para "recargar", pedir otro token antes de que venza (`expires_in` segundos).

Las credenciales van en el body (form) **o** en `Authorization: Basic base64(client_id:client_secret)`.

```bash
curl -X POST /api/v1/auth/token -d grant_type=client_credentials -d client_id=... -d client_secret=...
```

En esta página: botón **Authorize** → `client_id` + `client_secret` → Swagger pide y usa el token solo.
""",
)
async def token(
    request: Request,
    response: Response,
    grant_type: str = Form(...),
    client_id: Optional[str] = Form(None),
    client_secret: Optional[str] = Form(None),
) -> dict:
    if grant_type != "client_credentials":
        raise HTTPException(400, detail={"error_code": "UNSUPPORTED_GRANT_TYPE", "message": "Solo grant_type=client_credentials."})
    client_id, client_secret = client_from_basic(request) or (client_id or "", client_secret or "")
    response.headers["Cache-Control"] = "no-store"  # RFC 6749 §5.1
    return issue_token(client_id, client_secret)

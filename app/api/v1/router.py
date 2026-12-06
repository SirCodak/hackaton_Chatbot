from fastapi import APIRouter, Depends

from app.api.v1.endpoints import auth, chat, health, quota, threads
from app.api.v1.endpoints import ticketera
from app.core.security import require_token

api_router = APIRouter()
protegido = [Depends(require_token)]  # Authorization: Bearer <token de /auth/token>

api_router.include_router(health.router, tags=["health"])  # público: probes
api_router.include_router(auth.router, prefix="/auth", tags=["auth"])
api_router.include_router(threads.router, prefix="/threads", tags=["threads"], dependencies=protegido)
api_router.include_router(chat.router, prefix="/chat", tags=["chat"], dependencies=protegido)
api_router.include_router(quota.router, prefix="/quota", tags=["quota"], dependencies=protegido)
api_router.include_router(ticketera.router, prefix="/ticketera", tags=["ticketera"], dependencies=protegido)

from fastapi import APIRouter, Depends

from app.api.v1.endpoints import auth, chat_HACKATON, health, payku_HACKATON, threads_HACKATON, voz_HACKATON
from app.core.security import require_token

api_router = APIRouter()
protegido = [Depends(require_token)]  # Authorization: Bearer <token de /auth/token>

api_router.include_router(health.router, tags=["health"])  # público: probes
api_router.include_router(auth.router, prefix="/auth", tags=["auth"])
api_router.include_router(threads_HACKATON.router, prefix="/threads", tags=["threads"], dependencies=protegido)
api_router.include_router(chat_HACKATON.router, prefix="/chat", tags=["chat"], dependencies=protegido)
api_router.include_router(payku_HACKATON.router, prefix="/payku", tags=["payku"], dependencies=protegido)
api_router.include_router(voz_HACKATON.router, prefix="/voz", tags=["voz"], dependencies=protegido)

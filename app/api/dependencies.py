import asyncio
from typing import Annotated

from fastapi import Depends, HTTPException, status

from app.services.chat_service import ChatbotService, get_chatbot_service
from app.services.log_usage_service import LogUsageService
from app.services.quota_service import QuotaService
from app.services.ticketera_service import get_ticketera_service


async def get_service() -> ChatbotService:
    try:
        service = get_chatbot_service()
        if not service._initialized:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail={
                    "error_code": "SERVICE_INITIALIZING",
                    "message": "Service is still initializing. Please retry in a few seconds.",
                },
            )
        return service
    except AttributeError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "error_code": "SERVICE_NOT_READY",
                "message": "Service is not yet available. Please retry in a few seconds.",
            },
        )


def get_quota_service() -> QuotaService:
    return QuotaService()


def get_log_usage_service() -> LogUsageService:
    return LogUsageService()


ServiceDep = Annotated[ChatbotService, Depends(get_service)]
QuotaServiceDep = Annotated[QuotaService, Depends(get_quota_service)]
LogUsageServiceDep = Annotated[LogUsageService, Depends(get_log_usage_service)]


async def get_ticketera_dep() -> ChatbotService:
    # Normalmente ya está precalentado (main.py); si no, se construye aquí. Se resuelve antes de la cuota.
    try:
        return await asyncio.to_thread(get_ticketera_service)
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "error_code": "SERVICE_NOT_READY",
                "message": "El agente de ticketera no está disponible. Reintenta en unos segundos.",
                "details": str(e),
            },
        )


TicketeraServiceDep = Annotated[ChatbotService, Depends(get_ticketera_dep)]

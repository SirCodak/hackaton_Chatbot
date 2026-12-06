from typing import Annotated

from fastapi import Depends, HTTPException, status

from app.services import chat_service_HACKATON
from app.services.chat_service_HACKATON import ChatbotService


async def get_service() -> ChatbotService:
    # Solo lee el singleton que arma main_HACKATON en background; no lo construye en el request
    # (el original sí, y podía armar el agente dos veces en paralelo).
    service = chat_service_HACKATON._service_instance
    if service is None or not service._initialized:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "error_code": "SERVICE_INITIALIZING",
                "message": "Service is still initializing. Please retry in a few seconds.",
            },
        )
    return service


ServiceDep = Annotated[ChatbotService, Depends(get_service)]

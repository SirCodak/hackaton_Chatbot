"""
Entrada HACKATON (copia de main.py): asistente Payku, sin Azure SQL, cuota ni ticketera.
Correr: uvicorn main_HACKATON:app --reload
"""
import asyncio
from contextlib import asynccontextmanager
from pathlib import Path

import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles

from app.api.v1.router_HACKATON import api_router
from app.core.config_HACKATON import settings
from app.core.constants import API_VERSION
from app.services.agent.langsmith_config import get_langsmith_project_name, setup_langsmith
from app.services.chat_service_HACKATON import get_chatbot_service

API_TITLE = "Payku Chat API (HACKATON)"
API_DESCRIPTION = """
Habla con tu cuenta Payku en lenguaje natural: ventas, cobros pendientes, saldo y movimientos
de la wallet, payouts, liquidaciones y creación de links de cobro. Solo sandbox.

* `POST /chat/message` - mensaje → respuesta completa
* `POST /chat/stream` - mensaje → respuesta en streaming (SSE)
* `GET /chat/history` - historial del thread
* `/payku/...` - un endpoint REST por cada dato de Payku (ventas, wallet, transacciones, payouts, conciliación, cobros), sin LLM
* Auth: botón **Authorize** → `client_id` + `client_secret` (Swagger pide el token solo)
* Front de prueba en `/front/`
"""


@asynccontextmanager
async def lifespan(app: FastAPI):
    print(f"Starting {API_TITLE} v{API_VERSION}")
    print(f"LangSmith project: {get_langsmith_project_name()}")
    setup_langsmith()
    app.state.ready = False

    async def init_background():
        try:
            service = await asyncio.to_thread(get_chatbot_service)
            await asyncio.to_thread(service.thread_manager.warmup)
            app.state.ready = True
            print("Application fully ready to serve requests")
        except Exception as e:
            # /health queda en "starting" y /chat responde 503: el error queda visible, no silencioso.
            print(f"Background initialization failed: {e}")

    asyncio.create_task(init_background())
    yield
    print("Shutting down gracefully...")


def create_app() -> FastAPI:
    application = FastAPI(
        title=API_TITLE,
        description=API_DESCRIPTION,
        version=API_VERSION,
        lifespan=lifespan,
        swagger_ui_parameters={"persistAuthorization": True},  # /docs recuerda el token al recargar
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS,
        allow_credentials=settings.CORS_ALLOW_CREDENTIALS,
        allow_methods=settings.CORS_ALLOW_METHODS,
        allow_headers=settings.CORS_ALLOW_HEADERS,
    )

    application.include_router(api_router, prefix=settings.API_V1_PREFIX)
    # Front de prueba: http://localhost:8000/front/
    application.mount("/front", StaticFiles(directory=Path(__file__).parent / "front_hackaton", html=True), name="front")

    @application.get("/", include_in_schema=False)
    async def root():
        return RedirectResponse("/front/")

    return application


app = create_app()


if __name__ == "__main__":
    uvicorn.run(
        "main_HACKATON:app",
        host=settings.APP_HOST,
        port=settings.APP_PORT,
        reload=settings.APP_RELOAD,
        log_level=settings.LOG_LEVEL,
    )

import asyncio
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.router import api_router
from app.core.config import settings
from app.core.constants import API_DESCRIPTION, API_TITLE, API_VERSION
from app.db.models.checkpoint import CheckpointBase
from app.db.models.quota import Base
from app.db.session import engine
from app.services.agent.langsmith_config import get_langsmith_project_name, setup_langsmith
from app.services.chat_service import get_chatbot_service
from app.services.ticketera_service import get_ticketera_service


@asynccontextmanager
async def lifespan(app: FastAPI):
    print(f"Starting {API_TITLE} v{API_VERSION}")
    print(f"LangSmith project: {get_langsmith_project_name()}")
    setup_langsmith()
    app.state.ready = False

    async def init_background():
        try:
            # Create ORM-managed tables if they don't exist (replaces raw DDL init_db.py)
            await asyncio.to_thread(lambda: Base.metadata.create_all(engine, checkfirst=True))
            await asyncio.to_thread(lambda: CheckpointBase.metadata.create_all(engine, checkfirst=True))
            await asyncio.to_thread(get_chatbot_service)
            print("Chatbot service initialized")
            app.state.ready = True
            print("Application fully ready to serve requests")
        except Exception as e:
            print(f"Background initialization failed: {e}")
            app.state.ready = True

        try:  # demo ticketera: aislado, si falla no afecta /chat ni app.state.ready; se reintenta en el primer request
            await asyncio.to_thread(get_ticketera_service)
            print("Ticketera service initialized")
        except Exception as e:
            print(f"Ticketera init failed (retry on first request): {e}")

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

    @application.get("/")
    async def root():
        return {
            "message": "SQL Chatbot API",
            "version": API_VERSION,
            "docs": "/docs",
            "health": "/api/v1/health",
        }

    return application


app = create_app()


if __name__ == "__main__":
    uvicorn.run(
        "main:app",
        host=settings.APP_HOST,
        port=settings.APP_PORT,
        reload=settings.APP_RELOAD,
        log_level=settings.LOG_LEVEL,
    )

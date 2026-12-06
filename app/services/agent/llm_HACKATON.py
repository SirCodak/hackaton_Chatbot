"""
LLM — HACKATON (copia de llm.py + Gemini).

Prioridad: GEMINI_API_KEY → Gemini. Si no, igual que el original (Azure OpenAI / OpenAI).
"""
from langchain.chat_models import init_chat_model

from app.core.config_HACKATON import settings


def build_llm():
    if settings.GEMINI_API_KEY:
        from langchain_google_genai import ChatGoogleGenerativeAI

        # Sin temperature: Google recomienda dejar el default (1.0) en Gemini 3; bajarla puede hacerlo entrar en loops.
        return ChatGoogleGenerativeAI(
            model=settings.GEMINI_MODEL,
            api_key=settings.GEMINI_API_KEY,
            thinking_config={"thinking_level": settings.GEMINI_THINKING_LEVEL},
        )

    settings.validate_llm_config()

    if settings.is_azure():
        kwargs = {
            "azure_deployment": settings.AZURE_OPENAI_DEPLOYMENT_NAME,
            "azure_endpoint": settings.AZURE_OPENAI_ENDPOINT,
            "api_version": settings.OPENAI_API_VERSION,
            "temperature": settings.TEMPERATURE,
            "api_key": settings.OPENAI_API_KEY,
        }
        if settings.REASONING_EFFORT:
            kwargs["reasoning_effort"] = settings.REASONING_EFFORT

        return init_chat_model(
            f"azure_openai:{settings.MODEL}",
            **kwargs,
        )

    kwargs = {
        "temperature": settings.TEMPERATURE,
        "api_key": settings.OPENAI_API_KEY,
    }
    if settings.REASONING_EFFORT:
        kwargs["reasoning_effort"] = settings.REASONING_EFFORT

    return init_chat_model(settings.MODEL, **kwargs)

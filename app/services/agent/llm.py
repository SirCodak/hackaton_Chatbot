from langchain.chat_models import init_chat_model

from app.core.config import settings


def build_llm():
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

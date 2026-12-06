# Chatbot Payku — HACKATON
# requirements_HACKATON (sin pymssql/FreeTDS → una sola etapa, sin compilar nada), entra por main_HACKATON:app.
#
#   docker compose up --build
#   → http://localhost:8000/front/  ·  http://localhost:8000/docs

FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PYTHONPATH=/app \
    PORT=8000 \
    WEBSITES_PORT=8000

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends curl \
    && rm -rf /var/lib/apt/lists/*

COPY requirements_HACKATON.txt .
RUN pip install -r requirements_HACKATON.txt

RUN groupadd --gid 1000 appgroup && useradd --uid 1000 --gid appgroup --create-home appuser
COPY --chown=appuser:appgroup app/ app/
COPY --chown=appuser:appgroup front_hackaton/ front_hackaton/
COPY --chown=appuser:appgroup main_HACKATON.py mcp_payku_HACKATON.py ./
USER appuser

EXPOSE 8000

# start-period: el agente se arma y precalienta Gemini/Payku antes de quedar "healthy"
HEALTHCHECK --interval=30s --timeout=10s --start-period=60s --retries=3 \
    CMD curl --fail --silent http://localhost:8000/api/v1/health || exit 1

CMD ["python", "-m", "uvicorn", "main_HACKATON:app", "--host", "0.0.0.0", "--port", "8000"]

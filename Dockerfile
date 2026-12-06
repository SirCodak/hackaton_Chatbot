# =====================================
# Dockerfile - SQL Chatbot API
# Multi-stage build with best practices
# =====================================

# --- Stage 1: Builder ---
FROM python:3.11-slim AS builder

# Set environment variables
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /build

# Install build dependencies for pymssql (FreeTDS)
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    freetds-dev \
    && rm -rf /var/lib/apt/lists/*

# Copy requirements first for better layer caching
COPY requirements.txt .

# Create virtual environment and install dependencies
RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

RUN pip install --upgrade pip && \
    pip install -r requirements.txt


# --- Stage 2: Runtime ---
FROM python:3.11-slim AS runtime

# Labels
LABEL maintainer="DevOps Infostore" \
      description="SQL Chatbot API - Sistema de Monitoreo de Redes" \
      version="1.0"

# Set environment variables
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONFAULTHANDLER=1 \
    # App configuration
    APP_HOST=0.0.0.0 \
    APP_PORT=8000 \
    APP_RELOAD=false \
    LOG_LEVEL=info \
    # Python path
    PYTHONPATH=/app \
    # Azure App Service port configuration
    WEBSITES_PORT=8000 \
    PORT=8000

WORKDIR /app

# Install runtime dependencies for pymssql
RUN apt-get update && apt-get install -y --no-install-recommends \
    freetds-bin \
    libffi-dev \
    curl \
    && rm -rf /var/lib/apt/lists/* \
    && apt-get clean

# Copy virtual environment from builder
COPY --from=builder /opt/venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

# Create non-root user for security
RUN groupadd --gid 1000 appgroup && \
    useradd --uid 1000 --gid appgroup --shell /bin/bash --create-home appuser

# Copy application code
COPY --chown=appuser:appgroup . .

# Remove unnecessary files
RUN rm -rf .git .gitignore .env .env.* __pycache__ \
    */__pycache__ */*/__pycache__ \
    *.pyc *.pyo .pytest_cache .mypy_cache \
    tests/ docs/ .vscode/ .idea/ \
    2>/dev/null || true

# Switch to non-root user
USER appuser

# Expose port
EXPOSE 8000

# Health check - use root endpoint for liveness, start-period extended for heavy init
HEALTHCHECK --interval=30s --timeout=10s --start-period=120s --retries=5 \
    CMD curl --fail http://localhost:8000/ || exit 1

# Run the application
CMD ["python", "-m", "uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]

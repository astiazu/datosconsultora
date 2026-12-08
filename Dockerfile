# syntax=docker/dockerfile:1

# ==============================================================================
# Stage 1: base — Python 3.12 + uv + dependencias cacheadas en /opt/venv
# ==============================================================================
FROM python:3.12-slim-bookworm AS base

COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    PATH="/opt/venv/bin:$PATH"

WORKDIR /app

# Dependencias de sistema mínimas (PostgreSQL client libs, ffmpeg para pydub, curl para healthcheck)
RUN apt-get update && apt-get install -y --no-install-recommends \
    libpq5 \
    ffmpeg \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Instalar dependencias primero para aprovechar cache de capas de Docker
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-install-project

# Copiar código fuente del proyecto
COPY . .

# ==============================================================================
# Stage 2: web — Servidor Flask + Gunicorn (liviano, sin navegadores)
# ==============================================================================
FROM base AS web

EXPOSE 5000

CMD ["gunicorn", "app:app", "--bind", "0.0.0.0:5000", "--workers", "2", "--timeout", "300"]

# ==============================================================================
# Stage 3: worker — Celery worker con Playwright + Chromium preinstalado
# ==============================================================================
FROM base AS worker

RUN playwright install --with-deps chromium

CMD ["celery", "-A", "worker.celery_app:celery_app", "worker", "--loglevel=info"]

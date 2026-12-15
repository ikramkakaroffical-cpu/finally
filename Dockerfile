# syntax=docker/dockerfile:1
# FinAlly - multi-stage build: Next.js static export (Node) -> FastAPI (Python/uv)

# ---------- Stage 1: build the frontend static export ----------
FROM node:20-slim AS frontend
WORKDIR /app/frontend

# Install dependencies first (cached unless package files change)
COPY frontend/package*.json ./
RUN if [ -f package-lock.json ]; then npm ci; else npm install; fi

# Build the static export -> /app/frontend/out
COPY frontend/ ./
ENV NEXT_TELEMETRY_DISABLED=1
RUN npm run build && test -f out/index.html


# ---------- Stage 2: Python runtime ----------
FROM python:3.12-slim AS runtime

# uv binary from the official image
COPY --from=ghcr.io/astral-sh/uv:0.5.11 /uv /uvx /bin/

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy

WORKDIR /app/backend

# Install dependencies only (cached unless lockfile changes)
COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

# Copy the backend source and install the project itself
COPY backend/ ./
RUN uv sync --frozen --no-dev

# Frontend static files served by FastAPI
COPY --from=frontend /app/frontend/out /app/backend/static

# SQLite lives on a named volume mounted at /app/db
RUN mkdir -p /app/db

ENV PATH="/app/backend/.venv/bin:$PATH" \
    DB_PATH=/app/db/finally.db \
    STATIC_DIR=/app/backend/static

VOLUME ["/app/db"]
EXPOSE 8000

# slim image has no curl: use python for the health check
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=4).status == 200 else 1)"

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]

# ==============================================================================
# Software Intelligence Platform (SIP) - Production Backend Dockerfile
# Multi-stage, minimal size, non-root user, uv-cached builds
# ==============================================================================

FROM python:3.12-slim-bookworm AS builder

# Install uv from the official Astral image
COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

# Set working directory
WORKDIR /app

# Enable bytecode compilation and copy link mode for optimal speed and size
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    PYTHONUNBUFFERED=1

# Install build dependencies if needed
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Install project dependencies first (cached layer)
COPY pyproject.toml uv.lock README.md ./
RUN uv sync --frozen --no-dev --no-install-project

# Copy application source code and migration scripts
COPY src ./src
COPY alembic ./alembic
COPY alembic.ini ./

# Install the application package
RUN uv sync --frozen --no-dev

# ==============================================================================
# Production Runtime Stage
# ==============================================================================
FROM python:3.12-slim-bookworm AS runtime

# Install uv for runtime entrypoint execution & curl for healthcheck
COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

ENV PYTHONUNBUFFERED=1 \
    PATH="/app/.venv/bin:$PATH"

# Create a non-root system user for security
RUN groupadd -r sip && useradd -r -g sip -d /app -s /sbin/nologin sip

# Copy application and pre-built virtualenv from builder stage
COPY --from=builder --chown=sip:sip /app /app

# Switch to non-root user
USER sip

# Expose backend REST API port
EXPOSE 8000

# Container healthcheck
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD curl -f http://localhost:8000/api/health || exit 1

# Default command: run migrations and launch uvicorn
CMD ["sh", "-c", "alembic upgrade head && uvicorn sip.api.server:app --host 0.0.0.0 --port 8000"]

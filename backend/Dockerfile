FROM python:3.13.11-slim AS builder

ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy
COPY --from=ghcr.io/astral-sh/uv:0.12.20 /uv /usr/local/bin/uv
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
COPY src ./src
RUN uv sync --frozen --no-dev

FROM python:3.13.11-slim
ENV PATH="/app/.venv/bin:$PATH" PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
RUN groupadd --system --gid 10001 zentrapi && useradd --system --uid 10001 --gid zentrapi --home /nonexistent zentrapi
WORKDIR /app
COPY --from=builder --chown=zentrapi:zentrapi /app/.venv /app/.venv
COPY --from=builder --chown=zentrapi:zentrapi /app/src /app/src
COPY --chown=zentrapi:zentrapi alembic.ini ./
COPY --chown=zentrapi:zentrapi alembic ./alembic
USER 10001:10001
EXPOSE 8000
CMD ["uvicorn", "zentrapi.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips", "127.0.0.1"]

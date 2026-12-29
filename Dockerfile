# HR MCP server for Azure Container Apps.
# Built by .github/workflows/mcp-image.yml and pushed to GitHub Container Registry (no Azure registry needed).
FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:0.5 /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy PYTHONUNBUFFERED=1

WORKDIR /app
COPY pyproject.toml ./
RUN uv sync --no-dev --no-install-project

COPY hr ./hr
# Lab 15: read-only procurement tools, started as a second Container App with "-m procurement.mcp_server".
COPY procurement ./procurement
# Synthetic HR data for DATA_BACKEND=local. .dockerignore keeps hr_compensation.csv out of the image.
COPY data ./data

RUN useradd --create-home --uid 10001 app && mkdir -p /app/audit && chown -R app /app/audit
USER app

ENV PORT=8000 AUTH_MODE=entra DATA_BACKEND=local AUDIT_DB=/app/audit/audit.db
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s CMD python -c "import urllib.request,os; urllib.request.urlopen(f'http://127.0.0.1:{os.environ[\"PORT\"]}/health')"
CMD ["/app/.venv/bin/python", "-m", "hr.mcp_server"]

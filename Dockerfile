FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:0.13.5 /uv /bin/uv
WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy PYTHONUNBUFFERED=1
COPY pyproject.toml uv.lock README.md ./
COPY src ./src
COPY data/dur.sqlite ./data/dur.sqlite
RUN uv sync --frozen --no-dev
ENV YAK_DB=/app/data/dur.sqlite PORT=8000
EXPOSE 8000
CMD ["/app/.venv/bin/python", "-m", "yak_check.server"]

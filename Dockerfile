FROM python:3.13-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    UV_NO_DEV=1

WORKDIR /app

COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/
COPY . /app

RUN useradd -r -m -u 1000 app && chown -R app:app /app && mkdir -p /data
USER app

RUN uv sync --locked
CMD ["uv", "run", "main.py"]

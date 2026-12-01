FROM python:3.13-slim

WORKDIR /app

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    UV_NO_DEV=1

COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/
COPY . /app

RUN mkdir -p /data
RUN useradd -r -m -u 1000 app
RUN chown -R app:app /app
USER app

RUN uv sync --locked
CMD ["uv", "run", "main.py"]

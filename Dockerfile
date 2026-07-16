FROM ghcr.io/astral-sh/uv:0.11.28 AS uv

FROM python:3.14-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy

WORKDIR /app

COPY --from=uv /uv /uvx /bin/
COPY pyproject.toml uv.lock ./

RUN uv sync --frozen --no-dev --no-install-project

COPY . .

EXPOSE 8080

CMD ["sh", "-c", ".venv/bin/python manage.py migrate && exec .venv/bin/gunicorn config.wsgi:application --bind 0.0.0.0:8080 --workers 2 --access-logfile - --error-logfile -"]

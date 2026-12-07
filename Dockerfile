FROM python:3.11-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV POETRY_NO_INTERACTION=1
ENV POETRY_VIRTUALENVS_CREATE=false

WORKDIR /app

RUN pip install --no-cache-dir poetry==2.2.1
COPY pyproject.toml poetry.lock ./
RUN poetry check --lock --strict && poetry install --only main --no-root --no-ansi

COPY src/ ./src/
COPY docker/ ./src/docker/

RUN useradd --create-home app
USER app
WORKDIR /app/src
EXPOSE 8000
CMD ["gunicorn", "config.wsgi:application", "--bind", "0.0.0.0:8000", "--workers", "2", "--access-logfile", "-"]

FROM runtime AS qa
USER root
WORKDIR /app
RUN poetry install --with dev --no-root --no-ansi
COPY tests/ ./tests/
USER app
CMD ["sh", "src/docker/qa.sh"]

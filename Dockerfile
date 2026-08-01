# syntax=docker/dockerfile:1.7

# ---------------------------------------------------------------- dependencies
FROM python:3.12-slim AS deps

COPY --from=ghcr.io/astral-sh/uv:0.11.6 /uv /usr/local/bin/uv

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    UV_PROJECT_ENVIRONMENT=/opt/venv

WORKDIR /build
COPY pyproject.toml uv.lock ./

# Runtime dependencies only, resolved strictly from the committed lockfile.
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev --no-install-project

# ------------------------------------------------------------ dev dependencies
FROM deps AS deps-dev

RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-install-project

# --------------------------------------------------------------------- runtime
FROM python:3.12-slim AS runtime

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PATH="/opt/venv/bin:$PATH"

RUN groupadd --system --gid 1001 app \
    && useradd --system --uid 1001 --gid app --create-home app

WORKDIR /app

COPY --from=deps /opt/venv /opt/venv
COPY --chown=app:app alembic.ini ./
COPY --chown=app:app migrations ./migrations
COPY --chown=app:app app ./app
COPY --chmod=0755 docker/entrypoint.sh /usr/local/bin/entrypoint.sh

USER app
EXPOSE 8000

ENTRYPOINT ["entrypoint.sh"]
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]

# ------------------------------------------------------------------------ test
# The runtime image plus dev dependencies and the test suite.
FROM runtime AS test

USER root
COPY --from=deps-dev /opt/venv /opt/venv
COPY --chown=app:app tests ./tests
COPY --chown=app:app pyproject.toml ./
# pytest writes its cache into the working directory.
RUN chown app:app /app
USER app

ENV RUN_MIGRATIONS=0
CMD ["pytest"]

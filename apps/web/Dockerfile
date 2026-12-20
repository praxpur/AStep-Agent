FROM node:24-bookworm-slim AS frontend
WORKDIR /app
COPY package.json package-lock.json ./
COPY apps/desktop/package.json apps/desktop/package.json
RUN npm ci --ignore-scripts
COPY apps/desktop/index.html apps/desktop/tsconfig.json apps/desktop/vite.config.ts apps/desktop/
COPY apps/desktop/src apps/desktop/src
COPY apps/desktop/public apps/desktop/public
RUN npm run build:web

FROM python:3.13-slim-bookworm
COPY --from=ghcr.io/astral-sh/uv:0.13.10 /uv /uvx /bin/
WORKDIR /app
ENV UV_PROJECT_ENVIRONMENT=/opt/venv \
    PLAYWRIGHT_BROWSERS_PATH=/opt/browsers \
    PYTHONPATH=/app/services/agent \
    PYTHONUNBUFFERED=1 \
    FLA_WEB_HOST=0.0.0.0 \
    FLA_WEB_PORT=8080 \
    FLA_WEB_DATA_DIR=/data \
    FLA_WEB_STATIC_DIR=/app/apps/web/dist \
    GIT_CONFIG_NOSYSTEM=1 \
    GIT_CONFIG_GLOBAL=/dev/null

COPY pyproject.toml uv.lock ./
RUN apt-get update \
    && apt-get install -y --no-install-recommends libatomic1 git fonts-noto-cjk \
    && uv sync --frozen --no-dev --no-install-project \
    && /opt/venv/bin/python -m playwright install --with-deps chromium \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --uid 10001 --create-home --shell /usr/sbin/nologin learner \
    && mkdir -p /data \
    && chown learner:learner /data

COPY services/agent services/agent
COPY courses courses
COPY --from=frontend /app/apps/web/dist apps/web/dist
USER learner
EXPOSE 8080
VOLUME ["/data"]
CMD ["/opt/venv/bin/python", "-m", "app.web_server"]

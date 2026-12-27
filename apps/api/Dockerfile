# Built from the repository root, because it needs apps/widget as well:
#   docker build -f apps/api/Dockerfile .

# The chat widget.
FROM node:24-slim AS widget
WORKDIR /widget
COPY apps/widget/package.json apps/widget/package-lock.json ./
RUN npm ci
COPY apps/widget/build.mjs ./
COPY apps/widget/src ./src
RUN npm run build

FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:0.13 /uv /bin/
WORKDIR /app
ENV UV_NO_DEV=1 UV_COMPILE_BYTECODE=1

# Dependencies first, so a code change does not reinstall them.
COPY apps/api/pyproject.toml apps/api/uv.lock ./
RUN uv sync --locked --no-install-project
COPY apps/api/alembic.ini ./
COPY apps/api/src ./src
COPY --from=widget /widget/dist ./widget
ENV WIDGET_DIST_DIR=/app/widget

ENV STORAGE_DIR=/data
RUN mkdir /data && chown nobody /data
ENV PATH="/app/.venv/bin:$PATH"
USER nobody
EXPOSE 8000
# Hosts that choose the port give it as PORT.
CMD ["sh", "-c", "exec fastapi run src/main.py --host 0.0.0.0 --port ${PORT:-8000}"]

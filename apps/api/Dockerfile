# The chat widget, from apps/widget (compose.yaml names it "widget-src").
FROM node:24-slim AS widget
WORKDIR /widget
COPY --from=widget-src package.json package-lock.json ./
RUN npm ci
COPY --from=widget-src build.mjs ./
COPY --from=widget-src src ./src
RUN npm run build

FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:0.13 /uv /bin/
WORKDIR /app
ENV UV_NO_DEV=1 UV_COMPILE_BYTECODE=1

# Dependencies first, so a code change does not reinstall them.
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-install-project
COPY alembic.ini ./
COPY src ./src
COPY --from=widget /widget/dist ./widget
ENV WIDGET_DIST_DIR=/app/widget

ENV STORAGE_DIR=/data
RUN mkdir /data && chown nobody /data
ENV PATH="/app/.venv/bin:$PATH"
USER nobody
EXPOSE 8000
CMD ["fastapi", "run", "src/main.py", "--host", "0.0.0.0", "--port", "8000"]

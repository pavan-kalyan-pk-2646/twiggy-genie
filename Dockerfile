# The whole product in one container: website, API and /mcp on one address. Used by render.yaml.
# For three separate containers on your own machine, use docker-compose.yml.
FROM node:22-alpine AS web
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ .
RUN npm run build

FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 WEB_DIR=/srv/web
WORKDIR /srv/backend
COPY backend/requirements.txt .
RUN pip install --no-cache-dir --timeout 90 --retries 10 -r requirements.txt
COPY backend/ .
COPY dataset/ /srv/dataset/
COPY --from=web /web/dist /srv/web
RUN useradd --system --no-create-home app
USER app
EXPOSE 8000
# Render says what its public address is, so nobody has to type it. Values set by hand win.
# First start: create the tables and import the official dataset. Later starts skip the import. One worker: rate limits live in the process.
CMD ["sh", "-c", "export PUBLIC_BASE_URL=${PUBLIC_BASE_URL:-${RENDER_EXTERNAL_URL:-http://localhost:8000}}; export CORS_ORIGINS=${CORS_ORIGINS:-$PUBLIC_BASE_URL}; export MCP_ALLOWED_HOSTS=${MCP_ALLOWED_HOSTS:-${RENDER_EXTERNAL_HOSTNAME:-localhost:*}}; alembic upgrade head && python -m scripts.import_dataset --if-empty && exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]

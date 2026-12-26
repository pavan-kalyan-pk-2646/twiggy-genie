FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /srv/backend
COPY backend/requirements.txt .
RUN pip install --no-cache-dir --timeout 90 --retries 10 -r requirements.txt
COPY backend/ .
COPY dataset/ /srv/dataset/
RUN useradd --system --no-create-home app
USER app
EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=4s --start-period=20s CMD python -c "import os,urllib.request as u; u.urlopen(f'http://127.0.0.1:{os.getenv(\"PORT\",\"8000\")}/health/ready', timeout=3)"
# First start: create the tables and import the official dataset. Later starts skip the import.
# One worker: the rate limiter and simulator live in the process. PORT is set by most hosts.
CMD ["sh", "-c", "alembic upgrade head && python -m scripts.import_dataset --if-empty && exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]

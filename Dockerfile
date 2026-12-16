# VeriGraph read-only API image (Step 6.21).
# The API serves the SQLite graph mounted read-only at /data and the
# evaluation reports at /app/reports; PostgreSQL/pgvector runs as the
# separate `db` service in docker-compose.yml (migration target).
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/src \
    VERIGRAPH_DATABASE=/data/verigraph.sqlite \
    VERIGRAPH_REPORTS=/app/reports \
    VERIGRAPH_DATA=/app/data

WORKDIR /app

# Dependencies first for layer caching; only what the API imports.
RUN pip install --no-cache-dir "fastapi>=0.115" "uvicorn>=0.30" "psycopg[binary]>=3.2"

COPY src/ /app/src/
COPY reports/ /app/reports/

# Run unprivileged; /data is expected to be a read-only mount.
RUN useradd --create-home --uid 10001 verigraph
USER verigraph

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=4)"

CMD ["uvicorn", "verigraph.api:app", "--host", "0.0.0.0", "--port", "8000"]

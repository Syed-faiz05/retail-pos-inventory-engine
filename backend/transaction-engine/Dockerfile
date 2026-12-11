FROM python:3.13-slim

WORKDIR /app/backend/transaction-engine

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

COPY backend/transaction-engine/pyproject.toml ./pyproject.toml
RUN pip install --no-cache-dir .

COPY backend/transaction-engine/app ./app
COPY backend/transaction-engine/alembic.ini ./alembic.ini
COPY database/migrations /app/database/migrations

EXPOSE 8000
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --workers ${WEB_CONCURRENCY:-4}"]

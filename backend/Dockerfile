FROM python:3.14-slim

WORKDIR /app
COPY backend/requirements.txt /app/backend/requirements.txt
RUN pip install --no-cache-dir -r /app/backend/requirements.txt
COPY pyproject.toml alembic.ini /app/
COPY alembic /app/alembic
COPY backend /app/backend

ENV DATABASE_URL=sqlite:///./data/cave.db
EXPOSE 8000

CMD ["uvicorn", "backend.app.main:app", "--host", "0.0.0.0", "--port", "8000"]

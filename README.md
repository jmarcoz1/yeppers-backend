# Endpoint Tracker Backend

## Run locally

```bash
cd backend
python -m venv .venv
source .venv/bin/activate
pip install -e .[dev]
cp .env.example .env
uvicorn app.main:app --reload
```

## Migrations

```bash
cd backend
alembic upgrade head
```

## Test

```bash
cd backend
pytest
```

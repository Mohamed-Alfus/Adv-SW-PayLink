# PayLink (Phase 1 foundation)

Stack: FastAPI + PostgreSQL + Alembic + pytest + ruff.

Run: `docker compose up --build` then open http://localhost:8000/health and http://localhost:8000/docs

Test: `pip install -r requirements-dev.txt && ruff check . && pytest`

.PHONY: setup-backend setup-frontend dev-backend dev-frontend test lint typecheck migrate docker-up docker-down

setup-backend:
	cd backend && uv sync --all-extras

setup-frontend:
	cd frontend && npm install

dev-backend:
	cd backend && uv run uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

dev-frontend:
	cd frontend && npm run dev

test:
	cd backend && uv run pytest -v

lint:
	cd backend && uv run ruff check app tests

migrate:
	cd backend && uv run alembic upgrade head

docker-up:
	docker compose up --build -d

docker-down:
	docker compose down

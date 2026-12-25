.PHONY: install dev migrate seed test lint format compose-up compose-down

install:
	python3 -m pip install -e ".[dev,postgres]"

dev:
	uvicorn app.main:app --reload --port 8000

migrate:
	alembic upgrade head

seed:
	python3 -m scripts.seed

test:
	pytest

lint:
	ruff check .
	ruff format --check .

format:
	ruff check --fix .
	ruff format .

compose-up:
	docker compose up --build

compose-down:
	docker compose down -v

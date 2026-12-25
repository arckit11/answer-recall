.PHONY: setup preflight verify speed web types e2e

setup:
	uv sync

preflight:
	uv run python scripts/preflight.py

verify:
	uv run ruff check .
	uv run ruff format --check .
	uv run mypy
	uv run pytest -q

web:
	cd web && npm ci && npm run build

types:
	uv run python -c "import json; from recall.api.main import create_app; print(json.dumps(create_app().openapi(), indent=2))" > web/openapi.json
	cd web/typegen && npm ci && npm run generate

e2e: web
	cd web && npx playwright test

speed:
	uv run python -m recall.jobs.speed run

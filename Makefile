.PHONY: setup preflight verify speed

setup:
	uv sync

preflight:
	uv run python scripts/preflight.py

verify:
	uv run ruff check .
	uv run ruff format --check .
	uv run mypy
	uv run pytest -q

speed:
	uv run python -m recall.jobs.speed run

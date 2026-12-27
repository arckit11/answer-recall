.PHONY: setup preflight verify speed web types e2e demo check-claims claims export-demo report

setup:
	uv sync

preflight:
	uv run python scripts/preflight.py

# Everything ci.yml runs.
verify:
	uv run ruff check .
	uv run ruff format --check .
	uv run mypy
	uv run pytest -q
	uv run recall eval selftest --fake
	uv run python scripts/check_evidence.py
	uv run python scripts/check_claims.py
	uv run python scripts/check_search.py
	cd web && npm ci --no-audit --no-fund && npm run build && npm run build:demo && npx playwright test

web:
	cd web && npm ci && npm run build

# Needs Node only: the demo's data is committed in web/demo/.
demo:
	cd web && npm ci && npm run build:demo && npm run preview:demo

e2e: web
	cd web && npx playwright test

types:
	uv run python -c "import json; from recall.api.main import create_app; print(json.dumps(create_app().openapi(), indent=2))" > web/openapi.json
	cd web/typegen && npm ci && npm run generate

check-claims:
	uv run python scripts/check_claims.py

# Fill the README's claim markers from reports/.
claims:
	uv run python scripts/check_claims.py --write

export-demo:
	uv run python scripts/export_demo.py

speed:
	uv run python -m recall.jobs.speed run

# Records docs/demo/answer-recall-demo.mp4 from the running app. Needs ffmpeg, data/recall.db and, for
# the live question, Ollama.
video: web
	node web/scripts/record-demo.mjs

# Writes docs/Answer-Recall-Report.pdf from reports/.
report:
	cd web && node scripts/make-report.mjs

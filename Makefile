.PHONY: install ingest run test test-all lint format typecheck

install:
	pip install -e ".[dev]"
	pre-commit install

ingest:
	python -m studymind.rag.ingestion

run:
	chainlit run -w src/studymind/frontend/app.py

test:
	pytest tests/unit -v

test-all:
	pytest tests/ -v --tb=short

lint:
	ruff check src/ tests/

format:
	ruff format src/ tests/

typecheck:
	mypy src/

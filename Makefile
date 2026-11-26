# Urban Air Quality Assistant Makefile
.PHONY: help lint format test run check clean

help:
	@echo "Available commands:"
	@echo "  make lint    - Run ruff linter, formatting checks, and mypy type checks"
	@echo "  make format  - Auto-format code with ruff"
	@echo "  make test    - Run pytest test suite with code coverage"
	@echo "  make run     - Start development server with uvicorn"
	@echo "  make check   - Run all linting and test verifications"

lint:
	ruff check .
	ruff format --check .
	mypy app tests

format:
	ruff check --fix .
	ruff format .

test:
	pytest --cov=app --cov-report=term-missing

run:
	uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload

check: lint test

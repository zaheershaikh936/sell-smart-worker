BIN := .venv/bin
PYTHON ?= python3.13

.PHONY: install dev start test lint format check

install:
	$(PYTHON) -m venv .venv
	$(BIN)/pip install -r requirements-dev.txt
	$(BIN)/playwright install chromium

dev:
	$(BIN)/fastapi dev app/main.py --port 5000

start:
	$(BIN)/fastapi run app/main.py --port 5000

test:
	$(BIN)/pytest

lint:
	$(BIN)/ruff check .
	$(BIN)/ruff format --check .
	$(BIN)/mypy app tests

format:
	$(BIN)/ruff check --fix .
	$(BIN)/ruff format .

check: lint test

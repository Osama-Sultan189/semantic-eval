PYTHON ?= python3
BACKEND_DIR := backend
FRONTEND_DIR := frontend
VENV := $(BACKEND_DIR)/.venv

ifeq ($(OS),Windows_NT)
    VENV_BIN := $(VENV)/Scripts
else
    VENV_BIN := $(VENV)/bin
endif

.PHONY: install db-init db-reset lint test api web spike demo

install:
	$(PYTHON) -m venv $(VENV)
	$(VENV_BIN)/pip install --upgrade pip
	$(VENV_BIN)/pip install -e "$(BACKEND_DIR)[dev]"
	cd $(FRONTEND_DIR) && npm install

db-init:
	$(VENV_BIN)/python $(BACKEND_DIR)/scripts/init_db.py

db-reset:
	$(VENV_BIN)/python $(BACKEND_DIR)/scripts/init_db.py --reset

lint:
	$(VENV_BIN)/ruff check $(BACKEND_DIR)
	$(VENV_BIN)/ruff format --check $(BACKEND_DIR)
	cd $(FRONTEND_DIR) && npm run lint

test:
	cd $(BACKEND_DIR) && ../$(VENV_BIN)/python -m pytest

api:
	$(VENV_BIN)/uvicorn --app-dir $(BACKEND_DIR) app.main:app --reload --port 8000

web:
	cd $(FRONTEND_DIR) && npm run dev

spike:
	$(VENV_BIN)/python $(BACKEND_DIR)/scripts/spike_recall_decay.py

demo:
	$(VENV_BIN)/python $(BACKEND_DIR)/scripts/demo_run.py

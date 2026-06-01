PY  := backend/.venv/bin/python
PIP := backend/.venv/bin/pip

.DEFAULT_GOAL := help
.PHONY: help install db-init db-seed db-reset gmail-auth dev backend frontend

help:  ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | \
		awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-12s\033[0m %s\n", $$1, $$2}'

install:  ## Create venv + install backend and frontend deps
	python3 -m venv backend/.venv
	$(PIP) install --upgrade pip
	$(PIP) install -r backend/requirements.txt
	cd frontend && npm install

db-init:  ## Create the SQLite database and tables (WAL mode)
	$(PY) -m backend.app.seed --init

db-seed:  ## Load seed data from data/seed/*.json
	$(PY) -m backend.app.seed --seed

db-reset:  ## Drop and recreate the database, then reseed
	rm -f data/careeros.sqlite data/careeros.sqlite-wal data/careeros.sqlite-shm
	$(PY) -m backend.app.seed --init
	$(PY) -m backend.app.seed --seed

gmail-auth:  ## Authorize Gmail (opens a browser; one-time per ~7 days)
	$(PY) -m backend.app.services.gmail authorize

dev:  ## Run Flask + Next.js together (Ctrl-C stops both)
	@echo "Career OS  →  http://localhost:3000  (api: http://localhost:5001)"
	@trap 'kill 0' EXIT INT TERM; \
	$(PY) backend/wsgi.py & \
	( cd frontend && npm run dev -- -p 3000 ) & \
	wait

backend:  ## Run only the Flask backend
	$(PY) backend/wsgi.py

frontend:  ## Run only the Next.js frontend
	cd frontend && npm run dev -- -p 3000

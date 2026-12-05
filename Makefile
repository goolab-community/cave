.PHONY: install migrate seed run down test lint format backup

COMPOSE := docker compose
API := $(COMPOSE) run --rm api
WEB := $(COMPOSE) run --rm --no-deps web

install:  ## Build the API and web images
	$(COMPOSE) build

migrate:  ## Apply database migrations to ./data/cave.db
	$(API) alembic upgrade head

seed:  ## Load development seed data (once; skipped if locations exist)
	$(API) python -m backend.seed

run:  ## Start the API (:8000) and web UI (:5173)
	$(COMPOSE) up --build

down:  ## Stop all services
	$(COMPOSE) down

test:  ## Run backend and frontend tests
	$(API) pytest
	$(WEB) npm test

lint:  ## Check lint, formatting, and types
	$(API) sh -c "ruff check . && ruff format --check ."
	$(WEB) npm run lint

format:  ## Apply formatting and safe lint fixes
	$(API) sh -c "ruff check --fix . && ruff format ."
	$(WEB) npm run format

backup:  ## Stop the API and copy the database to ./data/backups/
	$(COMPOSE) stop api
	mkdir -p data/backups
	cp data/cave.db data/backups/cave-$$(date +%Y%m%d-%H%M%S).db
	@echo "Backup written. Restart with: make run"

.DEFAULT_GOAL := help
.PHONY: help up down logs ps test lint fmt typecheck check migrate revision psql clean

help: ## Show available targets
	@grep -hE '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) \
		| awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-12s\033[0m %s\n", $$1, $$2}'

up: ## Build and start the whole system (api + database)
	docker compose up --build -d
	@echo "API:  http://localhost:$${API_PORT:-8000}"
	@echo "Docs: http://localhost:$${API_PORT:-8000}/docs"

down: ## Stop everything and drop the database volume
	docker compose down -v

logs: ## Follow the api logs
	docker compose logs -f api

ps: ## Show container status
	docker compose ps

test: ## Run the test suite in a container against the containerised database
	docker compose run --rm --build tests

lint: ## PEP8 / static checks
	uv run ruff check .
	uv run ruff format --check .

fmt: ## Auto-format and fix imports
	uv run ruff format .
	uv run ruff check --fix .

typecheck: ## Static type checking
	uv run mypy app

check: lint typecheck ## Everything a CI run does, except tests

migrate: ## Apply migrations inside the api container
	docker compose exec api alembic upgrade head

revision: ## Autogenerate a migration: make revision m="add something"
	docker compose exec api alembic revision --autogenerate -m "$(m)"

psql: ## Open a psql shell on the database container
	docker compose exec db psql -U $${POSTGRES_USER:-wallet} -d $${POSTGRES_DB:-wallet}

clean: ## Remove local caches
	rm -rf .pytest_cache .ruff_cache .mypy_cache htmlcov .coverage
	find . -name __pycache__ -type d -prune -exec rm -rf {} +

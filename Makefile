SHELL := /bin/sh
.DEFAULT_GOAL := help

COMPOSE ?= docker compose
UV ?= uv
PNPM ?= corepack pnpm

.PHONY: help bootstrap demo demo-stop demo-down demo-logs demo-status check check-full \
	backend-check frontend-check audit compose-check integration-check

help: ## Show available commands.
	@awk 'BEGIN {FS = ":.*## "; printf "Usage: make <target>\n\n"} /^[a-zA-Z0-9_-]+:.*## / {printf "  %-18s %s\n", $$1, $$2}' $(MAKEFILE_LIST)

bootstrap: ## Generate ignored local credentials and Ed25519 keys.
	@./scripts/bootstrap-demo.sh

demo: bootstrap ## Build and start the complete synthetic Northstar Systems demo.
	@$(COMPOSE) up --build --detach --wait postgres redis mailpit
	@./scripts/load-runtime-keys.sh
	@$(COMPOSE) run --rm migrate
	@$(COMPOSE) run --rm seed
	@$(COMPOSE) up --build --detach --wait backend frontend gateway
	@./scripts/show-demo-access.sh

demo-stop: ## Stop the demo while retaining its generated local state.
	@environment_file=.env; test -f "$$environment_file" || environment_file=.env.example; \
		$(COMPOSE) --env-file "$$environment_file" down --remove-orphans

demo-down: ## Stop the demo and remove its generated local state.
	@environment_file=.env; test -f "$$environment_file" || environment_file=.env.example; \
		$(COMPOSE) --env-file "$$environment_file" down --volumes --remove-orphans
	@./scripts/clean-demo.sh

demo-logs: ## Follow logs from the public gateway and API.
	@environment_file=.env; test -f "$$environment_file" || environment_file=.env.example; \
		$(COMPOSE) --env-file "$$environment_file" logs --follow gateway frontend backend

demo-status: ## Show container and health status.
	@environment_file=.env; test -f "$$environment_file" || environment_file=.env.example; \
		$(COMPOSE) --env-file "$$environment_file" ps

backend-check: ## Run backend formatting, typing, tests, and migration checks.
	@cd backend && $(UV) sync --frozen --all-groups
	@cd backend && $(UV) run ruff format --check .
	@cd backend && $(UV) run ruff check .
	@cd backend && $(UV) run mypy src
	@cd backend && $(UV) run pytest --cov=zentrapi --cov-report=term-missing
	@cd backend && test "$$($(UV) run alembic heads | grep -c '(head)')" -eq 1

frontend-check: ## Run frontend linting, typing, unit tests, and production build.
	@cd frontend && $(PNPM) install --frozen-lockfile
	@cd frontend && $(PNPM) format:check
	@cd frontend && $(PNPM) lint
	@cd frontend && $(PNPM) typecheck
	@cd frontend && $(PNPM) test:run
	@cd frontend && $(PNPM) build

audit: ## Check the public tree for secrets and private provenance.
	@./scripts/public-audit.sh

compose-check: bootstrap ## Render Compose and enforce local exposure policy.
	@./scripts/validate-compose.sh

check: backend-check frontend-check audit ## Run the fast development validation suite.

integration-check: bootstrap ## Validate migrations, seed data, and browser behavior.
	@./scripts/integration-check.sh

check-full: check compose-check integration-check ## Run the complete release gate.

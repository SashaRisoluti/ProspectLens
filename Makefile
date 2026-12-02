# Comandi principali. Richiede: Docker, uv (https://docs.astral.sh/uv/).
SCALE ?= demo
-include .env
export

DB_URL_LOCAL = postgresql+psycopg://$(POSTGRES_USER):$(POSTGRES_PASSWORD)@localhost:$(POSTGRES_HOST_PORT)
# database demo visto da dentro i container: i dati mock non finiscono mai in quello reale
DEMO_DB_DOCKER = postgresql+psycopg://$(POSTGRES_USER):$(POSTGRES_PASSWORD)@db:5432/$(POSTGRES_DB)

.PHONY: env up down seed test lint fmt openapi web-check e2e model-report migration coverage highlightly-check import-real real-status

env:
	@test -f .env || (cp .env.example .env && echo "creato .env da .env.example")

up: env
	docker compose up -d --build --wait

down:
	docker compose down

seed: up  ## make seed SCALE=tiny|demo|full
	docker compose exec -T -e DATABASE_URL=$(DEMO_DB_DOCKER) api prospectlens seed --scale $(SCALE)

test: env
	docker compose up -d --wait db
	cd backend && TEST_DATABASE_URL=$(DB_URL_LOCAL)/$(POSTGRES_DB)_test uv run pytest

lint:
	cd backend && uv run ruff check . ../scripts && uv run ruff format --check . ../scripts && uv run mypy prospectlens

openapi:  ## rigenera backend/openapi.json (contratto API, controllato in CI)
	cd backend && DATABASE_URL=unused uv run prospectlens openapi > openapi.json

web-check:  ## frontend: tipi da openapi.json, lint, typecheck, unit test
	cd web && npm run gen:api && npm run lint && npm run typecheck && npm test

E2E_PASSWORD ?= e2e-password-locale
e2e: up  ## test end-to-end su dati mock (prima: make seed); crea l'utente e2e@example.com
	API_DB= docker compose up -d --wait api  # i test girano sempre sul database demo
	-docker compose exec -T -e PROSPECTLENS_PASSWORD=$(E2E_PASSWORD) api prospectlens create-user --org "Club E2E" --email e2e@example.com --name "Utente E2E"
	cd web && npm run build && E2E_PASSWORD=$(E2E_PASSWORD) npx playwright test; status=$$?; \
		cd .. && docker compose up -d --wait api; exit $$status  # API di nuovo su API_DB

model-report: env  ## backtest sui dati reali, scrive docs/model-report.md (solo valori aggregati)
	cd backend && DATABASE_URL=$(DB_URL_LOCAL)/$(POSTGRES_DB)_real uv run prospectlens backtest --out ../docs/model-report.md

fmt:
	cd backend && uv run ruff check --fix . ../scripts && uv run ruff format . ../scripts

migration: env  ## make migration MSG="descrizione"
	docker compose up -d --wait db
	cd backend && DATABASE_URL=$(DB_URL_LOCAL)/$(POSTGRES_DB) uv run alembic upgrade head
	cd backend && DATABASE_URL=$(DB_URL_LOCAL)/$(POSTGRES_DB) uv run alembic revision --autogenerate -m "$(MSG)"

coverage: env  ## verifica la copertura di API-Football (consuma richieste del piano)
	uv run --project backend python scripts/coverage_check.py $(ARGS)

highlightly-check: env  ## passo 0 Highlightly: verifica a campione, scrive docs/highlightly-coverage.md (ARGS="--discover")
	uv run --project backend python scripts/highlightly_check.py $(ARGS)

import-real: env  ## esegue ora il piano di import dei dati reali e il calcolo (consuma richieste)
	docker compose up -d --wait db
	cd backend && DATABASE_URL=$(DB_URL_LOCAL)/$(POSTGRES_DB)_real uv run alembic upgrade head
	cd backend && DATABASE_URL=$(DB_URL_LOCAL)/$(POSTGRES_DB)_real uv run prospectlens import-plan $(ARGS)

real-status:  ## avanzamento dell'import dei dati reali
	@docker compose exec -T db psql -U $(POSTGRES_USER) -d $(POSTGRES_DB)_real -c "\
	SELECT c.name, c.group_code AS girone, s.label AS stagione, count(DISTINCT m.id) AS partite, \
	       count(DISTINCT st.player_id) AS giocatori_con_minuti \
	FROM competition c JOIN season s ON true \
	JOIN match m ON m.competition_id = c.id AND m.season_id = s.id \
	LEFT JOIN player_season_stats st ON st.competition_id = c.id AND st.season_id = s.id \
	GROUP BY 1, 2, 3 ORDER BY 3 DESC, 1, 2;"
	@docker compose logs worker 2>&1 | grep -E "importato|interrotto|richieste reali|prossimo giro" | tail -4

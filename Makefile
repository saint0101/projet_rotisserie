# Tasty Roasty · commandes du projet. `make help` liste les cibles.
.DEFAULT_GOAL := help
COMPOSE := docker compose
MANAGE  := uv run src/manage.py
.PHONY: help install up down logs ps build migrate makemigrations shell superuser \
        test cov lint fmt typecheck ci css css-watch charte deps-up check-deploy \
        maquette maquette-build maquette-tokens

help: ## Liste des commandes
	@grep -hE '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN{FS=":.*?## "}{printf "  \033[1m%-16s\033[0m %s\n", $$1, $$2}'

# ---------------------------------------------------------------- Installation
install: ## Dépendances Python (uv) + front + hooks pre-commit
	uv sync
	cd frontend && npm ci && npm run vendor
	uv run pre-commit install

# --------------------------------------------------------------- Docker (dev)
up: css ## Démarre la stack dev (web, worker, beat, db, redis, mailpit)
	$(COMPOSE) up -d --build
	@echo "→ http://localhost:8000   ·   Mailpit http://localhost:8025"

down: ## Arrête la stack dev
	$(COMPOSE) down

logs: ## Suit les logs
	$(COMPOSE) logs -f --tail=100

ps: ## État des conteneurs
	$(COMPOSE) ps

deps-up: ## Démarre seulement PostgreSQL et Redis (pour les tests en local)
	$(COMPOSE) up -d --wait db redis

build: ## Construit l'image runtime (prod/test)
	docker build -f docker/Dockerfile --target runtime -t rotisserie:local .

# -------------------------------------------------------------------- Django
migrate: ## Applique les migrations
	$(COMPOSE) exec web python src/manage.py migrate

makemigrations: ## Crée les migrations
	$(COMPOSE) exec web python src/manage.py makemigrations

shell: ## Shell Django
	$(COMPOSE) exec web python src/manage.py shell

superuser: ## Crée un super-utilisateur
	$(COMPOSE) exec web python src/manage.py createsuperuser

# ------------------------------------------------------------------- Front
css: ## Compile le CSS (Bootstrap + charte, Sass) → src/static/dist/app.css
	cd frontend && npm run -s build

css-watch: ## Recompile le CSS à chaque modification
	cd frontend && npm run watch

charte: ## Recopie la charte de la maquette (tokens, polices, logos)
	./frontend/sync-charte.sh && $(MAKE) css

# ---------------------------------------------------------------- Qualité
test: deps-up ## Tests (pytest) avec PostgreSQL et Redis du compose
	uv run pytest

cov: deps-up ## Tests + couverture
	uv run pytest --cov --cov-report=term-missing

lint: ## ruff (lint + format) + mypy
	uv run ruff check .
	uv run ruff format --check .
	uv run mypy src

fmt: ## Formate et corrige automatiquement
	uv run ruff format .
	uv run ruff check --fix .

check-deploy: ## Contrôles Django de déploiement (settings prod)
	DJANGO_SETTINGS_MODULE=config.settings.prod DJANGO_SECRET_KEY=$$(python3 -c "import secrets;print(secrets.token_urlsafe(50))") \
	DATABASE_URL=sqlite://:memory: DJANGO_ALLOWED_HOSTS=example.com \
	uv run src/manage.py check --deploy --fail-level WARNING

ci: lint deps-up ## Reproduit la CI en local
	$(MANAGE) makemigrations --check --dry-run --settings=config.settings.test
	$(MAKE) check-deploy
	uv run pytest --cov --cov-report=term

# --------------------------------------------------------- Maquette (T-01)
maquette-tokens: ## Régénère tokens.css + vérifie les contrastes AA
	cd maquette && python3 tools/build_tokens.py && python3 tools/build_icons.py

maquette-build: maquette-tokens ## Compile Tailwind → maquette/dist/app.css
	cd maquette && npm run build

maquette: maquette-build ## Lance la maquette sur http://localhost:8000
	cd maquette && python3 -m http.server 8000

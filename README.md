# Tasty Roasty · Application de gestion de La Rôtisserie

Back-office unique de La Rôtisserie (Abidjan) : saisie des commandes multicanal (téléphone, WhatsApp, Yango Food, Glovo, comptoir), écran cuisine en temps réel, livraison, paiements, justificatifs et tableau de bord.
Ce dépôt contient le **lot 1 (MVP)**, dont la mise en production est prévue le 21/12/2026.

| | |
|---|---|
| Back-end | Python 3.12 · Django 5.2 LTS (MVT) · Django REST Framework · Channels (WebSocket) · Celery |
| Front | Templates Django · **Bootstrap 5.3** aux couleurs de la charte · HTMX (sans JS métier) |
| Données | PostgreSQL 16 · Redis 7 |
| Livraison | Docker · GitHub Actions · GHCR · VPS + Nginx + Cloudflare |

## Démarrage rapide

Prérequis : Docker Desktop, [uv](https://docs.astral.sh/uv/) et Node 20 ou plus.

```bash
cp .env.example .env      # facultatif en dev : des valeurs par défaut existent
make install              # dépendances Python + front + hooks pre-commit
make up                   # web, worker, beat, PostgreSQL, Redis, Mailpit
```

- Application : http://localhost:8000
- Santé : http://localhost:8000/health/
- API (Swagger, dev et test seulement) : http://localhost:8000/api/docs/
- E-mails de dev (Mailpit) : http://localhost:8025

`make help` liste toutes les commandes : `make test`, `make lint`, `make fmt`, `make ci`, `make migrate`, `make shell`, `make css`…

## Organisation (Django MVT)

```
src/config/            settings (base, dev, test, prod), urls, asgi, celery
src/apps/<app>/        models.py (Modèle) · views.py (Contrôleur) · services.py et selectors.py (règles métier)
                       api/ (DRF) · permissions.py · admin.py · tests/
src/templates/         Vues HTML (une zone par rôle : operateur, cuisine, livreur, gerant)
src/static/            CSS compilé, polices, logos, htmx et bootstrap en local (aucun CDN)
frontend/              sources Sass : Bootstrap + charte générée depuis la maquette
maquette/              prototype statique validé (T-01), référence visuelle uniquement
docs/                  cahier des charges, offre, QUESTIONS.md, architecture, exploitation
```

La charte (couleurs, canaux, statuts, polices) a une seule source : `maquette/data/charte.json`. Après une modification de cette charte, lancez `make charte` pour régénérer `frontend/scss/_charte.scss` et le CSS.

## Qualité

- `make lint` : ruff (lint et format) et mypy.
- `make test` : pytest sur un vrai PostgreSQL (lancé automatiquement par compose).
- `make ci` : reproduit la CI, avec en plus `makemigrations --check` et `check --deploy`.
- Commits au format Conventional Commits, avec l'ID de tâche : `feat(orders): T-18 calcul du total`.

Le contexte complet du projet et les règles métier se trouvent dans [`CLAUDE.md`](CLAUDE.md). Les questions ouvertes sont dans [`docs/QUESTIONS.md`](docs/QUESTIONS.md).

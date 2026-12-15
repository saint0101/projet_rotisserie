# Tasty Roasty · Application de gestion de La Rôtisserie

Back-office unique de La Rôtisserie (Abidjan) : saisie des commandes multicanal (téléphone, WhatsApp, Yango Food, Glovo, comptoir), écran cuisine en temps réel, livraison, paiements, justificatifs et tableau de bord.
Ce dépôt contient le **lot 1 (MVP)**, dont la mise en production est prévue le 21/12/2026.

| | |
|---|---|
| Framework | **Django 5.2 LTS** (Modèles · Vues · Templates) · Python 3.12 |
| API REST | **Django REST Framework** (serializers + api_views) · documentation Swagger |
| Front | Templates Django · **Bootstrap 5.3** aux couleurs de la charte · HTMX |
| Temps réel et tâches | Django Channels (WebSocket) · Celery |
| Données | PostgreSQL 16 · Redis 7 |
| Conteneurs et livraison | **Docker** · docker compose · GitHub Actions |

## Démarrage rapide

Prérequis : Docker Desktop et [uv](https://docs.astral.sh/uv/). Node.js n'est pas nécessaire.

```bash
# .env (facultatif en dev) : non versionné, modèle .env.example à demander au responsable du projet
make up                   # web, worker, beat, PostgreSQL, Redis, Mailpit (Docker)
```

| URL | Rôle |
|---|---|
| http://localhost:8000 | Application |
| http://localhost:8000/admin/ | Administration Django |
| http://localhost:8000/api/v1/ | API REST |
| http://localhost:8000/api/docs/ | Documentation de l'API (Swagger, dev et test seulement) |
| http://localhost:8000/health/ | Sonde de santé (base de données et Redis) |
| http://localhost:8025 | E-mails de dev (Mailpit) |

`make help` liste toutes les commandes.

## Architecture du code (structure Django standard)

```
projet_rotisserie/
├── manage.py                 commande Django : uv run manage.py <commande>
├── config/                   le projet Django
│   ├── settings/             base.py (commun) · dev.py · test.py · prod.py
│   ├── urls.py               routes HTML : inclut le urls.py de chaque app
│   ├── api_urls.py           routes de l'API REST /api/v1/ : inclut le api_urls.py de chaque app
│   ├── asgi.py · wsgi.py     serveurs (ASGI : HTTP + WebSocket)
│   └── celery.py             tâches de fond
├── apps/                     les applications Django (une par domaine métier)
│   └── orders/               exemple : les commandes
│       ├── models.py         MODÈLES : tables de la base (ORM Django)
│       ├── views.py          VUES : écrans HTML (reçoivent la requête, rendent un template)
│       ├── urls.py           routes des écrans HTML de l'app
│       ├── forms.py          formulaires Django (validation des saisies)
│       ├── templates/orders/ TEMPLATES : pages HTML (Bootstrap)
│       ├── serializers.py    API REST : conversion modèle ⇄ JSON (DRF)
│       ├── api_views.py      API REST : vues DRF (APIView / ViewSet)
│       ├── api_urls.py       API REST : routes de l'app (router DRF)
│       ├── services.py       règles métier (calcul du total, statuts…) partagées entre vues HTML et API
│       ├── admin.py          administration Django
│       ├── migrations/       évolutions du schéma de la base
│       └── tests/            tests automatisés (pytest)
├── templates/                templates communs : base.html (mise en page, CSS, JS)
├── static/                   fichiers statiques
│   ├── css/                  bootstrap.min.css + theme.css (charte Tasty Roasty)
│   ├── js/                   bootstrap.bundle.min.js + htmx.min.js (bibliothèques, pas de code métier)
│   └── fonts/ img/ icons/ sounds/
├── docker/                   Dockerfile (image unique web/worker/beat) · entrypoint.sh · nginx/
├── compose.yaml              environnement de dev (Docker)
├── scripts/                  build_theme.py : génère static/css/theme.css depuis la charte
├── tests/                    tests transverses (API, parcours complets)
├── docs/                     cahier des charges, offre, QUESTIONS.md
└── maquette/                 prototype statique validé (T-01) : référence visuelle uniquement,
                              non utilisé par l'application
```

**Fonctionnement d'une requête** : `config/urls.py` → `apps/<app>/urls.py` → `views.py` (qui lit et écrit via `models.py` et `services.py`) → `templates/<app>/*.html` → page HTML rendue par le serveur.
Pour l'API : `/api/v1/<app>/` → `api_urls.py` → `api_views.py` → `serializers.py` → JSON.

Les 14 apps : `core` (socle, santé), `accounts` (utilisateurs, rôles, PIN), `settings_app` (paramètres métier), `audit` (journal), `catalog` (produits), `customers` (clients), `orders` (commandes), `kitchen` (cuisine), `delivery` (livraison), `payments` (paiements), `receipts` (justificatifs), `dashboard` (KPI), `exports` (CSV/Excel), `continuity` (mode papier).

## Design

Bootstrap 5.3 est utilisé tel quel (`static/css/bootstrap.min.css`). Le fichier `static/css/theme.css` le personnalise aux couleurs de la charte de la maquette validée : brun du logo, bouton orange `btn-cta`, polices Baloo 2 et Atkinson, gros boutons tactiles de 48 px minimum, badges `badge-ch-<canal>` et `badge-st-<statut>`, thème sombre de la cuisine via `data-bs-theme="dark"`.
Ce fichier est généré depuis `maquette/data/charte.json` par `make theme`.

## Qualité

- `make lint` : ruff (lint et format) et mypy.
- `make test` : pytest sur un vrai PostgreSQL (lancé automatiquement par Docker).
- `make ci` : reproduit la CI, avec en plus `makemigrations --check` et `check --deploy`.
- Commits au format Conventional Commits, avec l'ID de tâche : `feat(orders): T-18 calcul du total`.

Le contexte complet du projet et les règles métier se trouvent dans [`CLAUDE.md`](CLAUDE.md). Les questions ouvertes sont dans [`docs/QUESTIONS.md`](docs/QUESTIONS.md). Mise en production : [`docs/DEPLOIEMENT.md`](docs/DEPLOIEMENT.md) ; sauvegardes : [`docs/SAUVEGARDES.md`](docs/SAUVEGARDES.md).

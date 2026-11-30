# CLAUDE.md · Application Rôtisserie (Tasty Roasty) · Lot 1 MVP

## Contexte
- Client : La Rôtisserie SARL, Abidjan (marque à l'écran : **Tasty Roasty · Saveurs du monde**).
- Back-office interne unique : saisie multicanal → cuisine → livraison → reçu → tableau de bord.
- Lot 1 (MVP) uniquement, **périmètre gelé** : pas de paiement agrégateur, de stock, de SMS ni de FNE par API (lot 2), pas d'app client, de chatbot ni d'API Yango/Glovo (lot 3).
- Calendrier : démo client **11/12/2026**, mise en production **lundi 21/12/2026**.
- Sources de vérité : `docs/cdc_v0.1.docx` (texte : `docs/cdc_v0.1.txt`) pour les EF/RG/ENF/KPI, et `docs/offre_lot1.pdf` pour les tâches T-xx du lot 1. Prompt de travail : `PROMPT_CLAUDE_CODE_LOT1_ROTISSERIE.md`.
- Maquette validée (référence visuelle uniquement, à ne pas modifier) : `maquette/`. C'est un prototype statique en HTML, JS et JSON. **Aucun de ses JS ou JSON n'est utilisé par l'application.** Charte : `maquette/data/charte.json` → `make charte` → `frontend/scss/_charte.scss`. Polices : Baloo 2 et Atkinson Hyperlegible Next.

## Décisions
- 2026-11-30 · **Front en Bootstrap 5 et non en Tailwind** (décision du client) : templates Django (MVT) + Bootstrap 5.3 compilé en Sass avec les variables de la charte + HTMX pour les mises à jour partielles et le temps réel. **Pas d'Alpine ni de SPA.** Le JS se limite aux bibliothèques servies en local (bootstrap.bundle, htmx) et à de petits scripts par écran si besoin (son « Prête », brouillon hors ligne T-24).
- Classes propres à l'application : `.btn-cta` (orange, action principale), `.btn-xl` (88 px en cuisine), `.badge-ch-<canal>`, `.badge-st-<statut>` (+ `-soft`), `.icon` (sprite Lucide `static/icons/sprite.svg`), thème cuisine sombre via `data-bs-theme="dark"`.
- `accounts.User` (AbstractUser) existe dès la phase 0 pour que AUTH_USER_MODEL soit en place avant la première migration.
- Versions de l'outillage : mypy 1.19.1 et djangorestframework-stubs 3.16.9 (contraintes de compatibilité de django-stubs 5.2.9).
- Ambiguïtés : `docs/QUESTIONS.md` (Q-xx). Dans le code, `# HYPOTHESE Q-xx`.

## Stack (versions retenues, voir pyproject.toml)
Python 3.12 · Django 5.2.19 LTS · DRF 3.18 · Channels 4.3 + channels-redis · Celery 5.7 + django-celery-beat · PostgreSQL 16 · Redis 7 · **Bootstrap 5.3.9 (Sass, aux couleurs de la charte) + HTMX 2.0.11** · WeasyPrint · openpyxl · django-otp · django-axes · drf-spectacular · django-environ · uv · ruff · mypy + django-stubs · pytest + pytest-django + factory_boy · Docker · GitHub Actions + GHCR · VPS Hostinger + Nginx + Cloudflare.

## Arborescence
```
src/config/settings/{base,dev,test,prod}.py   urls.py asgi.py wsgi.py celery.py
src/apps/<app>/  models · services · selectors · api/ · views · permissions · admin · tests/
src/templates/   Vues HTML (Bootstrap) : base.html, une zone par rôle : operateur/ cuisine/ livreur/ gerant/ public/
src/static/      dist/app.css (compilé, ignoré par git), fonts, img, icons, js/vendor (bootstrap, htmx)
frontend/        scss/ (app.scss, _components.scss, _charte.scss généré), scripts/, package.json
docker/  compose.yaml  compose.prod.yaml  scripts/  .github/workflows/
docs/    QUESTIONS · ARCHITECTURE · DEPLOIEMENT · EXPLOITATION · guides/
maquette/  maquette HTML statique validée (hors application)
```
Apps : core, accounts, settings_app, audit, catalog, customers, orders, kitchen, delivery, payments, receipts, dashboard, exports, continuity.

## Conventions
- Code et noms techniques en anglais ; libellés UI, messages et docs en français. `LANGUAGE_CODE="fr"`, `TIME_ZONE="Africa/Abidjan"`, `USE_TZ=True`.
- Montants en FCFA, **entiers** (jamais de float). Affichage « 12 500 F CFA ». Téléphones ivoiriens à 10 chiffres.
- La logique métier va dans `services.py` (écritures) et `selectors.py` (lectures). Vues, serializers et signaux restent fins, sans logique métier.
- `BigAutoField` ; `TimeStampedModel` (created_at, updated_at) sur tous les modèles.
- Toute diffusion temps réel se fait dans `transaction.on_commit`.
- Commits : Conventional Commits avec l'ID de tâche (`feat(orders): T-18 calcul du total`). Branches `feat/T-xx-...`.

## Commandes
```
make install              # uv sync + npm ci + vendor JS + pre-commit
make up / down / logs     # stack dev docker compose (web, worker, beat, db, redis, mailpit)
make css / css-watch      # compile le Sass → src/static/dist/app.css
make charte               # régénère la charte depuis la maquette + CSS
make build                # image runtime (prod/test)
make migrate / shell / superuser
make test                 # pytest + couverture
make lint                 # ruff check + ruff format --check + mypy
make fmt                  # ruff format + ruff check --fix
make ci                   # lint + test + makemigrations --check
make maquette             # maquette statique sur :8000 (inchangé)
```

## Règles métier critiques (testées)
- Rôles : GERANT, OPERATEUR, CUISINE, LIVREUR ; matrice centralisée dans `accounts/permissions.py`, appliquée aux vues HTMX et à l'API.
- Canaux : TELEPHONE, WHATSAPP, YANGO_FOOD, GLOVO, COMPTOIR, en données paramétrables (RG-01). Prix par canal (RG-04, EF-15).
- Total = articles + frais de zone − remise ; livraison offerte au-delà d'un seuil (RG-03). Remise : motif obligatoire et validation du gérant (RG-14, Q-24).
- Unicité en base de (canal, référence plateforme) et de la référence de transaction mobile money (RG-15).
- Statuts (CDC §5) : BROUILLON → VALIDEE → EN_PREPARATION → PRETE → EN_LIVRAISON → LIVREE, plus ECHEC et ANNULEE. Une table de transitions explicite dans `orders/services/transitions.py`. Horodatages jamais modifiables.
- Annulation : motif obligatoire ; après EN_PREPARATION, réservée au gérant (RG-08).
- Paiement : pas de LIVREE sans encaissement ou motif ; plafond d'espèces par commande et par livreur (RG-07).
- Justificatifs numérotés sans trou, par année, avec un compteur verrouillé par `select_for_update` (RG-09). Numéro court du jour pour la cuisine.
- Audit append-only : rien côté ORM, plus un trigger PostgreSQL.
- KPI calculés sur `t_validation`, au fuseau d'Abidjan ; les commandes ressaisies comptent avec leur heure déclarée.

## Plan des phases (état)
| Phase | Contenu | Cible | État |
|---|---|---|---|
| 0 Socle | T-02 | 24/11 | ✅ livrée le 30/11 (en attente de validation) |
| 1 Modèle de données | T-03 | 26/11 | — |
| 2 Accès et administration | T-04 à T-08 | 28/11 | — |
| 3 Catalogue et clients | T-09 à T-11, T-13 à T-15 | 02/12 | — |
| 4 Commande et cuisine | T-16 à T-24, T-26 à T-31 | 08/12 | — |
| 5 Livraison, paiement, reçus | T-32 à T-39, T-43 à T-45 | 10/12 | — |
| 6 Pilotage et continuité | T-48, T-49, T-60, T-61 | 14/12 | — |
| 7 Durcissement et MEP | T-66, T-67, T-70, T-72 | 18/12 | — |

Méthode : une phase à la fois. En fin de phase : tests verts, `make lint` propre, ce fichier mis à jour, puis arrêt pour validation.

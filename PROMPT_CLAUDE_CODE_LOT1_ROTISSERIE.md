# Prompt Claude Code – Application Rôtisserie · Lot 1 (MVP)

> **Mode d'emploi**
> 1. Crée un dossier vide `rotisserie/`, fais `git init`, puis copie dedans :
>    - `docs/cdc_v0.1.pdf` (cahier des charges fonctionnel du 4 novembre 2026, qui contient les EF-xx, RG-xx, ENF-xx et KPI-xx)
>    - `docs/offre_lot1.pdf` (ce chiffrage)
> 2. Lance `claude` dans ce dossier et colle **tout le bloc ci-dessous** (entre les deux lignes `====`).
> 3. Claude Code va créer un `CLAUDE.md` (mémoire permanente du projet), puis exécuter la **phase 0 uniquement** et s'arrêter.
> 4. Pour la suite, tape simplement : `Passe à la phase 1` (puis 2, 3…). Valide et teste chaque phase avant de passer à la suivante.

====

Tu es mon binôme technique senior (architecte Django et DevOps). Nous développons **l'application de gestion de La Rôtisserie (Abidjan)**, lot 1 (MVP), en **1 mois** : développement du 23/11 au 18/12/2026, **démo client le 11/12/2026**, **mise en production le lundi 21/12/2026**. Le périmètre est gelé : n'ajoute aucune fonctionnalité hors lot 1 (pas de paiement agrégateur, pas de stock, pas de SMS, pas de FNE par API : ce sont des fonctionnalités du lot 2).

## 0. Avant tout

1. Lis `docs/cdc_v0.1.pdf` et `docs/offre_lot1.pdf`. Les identifiants EF-xx / RG-xx / ENF-xx / KPI-xx cités plus bas renvoient au cahier des charges : c'est la source de vérité pour les règles métier. Si une règle est ambiguë ou absente, **note-la dans `docs/QUESTIONS.md`** (format Q-xx), choisis l'hypothèse la plus simple, marque-la `# HYPOTHESE Q-xx` dans le code, et continue.
2. Crée un `CLAUDE.md` à la racine qui résume : contexte, stack, arborescence, conventions, commandes utiles, règles métier critiques et plan des phases. Tu le mettras à jour à la fin de chaque phase.

## 1. Stack imposée

| Couche | Choix |
|---|---|
| Langage | Python 3.12 |
| Framework | Django 5.x + Django REST Framework (API-first : toute la logique passe par des services exposés en API, réutilisables au lot 3 par l'app mobile et le site) |
| Temps réel | Django Channels + channels-redis (WebSocket), serveur ASGI (uvicorn/daphne) |
| Tâches de fond | Celery + Redis (génération PDF, sauvegardes, tâches planifiées via celery-beat) |
| Base de données | PostgreSQL 16 |
| Front lot 1 | Templates Django + **HTMX** + Alpine.js + Tailwind (build via `django-tailwind` ou CLI standalone). PWA légère avec manifest et service worker pour le mode réseau faible. Pas de SPA au lot 1 (délai). |
| Auth | Sessions Django pour le back-office ; connexion par PIN pour les rôles terrain ; `django-otp` (TOTP) pour la 2FA du gérant ; `django-axes` pour le verrouillage après 5 échecs |
| API | DRF + `drf-spectacular` (OpenAPI, Swagger sur `/api/docs/` en dev et test uniquement) |
| PDF | WeasyPrint |
| Exports | `openpyxl` + CSV natif |
| Config | `django-environ`, variables d'environnement uniquement, **aucun secret dans le dépôt** |
| Qualité | `ruff` (lint et format), `mypy` + `django-stubs` (souple), `pytest`, `pytest-django`, `factory_boy`, `pytest-cov`, `pre-commit` |
| Conteneurs | Docker multi-stage, utilisateur non-root, `docker compose` (dev, test, prod) |
| CI/CD | GitHub Actions + GHCR (GitHub Container Registry) |
| Cible | VPS Hostinger KVM 2 (2 vCPU, 8 Go, Ubuntu 24.04), Nginx en reverse proxy, Cloudflare Pro devant (WAF), environnements **test** et **prod** séparés sur le même VPS avec des bases distinctes |

Conventions générales :
- Langue : code et noms techniques en anglais ; libellés UI, messages et docs en français. `LANGUAGE_CODE="fr"`, `TIME_ZONE="Africa/Abidjan"`, `USE_TZ=True`.
- Montants en **FCFA, stockés en entiers** (`PositiveIntegerField` / `BigIntegerField`), jamais en float.
- Logique métier dans des **services** (`services.py`) et des **sélecteurs** (`selectors.py`) ; vues et serializers fins. Pas de logique métier dans les signaux.
- Clés primaires `BigAutoField` ; `created_at` / `updated_at` sur tous les modèles via un modèle abstrait `TimeStampedModel`.
- Commits au format Conventional Commits (`feat(orders): ...`), un commit par tâche T-xx quand c'est possible, en citant l'ID dans le message.

## 2. Arborescence cible

```
rotisserie/
├── CLAUDE.md
├── README.md
├── Makefile                      # make up, make test, make lint, make migrate, make shell...
├── pyproject.toml                # deps (uv ou pip-tools), ruff, mypy, pytest
├── .env.example                  # toutes les variables, sans valeur sensible
├── .pre-commit-config.yaml
├── docker/
│   ├── Dockerfile                # multi-stage : builder → runtime slim, non-root
│   ├── entrypoint.sh
│   └── nginx/rotisserie.conf
├── compose.yaml                  # dev : web, worker, beat, db, redis, mailpit
├── compose.prod.yaml             # prod/test : web (ASGI), worker, beat, db, redis, nginx
├── .github/workflows/
│   ├── ci.yml                    # lint + tests + build sur chaque PR / push
│   └── deploy.yml                # build → GHCR → déploiement SSH (test auto, prod manuel)
├── scripts/
│   ├── backup.sh                 # pg_dump compressé + chiffré → local + Backblaze B2 (rclone)
│   ├── restore.sh                # restauration testable
│   └── deploy.sh                 # pull, migrate, collectstatic, restart sans coupure
├── docs/
│   ├── cdc_v0.1.pdf
│   ├── QUESTIONS.md
│   ├── ARCHITECTURE.md           # schéma C4 simplifié + modèle de données (Mermaid)
│   ├── DEPLOIEMENT.md            # guide de redéploiement par un tiers (T-70)
│   ├── EXPLOITATION.md           # sauvegardes, restauration, supervision, RPO 1 h / RTO 4 h
│   └── guides/                   # une fiche d'une page par rôle (T-68)
├── src/
│   ├── config/
│   │   ├── settings/{base,dev,test,prod}.py
│   │   ├── urls.py  asgi.py  wsgi.py  celery.py
│   └── apps/
│       ├── core/                 # TimeStampedModel, utils, healthcheck /health/
│       ├── accounts/             # User, rôles, PIN, 2FA, permissions (T-04, T-08)
│       ├── settings_app/         # paramètres métier : zones, frais, seuils, horaires (T-05)
│       ├── audit/                # journal d'audit immuable (T-06)
│       ├── catalog/              # produits, catégories, options, prix par canal (T-09 à T-11)
│       ├── customers/            # clients, téléphones, adresses, consentement (T-13 à T-15)
│       ├── orders/               # commandes, lignes, machine à états, calcul (T-16 à T-24, T-31)
│       ├── kitchen/              # écran de production + consumers WebSocket (T-26 à T-30)
│       ├── delivery/             # modes, app livreur, échecs, caisse livreur (T-32 à T-36)
│       ├── payments/             # moyens, statuts, références, plafond espèces (T-38, T-39)
│       ├── receipts/             # justificatifs PDF, RNE/FNE manuel, WhatsApp (T-43 à T-45)
│       ├── dashboard/            # KPI-01 à KPI-16, rapprochement plateformes (T-48, T-49)
│       ├── exports/              # CSV / Excel (T-07)
│       └── continuity/           # mode dégradé papier, ressaisie (T-60)
│   ├── templates/                # base.html, composants HTMX, une zone par rôle
│   └── static/                   # tailwind, alpine, htmx, service worker, sons
└── tests/                        # miroir de apps/, + tests e2e des parcours critiques
```

Chaque app contient : `models.py`, `services.py`, `selectors.py`, `api/` (serializers, views, urls), `views.py` (écrans HTMX), `permissions.py`, `admin.py`, `tests/`.

## 3. Règles métier critiques (à couvrir par des tests automatisés)

- **Rôles (T-04)** : `GERANT`, `OPERATEUR`, `CUISINE`, `LIVREUR`. Matrice de droits centralisée (`accounts/permissions.py`) et appliquée à la fois aux vues HTMX et à l'API. Chaque rôle n'accède qu'à ses écrans.
- **Sécurité (T-08)** : 2FA TOTP obligatoire pour le gérant ; verrouillage après 5 échecs (PIN et mot de passe) ; expiration de session configurable ; PIN stocké haché (jamais en clair).
- **Canaux (T-16)** : `TELEPHONE`, `WHATSAPP`, `YANGO_FOOD`, `GLOVO`, `COMPTOIR`. Le canal est obligatoire. On mesure la durée de saisie (horodatage d'ouverture et de validation de l'écran).
- **Prix par canal (T-11, RG-04)** : prix direct, Yango Food et Glovo par produit ; une commande Glovo prend automatiquement le prix Glovo.
- **Total (T-18)** : articles + frais de zone − remise ; livraison offerte au-delà d'un seuil paramétrable ; toute remise exige un motif et la validation du gérant. Fonction pure, testée sur au moins 10 cas.
- **Plateformes (T-19, RG-15)** : référence et heure Yango/Glovo obligatoires ; contrainte d'unicité en base `(canal, reference_plateforme)` : une 2e saisie de la même référence est refusée.
- **Machine à états (T-31)** : 8 statuts internes, 3 libellés affichés. Proposition à confirmer avec le CDC §5 : `BROUILLON → VALIDEE → EN_PREPARATION → PRETE → PARTIE → LIVREE`, plus `ECHEC` et `ANNULEE`. Les transitions sont contrôlées dans un service unique (`orders/services/transitions.py`) avec une table de transitions explicite ; chaque transition enregistre l'horodatage (`t_saisie`, `t_validation`, `t_debut_prep`, `t_prete`, `t_depart`, `t_livraison`…), l'auteur et le poste. **Aucun horodatage modifiable** après écriture.
- **Annulation (T-23, RG-08)** : motif obligatoire ; après `EN_PREPARATION`, seul le gérant peut annuler ; historique conservé.
- **Paiement (T-38, T-39)** : moyens `WAVE`, `ORANGE_MONEY`, `MTN_MOMO`, `MOOV`, `CARTE`, `ESPECES`, `PLATEFORME` ; statuts `A_PAYER`, `PAYE`, `REMBOURSE`. Référence de transaction **unique en base** et obligatoire pour le mobile money. Pas de passage à `LIVREE` sans encaissement ou motif. Contrôle du plafond d'espèces en poche du livreur avant départ (RG-07).
- **Justificatif (T-43, RG-09)** : numérotation **continue sans trou** via une table compteur verrouillée (`select_for_update`) dans la même transaction ; PDF avec mentions légales ; lien unique non devinable (token).
- **Journal d'audit (T-06)** : prix, remises, annulations, paiements → auteur, date, valeur avant/après (JSON). Table **append-only** : pas d'update ni de delete côté ORM, plus un trigger PostgreSQL qui les refuse. Conservation d'un an.
- **Temps réel (T-22, T-27)** : commande validée visible en cuisine en 3 s ou moins ; « Prête » notifiée à l'opérateur en 3 s ou moins avec un signal sonore. Groupes Channels par rôle. Diffusion déclenchée **après commit** (`transaction.on_commit`).
- **Réseau faible (T-24)** : brouillon de commande conservé côté navigateur (IndexedDB/localStorage), reprise après une coupure de 30 s sans perte, idempotence côté serveur (clé `client_uuid` unique par commande).
- **Mode dégradé (T-60)** : ressaisie de bons papier avec le drapeau `ressaisie=True` et l'heure réelle saisie ; ces commandes sont comptées dans les KPI.
- **Performance (ENF-06)** : 95 % des actions en moins de 1 s ; recherche client par 10 chiffres en moins de 1 s (index sur le téléphone) ; pas de requêtes N+1 (`select_related` / `prefetch_related`, à vérifier dans les tests avec `django_assert_max_num_queries`).
- **KPI (T-48)** : tableau « Journée » KPI-01 à KPI-15 comparé à la veille, calculé par des sélecteurs SQL testés : les résultats doivent être identiques à un recalcul manuel sur un jeu de 50 commandes (fixture dédiée).

## 4. DevOps

- **Docker** : image unique pour web, worker et beat (commande différente) ; healthchecks dans compose ; `collectstatic` au build ; Gunicorn + workers Uvicorn (ou Daphne) pour l'ASGI.
- **compose.yaml (dev)** : hot reload, Mailpit, ports exposés en local uniquement.
- **compose.prod.yaml** : paramétré par `ENV=test|prod` (projets compose distincts `rotisserie-test` et `rotisserie-prod`, volumes et bases séparés), Nginx avec WebSocket (`Upgrade` / `Connection`), en-têtes de sécurité, `client_max_body_size` pour les photos.
- **ci.yml** (PR et push) : `ruff check`, `ruff format --check`, `mypy`, `pytest` avec un service PostgreSQL 16 et Redis, **couverture ≥ 80 % sur `orders`, `payments`, `receipts`, `delivery`**, `python manage.py makemigrations --check`, `manage.py check --deploy` en settings prod, build de l'image Docker, scan `pip-audit` et Trivy (non bloquant au départ).
- **deploy.yml** : sur `main` → build, push GHCR (tag SHA + `latest`), déploiement automatique sur **test** ; déploiement **prod** sur tag `v*` avec GitHub Environment `production` protégé (approbation manuelle). Connexion SSH par clé (secrets `SSH_HOST`, `SSH_USER`, `SSH_KEY`), `scripts/deploy.sh` exécute pull, migrate, collectstatic et un redémarrage progressif, puis un smoke test sur `/health/`.
- **Branches** : `main` protégée, branches `feat/T-xx-...`, PR obligatoire avec CI verte.
- **Sauvegardes (T-61)** : `pg_dump` toutes les heures (RPO 1 h) et une sauvegarde quotidienne complète, compressées et chiffrées (`age` ou `gpg`), rétention locale de 30 jours, copie nocturne vers Backblaze B2 via `rclone`, `restore.sh` testé dans la CI ou par une tâche mensuelle. Endpoint `/health/` (DB + Redis) pour UptimeRobot.
- **Sécurité serveur** (documenté dans `DEPLOIEMENT.md`, pas exécuté par toi) : SSH par clé uniquement, `ufw` n'autorisant le 80/443 que depuis les IP Cloudflare, `fail2ban`, mises à jour automatiques de sécurité.
- **Settings prod** : `SECURE_*`, HSTS, cookies `Secure` / `HttpOnly` / `SameSite`, `CSRF_TRUSTED_ORIGINS`, `SECURE_PROXY_SSL_HEADER` (Cloudflare → Nginx), logs JSON sur stdout, Sentry optionnel via variable d'environnement.

## 5. Plan de travail par phases

**Travaille une phase à la fois. À la fin de chaque phase : tests verts, `make lint` propre, `CLAUDE.md` mis à jour, résumé de ce qui est fait, liste des hypothèses prises, puis ARRÊTE-TOI et attends ma validation.**

| Phase | Contenu | Tâches | Cible |
|---|---|---|---|
| **0 · Socle** | Arborescence, pyproject, settings éclatés, Docker, compose dev, Makefile, pre-commit, CI (`ci.yml`), healthcheck, `TimeStampedModel`, page d'accueil vide, README et CLAUDE.md. Le projet doit démarrer avec `make up` et la CI passer au vert. | T-02 | 24/11 |
| **1 · Modèle de données** | Tous les modèles du lot 1 (commandes, lignes, options choisies, clients, téléphones, adresses, zones, catalogue, prix par canal, canaux, paiements, horodatages, livreurs, caisse, justificatifs, audit, paramètres). Schéma Mermaid dans `ARCHITECTURE.md`. Prévois dès maintenant ce dont le stock du lot 2 aura besoin (lignes détaillées, options). Fixtures de démo (`manage.py seed_demo`). | T-03 | 26/11 |
| **2 · Accès et administration** | Utilisateurs, 4 rôles, matrice de droits, PIN, 2FA gérant, verrouillage, expiration de session ; écrans de paramètres métier ; journal d'audit immuable et écran de consultation ; exports CSV/Excel. | T-04 à T-08 | 28/11 |
| **3 · Catalogue et clients** | CRUD catalogue avec photos et options, bouton « épuisé » en 1 clic, prix par canal ; recherche client sur 10 chiffres, création rapide, fiche client, consentement daté, « Même commande ». | T-09 à T-11, T-13 à T-15 | 02/12 |
| **4 · Prise de commande et cuisine** | Écran de saisie multicanal à gros boutons (palette chaude, tactile), grille d'articles, calcul du total, plateformes et anti-doublon, comptoir/retrait, validation, envoi temps réel, modification/annulation, réseau faible ; écran cuisine lisible à 2 m, Commencer/Terminer, alerte de retard, totaux à produire, ticket thermique (optionnel, ESC/POS derrière un flag) ; machine à états complète. | T-16 à T-24, T-26 à T-31 | 08/12 |
| **5 · Livraison, paiement, reçus** | Modes de livraison, app livreur mobile, échecs, caisse livreur et clôture ; moyens et statuts de paiement, références uniques, plafond d'espèces ; justificatif PDF numéroté, saisie RNE/FNE et liste « reçus à émettre », bouton WhatsApp (`wa.me` avec message prérempli). | T-32 à T-39, T-43 à T-45 | 10/12 → **démo 11/12** |
| **6 · Pilotage et continuité** | Tableau de bord temps réel et « Journée » KPI-01 à 15 vs veille, lisible sur smartphone ; rapprochement plateformes KPI-16 ; mode dégradé papier ; sauvegardes, restauration, supervision. | T-48, T-49, T-60, T-61 | 14/12 |
| **7 · Durcissement et mise en production** | Tests de recette des critères d'acceptation du CDC, test d'intrusion simple (checklist OWASP, `check --deploy`, en-têtes), `compose.prod.yaml`, Nginx, `deploy.yml`, scripts, `DEPLOIEMENT.md`, `EXPLOITATION.md`, fiches d'une page par rôle, éléments techniques pour la déclaration ARTCI (données traitées, hébergement, transfert hors pays, mesures de sécurité). | T-66, T-67, T-70, T-72 | 18/12 → **MEP 21/12** |

Hors code (pas à faire par toi) : T-01 maquettes et ateliers, T-68 formation, T-69 assistance, T-71 gestion de projet.

## 6. Exigences UX (ENF-01, ENF-02, ENF-19)

- Interface tactile à **gros boutons**, **palette chaude**, contraste élevé, police lisible ; objectif : une commande type saisie en 35 s ou moins.
- Une zone par rôle : `/operateur/`, `/cuisine/` (plein écran, lisible sur TV/tablette à 2 m), `/livreur/` (mobile-first), `/gerant/` (tableau de bord et paramètres).
- Pages légères (pas de framework JS lourd), fonctionnement correct en 3G.

## 7. Démarrage

Commence maintenant par : lire les deux PDF dans `docs/`, créer `CLAUDE.md` et `docs/QUESTIONS.md`, puis réaliser **la phase 0 uniquement**. Avant d'écrire du code, montre-moi en 15 lignes maximum ton plan pour la phase 0 et les versions exactes des dépendances que tu retiens.

====

## Prompts de suivi utiles

- `Passe à la phase N. Rappelle d'abord les tâches T-xx concernées et les règles du CDC applicables.`
- `Fais une revue de la phase N : sécurité, requêtes N+1, couverture de tests, respect de la matrice de droits. Corrige ce qui est bloquant.`
- `Lance toute la suite de tests et la CI en local (act ou make ci) et corrige les échecs.`
- `Prépare la démo du 11/12 : jeu de données réaliste, scénario pas à pas pour chaque rôle dans docs/DEMO.md.`
- `Mets à jour CLAUDE.md et docs/QUESTIONS.md avec les décisions prises aujourd'hui.`

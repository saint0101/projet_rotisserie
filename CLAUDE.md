# CLAUDE.md · Application Rôtisserie (Tasty Roasty) · Lot 1 MVP

## Contexte
- Client : La Rôtisserie SARL, Abidjan (marque à l'écran : **Tasty Roasty · Saveurs du monde**).
- Back-office interne unique : saisie multicanal → cuisine → livraison → reçu → tableau de bord.
- Lot 1 (MVP) uniquement, **périmètre gelé** : pas de paiement agrégateur, de stock, de SMS ni de FNE par API (lot 2), pas d'app client, de chatbot ni d'API Yango/Glovo (lot 3).
- Calendrier : démo client **11/12/2026**, mise en production **lundi 21/12/2026**.
- Sources de vérité : `docs/cdc_v0.1.docx` (texte : `docs/cdc_v0.1.txt`) pour les EF/RG/ENF/KPI, et `docs/offre_lot1.pdf` pour les tâches T-xx du lot 1. Prompt de travail : `PROMPT_CLAUDE_CODE_LOT1_ROTISSERIE.md`.
- Maquette validée (référence visuelle uniquement, à ne pas modifier) : `maquette/`. C'est un prototype statique en HTML, JS et JSON. **Aucun de ses JS ou JSON n'est utilisé par l'application.** Charte : `maquette/data/charte.json` → `make theme` → `static/css/theme.css`. Polices : Baloo 2 et Atkinson Hyperlegible Next.

## Décisions
- 2026-11-30 · **Architecture Django standard** (demande de l'utilisateur) : `manage.py`, `config/`, `apps/`, `templates/` et `static/` à la racine (pas de `src/`). Chaque app contient models, views, urls, forms, `templates/<app>/`, serializers, api_views, api_urls, services, admin, migrations et tests. **Pas de Node ni de build front** : `static/css/bootstrap.min.css` (Bootstrap 5.3.9 non modifié) et `static/css/theme.css` (généré en Python par `scripts/build_theme.py`). Pas de `selectors.py` : les lectures vont dans les managers et QuerySets de `models.py`.
- 2026-11-30 · **Front en Bootstrap 5 et non en Tailwind** (décision de l'utilisateur) : templates Django (MVT) + Bootstrap 5.3 personnalisé par `theme.css` + HTMX pour les mises à jour partielles et le temps réel. **Pas d'Alpine ni de SPA.** Le JS se limite aux bibliothèques servies en local (bootstrap.bundle, htmx) et à de petits scripts par écran si besoin (son « Prête », brouillon hors ligne T-24).
- Classes propres à l'application : `.btn-cta` (orange, action principale), `.btn-xl` (88 px en cuisine), `.badge-ch-<canal>`, `.badge-st-<statut>` (+ `-soft`), `.icon` (sprite Lucide `static/icons/sprite.svg`), thème cuisine sombre via `data-bs-theme="dark"`.
- Démo du 11/12 : lancer `make reset-db` avant (les justificatifs créés avant la phase 5 ont un contenu incomplet, figé par le trigger).
- `accounts.User` (AbstractUser) existe dès la phase 0 pour que AUTH_USER_MODEL soit en place avant la première migration.
- Versions de l'outillage : mypy 1.19.1 et djangorestframework-stubs 3.16.9 (contraintes de compatibilité de django-stubs 5.2.9).
- Ambiguïtés : `docs/QUESTIONS.md` (Q-xx). Dans le code, `# HYPOTHESE Q-xx`.

## Stack (versions retenues, voir pyproject.toml)
Python 3.12 · Django 5.2.19 LTS · DRF 3.18 · Channels 4.3 + channels-redis · Celery 5.7 + django-celery-beat · PostgreSQL 16 · Redis 7 · **Bootstrap 5.3.9 (fichiers statiques + theme.css de la charte) + HTMX 2.0.11** · WeasyPrint · openpyxl · django-otp · django-axes · drf-spectacular · django-environ · uv · ruff · mypy + django-stubs · pytest + pytest-django + factory_boy · Docker · GitHub Actions + GHCR · VPS Hostinger + Nginx + Cloudflare.

## Arborescence
```
manage.py
config/settings/{base,dev,test,prod}.py   urls.py (HTML)  api_urls.py (/api/v1/)  asgi.py wsgi.py celery.py
apps/<app>/  models.py  views.py  urls.py  forms.py  templates/<app>/  serializers.py  api_views.py
             api_urls.py  services.py  admin.py  migrations/  tests/   (+ accounts/permissions.py)
templates/   base.html (+ partials communs)
static/      css/ (bootstrap.min.css, theme.css généré)  js/ (bootstrap.bundle, htmx)  fonts img icons sounds
scripts/     build_theme.py (charte → theme.css), plus tard backup/restore/deploy
docker/  compose.yaml  .github/workflows/  docs/  tests/ (transverses)
maquette/    maquette HTML statique validée (hors application)
```
Requête HTML : config/urls.py → apps/<app>/urls.py → views.py (models/services) → templates/<app>/x.html.
Requête API : /api/v1/<app>/ → api_urls.py (SimpleRouter) → api_views.py → serializers.py.
Apps : core, accounts, settings_app, audit, catalog, customers, orders, kitchen, delivery, payments, receipts, dashboard, exports, continuity.

## Conventions
- Code et noms techniques en anglais ; libellés UI, messages et docs en français. `LANGUAGE_CODE="fr"`, `TIME_ZONE="Africa/Abidjan"`, `USE_TZ=True`.
- Montants en FCFA, **entiers** (jamais de float). Affichage « 12 500 F CFA ». Téléphones ivoiriens à 10 chiffres.
- La logique métier va dans `services.py` (règles, écritures) ; les lectures optimisées vont dans les managers et QuerySets de `models.py`. `views.py`, `api_views.py`, les serializers et les signaux restent fins.
- `BigAutoField` ; `TimeStampedModel` (created_at, updated_at) sur tous les modèles.
- Toute diffusion temps réel se fait dans `transaction.on_commit`.
- Commits : Conventional Commits avec l'ID de tâche (`feat(orders): T-18 calcul du total`). Branches `feat/T-xx-...`.

## Commandes
```
make install              # uv sync + pre-commit
make up / down / logs     # stack dev docker compose (web, worker, beat, db, redis, mailpit)
make theme                # régénère static/css/theme.css depuis maquette/data/charte.json
make build                # image runtime (prod/test)
make migrate / shell / superuser
make seed                 # données de démo de la maquette (idempotent, refusé en prod)
make reset-db             # ⚠ dev : vide la base puis migrate + seed_demo
make test                 # pytest + couverture
make lint                 # ruff check + ruff format --check + mypy
make fmt                  # ruff format + ruff check --fix
make ci                   # lint + test + makemigrations --check
make maquette             # maquette statique sur :8000 (inchangé)
```

## Modèle de données (phase 1)
Schéma et règles garanties en base : `docs/ARCHITECTURE.md`. Points clés :
- Commande = snapshot (prix du canal, nom, adresse) + lignes + options choisies ; `OrderStatusEvent` = historique append-only.
- Horodatages : `opened_at` (t_saisie), `validated_at`, `prep_started_at`, `ready_at`, `departed_at` (1er départ), `delivered_at`, `cancelled_at`. Un trigger PostgreSQL les rend non modifiables, et une commande ne peut pas être supprimée.
- Tentatives de livraison dans `delivery.DeliveryAttempt` (Q-23). Encaissements dans `payments.Payment`. Justificatifs dans `receipts.Receipt` (trigger : numéro et contenu figés).
- Paramètres : `settings_app` (Channel, DeliveryZone, Neighborhood, Reason, OpeningHours, MessageTemplate, BusinessSettings.load()).
- Démo : `apps/core/demo_data.py` (généré depuis la maquette) + `manage.py seed_demo`.
- Tests : factories dans `tests/factories.py`, fixtures `operator` et `manager` dans `conftest.py` (racine). mypy est souple sur les tests (factory_boy non typé).

## Accès et administration (phase 2)
- **Matrice des droits** : `apps/accounts/permissions.py` (PERMISSIONS, codes `zone.*`, `orders.*`…). Vues HTML : `@permission_required("code")`. API : `permission_classes = [HasRolePermission]` + `required_permission = "code"`. Le gérant doit avoir validé sa 2FA (`needs_otp`).
- **Connexion** : équipe = `/connexion/` → nom → PIN (`backends.PinBackend`) ; gérant = `/connexion/gerant/` mot de passe puis TOTP (django-otp, enrôlement par QR code). Verrouillage après 5 échecs par compte (django-axes, `AXES_LOCKOUT_PARAMETERS=["username"]`, déverrouillage par le gérant). PIN provisoire 24 h à changer (`must_change_pin`). Admin Django protégé par la 2FA (`OTPAdminSite`).
- **Middlewares** : `SessionIdleTimeoutMiddleware` (inactivité réglée dans Paramètres, par rôle) et `WorkstationMiddleware` (`request.workstation` depuis un cookie signé posé sur `/connexion/poste/`).
- **Audit** : `apps.audit.services.record(actor, action, obj, before=, after=, reason=, request=)` ; `snapshot()` et `changes()` pour l'avant/après. Les secrets (PIN, mots de passe) ne sont jamais journalisés.
- **Écrans gérant** : layout `templates/layouts/gerant.html` (barre latérale / tiroir), `nav_active` dans le contexte. Paramètres = un seul formulaire (`settings_app.services.save_settings`). Exports : `apps.exports.services.DATASETS` (commandes, lignes, clients, catalogue ; CSV ou xlsx).
- **UI** : balises `{% load ui %}` → `{% icon "nom" %}`, `|fcfa`, `|kv`. CSS propre à l'app : `static/css/app.css` (écrit à la main). Le seul script maison est `static/js/pinpad.js` (pavé PIN + clavier physique).
- **Démo** : `make seed` puis `manage.py demo_totp akissi` donne le code 2FA du gérant de démo (refusé en prod). Tests : fixtures `login_as(user, otp=True)`, `operator`, `manager`, `manager_device` dans `conftest.py`.

## Catalogue et clients (phase 3)
- **Catalogue** (`/catalogue/`) : `catalog.services.save_product` (prix par canal, options, photo optimisée en WebP 800 px, audit PRICE_CHANGE / CATALOG_CHANGE), `set_availability` (épuisé en 1 clic, audit), `menu_for_channel(channel)` = grille de saisie au prix du canal (3 requêtes) : à utiliser par l'écran de saisie en phase 4. Écran « Épuisés » partagé cuisine / opérateur / gérant (`/catalogue/epuises/`, HTMX, thème sombre en cuisine via `core.layout.layout_context`).
- **Clients** (`/clients/`) : `customers.services.find_by_phone` (10 chiffres), `suggest_by_phone` (dès 4 chiffres, index `varchar_pattern_ops`), `quick_create` (nom + quartier), `reorder_lines` (« Même commande », EF-04), `set_consent`, `export_personal_data` / `anonymize` (droit `customers.privacy`, gérant).
- **Composant de recherche client** : `{% include "customers/partials/phone_search.html" %}` (HTMX → `customers:lookup`, cible `#lookup-result`) : à intégrer tel quel dans l'écran de saisie.
- **API** : `/api/v1/catalog/menu/?channel=`, `/api/v1/catalog/products/<id>/availability/`, `/api/v1/customers/lookup/?phone=`, `POST /api/v1/customers/`, `/api/v1/customers/<id>/reorder/`.
- Médias : servis par Django en dev (`DEBUG`), par Nginx en prod ; types WebP / manifest déclarés dans `CoreConfig.ready()`. En test, `MEDIA_ROOT` est un dossier temporaire.

## Commandes et cuisine (phase 4)
- `orders/pricing.py` : calcul du total, fonction pure (seule source des montants). `orders/transitions.py` : machine à états (`TRANSITIONS`, `apply()`, `available()`), droits, motifs, code du gérant, horodatages, audit, diffusion.
- `orders/services.py` : `preview()` (sans écriture), `create_order()` (idempotent par `client_uuid`, numéro du jour verrouillé, plateformes : paiement + livraison « coursier plateforme »), `update_order()` (motif, code du gérant après préparation). Entrées validées par `serializers.OrderInputSerializer` (écran et API).
- Contrôles métier dans les services : `permissions.role_allows()` (rôle) ; la 2FA reste vérifiée à l'entrée des vues/API (`has_perm`).
- Temps réel : `apps.core.realtime.broadcast()` (après commit, groupes `kitchen` / `operators`), consumer `orders/consumers.py` (`/ws/live/cuisine|operateur/`, 2FA du gérant lue dans la session). Client : `static/js/live.js` → `htmx.trigger(body, "live")` ; fragments avec `hx-trigger="live from:body, every 20s"`.
- Saisie : `static/js/order-entry.js` (panier, brouillon localStorage, chrono, aperçu serveur avec numéro de séquence, envoi avec réessai). Écrans : `/operateur/` (suivi), `/operateur/nouvelle/`, `/operateur/commandes/<id>/`, `/cuisine/`. API : `/api/v1/orders/` (+ `preview/`, `<id>/transition/`).
- Tests : fixture `shop` (conftest) ; tests WebSocket avec pytest-asyncio ; parcours navigateur e2e manuel (scratchpad) validé : brouillon, coupure réseau, cuisine < 3 s, « Prête » < 3 s, doublon Glovo.

## Livraison, paiement, reçus (phase 5)
- **Livraison** (`delivery.services`) : `assign()` (mode interne/Yango/plateforme, livreur, coût Yango ; modifiable jusqu'au départ), `courier_choices()` (suggestion EF-22), `complete_delivery()` (encaissement puis « Livrée »), `runs_for()`. Tentatives créées par `on_transition()`, appelé par `transitions.apply()` (départ, nouvelle tentative, livrée, échec).
- **Garde-fous du départ** (`transitions`) : mode renseigné, paiement conforme à RG-07 (`payments.services.departure_payment_refusal`), plafond en poche du livreur (`delivery.services.departure_refusal`). Un livreur n'agit que sur ses courses.
- **Paiements** (`payments.services`) : `record_payment()` (référence normalisée et unique, espèces : plafond par commande + monnaie rendue, espèces d'un livreur → sa caisse, audit PAYMENT, justificatif), `waive_payment()` (motif PAYMENT_WAIVER), `cash_refusal()`.
- **Caisse livreur** : `open_cash_session`, `cash_position` (encaissé / déposé / en poche), `record_deposit` (droit `cash.deposit`, GER+OPE), `close_cash_session` (livreur), `validate_cash_session` (gérant, décision si écart). Une seule caisse OUVERTE par livreur ; une caisse À_VALIDER n'empêche pas le service.
- **Justificatifs** (`receipts.services`) : `ensure_receipt()` (idempotent, compteur annuel verrouillé, contenu figé par `build_content()`), `record_fiscal()`, `whatsapp_url()` (message type `recu`), `render_pdf()` (WeasyPrint, 80 mm). `Receipt.objects.pending_fiscal()` = « reçus à émettre ».
- **Écrans** : `/livreur/` (courses, course, échec, caisse ; temps réel groupe `couriers`, `/ws/live/livreur/`), détail commande (cartes Paiement, Livraison, Justificatif), `/paiements/commandes/<id>/`, `/caisses/` (opérateur : dépôts ; gérant : validation), `/recus/`, lien public `/r/<jeton>/` (+ `pdf/`, 410 si expiré). Script : `static/js/payment.js` (référence / monnaie à rendre).
- **API** : `/api/v1/delivery/orders/<id>/assign/`, `/api/v1/delivery/runs/`, `/api/v1/payments/orders/<id>/`, `/api/v1/receipts/pending/`, `/api/v1/receipts/<id>/fiscal/`.
- **PDF en local (macOS)** : WeasyPrint a besoin de Pango (Homebrew) ; `DYLD_FALLBACK_LIBRARY_PATH=/opt/homebrew/lib .venv/bin/pytest` (sinon le test PDF est ignoré ; il passe dans Docker).
- Tests : fixtures `courier`, `kitchen_user`, `ready_order(quantity=, assign=)` dans `conftest.py`.

## Pilotage et continuité (phase 6)
- **KPI** (`dashboard.services`) : `compute(start, end)` → `Kpis` (KPI-01 à KPI-15, une lecture par table, calcul Python), `journee(day, now)` (aujourd'hui jusqu'à maintenant vs hier à la même heure ; cartes `Card` avec écart et tonalité), `live()` (« En direct »). Période : `period_orders()` (heure de validation, ou heure déclarée d'une ressaisie). Règles : Q-51. Test EF-38 : `dashboard/tests/test_kpis.py` (50 commandes recalculées à la main).
- **Rapprochement** : `reconciliation(monday)` / `save_statements()` sur `ChannelStatement` (semaine lun.-dim., canaux plateformes + comptoir, KPI-16).
- **Écrans gérant** : `/gerant/` (En direct, HTMX `live` + 30 s), `/gerant/journee/?jour=`, `/gerant/rapprochement/?semaine=`. Graphiques en HTML/CSS (pas de bibliothèque JS).
- **Mode papier** (`continuity.services`) : `start_outage` / `end_outage`, `reenter_order()` (crée via `create_order(..., reentered_at=)`, puis si « déjà servi » : `record_payment(enforce_cash_rules=False)` + transition `close_reentered` Validée → Livrée, réservée aux bons ressaisis). Écrans `/ressaisie/` (panne, liste du jour) et `/ressaisie/nouvelle/` (écran de saisie en mode ressaisie, `ReentryInputSerializer`).
- **Sauvegardes** : `scripts/backup.sh`, `restore.sh`, `restore_test.sh` ; service `backup` (profil compose) ; `make backup`, `make restore-test` ; `BACKUP_DIR` active le contrôle `backup` de `/health/` (`apps/continuity/backups.py`). Procédure : `docs/SAUVEGARDES.md`.

## Sécurité (audit du 14/12/2026, branche fix/securite)
- **Terminaux enregistrés** : la liste de l'équipe et la connexion par PIN ne marchent que sur un terminal dont le cookie de poste signé (`tr_poste`) a été posé par le gérant 2FA (`/connexion/poste/`, bouton « Enregistrer ce terminal » dans Utilisateurs ; le gérant est ensuite déconnecté). Sinon : écran « Terminal non enregistré » (403) et `PinBackend` refuse. Retirer un poste = le désactiver. En dev : se connecter comme gérant (`demo_totp akissi`) puis enregistrer le navigateur. Tests : fixture `terminal`.
- **Limites d'essais** (`accounts.services`, cache Redis, 5 échecs → blocage 15 min, audit LOGIN_LOCKOUT) : code du gérant par personne (`check_manager_pin(pin, actor=, request=)` lève `TooManyAttempts` ; à appeler hors transaction), 2FA par compte (`otp_failed` / `otp_blocked` : se reconnecter ne redonne pas d'essais).
- **Démo** : `seed_demo` / `demo_totp` exigent `DEMO_COMMANDS_ALLOWED` (vrai en dev et pytest, figé à faux dans `prod.py`, donc aussi sur le serveur de test).
- **Exports** : `exports.services.csv_safe()` / `xlsx_cells()` neutralisent les formules (exports et CSV du journal d'audit).
- **IP de l'audit** : `TRUSTED_PROXY_COUNT` (0 par défaut, 2 en prod pour Cloudflare → Nginx) ; seule l'entrée de `X-Forwarded-For` posée par nos proxys est retenue, une valeur invalide donne None.
- `.env.example` n'est plus versionné (`.gitignore`). Le mot de passe SMTP qui y figurait reste dans l'historique public : il doit être révoqué.
- **Déploiement** : `docs/DEPLOIEMENT.md` (VPS + Cloudflare + Nginx hôte), `compose.prod.yaml` (image `rotisserie:${APP_VERSION}` construite sur le serveur, réseau 172.30.0.0/24 → `FORWARDED_ALLOW_IPS=172.30.0.1`), `docker/nginx/rotisserie.conf` (Cloudflare seulement, `/ws/`, `/media/`). Données réelles par `dumpdata`/`loaddata` (seed_demo refusé). Copie hors site chiffrée par `rclone crypt` sur l'hôte.
- Restent à traiter en phase 7 : CSP, changement forcé du mot de passe provisoire du gérant, commande d'initialisation des données de référence, publication de l'image sur GHCR par la CI.

## Règles métier critiques (testées)
- Rôles : GERANT, OPERATEUR, CUISINE, LIVREUR ; matrice centralisée dans `accounts/permissions.py`, appliquée aux vues HTML et à l'API.
- Canaux : TELEPHONE, WHATSAPP, YANGO_FOOD, GLOVO, COMPTOIR, en données paramétrables (RG-01). Prix par canal (RG-04, EF-15).
- Total = articles + frais de zone − remise ; livraison offerte au-delà d'un seuil (RG-03). Remise : motif obligatoire et validation du gérant (RG-14, Q-24).
- Unicité en base de (canal, référence plateforme) et de la référence de transaction mobile money (RG-15).
- Statuts (CDC §5) : BROUILLON → VALIDEE → EN_PREPARATION → PRETE → EN_LIVRAISON → LIVREE, plus ECHEC et ANNULEE. Une table de transitions explicite dans `orders/transitions.py` (`apply()` est le seul moyen de changer un statut). Horodatages jamais modifiables.
- Annulation : motif obligatoire ; après EN_PREPARATION, réservée au gérant (RG-08).
- Paiement : pas de LIVREE sans encaissement ou motif ; plafond d'espèces par commande et par livreur (RG-07).
- Justificatifs numérotés sans trou, par année, avec un compteur verrouillé par `select_for_update` (RG-09). Numéro court du jour pour la cuisine.
- Audit append-only : rien côté ORM, plus un trigger PostgreSQL.
- KPI calculés sur `t_validation`, au fuseau d'Abidjan ; les commandes ressaisies comptent avec leur heure déclarée.

## Plan des phases (état)
| Phase | Contenu | Cible | État |
|---|---|---|---|
| 0 Socle | T-02 | 24/11 | ✅ validée le 30/11 |
| 1 Modèle de données | T-03 | 26/11 | ✅ validée le 01/12 |
| 2 Accès et administration | T-04 à T-08 | 28/11 | ✅ validée le 01/12 |
| 3 Catalogue et clients | T-09 à T-11, T-13 à T-15 | 02/12 | ✅ validée le 01/12 |
| 4 Commande et cuisine | T-16 à T-24, T-26 à T-31 | 08/12 | ✅ validée le 01/12 |
| 5 Livraison, paiement, reçus | T-32 à T-39, T-43 à T-45 | 10/12 | ✅ validée le 01/12 |
| 6 Pilotage et continuité | T-48, T-49, T-60, T-61 | 14/12 | ✅ validée le 01/12 |
| 7 Durcissement et MEP | T-66, T-67, T-70, T-72 | 18/12 | — |

Méthode : une phase à la fois. En fin de phase : tests verts, `make lint` propre, ce fichier mis à jour, puis arrêt pour validation.

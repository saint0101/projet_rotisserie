# Déploiement en production · Tasty Roasty (lot 1)

Procédure pas à pas pour installer l'application sur le VPS de production (Hostinger), derrière
Cloudflare et Nginx, puis la mettre à jour. Le serveur de test se monte de la même façon, sur un
autre domaine, avec `ENV_NAME=test`.

```
Navigateur ──HTTPS──▶ Cloudflare ──HTTPS (certificat d'origine)──▶ Nginx (hôte, :443)
                                                                     │  /media/ → /opt/rotisserie/media
                                                                     ▼
                                     127.0.0.1:8000 ─▶ conteneur web (gunicorn + uvicorn : HTTP + WebSocket)
                                                       conteneurs worker, beat (Celery)
                                                       conteneurs db (PostgreSQL 16), redis (Redis 7)
                                                       conteneur backup (dump horaire, test mensuel)
```

Fichiers du dépôt utilisés : `compose.prod.yaml`, `docker/Dockerfile` (cible `runtime`),
`docker/nginx/rotisserie.conf`, `scripts/` (sauvegardes). Sauvegardes et restauration :
`docs/SAUVEGARDES.md`.

Dans ce document, `DOMAINE` désigne le nom de domaine de l'application (ex. `commandes.exemple.ci`)
et `dc` est un raccourci :

```bash
alias dc='docker compose -f /opt/rotisserie/compose.prod.yaml --project-directory /opt/rotisserie'
```

---

## 1. Prérequis

| Élément | Valeur |
|---|---|
| VPS | Ubuntu 24.04 LTS, 2 vCPU, 4 Go de RAM, 40 Go de disque au minimum |
| Domaine | géré par Cloudflare (DNS chez Cloudflare) |
| Accès | clé SSH de l'administrateur, compte Cloudflare, accès au dépôt GitHub |
| Comptes externes | SMTP pour les e-mails, UptimeRobot (supervision), Sentry (facultatif), stockage hors région pour les sauvegardes (S3 ou équivalent) |
| Créneau | hors service (la mise en route complète prend environ 2 h) |

---

## 2. Préparer le serveur (une seule fois)

Connecté en `root` à la première connexion :

```bash
# Compte d'administration (jamais root au quotidien)
adduser deploy
usermod -aG sudo deploy
mkdir -p /home/deploy/.ssh && cp ~/.ssh/authorized_keys /home/deploy/.ssh/
chown -R deploy:deploy /home/deploy/.ssh && chmod 700 /home/deploy/.ssh

# SSH par clé uniquement, pas de root
sed -i 's/^#\?PasswordAuthentication.*/PasswordAuthentication no/; s/^#\?PermitRootLogin.*/PermitRootLogin no/' /etc/ssh/sshd_config
systemctl restart ssh
```

Vérifier dans un **second terminal** que `ssh deploy@IP` fonctionne avant de fermer la session root.
Puis, en `deploy` :

```bash
sudo timedatectl set-timezone Africa/Abidjan
sudo apt update && sudo apt upgrade -y
sudo apt install -y nginx git ufw fail2ban unattended-upgrades rclone
sudo dpkg-reconfigure -plow unattended-upgrades     # mises à jour de sécurité automatiques

# Pare-feu : SSH, HTTP, HTTPS seulement
sudo ufw default deny incoming
sudo ufw allow OpenSSH
sudo ufw allow 80,443/tcp
sudo ufw enable

# Docker (dépôt officiel) et rotation des journaux des conteneurs
curl -fsSL https://get.docker.com | sudo sh
sudo usermod -aG docker deploy
echo '{"log-driver":"json-file","log-opts":{"max-size":"10m","max-file":"5"}}' | sudo tee /etc/docker/daemon.json
sudo systemctl restart docker
```

Se déconnecter puis se reconnecter pour que le groupe `docker` soit pris en compte.

> Docker contourne `ufw` pour les ports qu'il publie. Ici, seul le port 8000 est publié, et
> uniquement sur `127.0.0.1` : la base et Redis ne sont joignables que par les conteneurs.

---

## 3. Configurer Cloudflare

1. **DNS** : enregistrement `A` `DOMAINE` → IP du VPS, **proxy activé** (nuage orange).
2. **SSL/TLS → Vue d'ensemble** : mode **Full (strict)**. Jamais « Flexible » (boucle de redirections).
3. **SSL/TLS → Serveur d'origine** : « Créer un certificat » (RSA, 15 ans, `DOMAINE`). Copier le
   certificat et la clé sur le serveur :
   ```bash
   sudo mkdir -p /etc/ssl/cloudflare
   sudo nano /etc/ssl/cloudflare/rotisserie.pem   # coller le certificat
   sudo nano /etc/ssl/cloudflare/rotisserie.key   # coller la clé privée
   sudo chmod 600 /etc/ssl/cloudflare/rotisserie.key
   ```
4. **SSL/TLS → Certificats Edge** : « Toujours utiliser HTTPS » activé.
5. **Réseau** : WebSockets activés (écrans en direct cuisine, opérateur, livreur).
6. **Vitesse → Optimisation** : Rocket Loader **désactivé** (il réécrit les scripts de la page).
7. Ne pas activer HSTS dans Cloudflare : l'application l'envoie déjà (voir `SECURE_HSTS_SECONDS`).

---

## 4. Récupérer le code et construire l'image

```bash
sudo mkdir -p /opt/rotisserie && sudo chown deploy:deploy /opt/rotisserie
git clone https://github.com/saint0101/projet_rotisserie.git /opt/rotisserie
cd /opt/rotisserie
git checkout dev_rotisserie            # ou le commit / l'étiquette validé(e) pour la mise en production

VERSION=$(git rev-parse --short HEAD)
docker build -f docker/Dockerfile --target runtime --build-arg GIT_SHA=$VERSION -t rotisserie:$VERSION .

# Photos du catalogue : écrites par le conteneur (utilisateur 1000), lues par Nginx
mkdir -p media && sudo chown 1000:1000 media && chmod 755 media
```

L'image est construite sur le serveur, à partir du commit choisi, et étiquetée avec ce commit. Les
versions précédentes restent disponibles pour revenir en arrière (§ 10).

---

## 5. Fichier `.env`

Le fichier `/opt/rotisserie/.env` contient tous les secrets. **Il n'est jamais commité** (ignoré par
git) et n'est lisible que par `deploy`.

```bash
cd /opt/rotisserie
python3 -c "import secrets; print(secrets.token_urlsafe(50))"   # → DJANGO_SECRET_KEY
python3 -c "import secrets; print(secrets.token_urlsafe(24))"   # → POSTGRES_PASSWORD
nano .env
chmod 600 .env
```

Contenu (remplacer chaque `<…>`) :

```ini
# --- Version déployée (étiquette de l'image construite au § 4)
APP_VERSION=<commit>

# --- Django
ENV_NAME=prod                                   # test sur le serveur de test
DJANGO_SECRET_KEY=<50 caractères aléatoires>
DJANGO_ALLOWED_HOSTS=DOMAINE
DJANGO_CSRF_TRUSTED_ORIGINS=https://DOMAINE
SESSION_COOKIE_AGE=50400                        # 14 h ; l'inactivité se règle dans Paramètres

# --- Base de données et Redis (noms des services du compose)
POSTGRES_PASSWORD=<mot de passe aléatoire>
DATABASE_URL=postgres://rotisserie:<même mot de passe>@db:5432/rotisserie
REDIS_URL=redis://redis:6379/0
CELERY_BROKER_URL=redis://redis:6379/1

# --- Proxys : Cloudflare puis Nginx
TRUSTED_PROXY_COUNT=2                           # IP réelle du client dans le journal d'audit
FORWARDED_ALLOW_IPS=172.30.0.1                  # passerelle du réseau du compose = Nginx

# --- HTTPS
SECURE_SSL_REDIRECT=true
SECURE_HSTS_SECONDS=3600                        # 1 h au départ ; 31536000 après 1 semaine sans incident

# --- Serveur
WEB_CONCURRENCY=3
CELERY_CONCURRENCY=2
LOG_LEVEL=INFO
LOG_FORMAT=json

# --- E-mail (compte dédié à l'application, jamais un compte personnel)
EMAIL_HOST=<smtp>
EMAIL_PORT=587
EMAIL_USE_TLS=true
EMAIL_HOST_USER=<identifiant>
EMAIL_HOST_PASSWORD=<mot de passe d'application>
DEFAULT_FROM_EMAIL=Tasty Roasty <no-reply@DOMAINE>

# --- Supervision (facultatif)
SENTRY_DSN=
SENTRY_TRACES_SAMPLE_RATE=0.0
BACKUP_MAX_AGE_HOURS=2
```

Valeurs fixées ailleurs, à ne pas mettre dans `.env` : `DJANGO_SETTINGS_MODULE`, `MEDIA_ROOT` et
`BACKUP_DIR` (dans `compose.prod.yaml`), `DEBUG=False`, `DEMO_COMMANDS_ALLOWED=False` et
`API_DOCS_ENABLED=False` par défaut (dans `config/settings/prod.py`).

> **HSTS** : `prod.py` envoie aussi `includeSubDomains` et `preload`. Si `DOMAINE` est un
> sous-domaine du site de l'entreprise, vérifier que tous les sous-domaines sont bien en HTTPS
> avant de passer à 1 an.

---

## 6. Configurer Nginx

```bash
# Site de l'application
sudo cp /opt/rotisserie/docker/nginx/rotisserie.conf /etc/nginx/sites-available/rotisserie
sudo sed -i 's/DOMAINE/<le vrai domaine>/g' /etc/nginx/sites-available/rotisserie
sudo ln -s /etc/nginx/sites-available/rotisserie /etc/nginx/sites-enabled/rotisserie
sudo rm -f /etc/nginx/sites-enabled/default

# N'accepter que Cloudflare : liste officielle de ses adresses
sudo tee /usr/local/bin/cloudflare-allow > /dev/null <<'EOF'
#!/bin/bash
set -euo pipefail
tmp=$(mktemp)
for ip in $(curl -fsS https://www.cloudflare.com/ips-v4) $(curl -fsS https://www.cloudflare.com/ips-v6); do
  echo "allow $ip;" >> "$tmp"
done
[ "$(wc -l < "$tmp")" -gt 10 ] || { echo "Liste Cloudflare vide : rien changé" >&2; exit 1; }
install -m 644 "$tmp" /etc/nginx/cloudflare-allow.conf && rm -f "$tmp"
nginx -t && systemctl reload nginx
EOF
sudo chmod +x /usr/local/bin/cloudflare-allow
sudo /usr/local/bin/cloudflare-allow

# Mise à jour mensuelle de la liste
echo '0 5 1 * * root /usr/local/bin/cloudflare-allow' | sudo tee /etc/cron.d/cloudflare-allow
```

Pourquoi refuser tout ce qui ne vient pas de Cloudflare : sinon, n'importe qui joint le serveur
directement, contourne la protection de Cloudflare et peut fausser l'IP notée dans le journal d'audit.

---

## 7. Premier démarrage

```bash
cd /opt/rotisserie
dc up -d --wait db redis
dc run --rm migrate                                              # crée les tables
dc run --rm web python manage.py check --deploy --fail-level WARNING
dc up -d web worker beat backup
dc exec backup /scripts/backup.sh                                # 1re sauvegarde tout de suite
```

Contrôles :

```bash
dc ps                                                            # web « healthy », les autres « Up »
curl -s -H "Host: 127.0.0.1" http://127.0.0.1:8000/health/       # {"status": "ok", … "backup": "ok"}
curl -s https://DOMAINE/health/                                  # idem, à travers Cloudflare et Nginx
curl -sk -o /dev/null -w "%{http_code}\n" https://IP_DU_VPS/     # 403 : l'accès direct (sans Cloudflare) est refusé
```

Tant que la première sauvegarde n'a pas eu lieu, `/health/` répond `"backup": "error"` (503) et le
conteneur web apparaît « unhealthy » : c'est normal. La commande `backup.sh` ci-dessus règle cela.

Ouvrir `https://DOMAINE/` : l'écran « Terminal non enregistré » s'affiche. C'est le comportement
attendu tant que le gérant n'a pas enregistré ce terminal (§ 8).

---

## 8. Initialiser les données

`seed_demo` est refusé en production : les données réelles se chargent comme suit.

### 8.1 Données de référence (canaux, zones, quartiers, motifs, horaires, messages, postes)

Sur un poste de développement dont la base contient les données validées avec le client :

```bash
DJANGO_SETTINGS_MODULE=config.settings.dev uv run manage.py dumpdata \
  settings_app.businesssettings settings_app.channel settings_app.deliveryzone \
  settings_app.neighborhood settings_app.reason settings_app.openinghours \
  settings_app.messagetemplate accounts.workstation \
  --indent 1 -o reference.json
scp reference.json deploy@IP_DU_VPS:/tmp/
```

Sur le serveur, **sur une base vide** :

```bash
dc cp /tmp/reference.json web:/tmp/reference.json
dc exec web python manage.py loaddata /tmp/reference.json        # « Installed 65 object(s) »
rm /tmp/reference.json
```

Le gérant vérifie ensuite **Paramètres** : raison sociale, RCCM, NCC, adresse, téléphone, seuils
(livraison offerte, plafonds d'espèces), horaires et textes des messages. Les données de la maquette
contiennent des valeurs de démonstration.

Le catalogue se saisit dans `/catalogue/`. On peut aussi le transférer de la même façon :
`catalog.category`, `catalog.optiongroup`, `catalog.option`, `catalog.product` et
`catalog.productprice`, avec le dossier `media/catalog/`.

### 8.2 Compte du gérant

```bash
dc exec web python manage.py shell -c '
import getpass
from django.contrib.auth.password_validation import validate_password
from apps.accounts.models import Role, User
user = User(username=input("Identifiant : "), first_name=input("Prénom : "),
            last_name=input("Nom : "), role=Role.GERANT)
password = getpass.getpass("Mot de passe (10 caractères au moins) : ")
validate_password(password, user)
user.set_password(password)
user.save()
print("Gérant créé :", user.username)'
```

Puis, avec le gérant, devant son téléphone :

1. `https://DOMAINE/connexion/gerant/` → identifiant et mot de passe.
2. Scanner le QR code avec une application d'authentification (Google Authenticator, Microsoft
   Authenticator…), saisir le code à 6 chiffres.
3. `https://DOMAINE/connexion/nouveau-code/` : choisir le **code du gérant** (4 chiffres), demandé
   sur les postes pour les remises et les annulations après préparation.

### 8.3 Compte technique (prestataire, facultatif)

Pour l'administration technique `/admin/` :

```bash
dc exec web python manage.py createsuperuser
```

Ce compte active sa double authentification par `/connexion/gerant/` (même parcours qu'en 8.2),
puis ouvre `/admin/`. Il ne sert pas à l'exploitation.

### 8.4 Équipe et terminaux

1. Gérant → **Utilisateurs → Nouvel utilisateur** pour chaque opérateur, cuisinier et livreur. Le
   PIN provisoire affiché est valable 24 h et doit être changé à la première connexion.
2. **Enregistrer chaque terminal** (postes de commande, écran cuisine, téléphone de chaque livreur) :
   sur le terminal, le gérant ouvre `https://DOMAINE/connexion/poste/`, se connecte (mot de passe et
   2FA), choisit le poste, puis valide. Il est ensuite déconnecté, et l'écran de l'équipe s'affiche.
   Seuls les terminaux enregistrés acceptent les PIN.
3. Pour retirer un terminal (téléphone perdu…) : désactiver son poste dans `/admin/` (Postes de
   travail), puis réenregistrer les autres terminaux de ce poste sous un nouveau poste.

---

## 9. Supervision et sauvegardes

1. **UptimeRobot** : moniteur HTTP(S) sur `https://DOMAINE/health/`, toutes les minutes, alerte
   e-mail et SMS au gérant et au prestataire. `/health/` répond 503 si la base, Redis ou la
   sauvegarde (plus de 2 h) sont en défaut.
2. **Copie hors région chiffrée** (ENF-14) : configurer sur l'hôte un stockage `rclone`
   (ex. S3 Paris) puis un dépôt chiffré `crypt` par-dessus (`rclone config`, en root). Les dumps
   contiennent les téléphones et adresses des clients : ils ne quittent le serveur que chiffrés.
   ```bash
   echo '20 * * * * root rclone copy /var/lib/docker/volumes/rotisserie_backups/_data sauvegardes-chiffrees:rotisserie --log-file /var/log/rclone-rotisserie.log' \
     | sudo tee /etc/cron.d/rotisserie-offsite
   ```
   Laisser `BACKUP_OFFSITE_CMD` vide : l'image du service `backup` ne contient pas `rclone`.
3. **Test de restauration** : automatique le 1er de chaque mois (`backup.log`). Le premier se lance
   à la main avant l'ouverture : `dc exec backup /scripts/restore_test.sh`.
4. **Sentry** (facultatif) : renseigner `SENTRY_DSN` dans `.env`, puis `dc up -d web worker beat`.

---

## 10. Mettre à jour l'application

À faire hors service : la coupure dure quelques secondes.

```bash
cd /opt/rotisserie
git fetch origin
git checkout <commit ou étiquette validé(e)>
VERSION=$(git rev-parse --short HEAD)
docker build -f docker/Dockerfile --target runtime --build-arg GIT_SHA=$VERSION -t rotisserie:$VERSION .

dc exec backup /scripts/backup.sh                       # sauvegarde juste avant
grep APP_VERSION .env                                   # noter la version actuelle (retour arrière)
sed -i "s/^APP_VERSION=.*/APP_VERSION=$VERSION/" .env
dc run --rm migrate
dc up -d web worker beat backup
curl -s https://DOMAINE/health/
```

Puis vérifier un parcours réel : connexion d'un opérateur, saisie d'une commande, affichage en
cuisine en moins de 3 s.

**Revenir en arrière** : remettre l'ancienne valeur de `APP_VERSION` dans `.env`, puis
`dc up -d web worker beat`. Si la nouvelle version avait des migrations, l'ancienne peut ne plus
fonctionner avec la base : restaurer la sauvegarde faite juste avant (`docs/SAUVEGARDES.md`,
« Restaurer »). Ne jamais annuler une migration à la main en production.

Ménage des anciennes images (garder les 3 dernières) : `docker image ls rotisserie`, puis
`docker image rm rotisserie:<ancien commit>`.

---

## 11. Vérifications avant l'ouverture

- [ ] `https://DOMAINE/health/` → `ok` partout ; moniteur UptimeRobot actif et alerte testée.
- [ ] `https://IP_DU_VPS/` répond 403 (pas d'accès direct sans Cloudflare ; en HTTP, simple redirection vers HTTPS).
- [ ] Gérant : connexion mot de passe + 2FA, code du gérant défini.
- [ ] Paramètres vérifiés avec le gérant (raison sociale, RCCM, NCC, seuils, horaires, messages).
- [ ] Catalogue et prix par canal vérifiés.
- [ ] Tous les terminaux enregistrés ; chaque membre de l'équipe s'est connecté et a choisi son PIN.
- [ ] Commande de test de bout en bout : saisie → cuisine → livraison → paiement → justificatif
      (PDF et lien WhatsApp), puis annulation avec motif.
- [ ] Journal d'audit : la colonne IP montre l'adresse publique réelle (comparer avec
      `https://ifconfig.me` depuis le même poste), pas une adresse Cloudflare.
- [ ] Première sauvegarde et test de restauration réussis ; copie hors région présente.
- [ ] Mode papier : le gérant sait déclarer une panne et ressaisir des bons (`/ressaisie/`).
- [ ] Ce dépôt ne contient aucun secret ; le mot de passe SMTP exposé le 14/12 a été révoqué.

---

## 12. Dépannage

| Symptôme | Cause probable | Que faire |
|---|---|---|
| Erreur 400 « Bad Request » | `DOMAINE` absent de `DJANGO_ALLOWED_HOSTS` | corriger `.env`, `dc up -d web` |
| « Échec de la vérification CSRF » | `DJANGO_CSRF_TRUSTED_ORIGINS` manquant ou sans `https://` | corriger `.env`, `dc up -d web` |
| Boucle de redirections | Cloudflare en mode « Flexible » | passer en « Full (strict) » |
| 403 Nginx pour tout le monde | `cloudflare-allow.conf` vide ou absent | `sudo /usr/local/bin/cloudflare-allow` |
| Écrans en direct figés (pas de mise à jour < 3 s) | WebSockets désactivés dans Cloudflare, ou bloc `/ws/` absent | vérifier § 3.5 et § 6 ; les écrans se rafraîchissent quand même toutes les 20 s |
| « Terminal non enregistré » sur un poste | cookie du poste absent (navigateur réinitialisé, poste désactivé) | le gérant réenregistre le terminal (§ 8.4) |
| `/health/` : `"backup": "error"` | pas de sauvegarde depuis plus de 2 h | `dc logs backup`, `dc exec backup cat /backups/backup.log` |
| Conteneur web « unhealthy » | `/health/` en erreur (voir ligne précédente) ou application arrêtée | `dc logs --tail=100 web` |
| Photos du catalogue absentes | droits du dossier `media/` | `sudo chown -R 1000:1000 /opt/rotisserie/media` |
| PDF des justificatifs indisponible | bibliothèques WeasyPrint | elles sont dans l'image : reconstruire l'image (§ 4) |

Commandes utiles : `dc ps`, `dc logs -f --tail=100 web`, `dc restart web`,
`dc exec web python manage.py shell`, `dc exec db psql -U rotisserie rotisserie`.

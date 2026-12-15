# Déploiement en production · Tasty Roasty (lot 1)

Procédure pas à pas pour installer l'application sur le VPS de production (Hostinger), derrière
Cloudflare et Nginx, puis la mettre à jour. Elle a été appliquée le 15/12/2026 sur le VPS de
production (Debian 13) : voir le journal au § 13 et les points « Vécu » dans le texte. Le serveur de test se monte de la même façon, sur un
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
| VPS | Debian 13 ou Ubuntu 24.04 LTS, 2 vCPU, 4 Go de RAM, 40 Go de disque au minimum (VPS de prod : Debian 13, 2 vCPU, 8 Go, 99 Go) |
| Domaine | géré par Cloudflare (DNS chez Cloudflare) |
| Accès | clé SSH de l'administrateur, compte Cloudflare, accès au dépôt GitHub |
| Comptes externes | SMTP pour les e-mails, UptimeRobot (supervision), Sentry (facultatif), stockage hors région pour les sauvegardes (S3 ou équivalent) |
| Créneau | hors service (la mise en route complète prend environ 2 h) |

---

## 2. Préparer le serveur (une seule fois)

Tout ce paragraphe se fait en `root` (première connexion). L'image Debian 13 de Hostinger est
minimale : ni `sudo`, ni pare-feu, ni Docker, fuseau UTC.

```bash
export DEBIAN_FRONTEND=noninteractive
timedatectl set-timezone Africa/Abidjan
apt-get update && apt-get upgrade -y
apt-get install -y sudo git curl ca-certificates ufw fail2ban python3-systemd \
                   unattended-upgrades rclone nginx

# Mises à jour de sécurité automatiques
printf 'APT::Periodic::Update-Package-Lists "1";\nAPT::Periodic::Unattended-Upgrade "1";\n' \
  > /etc/apt/apt.conf.d/20auto-upgrades

# Compte d'exploitation « deploy » : clé SSH seulement, pas de mot de passe (donc sudo sans mot de passe)
adduser --disabled-password --gecos "" deploy
usermod -aG sudo deploy
install -d -m 700 -o deploy -g deploy /home/deploy/.ssh
echo "<clé publique de l'administrateur, ex. contenu de ~/.ssh/id_ed25519.pub>" >> /home/deploy/.ssh/authorized_keys
chown deploy:deploy /home/deploy/.ssh/authorized_keys && chmod 600 /home/deploy/.ssh/authorized_keys
echo 'deploy ALL=(ALL) NOPASSWD:ALL' > /etc/sudoers.d/deploy && chmod 440 /etc/sudoers.d/deploy
visudo -cf /etc/sudoers.d/deploy

# systemd-resolved écoute LLMNR (port 5355) sur toutes les interfaces : inutile, on le coupe
mkdir -p /etc/systemd/resolved.conf.d
printf '[Resolve]\nLLMNR=no\nMulticastDNS=no\n' > /etc/systemd/resolved.conf.d/no-llmnr.conf
systemctl restart systemd-resolved

# fail2ban : Debian 13 n'a pas /var/log/auth.log, il lit le journal systemd
printf '[DEFAULT]\nbackend = systemd\nbantime = 1h\nfindtime = 10m\nmaxretry = 5\n\n[sshd]\nenabled = true\n' \
  > /etc/fail2ban/jail.local
systemctl enable --now fail2ban && systemctl restart fail2ban

# Nginx installé mais sans site tant que le domaine n'est pas prêt (§ 6)
rm -f /etc/nginx/sites-enabled/default && systemctl reload nginx

# Pare-feu : SSH seulement ; 80 et 443 s'ouvrent à l'étape du domaine (§ 6)
ufw default deny incoming && ufw default allow outgoing
ufw allow OpenSSH
ufw --force enable

# Docker (dépôt officiel, Debian 13 pris en charge) et rotation des journaux des conteneurs
curl -fsSL https://get.docker.com | sh
echo '{"log-driver":"json-file","log-opts":{"max-size":"10m","max-file":"5"}}' > /etc/docker/daemon.json
systemctl restart docker
usermod -aG docker deploy
```

Vérifier depuis le poste de l'administrateur que `ssh deploy@IP_DU_VPS` fonctionne **et** que
`sudo -n true` passe. Ensuite seulement, fermer l'accès root et les mots de passe :

```bash
sed -i 's/^#\?PasswordAuthentication.*/PasswordAuthentication no/; s/^#\?PermitRootLogin.*/PermitRootLogin no/' /etc/ssh/sshd_config
sshd -t && systemctl restart ssh
```

En cas d'erreur, la console web de Hostinger (VPS → Console) permet toujours de se reconnecter.

Contrôle : `ss -tlnp` ne montre que `:22` sur l'extérieur (puis `:80` et `:443` avec Nginx) ;
`127.0.0.1:8000` apparaîtra au § 7.

> Docker contourne `ufw` pour les ports qu'il publie. Ici, seul le port 8000 est publié, et
> uniquement sur `127.0.0.1` : la base et Redis ne sont joignables que par les conteneurs.

> **Vécu (15/12)** : l'hébergeur avait déjà créé deux comptes, dont un avec l'UID 1000, celui de
> l'utilisateur `app` des conteneurs. Ce compte peut donc écrire dans `media/`. Vérifier avec
> `getent passwd 1000` ; si le compte est inutile, le supprimer (`deluser --remove-home <compte>`).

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
mkdir -p media && sudo chown 1000:1000 media && sudo chmod 755 media
```

L'image est construite sur le serveur, à partir du commit choisi, et étiquetée avec ce commit. Les
versions précédentes restent disponibles pour revenir en arrière (§ 10).

---

## 5. Fichier `.env`

Le fichier `/opt/rotisserie/.env` contient tous les secrets. **Il n'est jamais commité** (ignoré par
git) et n'est lisible que par `deploy`.

```bash
cd /opt/rotisserie
umask 077                                                        # .env lisible par deploy seulement
openssl rand -base64 48 | tr -d '\n/+=' | cut -c1-60            # → DJANGO_SECRET_KEY
openssl rand -hex 24                                             # → POSTGRES_PASSWORD
nano .env
chmod 600 .env
```

Générer les secrets **sur le serveur** : ils ne doivent jamais passer par un e-mail, une
messagerie ou un poste de travail. Contenu (remplacer chaque `<…>`) :

```ini
# --- Version déployée (étiquette de l'image construite au § 4)
APP_VERSION=<commit>

# --- Django
ENV_NAME=prod                                   # test sur le serveur de test
DJANGO_SECRET_KEY=<50 caractères aléatoires>
DJANGO_ALLOWED_HOSTS=DOMAINE                    # vide tant que le domaine n'est pas prêt
DJANGO_CSRF_TRUSTED_ORIGINS=https://DOMAINE     # idem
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

**Le `.env` n'est pas dans les sauvegardes** (elles ne couvrent que la base et les médias). Sans
lui, la base n'est plus accessible (mot de passe) et toutes les sessions tombent (clé). Juste après
sa création, et après chaque modification :

```bash
sudo install -m 600 -o root -g root .env /root/rotisserie.env.secours   # copie sur le serveur
```

…et en garder une copie dans le gestionnaire de mots de passe du prestataire.

Pour modifier une valeur : copie d'abord, modification, puis contrôle avant de redémarrer.

```bash
cp -p .env .env.avant && sed -i 's/^CLE=.*/CLE=valeur/' .env
grep -c . .env && docker compose -f compose.prod.yaml config -q && rm .env.avant
```

> **Vécu (15/12) · `.env` vidé** : le fichier s'est retrouvé vide pendant une modification de
> `SECURE_SSL_REDIRECT`. La commande utilisée, rejouée, ne vide rien ; d'autres sessions
> (root, console) modifiaient le même fichier au même moment : **une seule personne modifie le
> `.env` à la fois**. Les conteneurs encore démarrés
> gardaient les valeurs : le fichier a été reconstruit sur le serveur, sans afficher les secrets,
> depuis `docker inspect rotisserie-web-1 --format '{{range .Config.Env}}{{println .}}{{end}}'`.
> **Ne redémarrer aucun conteneur** tant que le `.env` n'est pas rétabli : ce serait perdre cette
> dernière copie.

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
sudo ufw allow 80,443/tcp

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

Le site s'active seulement une fois le certificat d'origine en place (§ 3) : sans lui,
`nginx -t` échoue. Renseigner aussi `DJANGO_ALLOWED_HOSTS` et `DJANGO_CSRF_TRUSTED_ORIGINS` dans
`.env`, puis `dc up -d web`.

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

> **Vécu (15/12)** : dans un script envoyé par `ssh … 'bash -s' <<EOF`, `docker compose exec` et
> `run` lisent l'entrée standard et « avalent » la suite du script, qui s'arrête sans erreur.
> Ajouter `</dev/null` à ces commandes (ex. `dc() { docker compose -f compose.prod.yaml "$@" </dev/null; }`).
> Sans domaine, l'application se vérifie sur le serveur en simulant Nginx :
> `curl -s -o /dev/null -w "%{http_code}\n" -H "Host: localhost" -H "X-Forwarded-Proto: https" http://127.0.0.1:8000/connexion/`
> → `403` (écran « Terminal non enregistré », comportement attendu).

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
  settings_app.channel settings_app.deliveryzone \
  settings_app.neighborhood settings_app.reason settings_app.openinghours \
  settings_app.messagetemplate accounts.workstation \
  --indent 1 -o reference.json
scp reference.json deploy@IP_DU_VPS:/tmp/
```

Sur le serveur, **sur une base vide** :

```bash
dc cp /tmp/reference.json web:/tmp/reference.json
dc exec web python manage.py loaddata /tmp/reference.json        # « Installed 64 object(s) »
dc exec -u root web rm /tmp/reference.json                       # copié en root dans le conteneur
rm /tmp/reference.json
```

Les informations de l'entreprise (`settings_app.businesssettings` : raison sociale, RCCM, NCC,
adresse, seuils) ne sont **pas** copiées : celles de la maquette sont fictives, et elles sont figées
dans chaque justificatif émis. Le gérant les saisit dans **Paramètres** avant la première commande,
et vérifie aussi les zones, frais de livraison, horaires et textes des messages.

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

---

## 13. Journal des déploiements

### 15/12/2026 · installation du VPS de production (version `dc1598f`)

Fait :

- Système (§ 2) : Debian 13 à jour, fuseau Africa/Abidjan, mises à jour automatiques, compte
  `deploy` par clé SSH, fail2ban (SSH), LLMNR coupé, pare-feu `ufw` : SSH seulement.
- Docker 29 et Compose 5 ; code `dev_rotisserie` dans `/opt/rotisserie`, image construite sur le
  serveur (§ 4) ; `.env` généré sur le serveur, droits 600 (§ 5).
- Pile démarrée (§ 7) : migrations, `check --deploy` sans avertissement, web « healthy »,
  `/health/` = ok (base, Redis, sauvegarde), première sauvegarde et test de restauration réussis,
  `seed_demo` refusé. Ports ouverts : 22 seulement ; l'application écoute sur `127.0.0.1:8000`.
- Données de référence chargées (§ 8.1) : 5 canaux, zones et quartiers, motifs, horaires,
  4 modèles de messages, 5 postes (64 objets).
- Nginx : site copié dans `sites-available` (non activé), liste Cloudflare et tâche mensuelle
  en place (§ 6).

Accès de test sans domaine (**provisoire**) : `https://IP_DU_VPS/` par un site Nginx
`rotisserie-ip` avec un certificat auto-signé (`/etc/ssl/rotisserie-test/`, 90 jours), réservé à
l'IP du testeur (Nginx `allow` + règle `ufw` « tests avant domaine »). Dans `.env` :
`DJANGO_ALLOWED_HOSTS` et `DJANGO_CSRF_TRUSTED_ORIGINS` sur l'IP, `TRUSTED_PROXY_COUNT=1`
(Nginx seul). Si l'IP du testeur change : mettre à jour le site Nginx et la règle `ufw`.
À l'étape du domaine : supprimer le site `rotisserie-ip` et la règle `ufw`, remettre
`TRUSTED_PROXY_COUNT=2` et les valeurs du domaine.

Incident : `.env` vidé puis reconstruit depuis le conteneur web (voir § 5) ; copie de secours
root créée.

Temps réel : « Connexion temps réel interrompue · reconnexion… » sur les écrans en direct.
`redis-py` 8 coupe les lectures après 5 s, la durée exacte de l'attente de Channels : chaque
WebSocket plantait au bout de 5 s. Corrigé (`socket_timeout` 30 s dans `CHANNEL_LAYERS`).

Corrigé pendant le déploiement : `check --deploy` échouait sur un avertissement drf-spectacular
(`MethodEnum`) ; corrigé dans `config/settings/base.py` (commit `dc1598f`).

**Données de test chargées en prod (15/12, à la demande du client)** : `seed_demo` lancé une fois
avec les réglages de dev (refusé par ceux de prod) :

```bash
dc run --rm -e DJANGO_SETTINGS_MODULE=config.settings.dev -e DJANGO_DEBUG=false web python manage.py seed_demo
```

Catalogue de la maquette, 8 clients, 18 commandes, comptes d'équipe au PIN `1234`, informations de
l'entreprise fictives. Le gérant de démo `akissi` a été **désactivé** juste après (son code gérant
`0000` validerait des remises depuis n'importe quel poste).

Reste à faire, dans cet ordre :

0. **Avant l'ouverture, vider la base** : commandes, justificatifs et audit de test ne se
   suppriment pas un par un (triggers), et les numéros de justificatifs doivent repartir de 1.
   ```bash
   dc exec backup /scripts/backup.sh                      # trace de la période de test
   dc stop web worker beat
   dc exec db psql -U rotisserie -d rotisserie -c "DROP SCHEMA public CASCADE; CREATE SCHEMA public;"
   dc run --rm migrate
   dc up -d web worker beat
   ```
   Puis refaire § 8 en entier : données de référence (§ 8.1), gérant et 2FA (§ 8.2), compte
   technique (§ 8.3), équipe et **réenregistrement de tous les terminaux** (§ 8.4), Paramètres.
   Les médias de test (`media/catalog/`) se suppriment à la main si le catalogue réel diffère.
1. **Domaine** : DNS et certificat d'origine Cloudflare (§ 3), puis `DJANGO_ALLOWED_HOSTS`,
   `DJANGO_CSRF_TRUSTED_ORIGINS`, `TRUSTED_PROXY_COUNT=2`, activation du site Nginx et
   ouverture de 80/443 (§ 6) ; retrait de l'accès provisoire par l'IP (ci-dessus).
2. **SMTP** : compte dédié à l'application dans `.env` (§ 5). Le mot de passe SMTP ajouté le
   15/12 est celui exposé sur GitHub le 14/12 : le révoquer et en créer un nouveau.
3. **Gérant** : compte, 2FA et code du gérant (§ 8.2), puis **Paramètres** (raison sociale, RCCM,
   NCC, seuils) avant toute commande.
4. **Équipe, catalogue, terminaux** (§ 8.4).
5. **Supervision et sauvegardes hors région** chiffrées (§ 9).
6. **Durcissement SSH** : fermer root et les mots de passe une fois `deploy` validé (§ 2) ;
   traiter le compte UID 1000 laissé par l'hébergeur.
7. Liste de vérifications du § 11, puis ouverture.

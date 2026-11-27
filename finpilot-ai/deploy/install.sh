#!/usr/bin/env bash
# FinPilot AI : installation / mise a jour complete sur Ubuntu, Debian ou Amazon Linux 2023 (EC2).
#
#   sudo bash deploy/install.sh
#   sudo EMAIL=vous@exemple.com bash deploy/install.sh     (active HTTPS Let's Encrypt)
#
# Variables facultatives :
#   DOMAIN     domaine public                      (defaut : audit.ladini.tech)
#   EMAIL      e-mail Let's Encrypt ; sa presence vaut acceptation des conditions de Let's Encrypt
#   AUTH_USER  identifiant de connexion            (defaut : finpilot)
#   AUTH_PASS  mot de passe de connexion           (defaut : genere et conserve dans /etc/finpilot/credentials.txt)
#
# Le script est idempotent : le relancer apres un "git pull" met l'application a jour.
# Les donnees (/var/lib/finpilot) ne sont jamais supprimees ni reinitialisees ; une sauvegarde de la base est
# faite avant chaque migration. Les migrations sont versionnees et non destructives.
set -euo pipefail

[ "$(id -u)" -eq 0 ] || exec sudo -E bash "$0" "$@"

DOMAIN="${DOMAIN:-audit.ladini.tech}"
EMAIL="${EMAIL:-}"
AUTH_USER="${AUTH_USER:-finpilot}"
AUTH_PASS="${AUTH_PASS:-}"

APP_USER=finpilot
BASE=/opt/finpilot
APP="$BASE/app"
VENV="$BASE/venv"
DATA=/var/lib/finpilot
BACKUPS=/var/backups/finpilot
CONF_DIR=/etc/finpilot
ENV_FILE="$CONF_DIR/finpilot.env"
CRED_FILE="$CONF_DIR/credentials.txt"
HTPASSWD=/etc/nginx/finpilot.htpasswd
REPO_DIR="$(cd "$(dirname "$0")/.." && pwd)"
BACKEND_PORT=8000
FRONTEND_PORT=3000

step() { printf '\n==> %s\n' "$*"; }
warn() { printf 'ATTENTION : %s\n' "$*" >&2; }
die() { printf 'ERREUR : %s\n' "$*" >&2; exit 1; }

# 1. Verifications ------------------------------------------------------------------------------
step "Verification du systeme"
if command -v apt-get >/dev/null; then PM=apt
elif command -v dnf >/dev/null; then PM=dnf   # Amazon Linux 2023, Fedora, RHEL
else die "Systeme non pris en charge (apt ou dnf requis : Ubuntu, Debian, Amazon Linux 2023)."; fi
[ -d "$REPO_DIR/backend" ] && [ -d "$REPO_DIR/frontend" ] || die "Lancez le script depuis le depot clone (dossier deploy/)."
case "$(readlink -f "$REPO_DIR")/" in
  "$BASE"/*) die "Ne clonez pas le depot dans $BASE (il est gere par le script) : clonez-le dans votre dossier personnel, par exemple ~/audit." ;;
esac

# 2. Paquets systeme ----------------------------------------------------------------------------
step "Installation des paquets systeme ($PM)"
PY=python3
if [ "$PM" = apt ]; then
  export DEBIAN_FRONTEND=noninteractive
  apt-get update -qq
  apt-get install -y -qq nginx python3 python3-venv python3-pip sqlite3 rsync curl ca-certificates \
    apache2-utils certbot openssl >/dev/null
  # OCR des factures scannees (facultatif : l'application fonctionne sans, en signalant « OCR indisponible »).
  apt-get install -y -qq tesseract-ocr tesseract-ocr-fra poppler-utils >/dev/null     || warn "OCR non installe (tesseract/poppler indisponibles) : les scans ne seront pas lus."
  WEB_GROUP=www-data
  NGINX_CONF=/etc/nginx/sites-available/finpilot
else
  PY=python3.12
  # curl existe deja (curl-minimal) : on ne l'installe pas pour eviter un conflit de paquets.
  dnf install -y -q nginx python3.12 python3.12-pip sqlite rsync httpd-tools openssl cronie >/dev/null
  systemctl enable --now crond >/dev/null 2>&1 || true
  # OCR facultatif : tesseract n'est pas dans les depots Amazon Linux 2023 ; installe s'il est disponible.
  dnf install -y -q tesseract tesseract-langpack-fra poppler-utils >/dev/null 2>&1     || warn "OCR non installe (tesseract absent des depots) : les scans ne seront pas lus. Preferez Ubuntu 24.04."
  WEB_GROUP=nginx
  NGINX_CONF=/etc/nginx/conf.d/finpilot.conf
  # SELinux (si actif) : autoriser nginx a joindre les services locaux.
  command -v setsebool >/dev/null && setsebool -P httpd_can_network_connect 1 2>/dev/null || true
  # certbot n'est pas dans les depots Amazon Linux : installation isolee dans un venv.
  if ! command -v certbot >/dev/null; then
    "$PY" -m venv /opt/certbot
    /opt/certbot/bin/pip install -q --upgrade pip certbot
    ln -sf /opt/certbot/bin/certbot /usr/local/bin/certbot
  fi
  printf '17 3 * * * root /usr/local/bin/certbot renew -q\n' > /etc/cron.d/certbot-renew
  chmod 644 /etc/cron.d/certbot-renew
fi
"$PY" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 12) else 1)' \
  || die "Python 3.12 minimum requis (Ubuntu 24.04 ou Amazon Linux 2023)."

node_major() { node -p 'process.versions.node.split(".")[0]' 2>/dev/null || echo 0; }
if [ "$(node_major)" -lt 20 ]; then
  step "Installation de Node.js 22 (NodeSource)"
  if [ "$PM" = apt ]; then
    curl -fsSL https://deb.nodesource.com/setup_22.x | bash - >/dev/null
    apt-get install -y -qq nodejs >/dev/null
  else
    curl -fsSL https://rpm.nodesource.com/setup_22.x | bash - >/dev/null
    dnf install -y -q nodejs >/dev/null
  fi
fi
[ "$(node_major)" -ge 20 ] || die "Node.js 20 minimum requis."

# Petite instance : la compilation de Next.js a besoin de memoire, on ajoute un swap si besoin.
MEM_KB="$(awk '/MemTotal/ {print $2}' /proc/meminfo)"
if [ "$MEM_KB" -lt 1800000 ] && [ -z "$(swapon --show --noheadings)" ] && [ ! -e /swapfile ]; then
  step "Memoire faible : creation d'un swap de 2 Go"
  fallocate -l 2G /swapfile && chmod 600 /swapfile && mkswap /swapfile >/dev/null && swapon /swapfile
  grep -q '^/swapfile' /etc/fstab || echo '/swapfile none swap sw 0 0' >> /etc/fstab
fi

# 3. Utilisateur, dossiers, code ----------------------------------------------------------------
step "Utilisateur et dossiers"
id "$APP_USER" >/dev/null 2>&1 || useradd --system --home-dir "$BASE" --shell /usr/sbin/nologin "$APP_USER"
mkdir -p "$BASE" "$DATA" "$BACKUPS" "$CONF_DIR"
chown "$APP_USER":"$APP_USER" "$BASE" "$DATA"
chmod 750 "$DATA" "$BACKUPS"

step "Copie du code vers $APP"
mkdir -p "$APP"
if [ "$(readlink -f "$REPO_DIR")" != "$(readlink -f "$APP")" ]; then
  rsync -a --delete \
    --exclude '.git' --exclude 'node_modules' --exclude '.next' --exclude '.venv' \
    --exclude '__pycache__' --exclude '*.egg-info' --exclude '.mypy_cache' --exclude '.ruff_cache' \
    --exclude '.pytest_cache' --exclude 'backend/data' --exclude 'backend/data-pilot' \
    --exclude '*.db' --exclude '.env' \
    "$REPO_DIR/" "$APP/"
fi
chown -R "$APP_USER":"$APP_USER" "$APP"
install -m 755 "$APP/deploy/backup.sh" /usr/local/bin/finpilot-backup

# 4. Configuration ------------------------------------------------------------------------------
if [ ! -f "$ENV_FILE" ]; then
  step "Creation de $ENV_FILE"
  cat > "$ENV_FILE" <<EOF
# Configuration FinPilot AI (variables FINPILOT_). Modifiable ; relancer : systemctl restart finpilot-backend
FINPILOT_DATA_DIR=$DATA
FINPILOT_HOST=127.0.0.1
FINPILOT_PORT=$BACKEND_PORT
FINPILOT_CORS_ORIGINS='["https://$DOMAIN","http://$DOMAIN"]'
FINPILOT_MAX_UPLOAD_MB=20
FINPILOT_LLM_TIMEOUT_S=60
FINPILOT_LLM_ALLOW_REMOTE=false
EOF
  chown root:"$APP_USER" "$ENV_FILE"
  chmod 640 "$ENV_FILE"
fi

# 5. Backend ------------------------------------------------------------------------------------
step "Backend : environnement Python et dependances"
run_app() { runuser -u "$APP_USER" -- env HOME="$BASE" "$@"; }
[ -x "$VENV/bin/python" ] || run_app "$PY" -m venv "$VENV"
run_app "$VENV/bin/pip" install -q --upgrade pip
run_app "$VENV/bin/pip" install -q -e "$APP/backend"

if [ -f "$DATA/finpilot.db" ]; then
  step "Sauvegarde de la base avant migration"
  FINPILOT_DATA_DIR="$DATA" BACKUP_DIR="$BACKUPS" LABEL=pre-update /usr/local/bin/finpilot-backup
fi
step "Migrations de la base (versionnees, non destructives)"
run_app bash -c 'set -a; . "$1"; set +a; cd "$0/backend" && "$2/bin/alembic" upgrade head' \
  "$APP" "$ENV_FILE" "$VENV"

# 6. Frontend -----------------------------------------------------------------------------------
step "Frontend : installation et compilation (quelques minutes)"
# Meme origine : le navigateur appelle /api, relaye par nginx vers le backend (pas de CORS).
run_app env NEXT_TELEMETRY_DISABLED=1 NEXT_PUBLIC_API_BASE=/api bash -c \
  'cd "$0/frontend" && npm ci --no-audit --no-fund --legacy-peer-deps && npm run build' "$APP"

# 7. Services systemd ---------------------------------------------------------------------------
step "Services systemd"
NODE_BIN="$(command -v node)"
cat > /etc/systemd/system/finpilot-backend.service <<EOF
[Unit]
Description=FinPilot AI - backend (FastAPI)
After=network.target

[Service]
User=$APP_USER
WorkingDirectory=$APP/backend
EnvironmentFile=$ENV_FILE
ExecStart=$VENV/bin/uvicorn app.main:app --host 127.0.0.1 --port $BACKEND_PORT --proxy-headers
Restart=always
RestartSec=3
NoNewPrivileges=true
PrivateTmp=true
ProtectHome=true

[Install]
WantedBy=multi-user.target
EOF
cat > /etc/systemd/system/finpilot-frontend.service <<EOF
[Unit]
Description=FinPilot AI - frontend (Next.js)
After=network.target finpilot-backend.service

[Service]
User=$APP_USER
WorkingDirectory=$APP/frontend
Environment=NODE_ENV=production
Environment=NEXT_TELEMETRY_DISABLED=1
ExecStart=$NODE_BIN $APP/frontend/node_modules/next/dist/bin/next start -p $FRONTEND_PORT -H 127.0.0.1
Restart=always
RestartSec=3
NoNewPrivileges=true
PrivateTmp=true
ProtectHome=true

[Install]
WantedBy=multi-user.target
EOF
systemctl daemon-reload
systemctl enable finpilot-backend finpilot-frontend >/dev/null 2>&1
systemctl restart finpilot-backend finpilot-frontend

# 8. Authentification (l'application n'a pas de comptes : un acces protege devant elle) -----------
step "Protection d'acces (authentification HTTP)"
NEW_PASS=""
if [ -n "$AUTH_PASS" ]; then
  NEW_PASS="$AUTH_PASS"
elif [ ! -f "$HTPASSWD" ] || [ ! -f "$CRED_FILE" ]; then
  NEW_PASS="$(openssl rand -base64 30 | tr -dc 'A-Za-z0-9' | cut -c1-20)"
fi
if [ -n "$NEW_PASS" ]; then
  htpasswd -bBc "$HTPASSWD" "$AUTH_USER" "$NEW_PASS" >/dev/null 2>&1
  printf 'identifiant : %s\nmot de passe : %s\n' "$AUTH_USER" "$NEW_PASS" > "$CRED_FILE"
  chmod 600 "$CRED_FILE"
fi
chown root:"$WEB_GROUP" "$HTPASSWD"
chmod 640 "$HTPASSWD"

# 9. nginx (+ HTTPS Let's Encrypt) --------------------------------------------------------------
write_nginx() {
  local https="$1"
  local common
  common="$(cat <<EOF
    client_max_body_size 25m;
    auth_basic "FinPilot AI";
    auth_basic_user_file $HTPASSWD;
    add_header X-Content-Type-Options nosniff always;
    add_header Referrer-Policy no-referrer always;

    location /api/ {
        proxy_pass http://127.0.0.1:$BACKEND_PORT;
        proxy_set_header Host \$host;
        proxy_set_header X-Forwarded-For \$proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto \$scheme;
        proxy_read_timeout 300s;
    }
    location / {
        proxy_pass http://127.0.0.1:$FRONTEND_PORT;
        proxy_set_header Host \$host;
        proxy_set_header X-Forwarded-For \$proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto \$scheme;
    }
EOF
)"
  if [ "$https" = "yes" ]; then
    cat > "$NGINX_CONF" <<EOF
server {
    listen 80;
    listen [::]:80;
    server_name $DOMAIN;
    location /.well-known/acme-challenge/ { root /var/www/certbot; auth_basic off; }
    location / { return 301 https://\$host\$request_uri; }
}
server {
    listen 443 ssl http2;
    listen [::]:443 ssl http2;
    server_name $DOMAIN;
    ssl_certificate /etc/letsencrypt/live/$DOMAIN/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/$DOMAIN/privkey.pem;
    ssl_protocols TLSv1.2 TLSv1.3;
    add_header Strict-Transport-Security "max-age=31536000" always;
$common
}
EOF
  else
    cat > "$NGINX_CONF" <<EOF
server {
    listen 80;
    listen [::]:80;
    server_name $DOMAIN;
    location /.well-known/acme-challenge/ { root /var/www/certbot; auth_basic off; }
$common
}
EOF
  fi
  if [ "$PM" = apt ]; then ln -sf "$NGINX_CONF" /etc/nginx/sites-enabled/finpilot; rm -f /etc/nginx/sites-enabled/default; fi
  nginx -t >/dev/null 2>&1 || { nginx -t; die "Configuration nginx invalide."; }
  systemctl enable nginx >/dev/null 2>&1
  systemctl reload nginx 2>/dev/null || systemctl restart nginx
}

step "nginx"
mkdir -p /var/www/certbot
CERT="/etc/letsencrypt/live/$DOMAIN/fullchain.pem"
HTTPS=no
[ -f "$CERT" ] && HTTPS=yes
write_nginx "$HTTPS"

if [ "$HTTPS" = "no" ] && [ -n "$EMAIL" ]; then
  step "Certificat HTTPS Let's Encrypt pour $DOMAIN"
  PUBLIC_IP="$(curl -fsS --max-time 5 https://checkip.amazonaws.com 2>/dev/null || true)"
  DNS_IP="$(getent ahostsv4 "$DOMAIN" 2>/dev/null | awk '{print $1; exit}')"
  if [ -n "$PUBLIC_IP" ] && [ "$PUBLIC_IP" != "$DNS_IP" ]; then
    warn "$DOMAIN pointe vers '${DNS_IP:-rien}' et ce serveur est '$PUBLIC_IP' : configurez l'enregistrement DNS A."
  fi
  if certbot certonly --webroot -w /var/www/certbot -d "$DOMAIN" -m "$EMAIL" \
       --agree-tos --no-eff-email --non-interactive; then
    mkdir -p /etc/letsencrypt/renewal-hooks/deploy
    printf '#!/bin/sh\nsystemctl reload nginx\n' > /etc/letsencrypt/renewal-hooks/deploy/finpilot-nginx
    chmod 755 /etc/letsencrypt/renewal-hooks/deploy/finpilot-nginx
    HTTPS=yes
    write_nginx yes
  else
    warn "Certificat non obtenu (DNS pas encore propage ? port 80 ferme dans le groupe de securite ?)."
    warn "Corrigez puis relancez : sudo EMAIL=$EMAIL bash deploy/install.sh"
  fi
fi

# 10. Sauvegarde quotidienne --------------------------------------------------------------------
step "Sauvegarde quotidienne (02h30)"
cat > /etc/cron.d/finpilot-backup <<EOF
30 2 * * * root FINPILOT_DATA_DIR=$DATA BACKUP_DIR=$BACKUPS LABEL=daily /usr/local/bin/finpilot-backup >> /var/log/finpilot-backup.log 2>&1
EOF
chmod 644 /etc/cron.d/finpilot-backup

# 11. Verification ------------------------------------------------------------------------------
step "Verification"
ok=1
wait_http() { # url, attendu(s) separes par |, hote facultatif
  local i code
  for i in $(seq 1 40); do
    code="$(curl -s -o /dev/null -w "%{http_code}" --max-time 5 ${3:+-H "Host: $3"} "$1" || true)"
    case "|$2|" in *"|$code|"*) return 0 ;; esac
    sleep 2
  done
  return 1
}
if wait_http "http://127.0.0.1:$BACKEND_PORT/api/health" 200; then echo "backend  : OK"; else echo "backend  : ECHEC (journalctl -u finpilot-backend)"; ok=0; fi
if wait_http "http://127.0.0.1:$FRONTEND_PORT/" 200; then echo "frontend : OK"; else echo "frontend : ECHEC (journalctl -u finpilot-frontend)"; ok=0; fi
if wait_http "http://127.0.0.1/api/health" "200|301|401" "$DOMAIN"; then echo "nginx    : OK"; else echo "nginx    : ECHEC"; ok=0; fi

SCHEME=http
[ "$HTTPS" = "yes" ] && SCHEME=https
printf '\n'
if [ "$ok" -eq 1 ]; then echo "FinPilot AI est installe."; else echo "Installation terminee avec des erreurs (voir ci-dessus)."; fi
echo "Adresse        : $SCHEME://$DOMAIN"
if [ -n "$NEW_PASS" ]; then
  echo "Identifiant    : $AUTH_USER"
  echo "Mot de passe   : $NEW_PASS   (aussi dans $CRED_FILE, lisible par root seulement)"
else
  echo "Identifiants   : $CRED_FILE"
fi
[ "$HTTPS" = "yes" ] || warn "HTTPS inactif : le mot de passe circule en clair. Relancez avec EMAIL=vous@exemple.com des que le DNS pointe ici."
echo "Donnees        : $DATA (sauvegardes : $BACKUPS)"
echo "Mise a jour    : git pull && sudo bash deploy/install.sh"
echo "Journaux       : journalctl -u finpilot-backend -f   |   journalctl -u finpilot-frontend -f"
[ "$ok" -eq 1 ]

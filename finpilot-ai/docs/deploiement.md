# Déploiement sur un serveur (EC2 Ubuntu)

Une commande installe, configure et démarre tout. Cibles : **Ubuntu 24.04 / Debian** (apt) et **Amazon Linux 2023** (dnf, utilisateur `ec2-user`). Ne pas cloner le dépôt dans `/opt/finpilot` (dossier géré par le script) : le cloner dans votre dossier personnel.

## Avant de lancer
1. **DNS** : un enregistrement `A` de `audit.ladini.tech` vers l'IP publique de l'EC2 (idéalement une Elastic IP).
2. **Groupe de sécurité** : ouvrir les ports **80** et **443** (et 22 pour l'administration). Ne **pas** ouvrir 3000 ni 8000 : ils n'écoutent que sur `127.0.0.1`.
3. Instance conseillée : 2 Go de RAM (sur moins, un swap de 2 Go est créé pour la compilation).

## Installation
```bash
git clone https://github.com/IDOEFRAIM/audit.git
cd audit/finpilot-ai
sudo EMAIL=vous@exemple.com bash deploy/install.sh
```
`EMAIL` active le HTTPS Let's Encrypt (sa présence vaut acceptation des conditions de Let's Encrypt). Sans lui, l'application est servie en HTTP : **à éviter**, le mot de passe circulerait en clair. Si le DNS n'est pas encore propagé, l'installation réussit en HTTP ; relancez la même commande plus tard pour obtenir le certificat.

Le script affiche à la fin l'adresse, l'identifiant et un **mot de passe généré** (aussi dans `/etc/finpilot/credentials.txt`, lisible par root seulement). Pour imposer le vôtre : `AUTH_USER=... AUTH_PASS=... sudo -E bash deploy/install.sh`.

## Ce que fait le script
| Étape | Détail |
|---|---|
| Paquets | nginx, Python 3.12, Node.js 22, sqlite3, certbot… |
| Code | copié dans `/opt/finpilot/app` (utilisateur système `finpilot`) |
| Backend | venv `/opt/finpilot/venv`, migrations Alembic, service `finpilot-backend` (uvicorn, 127.0.0.1:8000) |
| Frontend | `npm ci` + `next build` avec `NEXT_PUBLIC_API_BASE=/api`, service `finpilot-frontend` (127.0.0.1:3000) |
| nginx | `/api/` → backend, `/` → frontend, authentification HTTP sur tout, envoi de fichiers jusqu'à 25 Mo, HTTPS + redirection |
| Données | `/var/lib/finpilot` (base et pièces déposées), hors du code : une mise à jour n'y touche pas |
| Sauvegardes | chaque nuit à 02h30 et avant chaque migration, dans `/var/backups/finpilot` ; purge au-delà de 90 jours (`KEEP_DAYS`, `0` = jamais) |

**Pourquoi une authentification nginx ?** FinPilot AI est conçu local et mono-utilisateur : il n'a ni comptes ni droits. Exposé sur Internet sans protection, n'importe qui lirait les données comptables. Le mot de passe nginx est donc **obligatoire** ; c'est un identifiant partagé, pas une gestion d'utilisateurs. Pour plusieurs comptables avec traçabilité individuelle, il faudra développer de vrais comptes.

## Mise à jour
```bash
cd audit && git pull && sudo bash finpilot-ai/deploy/install.sh
```
Le script est idempotent : il sauvegarde la base, applique les migrations (versionnées, non destructives), recompile et redémarre. Les données, le certificat et le mot de passe sont conservés.

## Exploitation
```bash
systemctl status finpilot-backend finpilot-frontend nginx
journalctl -u finpilot-backend -f          # journaux backend
sudo finpilot-backup                       # sauvegarde immédiate
sudo cat /etc/finpilot/credentials.txt     # identifiants
sudo nano /etc/finpilot/finpilot.env && sudo systemctl restart finpilot-backend   # configuration
```

### Restaurer une sauvegarde
```bash
sudo systemctl stop finpilot-backend
sudo cp /var/backups/finpilot/<dossier>/finpilot.db /var/lib/finpilot/finpilot.db
sudo chown finpilot:finpilot /var/lib/finpilot/finpilot.db
sudo systemctl start finpilot-backend
```
Pièces déposées : `uploads.tar.gz` de la même sauvegarde, à extraire dans `/var/lib/finpilot/`.

## Limites à connaître
- L'assistant IA (LLM) est **facultatif** et n'est pas installé : le serveur ne télécharge aucun modèle. Sans lui, l'analyste déterministe fonctionne.
- Une seule instance du backend (SQLite) : pas de montée en charge horizontale.
- Le script n'a pas été exécuté sur un vrai serveur avant sa livraison : le premier déploiement est le vrai test. En cas d'échec, `journalctl` et le message affiché indiquent l'étape.
- Les données saisies par de vrais comptables sont confidentielles : ne jamais les versionner dans Git.

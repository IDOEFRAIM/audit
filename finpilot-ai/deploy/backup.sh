#!/usr/bin/env bash
# Sauvegarde coherente des donnees FinPilot AI : base SQLite (API de sauvegarde, sure meme en service)
# et fichiers deposes (uploads). Installe sous /usr/local/bin/finpilot-backup par install.sh.
#
# Variables : FINPILOT_DATA_DIR (defaut /var/lib/finpilot), BACKUP_DIR (defaut /var/backups/finpilot),
#             LABEL (suffixe du dossier), KEEP_DAYS (defaut 90 ; 0 = ne jamais purger).
# Restauration : systemctl stop finpilot-backend ; copier finpilot.db dans /var/lib/finpilot/ ; redemarrer.
set -euo pipefail
DATA="${FINPILOT_DATA_DIR:-/var/lib/finpilot}"
DEST_ROOT="${BACKUP_DIR:-/var/backups/finpilot}"
LABEL="${LABEL:-manual}"
KEEP_DAYS="${KEEP_DAYS:-90}"

[ -f "$DATA/finpilot.db" ] || { echo "Aucune base dans $DATA : rien a sauvegarder."; exit 0; }
DEST="$DEST_ROOT/$(date +%Y%m%d-%H%M%S)-$LABEL"
mkdir -p "$DEST"
sqlite3 "$DATA/finpilot.db" ".backup '$DEST/finpilot.db'"
[ "$(sqlite3 "$DEST/finpilot.db" 'PRAGMA integrity_check;')" = "ok" ] || { echo "Base sauvegardee corrompue !" >&2; exit 1; }
[ -d "$DATA/uploads" ] && tar -czf "$DEST/uploads.tar.gz" -C "$DATA" uploads
chmod -R go-rwx "$DEST"
echo "Sauvegarde : $DEST"

if [ "$KEEP_DAYS" -gt 0 ]; then
  find "$DEST_ROOT" -mindepth 1 -maxdepth 1 -type d -mtime +"$KEEP_DAYS" -exec rm -rf {} + 2>/dev/null || true
fi

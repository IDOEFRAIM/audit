"""Sauvegarde cohérente du dossier de données (base SQLite + fichiers importés + pièces), sans rien supprimer.

Usage (depuis WSL) : python pilot/backup.py [dossier_de_données]
Par défaut : backend/data-pilot -> backend/data-pilot.bak-AAAAMMJJ-HHMMSS (ignoré par Git : *.bak*).
La base est copiée avec l'API de sauvegarde de SQLite : le résultat est cohérent même si le serveur tourne.
"""

import shutil
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

root = Path(__file__).resolve().parents[1]
src = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else root / "backend" / "data-pilot"
if not src.is_dir():
    sys.exit(f"Dossier de données introuvable : {src}")
dest = src.with_name(f"{src.name}.bak-{datetime.now():%Y%m%d-%H%M%S}")
shutil.copytree(src, dest, ignore=shutil.ignore_patterns("finpilot.db", "finpilot.db-*", "*.bak*"))
db = src / "finpilot.db"
if db.exists():
    with sqlite3.connect(db) as a, sqlite3.connect(dest / "finpilot.db") as b:
        a.backup(b)
    with sqlite3.connect(dest / "finpilot.db") as c:
        ok = c.execute("PRAGMA integrity_check").fetchone()[0]
    if ok != "ok":
        sys.exit(f"Sauvegarde créée mais contrôle d'intégrité en échec : {ok} ({dest})")
files = sum(1 for p in dest.rglob("*") if p.is_file())
print(f"Sauvegarde : {dest} ({files} fichier(s), base vérifiée)")

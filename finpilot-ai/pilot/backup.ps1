# Sauvegarde des données du pilote (base + fichiers + pièces) dans backend\data-pilot.bak-<date>. Ne supprime rien.
# Usage : powershell -NoProfile -File pilot\backup.ps1     (à faire avant chaque session de test)
param([string]$Distro = "Ubuntu")
$root = Split-Path $PSScriptRoot -Parent
$wslRoot = (wsl -d $Distro -- wslpath -a ($root -replace '\\', '/')).Trim()
wsl -d $Distro -- bash -c "cd '$wslRoot' && ~/.venvs/finpilot/bin/python -I pilot/backup.py"

# Arrête FinPilot AI (version test) : frontend (port 3001) et backend (port 8001). Ne supprime aucune donnée.
# Usage : powershell -NoProfile -File pilot\stop.ps1
param([string]$Distro = "Ubuntu")
$conn = Get-NetTCPConnection -LocalPort 3001 -State Listen -ErrorAction SilentlyContinue
foreach ($c in $conn) { Stop-Process -Id $c.OwningProcess -Force -ErrorAction SilentlyContinue }
# Le backend du pilote est le seul uvicorn lancé avec le port 8001.
wsl -d $Distro -- pkill -f "[u]vicorn app.main:app --host 127.0.0.1 --port 8001"
Write-Host "FinPilot AI arrêté (les données dans backend\data-pilot sont conservées)."

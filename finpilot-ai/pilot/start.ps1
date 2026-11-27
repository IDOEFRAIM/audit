# Lance FinPilot AI (version test) en une commande : backend (WSL, port 8001) + frontend (port 3001).
# Usage : powershell -NoProfile -File pilot\start.ps1          (ajouter -SkipBuild pour réutiliser le build)
# Journaux : pilot\out\backend.log et pilot\out\frontend.log. Arrêt : pilot\stop.ps1. Sauvegarde : pilot\backup.ps1.
param([switch]$SkipBuild, [string]$Distro = "Ubuntu")
$ErrorActionPreference = "Stop"
$root = Split-Path $PSScriptRoot -Parent
New-Item -ItemType Directory -Force (Join-Path $PSScriptRoot "out") | Out-Null

function Test-Port($port) {
    try { (Invoke-WebRequest "http://127.0.0.1:$port" -UseBasicParsing -TimeoutSec 3) | Out-Null; $true } catch { $_.Exception.Response -ne $null }
}

if (-not (Get-Command wsl -ErrorAction SilentlyContinue)) { throw "WSL est requis (voir README : prérequis)." }
$wslRoot = (wsl -d $Distro -- wslpath -a ($root -replace '\\', '/')).Trim()
if (-not $wslRoot) { throw "Distribution WSL '$Distro' introuvable (paramètre -Distro)." }

if (Test-Port 8001) { Write-Host "Backend déjà lancé (8001)." }
else {
    Write-Host "Démarrage du backend…"
    Start-Process wsl -WindowStyle Hidden -ArgumentList @("-d", $Distro, "--", "bash", "-c", "bash '$wslRoot/pilot/run-backend.sh' > '$wslRoot/pilot/out/backend.log' 2>&1")
    for ($i = 0; $i -lt 60 -and -not (Test-Port 8001); $i++) { Start-Sleep -Seconds 1 }
    if (-not (Test-Port 8001)) { throw "Le backend ne répond pas : voir pilot\out\backend.log" }
}

if (Test-Port 3001) { Write-Host "Frontend déjà lancé (3001)." }
else {
    Write-Host "Démarrage du frontend (le premier lancement construit l'application, environ 1 minute)…"
    $args = @("-NoProfile", "-File", (Join-Path $PSScriptRoot "run-frontend.ps1"))
    if ($SkipBuild) { $args += "-SkipBuild" }
    Start-Process powershell -WindowStyle Hidden -ArgumentList $args -RedirectStandardOutput (Join-Path $PSScriptRoot "out\frontend.log") -RedirectStandardError (Join-Path $PSScriptRoot "out\frontend.err.log")
    for ($i = 0; $i -lt 240 -and -not (Test-Port 3001); $i++) { Start-Sleep -Seconds 2 }
    if (-not (Test-Port 3001)) { throw "Le frontend ne répond pas : voir pilot\out\frontend.log" }
}
Write-Host "FinPilot AI prêt : http://localhost:3001 (données fictives ou saisies localement ; aucune donnée ne quitte cette machine)."
Start-Process "http://localhost:3001"

# Frontend du pilote : build séparé (.next-pilot) relié au backend pilote (port 8001), servi sur le port 3001.
# N'interfère pas avec le serveur de développement (port 3000 / .next).
# Usage : powershell -File pilot/run-frontend.ps1          (ajouter -SkipBuild pour réutiliser le build)
param([switch]$SkipBuild)
$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..\frontend")
$env:NEXT_DIST_DIR = ".next-pilot"
$env:NEXT_PUBLIC_API_BASE = "http://127.0.0.1:8001/api"
if (-not $SkipBuild) {
    npm run build
    # Next.js ajoute le dossier de build pilote à tsconfig.json : on le retire pour ne pas polluer le dépôt.
    $ts = Get-Content tsconfig.json -Raw
    $ts = ($ts -split "`n" | Where-Object { $_ -notmatch "next-pilot" }) -join "`n"
    $ts = $ts -replace '"\*\*/\*\.mts",', '"**/*.mts"'
    Set-Content tsconfig.json $ts -NoNewline
}
npx next start -p 3001

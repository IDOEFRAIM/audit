# Frontend de DÉMONSTRATION : build séparé (.next-demo) relié au backend de démonstration (port 8021), servi sur le port 3021.
# Usage : powershell -File demo/run-demo-frontend.ps1   (ajouter -SkipBuild pour réutiliser le build)
param([switch]$SkipBuild)
$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..\frontend")
$env:NEXT_DIST_DIR = ".next-demo"
$env:NEXT_PUBLIC_API_BASE = "http://127.0.0.1:8021/api"
if (-not $SkipBuild) { npm run build }
npx next start -p 3021

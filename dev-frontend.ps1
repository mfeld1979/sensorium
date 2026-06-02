# Frontend im Dev-Modus (Hot-Reload) auf :5173; /api wird nach :8000 geproxied.
# Backend separat starten: .\start.ps1
$ErrorActionPreference = "Stop"
Push-Location "$PSScriptRoot\frontend"
if (-not (Test-Path "node_modules")) { npm install }
npm run dev
Pop-Location

# Baut das Frontend (Vite) nach backend/app/static, sodass das Backend alles
# same-origin ausliefert.
$ErrorActionPreference = "Stop"
Push-Location "$PSScriptRoot\frontend"
if (-not (Test-Path "node_modules")) { npm install }
npm run build
Pop-Location
Write-Host "Frontend gebaut -> backend/app/static" -ForegroundColor Green

# Startet Design2Editable lokal: Backend (FastAPI) liefert SPA + API auf :8000.
# Voraussetzung: einmalig das Frontend gebaut (.\build-frontend.ps1) und die
# venv eingerichtet (siehe README).

$ErrorActionPreference = "Stop"
$root = $PSScriptRoot
$py   = "C:\Dev\design2editable-env\.venv\Scripts\python.exe"

if (-not (Test-Path $py)) {
  Write-Error "venv nicht gefunden unter $py. Siehe README (Setup)."
}

# Modell-/Arbeitsverzeichnisse ausserhalb von OneDrive (kein Sync von GBs).
$env:D2E_WORK_DIR = "C:\Dev\design2editable-env\work"
# VLM-Provider: heuristic (offline, Default) | local (Qwen3-VL) | api
if (-not $env:VLM_PROVIDER) { $env:VLM_PROVIDER = "heuristic" }

Write-Host "Sensorium -> http://localhost:8000  (VLM: $($env:VLM_PROVIDER))" -ForegroundColor Cyan
& $py -m uvicorn app.main:app --app-dir "$root\backend" --host 127.0.0.1 --port 8000

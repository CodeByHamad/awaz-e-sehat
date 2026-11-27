$ErrorActionPreference = 'Stop'
Set-Location (Split-Path -Parent $PSScriptRoot)

$python = Join-Path (Get-Location) '.venv/Scripts/python.exe'
if (-not (Test-Path -LiteralPath $python)) {
    throw 'Create .venv and install backend/requirements.txt first. See README.md.'
}
if (-not (Test-Path -LiteralPath 'frontend/dist/index.html')) {
    throw 'Build the frontend first with npm.cmd run build from frontend. See README.md.'
}
if (-not (Test-Path -LiteralPath '.env') -and -not $env:DEMO_MODE) {
    $env:DEMO_MODE = 'true'
}
& $python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000 --no-access-log


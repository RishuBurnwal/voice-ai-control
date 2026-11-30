$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath (Split-Path $PSScriptRoot -Parent)
& ./.venv/Scripts/python.exe -m backend.preflight
exit $LASTEXITCODE

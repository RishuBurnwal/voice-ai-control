param([switch]$Foreground, [string]$EnvFile = ".env")
$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path $PSScriptRoot -Parent
Set-Location -LiteralPath $projectRoot
$python = Join-Path $projectRoot '.venv/Scripts/python.exe'
if (-not (Test-Path -LiteralPath $python)) { throw 'Create .venv with Python 3.12 and install backend/requirements.txt first. See Docs/RUNBOOK.md.' }
$selectedEnv = [IO.Path]::GetFullPath((Join-Path $projectRoot $EnvFile))
$runtime = Join-Path $projectRoot '.runtime'
New-Item -ItemType Directory -Force -Path $runtime | Out-Null
$pidFile = Join-Path $runtime 'dev-process.json'
$stopFile = Join-Path $runtime 'dev.stop'
if (Test-Path -LiteralPath $pidFile) { throw 'Managed process record exists. Run scripts/dev_down.ps1 first.' }
if (Test-Path -LiteralPath $stopFile) { Remove-Item -LiteralPath $stopFile }
if ($Foreground) {
    & $python -m backend.local_runner --env-file $selectedEnv
    exit $LASTEXITCODE
}
$process = Start-Process -FilePath $python -ArgumentList @('-m', 'backend.local_runner', '--env-file', ('"' + $selectedEnv + '"'), '--stop-file', ('"' + $stopFile + '"')) -WorkingDirectory $projectRoot -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $runtime 'dev.stdout.log') -RedirectStandardError (Join-Path $runtime 'dev.stderr.log')
@{ pid = $process.Id; started = $process.StartTime.ToUniversalTime().ToString('O'); executable = $python } | ConvertTo-Json | Set-Content -LiteralPath $pidFile
Write-Output 'Launcher started. Logs: .runtime/dev.stdout.log and .runtime/dev.stderr.log. Dashboard becomes available at http://localhost:3000 after startup.'

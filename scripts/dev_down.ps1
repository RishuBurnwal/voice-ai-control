$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path $PSScriptRoot -Parent
$runtime = Join-Path $projectRoot '.runtime'
$pidFile = Join-Path $runtime 'dev-process.json'
$stopFile = Join-Path $runtime 'dev.stop'
if (-not (Test-Path -LiteralPath $pidFile)) { Write-Output 'No managed launcher record.'; exit 0 }
$record = Get-Content -LiteralPath $pidFile -Raw | ConvertFrom-Json
$process = Get-Process -Id $record.pid -ErrorAction SilentlyContinue
if ($process -and $process.StartTime.ToUniversalTime().ToString('O') -ne $record.started) {
    throw 'PID was reused; refusing to stop an unrelated process. Inspect .runtime/dev-process.json.'
}
if ($process) {
    # Cooperative shutdown lets the launcher close its own API, dashboard and database.
    Set-Content -LiteralPath $stopFile -Value 'stop'
    if (-not $process.WaitForExit(30000)) { throw 'Shutdown still pending. Wait, then retry; no unrelated process was killed.' }
}
Remove-Item -LiteralPath $pidFile
if (Test-Path -LiteralPath $stopFile) { Remove-Item -LiteralPath $stopFile }
Write-Output 'Managed services stopped; data retained.'

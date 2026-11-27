param([ValidateSet('check','test','build','verify')][string]$Task = 'check')
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath (Split-Path $PSScriptRoot -Parent)
$python = Join-Path $PWD '.venv/Scripts/python.exe'
switch ($Task) {
  'check' { & $python -m backend.preflight }
  'test' { & $python -m pytest backend/tests -q --basetemp=.runtime/task-test-tmp -o cache_dir=.runtime/pytest-cache }
  'build' { & npm.cmd run build }
  'verify' { & $python -m backend.verify_foundation }
}
exit $LASTEXITCODE

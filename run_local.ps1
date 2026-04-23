$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $root

if (-not (Test-Path ".deps")) {
  Write-Host "未检测到 .deps 目录，请先执行: python -m pip install --target .deps -r requirements.txt"
  exit 1
}

$env:PYTHONPATH = "$root\.deps"
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload

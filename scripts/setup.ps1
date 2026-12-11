param([string]$Python = "python", [string]$IndexUrl = "https://pypi.org/simple")
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Push-Location $root
$oldTemp = $env:TEMP
$oldTmp = $env:TMP
try {
    New-Item -ItemType Directory -Force .setup-tmp | Out-Null
    $env:TEMP = (Resolve-Path .setup-tmp).Path
    $env:TMP = $env:TEMP
    & $Python -m venv .venv-api
    & .\.venv-api\Scripts\python.exe -m ensurepip --upgrade
    & .\.venv-api\Scripts\python.exe -m pip install --index-url $IndexUrl -r requirements-api.lock.txt
    & $Python -m venv .venv-worker
    & .\.venv-worker\Scripts\python.exe -m ensurepip --upgrade
    & .\.venv-worker\Scripts\python.exe -m pip install --index-url $IndexUrl -r requirements-worker.lock.txt
    & .\.venv-api\Scripts\python.exe -m unittest discover -s tests -q
} finally {
    $env:TEMP = $oldTemp
    $env:TMP = $oldTmp
    Pop-Location
}

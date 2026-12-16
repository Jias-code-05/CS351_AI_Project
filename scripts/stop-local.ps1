$ErrorActionPreference = 'Stop'
$projectRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
Push-Location $projectRoot
try {
    docker compose --profile orchestration down
    if ($LASTEXITCODE -ne 0) { throw 'Docker Compose could not stop OmniCompress.' }
    Write-Output 'OmniCompress containers stopped; model files and Prefect state were preserved.'
} finally {
    Pop-Location
}

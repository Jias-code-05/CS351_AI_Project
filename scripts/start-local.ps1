param(
    [switch]$NoBuild,
    [string]$ModelDir
)

$ErrorActionPreference = 'Stop'
$projectRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
Push-Location $projectRoot
try {
    if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
        throw 'Docker is not installed or is not on PATH.'
    }
    docker info --format '{{.ServerVersion}}' *> $null
    if ($LASTEXITCODE -ne 0) { throw 'Docker Desktop or Docker Engine is not running.' }
    docker compose version *> $null
    if ($LASTEXITCODE -ne 0) { throw 'Docker Compose is unavailable.' }

    function Test-LoopbackPortFree([int]$candidate) {
        $listener = [System.Net.Sockets.TcpListener]::new([System.Net.IPAddress]::Loopback, $candidate)
        try { $listener.Start(); return $true }
        catch [System.Net.Sockets.SocketException] { return $false }
        finally { $listener.Stop() }
    }
    if (-not $env:OMNI_API_PORT) {
        $existing = docker compose port api 8000 2>$null
        if ($LASTEXITCODE -eq 0 -and $existing -match ':(\d+)$') {
            $env:OMNI_API_PORT = $Matches[1]
        } elseif (Test-LoopbackPortFree 8000) { $env:OMNI_API_PORT = '8000' }
        elseif (Test-LoopbackPortFree 18080) { $env:OMNI_API_PORT = '18080' }
        else { throw 'Both local API ports 8000 and 18080 are busy. Set OMNI_API_PORT to a free port.' }
    }
    if ($env:OMNI_API_PORT -notmatch '^[0-9]{2,5}$') { throw 'OMNI_API_PORT must be a TCP port.' }

    $modelDir = if ($ModelDir) {
        $ModelDir
    } elseif (Test-Path -LiteralPath 'artifacts/registry/current.json') {
        './artifacts/registry'
    } elseif (Test-Path -LiteralPath 'release/registry/current.json') {
        './release/registry'
    } else {
        throw 'No approved model bundle found. Restore artifacts/registry or use the committed release/registry.'
    }
    if (-not (Test-Path -LiteralPath (Join-Path $modelDir 'current.json'))) {
        throw 'Selected model directory has no current.json pointer.'
    }
    $pointer = Get-Content -LiteralPath (Join-Path $modelDir 'current.json') -Raw | ConvertFrom-Json
    $manifestName = [string]$pointer.manifest
    if ($manifestName -cnotmatch '^tabular-[0-9a-f]{64}\.json$') { throw 'Invalid approved-model pointer.' }
    if (-not (Test-Path -LiteralPath (Join-Path $modelDir $manifestName))) {
        throw 'Approved-model manifest is missing.'
    }
    $env:OMNI_MODEL_DIR = $modelDir
    $env:OMNI_CONTAINER_MANIFEST = "/models/$manifestName"
    $options = @('--profile', 'orchestration', 'up', '-d')
    if (-not $NoBuild) { $options += '--build' }
    $options += @('prefect', 'api')
    docker compose @options
    if ($LASTEXITCODE -ne 0) { throw 'Docker Compose could not start OmniCompress.' }

    $port = $env:OMNI_API_PORT
    $base = "http://127.0.0.1:$port"
    $ready = $false
    for ($attempt = 0; $attempt -lt 45; $attempt++) {
        try {
            $response = Invoke-RestMethod -Uri "$base/ready" -TimeoutSec 3
            $models = Invoke-RestMethod -Uri "$base/api/v1/models" -TimeoutSec 3
            if ($models.tabular_model_ready -and $response.status -eq 'ready') {
                $ready = $true
                break
            }
        } catch { Start-Sleep -Seconds 2 }
    }
    if (-not $ready) { throw 'API did not become model-ready; inspect docker compose logs api.' }
    $prefectReady = $false
    for ($attempt = 0; $attempt -lt 45; $attempt++) {
        try {
            $workflow = Invoke-RestMethod -Uri "$base/api/v1/workflows" -TimeoutSec 5
            if ($workflow.status -eq 'available') {
                $prefectReady = $true
                break
            }
        } catch { }
        Start-Sleep -Seconds 2
    }
    if (-not $prefectReady) { throw 'Prefect did not become available to the API; inspect docker compose logs prefect.' }
    Write-Output "OmniCompress is ready at $base/ui"
    Write-Output "Prefect is at http://127.0.0.1:$(if ($env:PREFECT_PORT) {$env:PREFECT_PORT} else {'4200'})"
    Write-Output "Model source: $modelDir"
} finally {
    Pop-Location
}

param(
    [string]$Output = 'artifacts/experiments/report/103a41e4db0f85d7/e11-local-deployment.json'
)

# Windows PowerShell 5 surfaces redirected native stderr as a PowerShell error,
# including Docker Compose's ordinary progress messages. Check exit codes below.
$ErrorActionPreference = 'Continue'
$projectRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
Push-Location $projectRoot
try {
    $env:COMPOSE_PROJECT_NAME = 'omni-e11'
    $env:OMNI_API_PORT = '18082'
    $env:PREFECT_PORT = '14202'
    $env:OMNI_MODEL_DIR = './release/registry'
    $pointer = Get-Content release/registry/current.json -Raw | ConvertFrom-Json
    $env:OMNI_CONTAINER_MANIFEST = "/models/$($pointer.manifest)"
    $python = if (Test-Path '.venv-api/Scripts/python.exe') {
        '.venv-api/Scripts/python.exe'
    } else { 'python' }
    & $python -m scripts.release_model verify *> $null
    if ($LASTEXITCODE -ne 0) { throw 'Release model integrity check failed.' }
    docker image inspect omnicompress-api:local *> $null
    if ($LASTEXITCODE -ne 0) { throw 'Build the API Docker image before this warm-image experiment.' }
    docker image inspect omnicompress-worker:local *> $null
    if ($LASTEXITCODE -ne 0) { throw 'Build the worker Docker image before this warm-image experiment.' }

    function Stop-Demo {
        docker compose --profile orchestration down *> $null
        if ($LASTEXITCODE -ne 0) { throw 'Could not stop isolated E11 containers.' }
    }
    function Wait-Demo {
        for ($attempt = 0; $attempt -lt 45; $attempt++) {
            try {
                $ready = Invoke-RestMethod 'http://127.0.0.1:18082/ready' -TimeoutSec 3
                $flows = Invoke-RestMethod 'http://127.0.0.1:18082/api/v1/workflows' -TimeoutSec 5
                if ($ready.status -eq 'ready' -and $flows.status -eq 'available') { return }
            } catch { }
            Start-Sleep -Seconds 2
        }
        throw 'E11 API or Prefect did not become ready.'
    }
    function Smoke-Demo {
        & $python -m scripts.smoke_release --base-url http://127.0.0.1:18082 *> $null
        if ($LASTEXITCODE -ne 0) { throw 'E11 byte-exact deployment smoke failed.' }
    }
    function Run-Trial([string]$method, [int]$repetition) {
        Stop-Demo
        $timer = [Diagnostics.Stopwatch]::StartNew()
        if ($method -eq 'manual') {
            docker compose --profile orchestration up -d --no-build prefect api *> $null
            if ($LASTEXITCODE -ne 0) { throw 'Manual Compose startup failed.' }
            Wait-Demo
        } else {
            & (Join-Path $PSScriptRoot 'start-local.ps1') -NoBuild -ModelDir './release/registry' | Out-Null
        }
        $deploymentSeconds = [math]::Round($timer.Elapsed.TotalSeconds, 3)
        Smoke-Demo
        $totalSeconds = [math]::Round($timer.Elapsed.TotalSeconds, 3)
        Stop-Demo
        return @{method=$method; repetition=$repetition; deployment_seconds=$deploymentSeconds;
                 verification_seconds=[math]::Round($totalSeconds-$deploymentSeconds, 3);
                 total_seconds=$totalSeconds; smoke='passed'; byte_exact=$true}
    }

    # The first start initializes Prefect's persistent SQLite state; exclude it
    # from the warm-image comparison and preserve the volume across trials.
    $warmup = Run-Trial 'manual' 0
    $results = @()
    foreach ($entry in @(@('manual',1),@('automated',1),@('automated',2),@('manual',2))) {
        $results += Run-Trial $entry[0] ([int]$entry[1])
    }
    $summary = @{}
    foreach ($method in @('manual','automated')) {
        $values = @($results | Where-Object method -eq $method | ForEach-Object total_seconds)
        $summary[$method] = @{mean_total_seconds=[math]::Round(($values | Measure-Object -Average).Average,3);
                              runs=$values.Count}
    }
    $report = @{experiment='E11 local deployment'; model_sha256=([string]$pointer.manifest -replace '^tabular-|\.json$','');
                timestamp_utc=(Get-Date).ToUniversalTime().ToString('o');
                environment='Windows 11, Docker Desktop WSL2, Ryzen 5 5500U, 16 GB RAM';
                scope='warm local images and persistent Prefect volume; no GitHub runner or public host';
                initial_conditions='containers stopped; API and worker images already built; same release model and smoke';
                warmup=$warmup; trials=$results; summary=$summary;
                procedure=@{manual='docker compose up, poll model and Prefect readiness, run identical smoke, docker compose down';
                            automated='start-local.ps1 -NoBuild, run identical smoke, docker compose down';
                            operator_command_count_manual=4; operator_command_count_automated=3;
                            human_time_measured=$false};
                limitations='Shell-driven manual procedure replay; operator elapsed time and cold image builds not measured.'}
    $outputPath = Join-Path $projectRoot $Output
    New-Item -ItemType Directory -Force -Path (Split-Path $outputPath) *> $null
    $report | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath $outputPath -Encoding UTF8
    $report | ConvertTo-Json -Depth 8
} finally {
    try { docker compose --profile orchestration down *> $null } catch { }
    Pop-Location
}

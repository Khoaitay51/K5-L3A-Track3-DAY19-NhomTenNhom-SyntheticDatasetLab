# LAB 19 · Start Ollama via Docker Desktop (Windows PowerShell)
# Usage:
#   .\scripts\docker_up.ps1
#   .\scripts\docker_up.ps1 -Model qwen2.5:3b
#   .\scripts\docker_up.ps1 -PullOnly

param(
    [string]$Model = $(if ($env:OLLAMA_MODEL) { $env:OLLAMA_MODEL } else { "qwen2.5:3b" }),
    [int]$Port = $(if ($env:OLLAMA_PORT) { [int]$env:OLLAMA_PORT } else { 11434 }),
    [switch]$PullOnly,
    [switch]$Down
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
Set-Location $Root

function Test-DockerDaemon {
    docker info 1>$null 2>$null
    return ($LASTEXITCODE -eq 0)
}

if ($Down) {
    Write-Host "==> docker compose down"
    docker compose down
    exit 0
}

if (-not (Test-DockerDaemon)) {
    Write-Host "ERROR: Docker daemon not running."
    Write-Host "Open Docker Desktop, wait until it is green, then re-run this script."
    exit 1
}

$env:OLLAMA_PORT = "$Port"
$env:OLLAMA_MODEL = $Model

if (-not $PullOnly) {
    Write-Host "==> docker compose up -d ollama  (port $Port)"
    docker compose up -d ollama
}

Write-Host "==> waiting for Ollama health ..."
$ready = $false
for ($i = 1; $i -le 60; $i++) {
    try {
        $resp = Invoke-RestMethod -Uri "http://localhost:$Port/api/tags" -TimeoutSec 3
        $ready = $true
        Write-Host "Ollama up. models:" ($resp.models | ForEach-Object { $_.name }) -Separator " "
        break
    } catch {
        Start-Sleep -Seconds 2
        Write-Host "  retry $i/60"
    }
}
if (-not $ready) {
    Write-Host "ERROR: Ollama did not become ready on port $Port"
    exit 1
}

Write-Host "==> pulling model: $Model"
docker compose exec -T ollama ollama pull $Model

Write-Host ""
Write-Host "Ready. Next (on host Python):"
Write-Host "  `$env:OLLAMA_BASE_URL='http://localhost:$Port'"
Write-Host "  `$env:OLLAMA_MODEL='$Model'"
Write-Host "  python -m src.ollama_client"
Write-Host "  python -m src.generate --pilot"
Write-Host "  python -m src.generate --n 60 --k 4"
Write-Host "  python -m src.filter"
Write-Host ""
Write-Host "Or all-in-Docker:"
Write-Host "  docker compose --profile pipeline run --rm pipeline"

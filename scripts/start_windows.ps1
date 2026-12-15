# Start FinAlly in Docker (Windows PowerShell). Idempotent: safe to run repeatedly.
# Usage: .\scripts\start_windows.ps1 [-Build] [-NoOpen]
param(
    [switch]$Build,
    [switch]$NoOpen
)

# 'Continue': PS 5.1 turns native stderr into terminating errors under 'Stop'; we check $LASTEXITCODE instead.
$ErrorActionPreference = 'Continue'

$Image = 'finally'
$Container = 'finally'
$Volume = 'finally-data'
$Port = 8000
$Url = "http://localhost:$Port"

$RootDir = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path

if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
    Write-Error 'docker is not installed or not on PATH.'
    exit 1
}

docker info *> $null
if ($LASTEXITCODE -ne 0) {
    Write-Error 'Docker is not running. Start Docker Desktop and try again.'
    exit 1
}

# Build the image if missing or if -Build was given
docker image inspect $Image *> $null
$imageExists = ($LASTEXITCODE -eq 0)
if ($Build -or -not $imageExists) {
    Write-Host "Building Docker image '$Image'..."
    docker build -t $Image $RootDir
    if ($LASTEXITCODE -ne 0) { Write-Error 'docker build failed.'; exit 1 }
}

$running = docker ps -q -f "name=^$Container$"
if (-not $Build -and $running) {
    Write-Host "FinAlly is already running at $Url"
}
else {
    # Remove any old container (stopped, or running with an outdated image)
    $existing = docker ps -aq -f "name=^$Container$"
    if ($existing) {
        docker rm -f $Container | Out-Null
    }

    $runArgs = @('run', '-d', '--name', $Container, '-v', "${Volume}:/app/db", '-p', "${Port}:8000")
    $envFile = Join-Path $RootDir '.env'
    if (Test-Path $envFile) {
        $runArgs += @('--env-file', $envFile)
    }
    else {
        Write-Warning "No .env file found in $RootDir. Copy .env.example to .env to enable AI chat."
    }
    $runArgs += $Image

    docker @runArgs | Out-Null
    if ($LASTEXITCODE -ne 0) { Write-Error 'docker run failed.'; exit 1 }

    Write-Host "FinAlly started at $Url"
}

if (-not $NoOpen) {
    Start-Process $Url
}

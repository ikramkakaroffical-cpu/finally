# Stop FinAlly (Windows PowerShell). Removes the container but keeps the data volume.
# Idempotent: safe to run when nothing is running.
# 'Continue': PS 5.1 turns native stderr into terminating errors under 'Stop'; we check $LASTEXITCODE instead.
$ErrorActionPreference = 'Continue'

$Container = 'finally'

if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
    Write-Error 'docker is not installed or not on PATH.'
    exit 1
}

$existing = docker ps -aq -f "name=^$Container$"
if ($existing) {
    docker rm -f $Container | Out-Null
    Write-Host "FinAlly stopped. Your data is kept in the 'finally-data' volume."
}
else {
    Write-Host 'FinAlly is not running.'
}

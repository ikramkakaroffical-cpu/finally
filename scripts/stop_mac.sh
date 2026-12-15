#!/usr/bin/env bash
# Stop FinAlly (macOS/Linux). Removes the container but keeps the data volume.
# Idempotent: safe to run when nothing is running.
set -euo pipefail

CONTAINER="finally"

if ! command -v docker >/dev/null 2>&1; then
  echo "Error: docker is not installed or not on PATH." >&2
  exit 1
fi

if [ "$(docker ps -aq -f "name=^${CONTAINER}$")" != "" ]; then
  docker rm -f "$CONTAINER" >/dev/null
  echo "FinAlly stopped. Your data is kept in the 'finally-data' volume."
else
  echo "FinAlly is not running."
fi

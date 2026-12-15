#!/usr/bin/env bash
# Start FinAlly in Docker (macOS/Linux). Idempotent: safe to run repeatedly.
# Usage: scripts/start_mac.sh [--build] [--no-open]
set -euo pipefail

IMAGE="finally"
CONTAINER="finally"
VOLUME="finally-data"
PORT="8000"
URL="http://localhost:${PORT}"

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"

BUILD=0
OPEN=1
for arg in "$@"; do
  case "$arg" in
    --build) BUILD=1 ;;
    --no-open) OPEN=0 ;;
    -h|--help)
      echo "Usage: $0 [--build] [--no-open]"
      echo "  --build    Rebuild the Docker image even if it exists"
      echo "  --no-open  Do not open the browser"
      exit 0 ;;
    *) echo "Unknown option: $arg" >&2; exit 1 ;;
  esac
done

if ! command -v docker >/dev/null 2>&1; then
  echo "Error: docker is not installed or not on PATH." >&2
  exit 1
fi
if ! docker info >/dev/null 2>&1; then
  echo "Error: Docker is not running. Start Docker Desktop and try again." >&2
  exit 1
fi

# Build the image if missing or if --build was given
if [ "$BUILD" -eq 1 ] || ! docker image inspect "$IMAGE" >/dev/null 2>&1; then
  echo "Building Docker image '$IMAGE'..."
  docker build -t "$IMAGE" "$ROOT_DIR"
fi

# If already running and no rebuild requested, nothing to do
if [ "$BUILD" -eq 0 ] && [ "$(docker ps -q -f "name=^${CONTAINER}$")" != "" ]; then
  echo "FinAlly is already running at ${URL}"
else
  # Remove any old container (stopped, or running with an outdated image)
  if [ "$(docker ps -aq -f "name=^${CONTAINER}$")" != "" ]; then
    docker rm -f "$CONTAINER" >/dev/null
  fi

  ENV_ARGS=()
  if [ -f "${ROOT_DIR}/.env" ]; then
    ENV_ARGS=(--env-file "${ROOT_DIR}/.env")
  else
    echo "Warning: no .env file found in ${ROOT_DIR}. Copy .env.example to .env to enable AI chat."
  fi

  docker run -d \
    --name "$CONTAINER" \
    -v "${VOLUME}:/app/db" \
    -p "${PORT}:8000" \
    ${ENV_ARGS[@]+"${ENV_ARGS[@]}"} \
    "$IMAGE" >/dev/null

  echo "FinAlly started at ${URL}"
fi

if [ "$OPEN" -eq 1 ]; then
  if command -v open >/dev/null 2>&1; then
    open "$URL" >/dev/null 2>&1 || true
  elif command -v xdg-open >/dev/null 2>&1; then
    xdg-open "$URL" >/dev/null 2>&1 || true
  fi
fi

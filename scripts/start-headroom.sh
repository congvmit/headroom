#!/bin/sh

set -eu

SCRIPT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
PROJECT_DIR=$(CDPATH= cd -- "$SCRIPT_DIR/.." && pwd)
COMPOSE_FILE="$PROJECT_DIR/docker-compose.local.yml"

fail() {
  printf 'Error: %s\n' "$*" >&2
  exit 1
}

command -v docker >/dev/null 2>&1 || fail "Docker is not installed or is not on PATH."
command -v curl >/dev/null 2>&1 || fail "curl is not installed or is not on PATH."
docker compose version >/dev/null 2>&1 || fail "Docker Compose v2 is unavailable."
docker info >/dev/null 2>&1 || fail "Docker is not running. Start Docker Desktop and try again."

: "${HEADROOM_HOST_HOME:=${HOME:?HOME is not set}}"
: "${HEADROOM_WORKSPACE:=$PROJECT_DIR}"
: "${HEADROOM_PORT:=8787}"
: "${HEADROOM_START_TIMEOUT:=180}"

case "$HEADROOM_PORT" in
  ''|*[!0-9]*) fail "HEADROOM_PORT must be a number." ;;
esac

case "$HEADROOM_START_TIMEOUT" in
  ''|*[!0-9]*) fail "HEADROOM_START_TIMEOUT must be a number." ;;
esac

if [ "$HEADROOM_PORT" -lt 1 ] || [ "$HEADROOM_PORT" -gt 65535 ]; then
  fail "HEADROOM_PORT must be between 1 and 65535."
fi

mkdir -p "$HEADROOM_HOST_HOME/.headroom" "$HEADROOM_HOST_HOME/.codex"

export HEADROOM_HOST_HOME HEADROOM_WORKSPACE HEADROOM_PORT

compose() {
  docker compose --project-name headroom-local --file "$COMPOSE_FILE" "$@"
}

printf 'Starting Headroom on http://127.0.0.1:%s ...\n' "$HEADROOM_PORT"
if ! compose up --detach --remove-orphans; then
  printf '\nHeadroom failed to start. A native Headroom service or another process may already be using port %s.\n' "$HEADROOM_PORT" >&2
  exit 1
fi

elapsed=0
while [ "$elapsed" -lt "$HEADROOM_START_TIMEOUT" ]; do
  if curl --fail --silent --show-error "http://127.0.0.1:$HEADROOM_PORT/readyz" >/dev/null 2>&1; then
    printf 'Headroom is ready: http://127.0.0.1:%s\n' "$HEADROOM_PORT"
    printf 'OpenAI-compatible endpoint: http://127.0.0.1:%s/v1\n' "$HEADROOM_PORT"
    exit 0
  fi

  container_id=$(compose ps --quiet proxy)
  if [ -z "$container_id" ] || [ "$(docker inspect --format '{{.State.Status}}' "$container_id" 2>/dev/null || true)" != "running" ]; then
    printf '\nHeadroom stopped before becoming ready. Recent logs:\n' >&2
    compose logs --tail 50 proxy >&2 || true
    exit 1
  fi

  sleep 2
  elapsed=$((elapsed + 2))
done

printf '\nHeadroom did not become ready within %s seconds. Recent logs:\n' "$HEADROOM_START_TIMEOUT" >&2
compose logs --tail 50 proxy >&2 || true
exit 1

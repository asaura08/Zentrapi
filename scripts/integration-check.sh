#!/bin/sh
set -eu

repository_root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
cd "$repository_root"

cleanup() {
  docker compose down --volumes --remove-orphans >/dev/null 2>&1 || true
}
trap cleanup EXIT HUP INT TERM

docker compose up --build --detach --wait postgres redis mailpit
./scripts/load-runtime-keys.sh
docker compose run --rm migrate
docker compose run --rm seed
docker compose up --build --detach --wait backend frontend gateway

gateway_port=$(sed -n 's/^ZENTRAPI_GATEWAY_PORT=//p' .env | tail -n 1)
demo_email=$(sed -n 's/^ZENTRAPI_BOOTSTRAP_ADMIN_EMAIL=//p' .env | tail -n 1)
demo_password=$(sed -n 's/^ZENTRAPI_BOOTSTRAP_ADMIN_PASSWORD=//p' .env | tail -n 1)
if [ -z "$demo_email" ] || [ -z "$demo_password" ]; then
  printf 'Live-stack credentials are missing from .env.\n' >&2
  exit 1
fi
curl --fail --silent --show-error "http://127.0.0.1:${gateway_port:-8080}/healthz" >/dev/null
curl --fail --silent --show-error "http://127.0.0.1:${gateway_port:-8080}/health/ready" >/dev/null

cd frontend
ZENTRAPI_OPENAPI_URL="http://127.0.0.1:${gateway_port:-8080}/api/openapi.json" \
  corepack pnpm api:check
corepack pnpm exec playwright install chromium
PLAYWRIGHT_BASE_URL="http://127.0.0.1:${gateway_port:-8080}" \
  ZENTRAPI_DEMO_EMAIL="$demo_email" \
  ZENTRAPI_DEMO_PASSWORD="$demo_password" \
  corepack pnpm test:e2e:live

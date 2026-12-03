#!/bin/sh
set -eu

repository_root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
rendered_configuration=$(mktemp)
trap 'rm -f "$rendered_configuration"' EXIT HUP INT TERM

cd "$repository_root"
docker compose config >"$rendered_configuration"

service_has_published_port() {
  service_name=$1
  awk -v service="$service_name" '
    /^services:$/ { in_services = 1; next }
    in_services && $0 ~ "^  " service ":$" { in_service = 1; next }
    in_service && /^  [a-zA-Z0-9_-]+:$/ { exit }
    in_service && /^    ports:$/ { found = 1 }
    END { exit found ? 0 : 1 }
  ' "$rendered_configuration"
}

for private_service in postgres redis backend frontend; do
  if service_has_published_port "$private_service"; then
    printf 'Service %s must not publish host ports.\n' "$private_service" >&2
    exit 1
  fi
done

if grep -Eq 'image: [^[:space:]]+:latest([[:space:]]|$)' "$rendered_configuration"; then
  printf 'Compose images must use an explicit version, not latest.\n' >&2
  exit 1
fi

for required_service in key-init postgres redis mailpit backend frontend gateway; do
  if ! grep -Eq "^  ${required_service}:$" "$rendered_configuration"; then
    printf 'Required service missing from Compose: %s\n' "$required_service" >&2
    exit 1
  fi
done

printf 'Compose policy checks passed.\n'

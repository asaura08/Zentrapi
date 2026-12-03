#!/bin/sh
set -eu

repository_root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
key_directory="$repository_root/.runtime/keys"

for key_name in auth-private.pem auth-public.pem license-private.pem license-public.pem; do
  if [ ! -f "$key_directory/$key_name" ]; then
    printf 'Missing runtime key: %s\n' "$key_directory/$key_name" >&2
    exit 1
  fi
done

cd "$repository_root"
tar -C "$key_directory" -cf - \
  auth-private.pem \
  auth-public.pem \
  license-private.pem \
  license-public.pem |
  docker compose run --build --rm --no-deps --no-TTY key-init

printf 'Signing keys loaded into the private runtime volume.\n'

#!/bin/sh
set -eu

repository_root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
runtime_directory="$repository_root/.runtime"
key_directory="$runtime_directory/keys"
environment_file="$repository_root/.env"

require_command() {
  if ! command -v "$1" >/dev/null 2>&1; then
    printf 'Required command not found: %s\n' "$1" >&2
    exit 1
  fi
}

generate_key_pair() {
  private_key=$1
  public_key=$2

  if [ -f "$private_key" ] && [ -f "$public_key" ]; then
    return
  fi
  if [ -e "$private_key" ] || [ -e "$public_key" ]; then
    printf 'Incomplete key pair found at %s. Remove both pair files and retry.\n' "$key_directory" >&2
    exit 1
  fi

  private_key_temporary=$(mktemp -p "$key_directory")
  public_key_temporary=$(mktemp -p "$key_directory")
  trap 'rm -f "$private_key_temporary" "$public_key_temporary"' EXIT HUP INT TERM
  openssl genpkey -algorithm ED25519 -out "$private_key_temporary"
  openssl pkey -in "$private_key_temporary" -pubout -out "$public_key_temporary"
  chmod 600 "$private_key_temporary"
  chmod 644 "$public_key_temporary"
  mv "$private_key_temporary" "$private_key"
  mv "$public_key_temporary" "$public_key"
  trap - EXIT HUP INT TERM
}

replace_placeholder() {
  variable_name=$1
  byte_count=$2

  if ! grep -Fqx "${variable_name}=generated-by-make-demo" "$environment_file"; then
    return
  fi

  generated_value=$(openssl rand -hex "$byte_count")
  environment_temporary=$(mktemp -p "$repository_root")
  trap 'rm -f "$environment_temporary"' EXIT HUP INT TERM
  awk -v name="$variable_name" -v value="$generated_value" '
    index($0, name "=") == 1 { print name "=" value; next }
    { print }
  ' "$environment_file" >"$environment_temporary"
  chmod 600 "$environment_temporary"
  mv "$environment_temporary" "$environment_file"
  trap - EXIT HUP INT TERM
}

require_command openssl
umask 077
mkdir -p "$key_directory"

generate_key_pair "$key_directory/auth-private.pem" "$key_directory/auth-public.pem"
generate_key_pair "$key_directory/license-private.pem" "$key_directory/license-public.pem"

if [ ! -f "$environment_file" ]; then
  postgres_password=$(openssl rand -hex 24)
  administrator_password=$(openssl rand -base64 24 | tr -d '\n')
  fixture_webhook_secret=$(openssl rand -hex 32)

  {
    printf '%s\n' 'COMPOSE_PROJECT_NAME=zentrapi'
    printf '%s\n' 'ZENTRAPI_BIND_ADDRESS=127.0.0.1'
    printf '%s\n' 'ZENTRAPI_GATEWAY_PORT=8080'
    printf '%s\n' 'ZENTRAPI_MAILPIT_PORT=8025'
    printf '%s\n' 'POSTGRES_DB=zentrapi'
    printf '%s\n' 'POSTGRES_USER=zentrapi'
    printf 'POSTGRES_PASSWORD=%s\n' "$postgres_password"
    printf '%s\n' 'ZENTRAPI_BOOTSTRAP_ADMIN_EMAIL=owner@northstar.example'
    printf 'ZENTRAPI_BOOTSTRAP_ADMIN_PASSWORD=%s\n' "$administrator_password"
    printf '%s\n' 'ZENTRAPI_BILLING_PROVIDER=fixture'
    printf 'ZENTRAPI_FIXTURE_WEBHOOK_SECRET=%s\n' "$fixture_webhook_secret"
    printf '%s\n' 'ZENTRAPI_STRIPE_SECRET_KEY='
    printf '%s\n' 'ZENTRAPI_STRIPE_WEBHOOK_SECRET='
  } >"$environment_file"
  chmod 600 "$environment_file"
fi

replace_placeholder POSTGRES_PASSWORD 24
replace_placeholder ZENTRAPI_BOOTSTRAP_ADMIN_PASSWORD 24
replace_placeholder ZENTRAPI_FIXTURE_WEBHOOK_SECRET 32
chmod 600 "$environment_file"

for required_name in \
  POSTGRES_DB \
  POSTGRES_USER \
  POSTGRES_PASSWORD \
  ZENTRAPI_BOOTSTRAP_ADMIN_EMAIL \
  ZENTRAPI_BOOTSTRAP_ADMIN_PASSWORD \
  ZENTRAPI_FIXTURE_WEBHOOK_SECRET
do
  value_count=$(grep -Ec "^${required_name}=.+" "$environment_file" || true)
  if [ "$value_count" -ne 1 ]; then
    printf 'Expected exactly one non-empty %s value in %s\n' "$required_name" "$environment_file" >&2
    exit 1
  fi
done

printf 'Local runtime material is ready in ignored files.\n'

#!/bin/sh
set -eu

repository_root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
environment_file="$repository_root/.env"

read_value() {
  sed -n "s/^$1=//p" "$environment_file" | tail -n 1
}

bind_address=$(read_value ZENTRAPI_BIND_ADDRESS)
gateway_port=$(read_value ZENTRAPI_GATEWAY_PORT)
mailpit_port=$(read_value ZENTRAPI_MAILPIT_PORT)
administrator_email=$(read_value ZENTRAPI_BOOTSTRAP_ADMIN_EMAIL)
administrator_password=$(read_value ZENTRAPI_BOOTSTRAP_ADMIN_PASSWORD)

printf '\nZentrapi local demo\n'
printf '  Portal:   http://%s:%s\n' "${bind_address:-127.0.0.1}" "${gateway_port:-8080}"
printf '  Mailpit:  http://%s:%s\n' "${bind_address:-127.0.0.1}" "${mailpit_port:-8025}"
printf '  Email:    %s\n' "$administrator_email"
printf '  Password: %s\n\n' "$administrator_password"
printf 'These credentials are synthetic and stored only in the ignored .env file.\n'

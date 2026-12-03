#!/bin/sh
set -eu

repository_root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
runtime_directory="$repository_root/.runtime"

rm -f "$repository_root/.env"
if [ -d "$runtime_directory" ]; then
  find "$runtime_directory" -type f -delete
  find "$runtime_directory" -depth -type d -empty -delete
fi

printf 'Ignored demo credentials and runtime keys were removed.\n'

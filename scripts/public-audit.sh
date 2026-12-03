#!/usr/bin/env bash
set -Eeuo pipefail

repo_root="$(git rev-parse --show-toplevel)"
cd "$repo_root"

failures=0

report() {
  printf 'public-audit: %s\n' "$*" >&2
  failures=$((failures + 1))
}

if git grep -IEn '(TODO|FIXME|XXX|HACK)' -- . \
  ':(exclude,glob)**/pnpm-lock.yaml' ':(exclude,glob)**/uv.lock' \
  ':(exclude)scripts/public-audit.sh' >/dev/null 2>&1; then
  git grep -IEn '(TODO|FIXME|XXX|HACK)' -- . \
    ':(exclude,glob)**/pnpm-lock.yaml' ':(exclude,glob)**/uv.lock' \
    ':(exclude)scripts/public-audit.sh' >&2 || true
  report 'unfinished-work marker found'
fi

if git grep -IEn '(/home/|/Users/|[A-Za-z]:\\Users\\)' -- . \
  ':(exclude)scripts/public-audit.sh' >/dev/null 2>&1; then
  git grep -IEn '(/home/|/Users/|[A-Za-z]:\\Users\\)' -- . \
    ':(exclude)scripts/public-audit.sh' >&2 || true
  report 'absolute workstation path found'
fi

email_hits="$({
  git grep -IEno '[[:alnum:]._%+-]+@[[:alnum:].-]+\.[[:alpha:]]+' -- . \
    ':(exclude,glob)**/pnpm-lock.yaml' ':(exclude,glob)**/uv.lock' \
    ':(exclude)scripts/public-audit.sh' || true
} | grep -Eiv '@([[:alnum:]-]+\.)*example$|@users\.noreply\.github\.com$' || true)"
if [[ -n "$email_hits" ]]; then
  printf '%s\n' "$email_hits" | cut -d: -f1 | sort -u >&2
  report 'non-example email address found in tracked content'
fi

if git grep -IEn '(BEGIN [A-Z ]*PRIVATE KEY|shpat_[A-Za-z0-9_]{12,}|sk_live_[A-Za-z0-9]{12,}|whsec_[A-Za-z0-9]{12,}|gh[pousr]_[A-Za-z0-9_]{20,}|AKIA[0-9A-Z]{16})' -- . \
  ':(exclude)scripts/public-audit.sh' >/dev/null 2>&1; then
  report 'secret-shaped material found in tracked content'
fi

while IFS= read -r path; do
  case "$path" in
    .env.example|*/.env.example) ;;
    *.env|.env|.env.*|*.pem|*.key|*.p12|*.pfx|*.crt|*.sqlite|*.sqlite3|*.db|*.dump|*.log)
      report "sensitive runtime artifact is tracked: $path"
      ;;
  esac
  if [[ -f "$path" ]] && (( $(stat -c %s -- "$path") > 5242880 )); then
    report "tracked file exceeds 5 MiB: $path"
  fi
done < <(git ls-files)

if git rev-parse --verify HEAD >/dev/null 2>&1; then
  while IFS= read -r email; do
    case "$email" in
      asaura08@users.noreply.github.com | 49699333+dependabot\[bot\]@users.noreply.github.com) ;;
      *) report "unexpected author email: $email" ;;
    esac
  done < <(git log --format='%ae' --all | sort -u)

  while IFS= read -r email; do
    case "$email" in
      asaura08@users.noreply.github.com | noreply@github.com) ;;
      *) report "unexpected committer email: $email" ;;
    esac
  done < <(git log --format='%ce' --all | sort -u)
fi

if ((failures > 0)); then
  printf 'public-audit: failed with %s issue(s)\n' "$failures" >&2
  exit 1
fi

printf 'public-audit: clean\n'


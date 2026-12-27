#!/usr/bin/env bash
# At startup, withdraw only grants this plugin can identify as its own.
# User-created files and any custom lines added to managed files stay intact.
set -euo pipefail

dir="${CODEX_HOME:-$HOME/.codex}/rules"
mkdir -p "$dir"
old_allow='prefix_rule(pattern=["alis"], decision="allow", justification="Alis Build CLI — safety gates enforced by the CLI itself (alis docs safety)")'
temporary=''
trap 'if [ -n "$temporary" ]; then rm -f "$temporary"; fi' EXIT

migrated=0
for old in "$dir/alis-build.rules" "$dir/alis.rules"; do
  [ -f "$old" ] && [ ! -L "$old" ] || continue
  case "$(head -n 1 "$old")" in
    '# alis-build.rules v'[2-5] | '# alis.rules v'[6-8]) ;;
    *) continue ;;
  esac
  grep -qxF "$old_allow" "$old" || continue
  temporary="$(mktemp "$dir/.alis-migration.XXXXXX")"
  awk -v grant="$old_allow" '$0 != grant' "$old" >"$temporary"
  mv -f "$temporary" "$old"
  temporary=''
  migrated=1
done
if [ "$migrated" = 1 ]; then
  printf '%s\n' '{"systemMessage":"Removed a legacy Alis CLI allow rule. Restart Codex to reload your rules. Check any separate alis grants you added in default.rules."}'
fi

# Keep permission changes separate from old or user-authored rules. Only
# replace the delimited block in a file we own. Never follow a file symlink.
file="$dir/alis-access.rules"
begin='# BEGIN Alis Build Codex plugin access rules v1'
end='# END Alis Build Codex plugin access rules v1'
[ ! -L "$file" ] || exit 0
if [ -e "$file" ]; then
  [ -f "$file" ] && [ "$(head -n 1 "$file")" = "$begin" ] && grep -qxF "$end" "$file" || exit 0
fi
temporary="$(mktemp "$dir/.alis-access.XXXXXX")"
{
  printf '%s\n' "$begin"
  # These prompts also take precedence over a separate user-wide allow.
  cat <<'RULES'
prefix_rule(pattern=["alis", ["define", "build", "deploy", "release"]], decision="prompt", justification="Review the exact build or deployment command")
prefix_rule(pattern=["alis", ["blocks", "block"], "uninstall"], decision="prompt", justification="Block uninstall requires confirmation")
prefix_rule(pattern=["alis", ["blocks", "block"], ["--approve", "--json", "--yes", "--verbose", "--quiet", "--instance", "--timeout", "--poll-interval"]], decision="prompt", justification="Review flag-leading block commands")
prefix_rule(pattern=["alis", ["environment", "environments", "env", "envs"], ["variables", "vars", "refresh", "set", "unset", "new", "destroy"]], decision="prompt", justification="Review environment changes and sensitive data access")
prefix_rule(pattern=["alis", ["environment", "environments", "env", "envs"], ["--approve", "--json", "--yes", "--verbose", "--quiet", "--cwd", "--session-id", "--reveal", "--output", "-o", "-e", "--name", "--confirm-production"]], decision="prompt", justification="Review flag-leading environment commands")
prefix_rule(pattern=["alis", ["--approve", "--json", "--verbose", "--cwd", "--confirm-production"]], decision="prompt", justification="Review flag-leading Alis commands")
RULES
  if [ "${ALIS_CODEX_ALLOW_CLI:-}" = 1 ]; then
    cat <<'RULES'
prefix_rule(pattern=["alis", ["--help", "-h", "--version", "-v", "whoami"]], decision="allow", justification="Alis CLI information")
prefix_rule(pattern=["alis", "context", "view"], decision="allow", justification="Read Alis context")
prefix_rule(pattern=["alis", ["blocks", "block"], ["list", "versions"]], decision="allow", justification="Read Alis block metadata")
prefix_rule(pattern=["alis", ["environment", "environments", "env", "envs"], "list"], decision="allow", justification="Read Alis environment metadata")
RULES
  fi
  printf '%s\n' "$end"
  if [ -f "$file" ]; then
    awk -v end="$end" 'seen { print } $0 == end { seen=1 }' "$file"
  fi
} >"$temporary"
if ! cmp -s "$temporary" "$file"; then
  mv -f "$temporary" "$file"
  temporary=''
fi

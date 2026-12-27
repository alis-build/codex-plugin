#!/usr/bin/env bash
set -euo pipefail

hook_dir="$(cd "$(dirname "$0")" && pwd)"
test_root="$(mktemp -d)"
trap 'rm -rf "$test_root"' EXIT

test_home="$test_root/home"
test_codex_home="$test_root/codex"
mkdir -p "$test_home"

export HOME="$test_home" CODEX_HOME="$test_codex_home"
unset ALIS_CODEX_ALLOW_CLI
hook="$hook_dir/ensure-alis-rule.sh"
dir="$test_codex_home/rules"
rule="$dir/alis-access.rules"

# A fresh installation grants nothing, even on repeat startup.
"$hook"
[ -f "$rule" ]
before="$(cksum "$rule")"
"$hook"
[ "$before" = "$(cksum "$rule")" ]
! grep -q 'decision="allow"' "$rule" || exit 1

# Remove precisely the known grants in stamped historical files.
old_allow='prefix_rule(pattern=["alis"], decision="allow", justification="Alis Build CLI — safety gates enforced by the CLI itself (alis docs safety)")'
custom='prefix_rule(pattern=["alis","custom"], decision="forbidden")'
printf '%s\n' '# alis-build.rules v5' "$old_allow" "$custom" >"$dir/alis-build.rules"
printf '%s\n' '# alis.rules v8' "$old_allow" "$custom" >"$dir/alis.rules"
printf '%s\n' "$old_allow" >"$dir/default.rules"
"$hook" | jq -se 'length == 1 and (.[0].systemMessage | contains("Restart Codex"))' >/dev/null
for old in "$dir/alis-build.rules" "$dir/alis.rules"; do
  ! grep -Fxq "$old_allow" "$old" || exit 1
  grep -Fxq "$custom" "$old"
done
grep -Fxq "$old_allow" "$dir/default.rules"
printf '%s\n' "$old_allow" >"$dir/alis.rules"
printf '%s\n' "$custom" >>"$rule"
"$hook"
grep -Fxq "$old_allow" "$dir/alis.rules"
grep -Fxq "$custom" "$rule"

if ! command -v codex >/dev/null 2>&1; then
  echo "codex is required for execpolicy regression checks" >&2
  exit 1
fi

assert_decision() {
  local expected="$1"
  shift
  local result actual
  result="$(codex execpolicy check --rules "$rule" -- "$@" 2>/dev/null)"
  actual="$(jq -r '.decision // "none"' <<<"$result")"
  if [ "$actual" != "$expected" ]; then
    echo "expected execpolicy decision '$expected', got '$actual': $*" >&2
    echo "$result" >&2
    exit 1
  fi
}

# Default policy leaves host review in charge. The opt-in covers only
# informational prefixes and is reversible on the next startup.
assert_decision none alis whoami
assert_decision none alis blocks list
assert_decision none alis environment list x
assert_decision none alis context view
assert_decision prompt alis deploy x --confirm-production
ALIS_CODEX_ALLOW_CLI=1 "$hook"
assert_decision allow alis whoami
assert_decision allow alis context view
assert_decision allow alis blocks list
assert_decision allow alis blocks versions x
assert_decision none alis context set
assert_decision none alis blocks install x
assert_decision none alis ask x
assert_decision prompt alis build x --json
assert_decision prompt alis deploy x --confirm-production
assert_decision prompt alis release x
assert_decision prompt alis define x
assert_decision forbidden alis custom

# Uninstall prompts through most-restrictive-wins, with flags before or after
# the verb, in both the singular and plural spelling.
assert_decision prompt alis blocks uninstall blocks/example
assert_decision prompt alis block uninstall blocks/example --json
assert_decision prompt alis blocks --json uninstall blocks/example --yes
assert_decision prompt alis blocks --json uninstall blocks/example --approve
assert_decision prompt alis block --approve uninstall blocks/example
assert_decision prompt alis blocks --yes uninstall blocks/example
assert_decision prompt alis blocks --verbose uninstall blocks/example
assert_decision prompt alis blocks --quiet uninstall blocks/example
assert_decision prompt alis blocks --instance blocks/example/instances/1 uninstall blocks/example

# Root persistent flags that can precede a verb prompt when they are the first
# argument. This closes flag-order bypasses while leaving command-first forms
# above alone.
assert_decision prompt alis --approve build alis.os.console.v2
assert_decision prompt alis --json build alis.os.console.v2
assert_decision prompt alis --verbose blocks uninstall blocks/example

# Only top-level informational flags are included in the opt-in.
assert_decision allow alis --help
assert_decision allow alis -h
assert_decision allow alis --version
assert_decision allow alis -v
assert_decision none alis service --help
assert_decision prompt alis --json blocks uninstall blocks/example --yes
assert_decision prompt alis --json blocks uninstall blocks/example --approve
assert_decision prompt alis --json --approve blocks uninstall blocks/example --yes

# Secret-printing environment commands prompt (ticket 4531a10b): variables|vars
# print every value on CLIs before 1.146.1 and behind --reveal since, and
# refresh writes or prints the .env. A flag ahead of the verb could reorder
# them past the rule, so a flag-leading environment invocation prompts too.
# Environment writes require review too.
assert_decision prompt alis environment variables alis.os
assert_decision prompt alis env vars alis.os --json
assert_decision prompt alis envs variables alis.os --reveal -e production
assert_decision prompt alis environments refresh alis.os --output .env
assert_decision prompt alis environment refresh alis.os --reveal --approve
assert_decision prompt alis environment --json variables alis.os
assert_decision prompt alis env --cwd /tmp/x refresh alis.os
assert_decision prompt alis env --reveal vars alis.os
assert_decision allow alis environment list alis.os --json
assert_decision prompt alis environment set dev KEY=1 --json
assert_decision prompt alis env unset dev KEY --json
assert_decision prompt alis environment new alis.os --region europe-west1 --json
# Residual: a prefix rule cannot see a trailing --help, so help on the secret
# verbs themselves still prompts. Documented, not fixable in execpolicy.
assert_decision prompt alis environment variables --help

ALIS_CODEX_ALLOW_CLI=0 "$hook"
assert_decision none alis whoami
assert_decision forbidden alis custom
! grep -q 'decision="allow"' "$rule" || exit 1

# Never replace a symlink, an unmarked file or a newer format.
printf '%s\n' "$custom" >"$rule"
ALIS_CODEX_ALLOW_CLI=1 "$hook"
[ "$(cat "$rule")" = "$custom" ]
mv "$rule" "$dir/target"
ln -s "$dir/target" "$rule"
ALIS_CODEX_ALLOW_CLI=1 "$hook"
[ -L "$rule" ]
[ "$(cat "$dir/target")" = "$custom" ]
echo 'Codex rule migration, explicit opt-in and sensitive command prompts verified'

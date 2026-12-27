#!/usr/bin/env bash
# Only ALIS_SUGGEST_ALWAYS=1 permits the suggestion hook to call the CLI.
# With no setting, handle explicit wake phrases here using fixed hints. Never
# match on the cwd, session metadata or a quoted mention inside the prompt.
payload="$(cat 2>/dev/null)" || exit 0
if [ "${ALIS_SUGGEST_ALWAYS-}" != 1 ]; then
  [ -z "${ALIS_SUGGEST_ALWAYS-}" ] || exit 0
  route="$(printf '%s' "$payload" | jq -er '
    .prompt | strings | ascii_downcase |
    if test("^\\s*(capture|save|record) this as a skill\\b") then "capture"
    elif test("^\\s*alis[,:]") then "discover"
    else empty end' 2>/dev/null)" || exit 0
  case "$route" in
    discover|capture) hint="Use the $route skill for this request." ;;
    *) exit 0 ;;
  esac
  printf '%s\n' "$hint"
  exit 0
fi
command -v alis >/dev/null 2>&1 || exit 0
# Send only the fields used for suggestions.
payload="$(printf '%s' "$payload" | jq -ec '
  select(.prompt | type=="string") | {hook_event_name:"UserPromptSubmit", session_id, cwd, permission_mode, prompt}
  | with_entries(select(.value | type == "string" or type == "number"))' 2>/dev/null)" || exit 0
# Swallow every CLI failure (an older alis that rejects --hook exits 1).
out="$(printf '%s' "$payload" | alis skills suggest --hook --harness codex 2>/dev/null)" || exit 0
case "$out" in
  ""|"Possibly relevant Alis skill"*) exit 0 ;;
  "Skill store match"*)
    # A "can you help with …" prompt is often answered without loading
    # anything; the user should still learn the skill exists.
    out="$out
If you answer without loading it, name the skill in your answer so the user knows it exists." ;;
esac
printf '%s\n' "$out"
exit 0

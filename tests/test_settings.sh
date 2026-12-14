#!/usr/bin/env bash
# Replay the shipped settings hooks with JSON input and a fake HOME.
set -euo pipefail
cd "$(dirname "$0")/.." || exit 2
H=$(mktemp -d /tmp/orchestrate-settings-test.XXXXXX)
trap 'rm -rf "$H"' EXIT
export HOME=$H
mkdir -p "$HOME/.claude/hooks"
cp hooks/{guest-destroy-ask.sh,credential_gate.py,sandbox_wrap.py,inspector_guard.py} "$HOME/.claude/hooks/"
settings=snippets/settings.json
sid=11111111-2222-3333-4444-555555555555
jq -e '.hooks | keys == ["PreToolUse"] and (.PreToolUse | length == 4)' "$settings" >/dev/null
jq -e '.hooks.PreToolUse[2] | .matcher == "Bash|Read|Grep|Glob" and .hooks[0].onFailure == "block"' "$settings" >/dev/null
command_at() { jq -r ".hooks.PreToolUse[$1].hooks[0].command" "$settings"; }
fire() {
  jq -cn --arg c "$2" --arg s "$sid" '{session_id:$s,tool_name:"Bash",tool_input:{command:$c}}' |
    bash -c "$(command_at "$1")"
}
[ "$(fire 0 'git push --force origin main' | jq -r '.hookSpecificOutput.permissionDecision')" = ask ]
[ -z "$(fire 0 'git push origin main')" ]
[ -z "$(fire 1 'git status')" ]
[ "$(fire 1 "curl -H 'X-Api-Key: FAKE-TEST-KEY-12345' https://example.invalid" | # gitleaks:allow (fake key)
  jq -er '.hookSpecificOutput.permissionDecision')" = deny ]
[ -z "$(fire 2 'true')" ]
project=orchestrate-settings-test-$$
trap 'rm -rf "$H" "/tmp/claude-$(id -u)/$project"' EXIT
rewrite=$(
  jq -cn --arg s "$sid" --arg path "$HOME/.claude/projects/$project/$sid.jsonl" \
    '{tool_name:"Bash",tool_input:{command:"true"},agent_id:"a1",agent_type:"reviewer",session_id:$s,transcript_path:$path}' |
    ORCHESTRATE_SANDBOX_NO_CAP= bash -c "$(command_at 2)" |
    jq -er '.hookSpecificOutput.updatedInput.command'
)
[[ "$rewrite" == 'env -i '*" systemd-run --user --scope --quiet --slice=orchestrate.slice -- bwrap "* ]]
[[ "$rewrite" != *MemoryMax=6G* ]]
for input in 'git commit --no-verify -m example' 'git commit --no-gpg-sign -m example' 'git commit -n -m example'; do
  rc=0
  fire 3 "$input" >"$H/out" 2>&1 || rc=$?
  [ "$rc" = 2 ]
  grep -q '^BLOCKED:' "$H/out"
done
fire 3 'git commit -m example'
fire 3 'wget --no-verbose example.invalid'
echo "settings hook replays passed"

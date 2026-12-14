#!/usr/bin/env bash
# Replay Bash commands as PreToolUse JSON without executing them.
set -o pipefail
cd "$(dirname "$0")/.." || exit 2
command -v jq >/dev/null || { echo 'jq required'; exit 2; }
H=$(mktemp -d /tmp/orchestrate-guest-destroy-test.XXXXXX) || exit 2
trap 'rm -rf "$H"' EXIT
export HOME=$H
n=0 fails=0

test_hook() {
  local want=$1 command=$2 rc=0
  n=$((n+1))
  jq -cn --arg c "$command" '{tool_name:"Bash",tool_input:{command:$c}}' |
    bash hooks/guest-destroy-ask.sh > "$H/output" 2> "$H/error" || rc=$?
  if [ "$rc" -eq 0 ] && [ ! -s "$H/error" ]; then
    case $want in
      ask)
        jq -e '.hookSpecificOutput | .hookEventName == "PreToolUse" and .permissionDecision == "ask"' \
          "$H/output" >/dev/null && return
        ;;
      silent) [ ! -s "$H/output" ] && return ;;
    esac
  fi
  printf 'WRONG guest-destroy: wanted %s for %q, got exit %s\n' "$want" "$command" "$rc"
  cat "$H/output" "$H/error"
  fails=$((fails+1))
}

for command in \
  'qm destroy 9999' \
  'pct destroy 9999' \
  'pvesh delete /nodes/example/qemu/9999' \
  'git push --force origin main' \
  'git push -f' \
  'git push --force-with-lease=main origin main' \
  'git push origin :old' \
  'git push origin +main' \
  'git -C /x push --delete origin b' \
  'git branch -D b'; do
  test_hook ask "$command"
done

for command in \
  'git push origin main' \
  'git push origin feat:main' \
  'git push -u origin fix-foo' \
  'git branch -d b' \
  'git push origin main && git status -f'; do
  test_hook silent "$command"
done

echo "guest-destroy cases=$n fails=$fails"
[ "$fails" -eq 0 ]

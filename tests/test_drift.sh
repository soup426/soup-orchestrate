#!/usr/bin/env bash
# Tests for scripts/check_drift.sh.
cd "$(dirname "$0")/.." || exit 2
W=$(mktemp -d /tmp/orchestrate-drift-test.XXXXXX) || exit 2
trap 'rm -rf "$W"' EXIT
export HOME="$W/a#b.c*"
unset CLAUDE_DIR
C=$HOME/.claude
bash install.sh --no-reload >/dev/null 2>&1 || exit 2
n=0 fails=0
check() {
  local want=$1 message=$2 out rc
  shift 2
  n=$((n+1))
  out=$(bash scripts/check_drift.sh "$@" 2>&1)
  rc=$?
  if [[ "$rc" != "$want" || ( -n "$message" && "$out" != *"$message"* ) ]]; then
    echo "WRONG drift: wanted exit $want and [$message], got $rc and [$out]"
    fails=$((fails+1))
  elif [ -z "$message" ] && [ -n "$out" ]; then
    echo "WRONG drift: expected silence, got [$out]"
    fails=$((fails+1))
  fi
}

check 0 ""
check 0 "" --quiet
# The shipped sandbox hook contains one literal $HOME in a comment.
sed -i 's|\$HOME|'"$HOME"'|g' "$C/hooks/sandbox_wrap.py"
check 0 "" --quiet
truncate -s -1 "$C/hooks/sandbox_wrap.py"
check 1 "hook differs: sandbox_wrap.py" --quiet
cp hooks/sandbox_wrap.py "$C/hooks/"
rm "$C/hooks/guest-destroy-ask.sh"
check 1 "hook missing: guest-destroy-ask.sh" --quiet
cp hooks/guest-destroy-ask.sh "$C/hooks/"

for name in copy_repo.py grade grader.md ledger.py test_ledger.py roles.md SMOKE.md; do
  printf '\nlocal edit\n' >> "$C/orchestrate/$name"
  check 1 "helper differs: $name" --quiet
  rm "$C/orchestrate/$name"
  check 1 "helper missing: $name"
  cp "scripts/$name" "$C/orchestrate/"
done

printf '\nlocal edit\n' >> "$C/agents/reviewer.md"
check 0 "agent differs: reviewer.md"
rm "$C/agents/inspector.md"
check 0 "agent missing: inspector.md"
printf '\nlocal edit\n' >> "$C/skills/orchestrate/race.md"
check 0 "skill differs: orchestrate/race.md"
rm "$C/skills/board/SKILL.md"
check 0 "skill missing: board/SKILL.md"
check 0 "" --quiet
printf '%s\n' '---' > "$C/agents/custom-agent.md"
check 0 "agent not in repo: custom-agent.md" --quiet

echo "drift cases=$n fails=$fails"
[ "$fails" -eq 0 ]

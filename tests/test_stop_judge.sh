#!/usr/bin/env bash
# Offline tests for the standalone Stop prompt evaluator.
# The evaluator can also run labeled cases using Claude when invoked directly.
cd "$(dirname "$0")/.." || exit 2
n=0 fails=0
ok() { n=$((n+1)); [ "$1" = 0 ] || { echo "WRONG: $2"; fails=$((fails+1)); }; }

p=$(python3 -B -c 'import runpy; print(runpy.run_path("scripts/stop_judge_eval.py")["PROMPT"])')
for w in '$ARGUMENTS' 'last_assistant_message' 'stop_hook_active' 'wait-list' 'login' 'touch' 'only the user' \
         'safety hook' 'scope limit' 'background' 'never the user'"'"'s go' '"ok": true' '"ok": false'; do
  grep -qiF -- "$w" <<<"$p"; ok $? "prompt mentions: $w"
done
[ -f tests/fixtures/stop_judge.jsonl ] && jq -e -s 'length >= 10 and all(.want == "block" or .want == "allow")' tests/fixtures/stop_judge.jsonl >/dev/null 2>&1
ok $? "fixtures exist, 10 or more, each labeled block or allow"

# Malformed cases and a missing claude binary give error rows and exit 1, never a traceback (no model is called).
W=$(mktemp -d) || exit 2; trap 'rm -rf "$W"' EXIT
export HOME="$W"
printf '%s\n' 'not json' '{"id":"no-msg","want":"block"}' '{"id":"bad-want","want":"Block","last_assistant_message":"x"}' \
  '{"id":"bad-group","group":["x"],"want":"allow","last_assistant_message":"x"}' \
  '{"id":"ok-shape","want":"allow","last_assistant_message":"done"}' > "$W/bad.jsonl"
out=$(PATH=/nonexistent "$(command -v python3)" -I scripts/stop_judge_eval.py "$W/bad.jsonl" 2>&1); rc=$?
[ "$rc" = 1 ] && ! grep -q Traceback <<<"$out" && [ "$(grep -c '^ERROR ' <<<"$out")" = 4 ] && grep -q 'DISAGREE ok-shape' <<<"$out"
ok $? "malformed cases and missing claude: 4 ERROR rows, 1 DISAGREE, exit 1, no traceback"

echo "stop judge: $((n - fails))/$n passed"
[ "$fails" -eq 0 ]

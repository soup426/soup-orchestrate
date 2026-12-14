#!/usr/bin/env bash
# Run one live v2 smoke session in a clean toy repo. Requires Claude login and can incur usage costs.
# Usage: scripts/smoke.sh <toy repo> [prompt file]
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
repo=$(git -C "${1:?usage: smoke.sh <toy repo> [prompt file]}" rev-parse --show-toplevel)
prompt=${2:-$here/smoke-prompt.txt}
[ -f "$prompt" ] || { echo "no prompt file: $prompt" >&2; exit 2; }
status=$(git -C "$repo" status --porcelain)
[ -z "$status" ] || { echo "toy repo is not clean: $repo" >&2; exit 2; }

umask 077
out=${SMOKE_OUT:-$(mktemp -d "${TMPDIR:-/tmp}/orchestrate-smoke.XXXXXX")}
mkdir -p "$out"
out=$(cd "$out" && pwd)
start=$SECONDS
rc=0
(
  cd "$repo"
  timeout 2400 claude -p "$(cat "$prompt")" --output-format json --debug-file "$out/debug.log"
) > "$out/result.json" 2> "$out/stderr.log" || rc=$?
echo "Claude exit: $rc   elapsed: $((SECONDS - start))s   output: $out"
sid=$(jq -r '.session_id // empty' "$out/result.json")
[ -n "$sid" ] || exit 1
jq -r '"session: \(.session_id)   turns: \(.num_turns)   cost: $\(.total_cost_usd)"' "$out/result.json"

shopt -s nullglob
for transcript in "$HOME"/.claude/projects/*/"$sid".jsonl; do
  echo "transcript: $transcript"
  jq -r 'select(.message.content | type == "array") | .message.content[]
    | select(.type == "tool_use" and (.name == "Skill" or .name == "Agent" or .name == "mcp__t3_code__delegate_task"))
    | [.name, (.input.skill // .input.subagent_type // .input.title // "")] | @tsv' "$transcript"
  for agent_trace in "${transcript%.jsonl}"/subagents/*.jsonl; do
    printf '  %s sandboxed calls: %s\n' "$(basename "$agent_trace")" "$(grep -cF 'bwrap --die-with-parent' "$agent_trace" || true)"
  done
done
jq -r '.result // empty' "$out/result.json"
git -C "$repo" status --short
exit "$rc"

#!/usr/bin/env bash
# PreToolUse hook (Bash): ask before ask-first actions that have no other guard since cc-safety-net was disabled
# (2026-12-13). Any command text that destroys a Proxmox guest, including inside ssh '...' or bash -c, and git
# force-pushes, remote branch deletes and forced local branch deletes. Everything else passes silently.
cmd=$(jq -r '.tool_input.command // empty')
ask() { jq -n --arg r "$1" '{hookSpecificOutput:{hookEventName:"PreToolUse",permissionDecision:"ask",permissionDecisionReason:$r}}'; exit 0; }

if printf '%s' "$cmd" | command grep -qE '(^|[^[:alnum:]_-])(qm|pct)[[:space:]]+destroy([^[:alnum:]_-]|$)|pvesh[[:space:]]+delete[[:space:]]+[^[:space:]]*/(qemu|lxc)/[0-9]+'; then
  ask "Destroys a Proxmox guest. The user must approve this guest by name and VMID (memory: never-destroy-guests-without-asking)."
fi

# Check each command segment on its own, so a flag in one command is not read as part of a git push in another.
while IFS= read -r seg; do
  if printf '%s' "$seg" | command grep -qE '(^|[^[:alnum:]_-])git([[:space:]].*)?[[:space:]]push([[:space:]]|$)'; then
    rest=${seg#*push}
    if printf '%s' " $rest" | command grep -qE '[[:space:]](--force|--delete([[:space:]=]|$)|-[a-zA-Z]*[fd]([[:space:]]|$)|\+[^[:space:]]|:[^[:space:]])'; then
      ask "Force-push or remote branch delete (ask-first list). The user must approve this push."
    fi
  fi
  if printf '%s' "$seg" | command grep -qE '(^|[^[:alnum:]_-])git([[:space:]].*)?[[:space:]]branch[[:space:]]' &&
     printf '%s' " ${seg#*branch}" | command grep -qE '[[:space:]](-[a-zA-Z]*D([[:space:]]|$)|--delete[[:space:]].*--force|--force[[:space:]].*--delete)'; then
    ask "Force-deletes a git branch that may hold unmerged work (ask-first list). The user must approve it."
  fi
done < <(printf '%s\n' "$cmd" | tr ';&|' '\n\n\n')
exit 0

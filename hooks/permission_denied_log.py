#!/usr/bin/env python3
"""PermissionDenied hook: append one JSON line per auto mode denial to ~/.local/state/orchestrate/permission-denied.jsonl
(time, session, agent type or "main", tool, reason), so refused agent calls can be counted instead of guessed at.
The tool input is never written, and of the reason only its leading "[Category]" is kept, since free text can carry
a secret from the command.
Prints nothing and always exits 0: a logging hook must never change what Claude Code does.
shortcut: the log grows without rotation; denials are rare, so add rotation if it ever passes a few MB.
"""
import json, os, re, sys, time

try:
    d = json.load(sys.stdin)
    if isinstance(d, dict):
        # Only the leading "[Category]" of the reason is kept: free text can paraphrase a command and carry a secret.
        m = re.match(r"\s*(\[[A-Za-z ,/-]{1,60}\])", str(d.get("reason") or ""))
        rec = {"ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "session": str(d.get("session_id") or ""),
               "agent": str(d.get("agent_type") or "main") if d.get("agent_id") else "main",
               "tool": str(d.get("tool_name") or ""), "reason": m.group(1) if m else "(other)"}
        path = os.path.expanduser("~/.local/state/orchestrate/permission-denied.jsonl")
        os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)
        fd = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT | os.O_NOFOLLOW, 0o600)   # a symlink there fails
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "a") as f:
            f.write(json.dumps(rec) + "\n")
except Exception:
    pass
sys.exit(0)

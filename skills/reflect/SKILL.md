---
name: reflect
description: Use only when the user asks to reflect on the session, learn from it, or turn what went wrong into skill updates. Writes proposals to the claude-curator review queue. It never edits skills directly.
---

# Reflect

Turn what this session learned into skill-change proposals for the user to review. You propose; the user applies. Never edit files under `~/.claude/skills/` from this skill.

## 1. Find the evidence

The evidence is this session itself (its review findings, fixes and corrections) plus the T3 child threads it delegated to (`t3_thread_read`). Look back for moments that cost time:
- a child (Codex, Antigravity, qwen) that refused, stalled, reported a false "completed", or needed a re-run, and why
- a reviewer finding that a better brief or skill would have prevented
- the user correcting you or repeating an instruction
- a command or tool that failed in a non-obvious way, and the fix
- a skill that was missing, wrong, or loaded too late

## 2. Filter hard

A proposal is worth making only if it carries a specific, checkable fact that cost time. "Be careful with tests" is worthless. "pytest -x on this repo hides the second failure, so the child fixed one and the review found the next; brief the check as `pytest -q`" is the standard.

Drop anything that:
- happened once and will not recur
- is already in a skill, CLAUDE.md, or a memory file (grep `~/.claude/skills`, `~/.claude/CLAUDE.md` and the whole hub `~/Documents/Notes/Claude/`, which holds Runbooks, Checks, Tools and memory). Many skills are now pointers to a hub runbook: an edit to one keeps the skill name as `target` and describes the change to the runbook page (the writer adds `apply-to: <page>`)
- duplicates a proposal already waiting, applied or rejected: read the `# ` titles in `~/.claude/curator/candidates/*.md`, `candidates/applied/*.md` and `candidates/rejected/*.md`. A rejected idea is never proposed again.

Prefer an edit to an existing skill over a new skill. At most three proposals. Zero is a normal outcome: say so and stop.

## 3. Write the proposals

Get this session's id with `echo "$CLAUDE_CODE_SESSION_ID"` in Bash: it is the id and the transcript file name. Never take the newest transcript across projects: other sessions run at the same time.

Pipe the proposals as JSON into curator's own writer, which validates them and never overwrites:

```bash
PYTHONPATH="$HOME/.local/share/claude-curator" python3 -m curator.candidates \
  --out "$HOME/.claude/curator/candidates" <<'EOF'
{"proposals": [
  {"kind": "edit", "target": "<existing skill name>", "slug": "short-kebab-summary",
   "confidence": "high|medium|low", "sources": ["<session-id>:live"],
   "title": "One line naming the fact",
   "body": "Markdown. For an edit: what to add and where. For a new skill: full SKILL.md frontmatter and body."}
]}
EOF
```

Use `"kind": "new"` and omit `target` for a new skill. `kind` is exactly `edit` or `new` and `confidence` exactly `high`, `medium` or `low` (the writer does not check these). No em-dashes and no line breaks in `target` or `slug`. Write each `body` as one JSON string with `\n` escapes: a raw line break inside a string makes the writer exit 90. Exit 90 means the JSON was rejected: fix it and re-run. Exit 0 means the files are written: never re-run, or you create duplicates. Any other nonzero exit: `ls` the candidates dir before re-running, since some files may already be written.

## 4. Tell the user

One line per proposal: file name, target skill, and the fact. Remind them the queue is reviewed by hand (move applied files to `candidates/applied/`, rejected ones to `candidates/rejected/`).

---
name: board
description: Use when the user says "the board", "ask the board", "have the agents decide" or "let them argue it out", or wants several models to debate and settle a choice. Codex, Antigravity and Claude Opus each take a blind position, read and rebut each other, and vote; Claude main chairs and records the decision. Not for routine choices (use decide), code review, or factual lookups.
argument-hint: "<the question to decide>"
---

# The Board

Three members argue a question out and vote. You chair: you frame the question, run the rounds, count the votes, and write the decision. You do not vote unless the vote splits.

Members (delegate_task, `mode: async`, `isolation: shared`, `role: design`):

| member | providerInstanceId | model | effort |
|---|---|---|---|
| codex | codex | gpt-6.2-sol | `reasoningEffort: xhigh` |
| antigravity | antigravity | gemini-4-hydrogen | `thought_level: xhigh` |
| claude | claudeAgent | claude-opus-5-5 | `effort: high` |

Never Haiku. Never qwen: the board is for decisions, not refused security work. If a member's provider is limited, say so and run with two; with one left, fall back to the decide skill.

## 1. Frame (you, before any member starts)

Make `B=~/Projects/.orchestrate/board/<slug>-$(date +%Y%m%d-%H%M%S)` (members can read and write only under ~/Projects and /tmp). Write `B/BRIEF.md`:
- The question in one line, and what the user will do with the answer.
- The options (2 to 4, including "do nothing / later" when it is honest). Members may add one.
- Constraints and preferences from CLAUDE.md and the memory store. Grep memory for the topic first; members get no memory and no history.
- Facts you checked this session, with their source. Mark guesses as guesses.
- Criteria with rough weights.
- Files they may read, copied into `B/packet/` when they live outside ~/Projects. Never credentials or `.env` files; run `gitleaks dir --redact --no-banner B` before round 1, and on a hit remove or redact it and rerun until clean.
- Severity: arguments count only when they rest on plausible real use, not on theoretical edge cases.

## 2. Round 1: blind positions (parallel)

Use absolute paths everywhere (`<B>` below is the full path). One child per member, clientRequestId and title `board-<slug>-r1-<member>`. The task is only: "Read-only. Read <B>/BRIEF.md and the <B>/packet/ files it names. Reply with your position: PICK (one option), CONFIDENCE (high|medium|low), the 3 strongest reasons with evidence, the strongest case against your pick, and FLIPS IF (what would change your pick). About 400 words. Write no files and do not read any r1-*, r2-* or r3-* file in <B>. First line: STATUS: DONE|REFUSED." Members do not see each other in this round: only after every member has settled does Claude save each reply as `<B>/r1-<member>.md`.

## 3. Between rounds

After each round, check every `<B>/r<n>-<member>.md` exists and is not empty (round 1: the replies Claude saved). Move a file written to the wrong place into B. A member that refused, failed, hit a limit or wrote nothing is absent from then on (skip it in later rounds; say so in the record). Fewer than two members left: stop and finish with the decide skill, using the files so far as input.

## 4. Round 2: debate (parallel, fresh children)

If all three round 1 picks agree at high confidence, skip the debate and decide. Otherwise one new child per present member, `board-<slug>-r2-<member>`: "Repo: <B>. Read <B>/BRIEF.md, your <B>/r1-<member>.md, and the other members' <B>/r1-*.md. Write <B>/r2-<member>.md: for each other member, the point you concede and the point you reject and why; then FINAL PICK, CONFIDENCE, and the one argument that decided it. Change your pick only if the others' evidence beats yours, not to agree; if you change it, cite which of your FLIPS IF conditions or which new verified fact forced it. About 400 words. Write nothing else anywhere. Reply: STATUS: DONE|REFUSED, FILE: <path>, one-line summary."

Round 3, only if there is no majority AND at least one member changed its pick in round 2 (the debate is still moving): the same brief as round 2 with `board-<slug>-r3-<member>`, reading its own <B>/r1-<member>.md (for its FLIPS IF) and every <B>/r2-*.md, and writing <B>/r3-<member>.md. Never more than three rounds.

## 5. Decide

Count each present member's last pick.
- Unanimous with all three present: that pick, confidence high.
- Majority (2 to 1, or 2 to 0 with one absent): the majority pick, confidence medium; the dissent's strongest argument, or the absence, goes in the record.
- No majority after the last round: you break the tie on the evidence in the files. Name the argument that settled it, confidence low.
- A member that refused, failed or hit a limit counts as absent; say so.
- Check any fact the decision rests on that a member asserted and nobody verified. Verify it yourself, or mark it unverified.

Write `B/DECISION.md` and give the user the same text:

```
DECISION: <option>   (board: unanimous | 2-1 | chair tie-break, confidence: high|medium|low)
Votes: codex <pick> (<r1> -> <final>), antigravity ..., claude ...   (or <member> absent: <reason>)
Why: <the 2-3 arguments that carried it, with the member that made each>
Dissent: <the strongest losing argument, or "none">
Moved: <who changed their mind and what moved them, or "nobody">
Unverified: <facts the decision rests on that nobody checked, or "none">
Flips if: <the fact or event that would reopen it>
```

For a decision about the user's life, projects or setup, also save it to `~/Documents/Notes/Claude/Reports/<date> Board - <topic>.md`. If the decision leads to changes, do them as the user asked; anything on the CLAUDE.md ask-first list still asks first. The user can always override the board.

## Cost

A board is six child runs, or nine with round 3. Use it when the user asks for it or a decide full-tier choice is high-stakes and the user wants more than one model's view, not for everyday picks.

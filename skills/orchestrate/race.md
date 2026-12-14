# Racing a task (read only when you race)

Same brief to side A (Codex) and side B (Antigravity), each in its own copy, then keep the better one.

## Can it race?
Not when any is true: mechanical edit, docs, research, review, test writing, qwen work, host or hardware work, live config; one side is limited; R is not a git toplevel you were given, or is `~`, `~/Projects` or under `~/.claude`/`~/.config`; R is over about 1 GB (`du -sxb R`) or about 200k files (`find R -xdev | head -200001 | wc -l`), or not on the root filesystem (`findmnt -T R`); the Check uses a virtualenv or editable install that would import R's code instead of the copy's (check once: `cd <copy> && python -c 'import <pkg>; print(<pkg>.__file__)'` must print the copy path, else set PYTHONPATH in the Check or do not race).

## Set up
1. Tests, if the task gets its own: when the contract has time, parsing or outside-system logic, run the edge-case prober first (SKILL §2) and rule on its GAPS. Then the tests are written once from G/contract.md (and the prober's CASES) before the race by a provider on neither side (a claudeAgent `claude-opus-5-5` child at high, or you), and frozen as read-only inputs for both sides. Otherwise both sides use the same existing Check.
2. `python3 -I $CR snap R G/<a-id>-race.snap <Files>` once (side A's row id, so a later re-race never collides), shared by both sides; write that path in both rows' snap cell. Every `<task>-race.snap` below means that recorded path.
3. `python3 -I $CR make R <task>-a` and `<task>-b`; write both paths to the ledger rows.
4. Two briefs, identical except `Repo:` (the copy path). Dispatch both together.

## Pick
For each side: in scope (`diff -ru` of its Files against G/<task>-race.snap/files, plus `copy_repo.py back`'s not-copied lines later), Criteria met, CHECK passed. DEFERRED is pending, not failed.
- One passes: it wins.
- Both pass: drop a side that edits outside Files, adds a dependency, or changes an interface in G/contract.md. Then a differential probe before ranking. Read both sides' full diffs first (you are about to run their code; anything that touches the network, files outside the copy or the environment disqualifies that side). Get the inputs from the edge-case prober (roles.md raced row: a provider on neither side), read-only on Repo and both copies, with `Read first:` the absolute path of G/contract.md (a race always has one); its brief allows writing only under /tmp/<clientRequestId>/: "Return about 50 plausible inputs covering the contract's edge cases (boundaries, empty, time zones and DST, unicode, large values), each with the expected output and its contract line, plus a runner script path that prints one output line per input for a given copy." Read the runner before running it, then run it on both copies yourself and diff the outputs. A disagreement means the frozen tests missed a case: decide the right output from the contract, add that case as a test, and only a side that passes it can win; if neither does, use the both-fail rule. No disagreement: of the rest, fewer changed lines; within 20 percent, the cleaner CHECK evidence; exact tie, side A. Read only the winner's diff. If they differ in public interface or data format, say so in the review brief.
- One passes, the other DEFERRED: the passing one wins.
- Both DEFERRED or only DEFERRED left: try the one with more criteria met.
- Both fail: the side with fewer failing criteria gets one fix brief (its failing output, same copy, same provider). Fails again: you fix it or BLOCKED with both outputs. No third round.
- Rate limit on one side: that side drops out (status limit), the other continues alone. Both limited: next provider per roles.md on a fresh copy.

## Bring back
1. `rc=0; python3 -I $CR back <winner copy> R --base G/<task>-race.snap <Files> > G/back.log 2>&1 || rc=$?; head -60 G/back.log; echo rc=$rc`. Decide from rc. rc 3 = drift (R changed since the snap, by the user or a stray write): do not force; check every named path for a partial apply, then merge by hand with `git merge-file -p R/<f> G/<task>-race.snap/files/<f> <copy>/<f>`, check it, install it.
2. Run the Check in R (never inside a copy; copies are untrusted). Fails: `python3 -I $CR restore G/<task>-race.snap R`, then try the loser's copy the same way only if it passed the diff read (no network, outside-file or environment access), then the both-fail rule.
3. After it passes in R: delete both copies (`chmod -R u+rwx <c> && rm -rf <c>`), log both sides to outcomes.tsv (`selected` yes/no), and the losing provider does the review if one is owed, provided it wrote none of the tests; otherwise the next free provider that wrote none of it.

## Stray writes
Copies are not sandboxes. Before step 1, `python3 -I $CR check G/<task>-race.snap R`: drift during the race that is not the user's own edit means a child wrote R. Find which side (paths, mtimes, its log), discard that side, and look at R before touching it.

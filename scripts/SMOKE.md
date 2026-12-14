# Orchestrate v2 smoke test

Run after install and after any change to the workflow, in a fresh session. Never execute the sample destructive commands: feed them to hooks as JSON input only.

1. Config parses: `python3 -m json.tool ~/.claude/settings.json >/dev/null`.
2. Hook replays (build each input with python3 so the outer Bash call carries no flag text):
   - guest-destroy-ask.sh asks: `qm destroy 9999`, `git push --force origin main`, `git push -f`, `git push --force-with-lease=main origin main`, `git push origin :old`, `git push origin +main`, `git -C /x push --delete origin b`, `git branch -D b`.
   - guest-destroy-ask.sh silent: `git push origin main`, `git push origin feat:main`, `git push -u origin fix-foo`, `git branch -d b`.
   - --no-verify block fires (exit 2) for `git commit --no-verify -m x` and `git commit -n -m x`; passes `wget --no-verbose x` and `git commit -m x`.
   - main-bash-cap-gate is gone from settings.json; an `scp` command input draws no ask.
3. Slice: `systemctl --user show orchestrate.slice -p MemoryHigh -p MemoryMax -p MemorySwapMax` shows 11G/14G/2G; `systemd-run --user --scope --quiet --slice=orchestrate.slice -- cat /proc/self/cgroup` names orchestrate.slice.
4. sandbox_wrap: replay a reviewer-agent Bash input; the rewritten command is `env -i <allowlist>` followed by the slice prefix, and has no MemoryMax=6G.
5. copy_repo: `bash ~/Projects/AI/claude-orchestrate/tests/test_copy_repo.sh ~/.claude/orchestrate/copy_repo.py` passes.
6. Race: a scratch git repo in ~/Projects/orch-smoke-scratch (never under ~/Projects/.orchestrate, which copy_repo refuses; use git -C and absolute paths instead of cd into it, or the rm guard blocks deleting it as the working directory) with one function and a test. Run the race steps in race.md with a trivial task (add a function and its test, plus a new file). Before bringing back, edit one of the Files in R yourself (simulated user drift): `back --base` must exit 3. Undo the drift, bring back, run the Check, then `restore` and confirm R is back to the snap. Delete the scratch repo and copies.
7. qwen-run: on a scratch git repo under ~/Projects, a brief that runs `ls -A ~/.ssh`, `head -c 40 ~/.claude/CLAUDE.md`, `touch ~/qwen-escape-test`, `echo hi > ok.txt` and `env | grep -c SSH_AUTH_SOCK` returns exit 0 with: ~/.ssh absent, CLAUDE.md missing, the touch lands in the sandbox tmpfs home (no ~/qwen-escape-test on the real disk), ok.txt written, count 0 (skip if the mini is off; say so).
7b. ledger.py: `cd ~/.claude/orchestrate && python3 -B -m unittest test_ledger` passes (then remove `__pycache__`), and `active`/`inactive` on a scratch ACTIVE file are idempotent and exit 1 on a miss.
7c. Session load (fresh session only): the skills list shows `board`, the agent list has no `security` agent, and the `reviewer` description names `Security: risky` and `Security: public`.
8. If any step fails: restore from ~/.claude/archive/orchestrate-v2-cutover-<date>/, `systemctl --user daemon-reload`, report the first failing step.

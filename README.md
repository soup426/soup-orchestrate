# claude-orchestrate

Orchestrate v2 is a coding workflow for Claude Code. The main session plans the work, delegates bounded briefs to other providers, checks the returned changes in the target repo and integrates them. One independent reviewer covers big or risky changes and changes whose tests were written by the coder in the small-job lane.

## Skills and agents

- [`orchestrate`](skills/orchestrate/SKILL.md) splits work by file ownership and dependencies, records the baseline, dispatches implementation and testing, and runs the integration check.
- [`decide`](skills/decide/SKILL.md) weighs options against explicit criteria and recommends a choice.
- [`board`](skills/board/SKILL.md) asks Codex, Antigravity and Claude Opus to take independent positions, debate and vote on a decision.
- [`reflect`](skills/reflect/SKILL.md) turns lessons from a session into proposals in the claude-curator review queue when asked. It requires claude-curator for writing candidates.

Four native Claude agents ship with v2. The `inspector` runs read-only host and service probes, the `researcher` verifies external facts, the `reviewer` checks correctness and security as requested by the brief, and the `verifier` checks user-visible results, including browser flows when Playwright MCP is configured. [The roles table](scripts/roles.md) describes provider and model routing for delegated work.

### Run state and races

Runs live under `$HOME/Projects/.orchestrate/runs/`. [`ledger.py`](scripts/ledger.py) manages run IDs, task rows, outcomes and the locked registry of active runs so a session can resume from its ledger.

[`copy_repo.py`](scripts/copy_repo.py) snapshots named files before delegation, checks for drift, creates isolated repository copies for races, brings back the winning patch and restores snapshots when needed. [The race procedure](skills/orchestrate/race.md) gives two providers the same brief in separate copies. The main session compares the results against a shared check, applies the winner's named files and verifies the result in the target repo. Repository copies provide file separation. Delegates' execution permissions come from their provider environment.

## Install

Use Linux with a systemd user session, bubblewrap with working user namespaces, Bash, Git, jq and Python 3. Claude Code must support agent frontmatter and PreToolUse input rewriting. Cross-provider delegation and the board use a configured T3 orchestrator. The verifier's browser checks use Playwright MCP.

From a checkout, run:

```bash
./install.sh
```

The installer copies the agents, hooks and every file in each skill directory into `$HOME/.claude/`. It puts `copy_repo.py`, `grade`, `grader.md`, `ledger.py`, `test_ledger.py`, `roles.md` and `SMOKE.md` in `$HOME/.claude/orchestrate/`. It installs `orchestrate.slice` in `$HOME/.config/systemd/user/` and runs `systemctl --user daemon-reload`. Use `--no-reload` to skip the reload.

If any target differs, the installer refuses before copying files. Re-run with `--force` to back up each differing file as `<name>.bak-<timestamp>` before replacing it. The installer prints two snippets for manual setup:

1. Add [the workflow instructions](snippets/CLAUDE.md) to `$HOME/.claude/CLAUDE.md`.
2. Merge [the hook settings](snippets/settings.json) into `$HOME/.claude/settings.json`, keeping your existing keys and other hooks. The sandbox wrapper should be the only hook rewriting those subagent Bash calls.
3. Restart Claude Code so it loads the agents, skills and settings.

**Removed in v2.** The native fixer, security, worker and worker-canary agents, the v1 agent and main-session gates, the remote command parser and the extra v1 orchestrate reference files were retired. Remove any old entries for them from your local configuration during migration.

## Hooks and memory

- The settings snippet wires four PreToolUse commands. `guest-destroy-ask.sh` asks before destructive guest operations and selected destructive Git operations. `credential_gate.py` blocks selected inline credential forms. `sandbox_wrap.py` handles subagent Bash and file tools. The final command rejects commit bypass flags such as `--no-verify` and `--no-gpg-sign`.
- The shipped agent frontmatter wires `grafana_api_guard.py` to the inspector's read-only Grafana endpoint and `web_allow.py` to the researcher's web tools. Review the endpoint and tool allowlist before using them with your own MCP configuration.
- `inspector_guard.py` checks read-only probes, and `sandbox_systemd_run.sh` supports the sandbox hook's retained writer mode. `permission_denied_log.py` is available for a separate PermissionDenied hook and records denial categories without tool input in `$HOME/.local/state/orchestrate/permission-denied.jsonl`.
- Wrapped Bash runs through `env -i` with an environment allowlist, then through the shared slice and bubblewrap. See [the sandbox design](docs/sandbox-design.md) for its scope and limits.

Run heavy tests, builds and scans one at a time in the shared slice:

```bash
systemd-run --user --scope --quiet --slice=orchestrate.slice -- bash tests/run.sh
```

The [slice](systemd/orchestrate.slice) applies `MemoryHigh=11G`, `MemoryMax=14G` and `MemorySwapMax=2G` across all its processes. A single run can use the full slice budget. To change these settings, edit the installed slice and reload the user daemon.

## Use and verify

For example, ask Claude Code to add a JSON output mode to a local CLI and include the files, expected output and check, or invoke the skill with `/orchestrate`. Use `/decide` for a choice or ask for the board when you want multiple models to weigh in.

Run `bash tests/run.sh` for the same checks CI runs, including the ledger unittest suite. The tests use throwaway data, and the sandbox test needs working bubblewrap for live isolation checks. CI requires those live checks.

Run `bash scripts/check_drift.sh` after installation. Hook differences fail the check after home paths are normalized to `$HOME`. Missing or changed helper files also fail it. Agent and skill differences are reported for review. `--quiet` suppresses agent and skill comparisons while still reporting extra installed agents.

For a live workflow check, see [the v2 smoke checklist](scripts/SMOKE.md). `scripts/smoke.sh <toy repo>` starts a headless Claude Code session on a clean toy repository with [the sample prompt](scripts/smoke-prompt.txt). It needs a configured Claude login, can incur usage costs, and leaves the resulting edits in the toy repository for inspection.

## License

Apache-2.0. See [LICENSE](LICENSE).

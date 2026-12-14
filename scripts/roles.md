# Orchestrate roles

Checked: 2026-12-14 (orchestrator_capabilities, plus web benchmarks in ~/.local/state/orchestrate/redesign/features-*.md)

Refresh when a delegate_task fails on an unknown model or option, the user names a new model, or today's date is more than 60 days after Checked: run orchestrator_capabilities, update the rows, set Checked, continue. No benchmark tasks. Tune from ~/.local/state/orchestrate/outcomes.tsv (races there are head-to-head data).

T3 target: `providerInstanceId`, `model`, `options`. Effort keys: codex `reasoningEffort` (defaults to low if omitted, so always pass it), antigravity `thought_level`, claudeAgent `effort`. T3 Claude model ids: `claude-sonnet-5-5`, `claude-opus-5-5`. Never Haiku.

Limits are per provider: on a limit, skip every fallback on the same provider. A same-provider fallback is only for a rejected model or option.

Probed 2026-12-13: Codex and Antigravity children can write ~/Projects (so copies live in ~/Projects/.orchestrate/copies) but not /var/tmp or ~/.claude; neither can run `systemd-run --user`, so neither runs heavy checks (they return DEFERRED); Antigravity's shell cannot see ~/.local/state or ~/.claude; both read AGENTS.md.

| Role | providerInstanceId | model | effort | Fallback (different provider first) |
|---|---|---|---|---|
| Coder (race side A) | codex | gpt-6.3-astra (TRIAL from 2026-12-14: next ~5 coder jobs, note `trial-6.3` in outcomes; then compare with gpt-6.2-sol medium's 11/14 passes and Codex limit hits, keep the winner, drop this note) | medium | antigravity gemini-4-hydrogen high, then claudeAgent claude-sonnet-5-5 high |
| Coder, wide or big context (race side B) | antigravity | gemini-4-hydrogen | high | codex gpt-6.2-sol medium, then claudeAgent claude-sonnet-5-5 high |
| Hard bug, tricky algorithm (race side A) | codex | gpt-6.3-astra | high | antigravity gemini-4-hydrogen xhigh, then claudeAgent claude-sonnet-5-5 high |
| Hard bug (race side B) | antigravity | gemini-4-hydrogen | xhigh | codex gpt-6.3-astra high |
| Oracle (read-only stuck-bug diagnosis) | codex | gpt-6.3-astra | high | antigravity gemini-4-hydrogen xhigh |
| Test writer | the provider not coding it; when raced, a provider on neither side | gpt-6.2-sol medium or gemini-4-hydrogen high; raced: claudeAgent claude-opus-5-5 high | as listed | Claude main writes them |
| Edge-case prober (read-only on Repo and copies; SKILL §2 and race.md say when) | the provider not coding it; when raced, claudeAgent | solo: gpt-6.3-astra high (Antigravity or Claude coding) or gemini-4-hydrogen high (Codex coding); raced: claude-opus-5-5 high | as listed | another provider that is not coding it, else Claude main; never the coder (a fresh claudeAgent child is fine even if one wrote the race tests: the probe's inputs are judged against the contract, not the tests) |
| Reviewer (one pass: correctness, security, and the new tests) | a provider that wrote none of it, tests included | gpt-6.3-astra (codex) or gemini-4-hydrogen (antigravity) | high, xhigh when §5 risky (auth, secrets, network, untrusted input, data deletion or migration, live config, host config) | the other independent provider first; the native `reviewer` agent (Agent tool) only when both Codex and Antigravity are limited (and Claude wrote none of it), else the review stays open |
| Researcher, big reads | antigravity | gemini-4-hydrogen | high | codex gpt-6.2-sol medium, then the native `researcher` agent |
| Refused cyber work (authorized only) | qwen-run (not T3) | qwen3.6-abliterated 35B-A3B MoE (only model on the mini) | thinking off (fixed) | Claude main for the parts it will do |

Docs and mechanical edits (rename, format) use codex `gpt-6.1-terra` `low`, or antigravity `gemini-4-hydrogen` `low` (falling back to a Coder row at `low`).

Native Claude agents (Agent tool, not delegate_task; model forced to Sonnet by settings): `verifier` (Playwright), `inspector` (read-only host sweeps), and `reviewer`/`researcher` only when Codex and Antigravity are both limited. The pre-public secrets and private-terms check is Claude main running SKILL §6's commands, not an agent. Heavy checks and the integrated suite: Claude main, in orchestrate.slice.

## Orchestrate

- Use the `orchestrate` skill for coding jobs. Delegate bounded implementation briefs to other providers and verify their work in the target repo.
- Run heavy tests, builds and scans one at a time with `systemd-run --user --scope --quiet --slice=orchestrate.slice -- <command>`.
- Get one independent review of big or risky changes from a provider that wrote none of the change, including its tests.

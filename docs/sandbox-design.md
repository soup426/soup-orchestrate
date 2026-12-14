# Subagent sandbox

The PreToolUse wrapper in [settings.json](../snippets/settings.json) dispatches agent-tagged Bash, Read, Grep and Glob calls to [sandbox_wrap.py](../hooks/sandbox_wrap.py). For Bash, the hook returns a rewritten command with this structure:

```text
env -i <allowlisted environment> systemd-run --user --scope --quiet --slice=orchestrate.slice -- bwrap <mounts and namespaces> -- bash -c <command>
```

Bubblewrap mounts the root read-only and gives each call a private `/tmp`, process namespace and device view. It binds the session's scratch directory and any trusted scratchpad for writes. The reviewer and Explore also get a private network namespace. The inspector, researcher and verifier keep network access.

The wrapper masks the user runtime directory, scans for sockets under `/run` and the home directory, and hides SSH keys, GnuPG state and selected credential files. List additional paths in `$HOME/.config/orchestrate/hidden-paths`. The Read, Grep and Glob checks cover listed sensitive paths and the private runtime locations outside the session's own permitted directories.

The inspector's Bash command must pass the read-only parser in [inspector_guard.py](../hooks/inspector_guard.py). The inspector and verifier can use an existing SSH connection for permitted probes by chaining the probe after `ssh -O check <host> &&`. Keep master sockets in one directory or configure `ORCHESTRATE_SSH_SOCKET_DIR`. Put privileged host aliases in `$HOME/.config/orchestrate/ssh-hidden-hosts` to mask their master sockets. The [dedicated inspector account helper](../deploy/inspector-account.sh) is available for a host-side read-only boundary.

## Limits

The configuration applies to roles the hook recognizes. Read-only mounts still allow ordinary file reads, and the network-enabled roles retain egress. The socket scan has a depth limit and sees only sockets present when it runs. MCP calls, including browser tools, run outside bubblewrap. The sandbox governs local execution. Remote privileges depend on the host account.

[The sandbox test](../tests/test_sandbox.sh) exercises the rewritten Bash command with real bubblewrap and separately checks decisions for file tools. [The settings test](../tests/test_settings.sh) replays the configured hooks without executing the JSON command payloads.

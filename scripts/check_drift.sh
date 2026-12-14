#!/usr/bin/env bash
# Usage: scripts/check_drift.sh [--quiet]
# Hook and helper drift fails the check. Agent and skill drift is informational.
# --quiet suppresses agent and skill comparisons, but still reports extra agents.
set -euo pipefail
here=$(cd "$(dirname "$0")/.." && pwd)
python3 -B - "$here" "${CLAUDE_DIR:-$HOME/.claude}" "$HOME" "${1:-}" <<'PY'
import os
from fnmatch import fnmatchcase
from pathlib import Path
import sys

repo, installed = map(Path, sys.argv[1:3])
home = os.fsencode(sys.argv[3])
quiet = sys.argv[4] == "--quiet"
helpers = ("copy_repo.py", "grade", "grader.md", "ledger.py", "test_ledger.py",
           "roles.md", "SMOKE.md")


def compare(source, destination, kind, name, normalize=False):
    if not destination.is_file():
        print(f"{kind} missing: {name}")
        return True
    expected, actual = source.read_bytes(), destination.read_bytes()
    if normalize and home:
        expected = expected.replace(home, b"$HOME")
        actual = actual.replace(home, b"$HOME")
    if actual != expected:
        print(f"{kind} differs: {name}")
        return True
    return False


drift = False
for hook in sorted((repo / "hooks").iterdir()):
    if hook.is_file() and hook.suffix in {".py", ".sh"}:
        drift |= compare(hook, installed / "hooks" / hook.name, "hook", hook.name, normalize=True)

for name in helpers:
    drift |= compare(repo / "scripts" / name, installed / "orchestrate" / name,
                     "helper", name)

for agent in sorted((installed / "agents").glob("*.md")):
    if agent.is_file() and not (repo / "agents" / agent.name).is_file():
        print(f"agent not in repo: {agent.name}")

if not quiet:
    for agent in sorted((repo / "agents").glob("*.md")):
        compare(agent, installed / "agents" / agent.name, "agent", agent.name, normalize=True)
    skills = repo / "skills"
    for skill in sorted(skills.rglob("*")):
        name = skill.relative_to(skills)
        if len(name.parts) < 2 or any(part.startswith(".") or part == "__pycache__" for part in name.parts):
            continue
        if skill.is_symlink() or not skill.is_file():
            continue
        if any(fnmatchcase(skill.name, pattern) for pattern in ("*.pyc", "*~", "*.swp", "#*#")):
            continue
        compare(skill, installed / "skills" / name, "skill", name, normalize=True)

sys.exit(int(drift))
PY

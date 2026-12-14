#!/usr/bin/env bash
# Check the full install, refusal and backup behavior with a throwaway HOME.
cd "$(dirname "$0")/.." || exit 2
H=$(mktemp -d /tmp/orchestrate-install-test.XXXXXX) || exit 2
trap 'rm -rf "$H"' EXIT
export HOME=$H
claude=$HOME/.claude
slice=$HOME/.config/systemd/user/orchestrate.slice
n=0 fails=0
check() {
  local description=$1
  shift
  n=$((n+1))
  "$@" || { echo "FAIL: $description"; fails=$((fails+1)); }
}
run() { bash install.sh --no-reload "$@" >"$H/out.txt" 2>&1; }

check "first install" run
terms=$claude/security/private-terms.txt
check "fresh install seeds private terms" cmp -s templates/private-terms.txt "$terms"
check "seeded private terms have mode 600" test "$(stat -c %a "$terms")" = 600
for f in agents/{inspector,researcher,reviewer,verifier}.md \
         skills/{board,decide,orchestrate,reflect}/SKILL.md skills/orchestrate/race.md \
         hooks/{credential_gate,grafana_api_guard,inspector_guard,permission_denied_log,sandbox_wrap,web_allow}.py \
         hooks/{guest-destroy-ask,sandbox_systemd_run}.sh; do
  check "installed $f" cmp -s "$f" "$claude/$f"
done
for f in copy_repo.py grade grader.md ledger.py test_ledger.py roles.md SMOKE.md; do
  check "installed helper $f" cmp -s "scripts/$f" "$claude/orchestrate/$f"
done
for f in hooks/guest-destroy-ask.sh hooks/sandbox_systemd_run.sh orchestrate/grade orchestrate/copy_repo.py; do
  check "$f is executable" test -x "$claude/$f"
done
check "installed slice" cmp -s systemd/orchestrate.slice "$slice"
check "settings file was not created" test ! -e "$claude/settings.json"
check "instructions file was not created" test ! -e "$claude/CLAUDE.md"
printf '{}\n' > "$claude/settings.json"
printf 'Local instructions\n' > "$claude/CLAUDE.md"
check "identical files can be reinstalled" run
check "identical reinstall wrote no files" test "$(grep -c '^installed ' "$H/out.txt")" = 0

agent=$claude/agents/reviewer.md
printf '\n# local edit\n' >> "$agent"
cp "$agent" "$H/expected-backup"
rm "$claude/agents/inspector.md"
run
check "refuses a changed file" test "$?" = 1
check "refused install preserves the local edit" cmp -s "$agent" "$H/expected-backup"
check "refused install writes no other files" test ! -e "$claude/agents/inspector.md"
printf 'example private term\n' > "$H/expected-terms"
cp "$H/expected-terms" "$terms"
check "force install succeeds" run --force
check "force preserves existing private terms" cmp -s "$H/expected-terms" "$terms"
check "force creates the missing file" cmp -s agents/inspector.md "$claude/agents/inspector.md"
check "force restores the shipped file" cmp -s agents/reviewer.md "$agent"
backups=("$agent".bak-*)
check "force backs up the exact prior contents" cmp -s "$H/expected-backup" "${backups[0]}"
check "existing settings are unchanged" test "$(cat "$claude/settings.json")" = '{}'
check "existing instructions are unchanged" test "$(cat "$claude/CLAUDE.md")" = 'Local instructions'

fixture=$H/repo
fixture_home=$H/fixture-home
fixture_terms=$fixture_home/.claude/security/private-terms.txt
mkdir -p "$fixture" "$(dirname "$fixture_terms")" || exit 2
cp -a install.sh agents skills hooks scripts systemd snippets templates "$fixture/" || exit 2
ln -s "$H/expected-terms" "$fixture_terms" || exit 2
mkdir "$fixture/skills/__pycache__" "$fixture/skills/board/__pycache__" || exit 2
skill_with_space='board/extra notes.md'
printf 'Extra skill notes\n' > "$fixture/skills/$skill_with_space"
ignored=( '__pycache__/x.pyc' 'board/__pycache__/notes.md' 'board/SKILL.md~'
          'board/.notes' 'board/notes.pyc' 'board/notes.swp' 'board/#notes#' )
for f in "${ignored[@]}"; do
  : > "$fixture/skills/$f" || exit 2
done
ln -s SKILL.md "$fixture/skills/board/link.md" || exit 2
ln -s orchestrate "$fixture/skills/linked-skill" || exit 2
ln -s ../orchestrate "$fixture/skills/board/linked-dir" || exit 2

HOME="$fixture_home" bash "$fixture/install.sh" --force --no-reload > "$H/fixture-out.txt" 2>&1
check "install fixture copy with a private terms symlink" test "$?" = 0
check "private terms symlink is unchanged" test "$(readlink "$fixture_terms")" = "$H/expected-terms"
check "private terms symlink target is unchanged" test "$(cat "$H/expected-terms")" = 'example private term'
installed_skills=$fixture_home/.claude/skills
check "installed skill file with a space" cmp -s "$fixture/skills/$skill_with_space" "$installed_skills/$skill_with_space"
for f in "${ignored[@]}" board/link.md board/linked-dir linked-skill; do
  check "omitted $f" test ! -e "$installed_skills/$f"
  check "no dangling symlink at $f" test ! -L "$installed_skills/$f"
done
drift=$(HOME= CLAUDE_DIR="$fixture_home/.claude" bash "$fixture/scripts/check_drift.sh" 2>&1)
check "fixture drift check succeeds with empty HOME" test "$?" = 0
check "drift ignores the excluded skill files" test -z "$drift"

echo "install cases=$n fails=$fails"
[ "$fails" -eq 0 ]

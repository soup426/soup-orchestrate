#!/usr/bin/env bash
# Run each test independently and keep going after a failure.
cd "$(dirname "$0")/.." || exit 2
rc=0
# The glob also picks up standalone hook regressions in this directory.
for test in tests/test_*.sh; do
  echo "== bash $test"
  bash "$test" || rc=1
done
echo "== (cd scripts && python3 -B -m unittest test_ledger.py)"
(
  test_home=$(mktemp -d /tmp/orchestrate-ledger-test.XXXXXX) || exit 2
  trap 'rm -rf "$test_home"' EXIT
  export HOME="$test_home"
  cd scripts && python3 -B -m unittest test_ledger.py
) || rc=1
[ "$rc" -eq 0 ] && echo "ALL PASS" || echo "SOME FAILED"
exit "$rc"

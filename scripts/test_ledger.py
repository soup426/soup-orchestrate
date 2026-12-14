import datetime
import fcntl
import io
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

import ledger


TABLE = "| ID | Result | Check |\n| --- | :--- | ---: |\n"
OUTCOME_HEADER = "date\trun\ttask\tside\trole\tprovider\tmodel\teffort\tstatus\tcheck\tselected\tnote\tattempt\n"
OUTCOME = ["run", "task", "side", "role", "provider", "model", "effort",
           "DONE", "PASS", "YES", "note", "alpha"]


class LedgerTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parent)
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.ledger_file = self.root / "ledger.md"
        self.outcomes = self.root / "results" / "outcomes.tsv"
        self.active_file = self.root / "ACTIVE"

    def run_ledger(self, *args, status=0, error=None):
        stdout = io.StringIO()
        stderr = io.StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            result = ledger.main([str(arg) for arg in args])
        self.assertEqual(result, status, stderr.getvalue())
        if error is None:
            self.assertEqual(stderr.getvalue(), "")
        else:
            self.assertIn(error, stderr.getvalue())
            self.assertEqual(len(stderr.getvalue().splitlines()), 1)
        return stdout.getvalue()

    def test_id_prints_four_lowercase_hex_digits(self):
        with patch.object(ledger.os, "urandom", return_value=b"\x0a\xbc") as random:
            self.assertEqual(self.run_ledger("id"), "0abc\n")
        random.assert_called_once_with(2)

    def test_set_finds_header_after_prose_and_normalizes_value(self):
        preamble = "Notes with a | pipe.\n| Another pipe in prose\n  "
        original = preamble + TABLE + "| alpha | old | a\\|b |\n"
        self.ledger_file.write_text(original, encoding="utf-8")
        self.run_ledger("set", self.ledger_file, "alpha", " RESULT = a\n\tb  | c ")
        self.assertEqual(
            self.ledger_file.read_text(encoding="utf-8"),
            preamble + TABLE + "| alpha | a b  \\| c | a\\|b |\n",
        )

    def test_set_rejects_duplicate_id_without_editing_file(self):
        original = TABLE + "| same | a | b |\n| same | c | d |\n"
        self.ledger_file.write_text(original, encoding="utf-8")
        self.run_ledger("set", self.ledger_file, "same", "result=new",
                        status=2, error="duplicate id")
        self.assertEqual(self.ledger_file.read_text(encoding="utf-8"), original)

    def test_set_only_updates_the_first_table(self):
        later = "\nNotes\n\n" + TABLE + "| same | later | |\n"
        self.ledger_file.write_text(TABLE + "| same | first | |\n" + later,
                                    encoding="utf-8")
        self.run_ledger("set", self.ledger_file, "same", "result=changed")
        self.assertEqual(self.ledger_file.read_text(encoding="utf-8"),
                         TABLE + "| same | changed |  |\n" + later)

    def test_row_rejects_too_few_and_too_many_cells(self):
        self.ledger_file.write_text(TABLE, encoding="utf-8")
        for cells in (("new", "result"), ("new", "result", "check", "extra")):
            with self.subTest(cells=cells):
                self.run_ledger("row", self.ledger_file, *cells, status=2,
                                error="wrong cell count")
        self.assertEqual(self.ledger_file.read_text(encoding="utf-8"), TABLE)

    def test_row_rejects_duplicate_normalized_id(self):
        original = TABLE + "| a\\|b | old | |\n"
        self.ledger_file.write_text(original, encoding="utf-8")
        self.run_ledger("row", self.ledger_file, " a|b ", "new", "",
                        status=2, error="duplicate id")
        self.assertEqual(self.ledger_file.read_text(encoding="utf-8"), original)

    def test_row_inserts_normalized_cells_before_prose_and_second_table(self):
        first = TABLE + "| old | existing | |\n"
        later = "Notes with a | pipe\n\n" + TABLE + "| later | untouched | |\n"
        self.ledger_file.write_text(first + later, encoding="utf-8")
        self.run_ledger("row", self.ledger_file, "new", " two\r\n\twords  here | ", " ok ")
        self.assertEqual(self.ledger_file.read_text(encoding="utf-8"),
                         first + "| new | two words  here \\| | ok |\n" + later)

    def test_row_inserts_after_an_empty_table_without_final_newline(self):
        self.ledger_file.write_text(TABLE.rstrip("\n"), encoding="utf-8")
        self.run_ledger("row", self.ledger_file, "new", "", "")
        self.assertEqual(self.ledger_file.read_text(encoding="utf-8"),
                         TABLE + "| new |  |  |\n")

    def test_row_and_set_replace_complete_ledger_under_sidecar_lock(self):
        original = TABLE
        inserted = TABLE + "| new | initial |  |\n"
        updated = TABLE + "| new | final |  |\n"
        self.ledger_file.write_text(original, encoding="utf-8")
        self.ledger_file.chmod(0o640)
        lock_path = self.ledger_file.with_suffix(".md.lock")
        replace = os.replace
        changes = iter([(original, inserted), (inserted, updated)])

        def check_lock():
            with lock_path.open() as lock:
                with self.assertRaises(BlockingIOError):
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)

        def check_open(path, *args, **kwargs):
            if Path(path) == self.ledger_file:
                check_lock()
            return open(path, *args, **kwargs)

        def check_replace(source, destination):
            before, after = next(changes)
            self.assertEqual(Path(destination), self.ledger_file)
            self.assertEqual(Path(source).parent, self.root)
            self.assertNotEqual(Path(source), self.ledger_file)
            self.assertEqual(self.ledger_file.read_text(encoding="utf-8"), before)
            self.assertEqual(Path(source).read_text(encoding="utf-8"), after)
            check_lock()
            replace(source, destination)

        with (
            patch.object(ledger, "open", side_effect=check_open, create=True),
            patch.object(ledger.os, "replace", side_effect=check_replace) as replace_mock,
        ):
            self.run_ledger("row", self.ledger_file, "new", "initial", "")
            self.run_ledger("set", self.ledger_file, "new", "result=final")
        self.assertEqual(replace_mock.call_count, 2)
        self.assertEqual(self.ledger_file.read_text(encoding="utf-8"), updated)
        self.assertEqual(self.ledger_file.stat().st_mode & 0o777, 0o640)

    def test_outcome_rejects_eleven_or_thirteen_fields(self):
        for fields in (OUTCOME[:-1], [*OUTCOME, "extra"]):
            with self.subTest(count=len(fields)):
                self.run_ledger("outcome", self.outcomes, *fields, status=2,
                                error="usage: outcome")
        self.assertFalse(self.outcomes.exists())

    def test_outcome_rejects_invalid_status_check_and_selected(self):
        for index, name in ((7, "status"), (8, "check"), (9, "selected")):
            with self.subTest(field=name):
                fields = OUTCOME.copy()
                fields[index] = "invalid"
                self.run_ledger("outcome", self.outcomes, *fields, status=2,
                                error=f"invalid {name}")
        self.assertFalse(self.outcomes.exists())

    def test_outcome_appends_dated_rows_with_sanitized_fields(self):
        fields = OUTCOME.copy()
        fields[0] = "run\tname"
        fields[-2] = "one\ntwo\r\nthree\rfour"
        self.run_ledger("outcome", self.outcomes, *fields)
        self.run_ledger("outcome", self.outcomes, *OUTCOME)
        today = datetime.date.today().isoformat()
        prefix = "\ttask\tside\trole\tprovider\tmodel\teffort\tdone\tpass\tyes\t"
        self.assertEqual(
            self.outcomes.read_text(encoding="utf-8"),
            OUTCOME_HEADER
            + f"{today}\trun name{prefix}one two three four\talpha\n{today}\trun{prefix}note\talpha\n",
        )

    def test_outcome_uses_the_canonical_sidecar_lock_for_a_symlink(self):
        self.outcomes.parent.mkdir()
        alias = self.root / "alias.tsv"
        alias.symlink_to(self.outcomes)
        lock_path = self.outcomes.with_suffix(".tsv.lock")

        def check_open(path, *args, **kwargs):
            if Path(path) in (alias, self.outcomes):
                self.assertEqual(Path(path), self.outcomes)
                with lock_path.open() as lock:
                    with self.assertRaises(BlockingIOError):
                        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return open(path, *args, **kwargs)

        with patch.object(ledger, "open", side_effect=check_open, create=True):
            self.run_ledger("outcome", alias, *OUTCOME)
            self.run_ledger("outcome", self.outcomes, *OUTCOME, error="replay")
        self.assertTrue(alias.is_symlink())
        self.assertFalse(alias.with_suffix(".tsv.lock").exists())

    def test_outcome_preserves_headerless_legacy_rows(self):
        self.outcomes.parent.mkdir()
        fields = [*OUTCOME[:7], "done", "pass", "yes", *OUTCOME[10:]]
        legacy = "\t".join(["2020-01-01", *fields[:-1]]).encode()
        self.outcomes.write_bytes(legacy)

        self.run_ledger("outcome", self.outcomes, *OUTCOME)
        new_row = "\t".join([datetime.date.today().isoformat(), *fields]).encode()
        expected = legacy + b"\n" + new_row + b"\n"
        self.assertEqual(self.outcomes.read_bytes(), expected)
        self.run_ledger("outcome", self.outcomes, *OUTCOME, error="replay")
        self.assertEqual(self.outcomes.read_bytes(), expected)

    def test_outcome_leaves_legacy_rows_and_detects_replays_and_conflicts(self):
        self.outcomes.parent.mkdir()
        fields = [*OUTCOME[:7], "done", "pass", "yes", *OUTCOME[10:]]
        old_row = "\t".join(["2020-01-01", *fields[:-1]])
        self.outcomes.write_bytes((OUTCOME_HEADER.rstrip("\n").rsplit("\t", 1)[0]
                                   + "\r\n" + old_row + "\r\n").encode())
        legacy = self.outcomes.read_bytes()
        self.run_ledger("outcome", self.outcomes, *OUTCOME)
        appended = self.outcomes.read_bytes()
        self.assertTrue(appended.startswith(legacy))
        self.assertEqual(len(appended.splitlines()), 3)

        # A replay the next day still matches the original invocation.
        with patch.object(datetime, "date", wraps=datetime.date) as date:
            date.today.return_value = date(2030, 1, 1)
            self.assertEqual(self.run_ledger("outcome", self.outcomes, *fields,
                                             error="replay"), "")
        changed = [*OUTCOME[:-2], "different note", OUTCOME[-1]]
        self.run_ledger("outcome", self.outcomes, *changed, status=1,
                        error="conflicting run and attempt")
        self.assertEqual(self.outcomes.read_bytes(), appended)
        self.run_ledger("outcome", self.outcomes, *OUTCOME[:-1], "retry")
        self.assertEqual(len(self.outcomes.read_bytes().splitlines()), 4)

    def test_active_creates_missing_file_and_registers_once(self):
        target = self.root / "checkout"
        self.run_ledger("active", self.active_file, f" {target}/ ")
        self.run_ledger("active", self.active_file, target)
        self.assertEqual(self.active_file.read_text(encoding="utf-8"), f"{target}\n")

    def test_active_and_inactive_match_home_and_trailing_slash_forms(self):
        target = self.root / "checkout"
        self.active_file.write_text(" ~/checkout/ \n", encoding="utf-8")
        with patch.dict(os.environ, {"HOME": str(self.root)}):
            self.run_ledger("active", self.active_file, target)
            self.assertEqual(self.active_file.read_text(encoding="utf-8"),
                             f"{target}\n")
            self.run_ledger("inactive", self.active_file, " ~/checkout/ ")
        self.assertEqual(self.active_file.read_bytes(), b"")

    def test_active_stores_the_resolved_path_and_inactive_matches_symlinks(self):
        target = self.root / "checkout"
        target.mkdir()
        alias = self.root / "alias"
        alias.symlink_to(target, target_is_directory=True)
        self.run_ledger("active", self.active_file, alias)
        self.assertEqual(self.active_file.read_text(encoding="utf-8"), f"{target}\n")
        self.run_ledger("inactive", self.active_file, alias)
        self.assertEqual(self.active_file.read_bytes(), b"")

    def test_inactive_removes_matches_and_preserves_other_lines(self):
        target = self.root / "checkout"
        first = b"  keep with spaces  \r\n"
        last = b"last without newline"
        self.active_file.write_bytes(first + f"{target}/\n{target}\n".encode() + last)
        self.run_ledger("inactive", self.active_file, target)
        self.assertEqual(self.active_file.read_bytes(), first + last)
        self.run_ledger("inactive", self.active_file, target,
                        status=1, error="not active")
        self.assertEqual(self.active_file.read_bytes(), first + last)

    def test_inactive_reports_missing_file_as_not_active(self):
        self.run_ledger("inactive", self.active_file, self.root / "missing",
                        status=1, error="not active")
        self.assertFalse(self.active_file.exists())

    def test_active_and_inactive_replace_with_same_directory_temp_under_lock(self):
        lock_path = self.root / "ACTIVE.lock"
        replace = os.replace
        replacements = []

        def check_replace(source, destination):
            self.assertEqual(Path(source).parent, self.root)
            self.assertNotEqual(Path(source), self.active_file)
            self.assertEqual(Path(destination), self.active_file)
            with lock_path.open() as lock:
                with self.assertRaises(BlockingIOError):
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            replacements.append(Path(source))
            replace(source, destination)

        with patch.object(ledger.os, "replace", side_effect=check_replace):
            self.run_ledger("active", self.active_file, self.root / "checkout")
            self.run_ledger("inactive", self.active_file, self.root / "checkout")
        self.assertEqual(len(replacements), 2)
        self.assertTrue(all(not path.exists() for path in replacements))


if __name__ == "__main__":
    unittest.main()

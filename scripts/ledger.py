#!/usr/bin/env python3
"""Orchestrate ledger/outcomes helper: replaces fiddly sed upkeep.

Subcommands:
  id
      Print a fresh 4-hex-char run id (replaces the od /dev/urandom incantation).

  set <ledger.md> <rowid> col=val [col=val ...]
      Rewrite named cells in the ledger-table row whose first column equals
      <rowid>. Column names match the markdown header (case/space-insensitive),
      e.g. status, check, result. Fails if the row or a column is not found.

  row <ledger.md> cell [cell ...]
      Insert one table row right after the table's last row, even when notes
      follow the table. Pipes in cells are escaped.

  outcome <outcomes.tsv> run task side role provider model effort status check selected note
      Append one tab-joined row, prefixed with today's date (YYYY-MM-DD).
      Creates the file if missing. Tabs/newlines in fields are spaced out.

  active <ACTIVE> <G>
      Register the normalized path <G> once in the ACTIVE file.

  inactive <ACTIVE> <G>
      Remove entries matching the normalized path <G>, keeping every other
      line. Exit 1 if no entry matches.
"""
import fcntl
import os
import re
import sys
import tempfile
from pathlib import Path


OUTCOME_USAGE = (
    "usage: outcome <outcomes.tsv> run task side role provider model effort "
    "status check selected note"
)
OUTCOME_CHOICES = (
    (7, "status", {"done", "failed", "blocked", "refused", "limit", "cancelled", "lost"}),
    (8, "check", {"pass", "fail", "deferred", "-"}),
    (9, "selected", {"yes", "no", "-"}),
)


def run_id() -> str:
    return os.urandom(2).hex()


def _split_row(line: str) -> list[str]:
    # "| a | b | c |" -> ["a","b","c"]; tolerant of missing outer pipes.
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|") and not s.endswith(r"\|"):
        s = s[:-1]
    return [c.strip() for c in re.split(r"(?<!\\)\|", s)]


def _is_separator(cells: list[str]) -> bool:
    return bool(cells) and all(set(c) <= set("-: ") and "-" in c for c in cells)


def _norm(name: str) -> str:
    return "".join(ch for ch in name.lower() if ch.isalnum())


def _cell(value: str) -> str:
    return " ".join(value.split()).replace("|", r"\|")


def _table(lines: list[str]) -> tuple[int, int] | None:
    for start, line in enumerate(lines[:-1]):
        separator = lines[start + 1]
        if (
            line.lstrip().startswith("|")
            and separator.lstrip().startswith("|")
            and _is_separator(_split_row(separator))
        ):
            end = start + 2
            while end < len(lines) and lines[end].lstrip().startswith("|"):
                end += 1
            return start, end
    return None


def _row_matches(lines: list[str], start: int, end: int, rowid: str) -> list[int]:
    return [
        i for i in range(start + 2, end) if _split_row(lines[i])[0] == rowid
    ]


def set_cells(path: str, rowid: str, assigns: list[str]) -> int:
    pairs = []
    for a in assigns:
        if "=" not in a:
            sys.stderr.write(f"ledger set: not col=val: {a!r}\n")
            return 2
        k, v = a.split("=", 1)
        pairs.append((_norm(k), v))
    with open(path, encoding="utf-8") as fh:
        lines = fh.readlines()
    table = _table(lines)
    if table is None:
        sys.stderr.write("ledger set: no table header found\n")
        return 2
    start, end = table
    matches = _row_matches(lines, start, end, rowid)
    if not matches:
        sys.stderr.write(f"ledger set: no row with id {rowid!r}\n")
        return 2
    if len(matches) > 1:
        sys.stderr.write("ledger set: duplicate id\n")
        return 2
    i = matches[0]
    header = [_norm(c) for c in _split_row(lines[start])]
    cells = _split_row(lines[i])
    for k, v in pairs:
        if k not in header:
            sys.stderr.write(f"ledger set: no column {k}; have {header}\n")
            return 2
        idx = header.index(k)
        while len(cells) <= idx:
            cells.append("")
        cells[idx] = _cell(v)
    lines[i] = "| " + " | ".join(cells) + " |\n"
    with open(path, "w", encoding="utf-8") as fh:
        fh.writelines(lines)
    return 0


def add_row(path: str, cells: list[str]) -> int:
    with open(path, encoding="utf-8") as fh:
        lines = fh.readlines()
    table = _table(lines)
    if table is None:
        sys.stderr.write("ledger row: no table found\n")
        return 2
    start, end = table
    if len(cells) != len(_split_row(lines[start])):
        sys.stderr.write("ledger row: wrong cell count\n")
        return 2
    cells = [_cell(c) for c in cells]
    if _row_matches(lines, start, end, cells[0]):
        sys.stderr.write("ledger row: duplicate id\n")
        return 2
    row = "| " + " | ".join(cells) + " |\n"
    if not lines[end - 1].endswith("\n"):
        lines[end - 1] += "\n"
    lines.insert(end, row)
    with open(path, "w", encoding="utf-8") as fh:
        fh.writelines(lines)
    return 0


def _active_path(value: str) -> str:
    return os.path.realpath(os.path.expanduser(value.strip()))


def _replace_active(path: str, lines: list[str]) -> None:
    temp = tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", newline="", dir=os.path.dirname(path) or ".",
        delete=False,
    )
    try:
        with temp:
            temp.writelines(lines)
        os.replace(temp.name, path)
    finally:
        Path(temp.name).unlink(missing_ok=True)


def _update_active(path: str, g: str, register: bool) -> int:
    if not g.strip():
        sys.stderr.write("ledger active: empty run dir\n")
        return 2
    target = _active_path(g)
    with open(path + ".lock", "a", encoding="utf-8") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        try:
            with open(path, encoding="utf-8", newline="") as fh:
                lines = fh.readlines()
        except FileNotFoundError:
            lines = []

        updated = []
        matched = False
        for line in lines:
            if line.strip() and _active_path(line) == target:
                if register and not matched:
                    updated.append(target + "\n")
                matched = True
            else:
                updated.append(line)

        if not matched:
            if not register:
                sys.stderr.write("ledger inactive: not active\n")
                return 1
            if updated and not updated[-1].endswith(("\n", "\r")):
                updated[-1] += "\n"
            updated.append(target + "\n")

        if updated != lines:
            _replace_active(path, updated)
    return 0


def outcome(path: str, fields: list[str]) -> int:
    import datetime

    if len(fields) != 11:
        sys.stderr.write(OUTCOME_USAGE + "\n")
        return 2
    clean = [re.sub(r"\r\n|[\t\r\n]", " ", field) for field in fields]
    for index, name, choices in OUTCOME_CHOICES:
        clean[index] = clean[index].lower()
        if clean[index] not in choices:
            sys.stderr.write(f"ledger outcome: invalid {name}\n")
            return 2
    row = "\t".join([datetime.date.today().isoformat(), *clean]) + "\n"
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "a", encoding="utf-8") as fh:
        fh.write(row)
    return 0


def main(argv: list[str]) -> int:
    if not argv:
        sys.stderr.write("usage: ledger.py {id,set,row,outcome,active,inactive} ...\n")
        return 2
    cmd, rest = argv[0], argv[1:]
    if cmd == "id":
        print(run_id())
        return 0
    if cmd == "set":
        if len(rest) < 3:
            sys.stderr.write("usage: set <ledger.md> <rowid> col=val ...\n")
            return 2
        return set_cells(rest[0], rest[1], rest[2:])
    if cmd == "outcome":
        if not rest:
            sys.stderr.write(OUTCOME_USAGE + "\n")
            return 2
        return outcome(rest[0], rest[1:])
    if cmd == "row":
        if len(rest) < 2:
            sys.stderr.write("usage: row <ledger.md> cell ...\n")
            return 2
        return add_row(rest[0], rest[1:])
    if cmd in ("active", "inactive"):
        if len(rest) != 2:
            sys.stderr.write(f"usage: {cmd} <ACTIVE> <G>\n")
            return 2
        return _update_active(rest[0], rest[1], register=cmd == "active")
    sys.stderr.write(f"unknown subcommand: {cmd!r}\n")
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

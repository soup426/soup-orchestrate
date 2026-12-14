#!/usr/bin/env python3
"""Make a .git-less repo copy for a worker and bring back only the named files.

  copy_repo.py make <repo> <task>          Print the path of a new private copy under <base>/copies, made with reflinks
                                          where available. Base is ORCHESTRATE_HOME or ~/Projects/.orchestrate.
                                          Use <run id>-<task> when naming a copy for a run.
  copy_repo.py run <copy> [--ro <path>]... -- <cmd> [args...]
                                          Run in a copy made by make, using bwrap to isolate the network and hide
                                          the host home. The copy is writable and --ro exposes read-only paths.
                                          The command inherits only HOME, PATH, LANG and TERM from the sandbox.
                                          Return the command's exit code, or 2 for usage errors or missing bwrap.
  copy_repo.py snap <repo> <snapdir> <file>...
                                          Save named files, their modes and hashes, and which paths are absent.
  copy_repo.py check <snapdir> <repo>     Report changes since the snapshot.
  copy_repo.py back <copy> <repo> --base <snapdir> <file>...
                                          Check named files against the snapshot, then copy them back or delete them
                                          if absent in the copy. List other differences for the reviewer's scope check.
                                          New files keep their source read, write and execute permissions.
  copy_repo.py restore <snapdir> <repo>   Restore the saved bytes and modes and remove files recorded as absent.

Named paths must be plain repo-relative paths (absolute paths inside the repo are also accepted).
Paths through symlinks or .git and files that are not regular are refused.
Back and restore stage writes before changing named files. Each replacement is atomic,
but concurrent edits or an I/O failure during commit can leave a partially applied batch.
Staging can leave directory metadata changes or, if cleanup fails, empty directories.
For file operations, exit 0 when done, 2 when refused, 3 on drift.
"""
import hashlib, json, os, re, secrets, shutil, stat, subprocess, sys, tempfile, time
from contextlib import ExitStack, contextmanager, suppress
from typing import NoReturn

PREFIX = "orchestrate-copy-"
MAX_FILE = 50 << 20   # a named file over 50 MiB is refused: back reads each one whole
MAX_LIST = 40
CACHES = {"__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache"}
DIRECTORY_FLAGS = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
RUN_USAGE = "run <copy> [--ro <path>]... -- <cmd> [args...]"


def die(msg) -> NoReturn:
    print(f"copy_repo: {msg}", file=sys.stderr)
    sys.exit(2)


def show(rel):
    """Escape paths from the untrusted copy so they cannot start a line of their own."""
    return rel if rel.isprintable() else rel.encode("unicode_escape").decode("ascii")


def repo_dir(repo):
    repo = os.path.realpath(repo)
    if not os.path.isdir(repo):
        die(f"{show(repo)} is not a directory")
    return repo


def copy_base():
    return os.path.realpath(os.environ.get("ORCHESTRATE_HOME") or os.path.expanduser("~/Projects/.orchestrate"))


def remove(copy):
    subprocess.run(["chmod", "-R", "u+rwx", "--", copy], capture_output=True)   # the canary may have locked a directory
    shutil.rmtree(copy, ignore_errors=True)


def make(repo, task):
    if not re.fullmatch(r"(?:[0-9a-f]{4}-)?[A-Za-z0-9_-]{1,40}", task):
        die("the task name may hold only letters, digits, - and _")
    repo = repo_dir(repo)
    home = os.path.expanduser("~")
    base = copy_base()
    if (repo in (os.path.realpath(home), os.path.realpath(os.path.join(home, "Projects")))
            or any(os.path.commonpath((repo, root)) == root for root in
                   (base, os.path.realpath(os.path.join(home, ".claude")),
                    os.path.realpath(os.path.join(home, ".config"))))):
        die(f"refused repo {show(repo)}: protected directory")

    copies = os.path.join(base, "copies")
    if os.path.realpath(copies) != copies:
        die(f"refused copies directory {show(copies)}: it is a symlink")
    try:
        old_umask = os.umask(0o077)
        try:
            os.makedirs(copies, mode=0o700, exist_ok=True)
            copy = tempfile.mkdtemp(prefix=f"{PREFIX}{time.strftime('%Y%m%d-%H%M%S')}-{task}-", dir=copies)
        finally:
            os.umask(old_umask)
    except OSError as e:
        die(f"could not make the copy: {show(str(e))}")
    try:
        r = subprocess.run(["cp", "-a", "--reflink=auto", "--", repo + "/.", copy + "/"], capture_output=True, text=True)
        if r.returncode:
            raise OSError(f"cp failed: {r.stderr.strip()}")
        for root, dirs, files in os.walk(copy):
            for name in [x for x in dirs + files if x == ".git"]:
                p = os.path.join(root, name)
                shutil.rmtree(p) if os.path.isdir(p) and not os.path.islink(p) else os.unlink(p)
            dirs[:] = [x for x in dirs if x != ".git"]
        os.chmod(copy, 0o700)   # cp -a copied the repo's own mode onto it
    except OSError as e:
        remove(copy)   # never leave a half-made copy, which might still hold a .git
        die(f"could not make the copy: {show(str(e))}")
    print(copy)


def relative_path(f, repo=None):
    if repo is not None and f.startswith(repo + "/"):
        f = f[len(repo) + 1:]
    parts = f.split("/")
    if not f or "\0" in f or any(x in ("", ".", "..", ".git") for x in parts):
        die(f"refused '{show(f)}': give a plain relative path, never into .git")
    return f


def reject_ancestors(paths):
    paths = set(paths)
    for path in sorted(paths):
        parent = path.rpartition("/")[0]
        while parent:
            if parent in paths:
                die(f"refused '{show(path)}': '{show(parent)}' is also a named path")
            parent = parent.rpartition("/")[0]


@contextmanager
def directory(top, rel, *, mode=None, created=None):
    """Open each component below top without following symlinks. Yield None if absent."""
    fd = os.dup(top)
    try:
        for part in rel.split("/") if rel else ():
            try:
                child = os.open(part, DIRECTORY_FLAGS, dir_fd=fd)
            except FileNotFoundError:
                if mode is None:
                    yield None
                    return
                try:
                    os.mkdir(part, mode, dir_fd=fd)
                except FileExistsError:
                    pass
                else:
                    if created is not None:
                        created.append((os.dup(fd), part))
                child = os.open(part, DIRECTORY_FLAGS, dir_fd=fd)
            os.close(fd)
            fd = child
        yield fd
    finally:
        os.close(fd)


@contextmanager
def root_directory(path):
    root = os.open("/", DIRECTORY_FLAGS)
    try:
        with directory(root, os.path.abspath(path).lstrip("/")) as fd:
            if fd is None:
                die(f"refused '{show(path)}': it is not a directory")
            yield fd
    finally:
        os.close(root)


@contextmanager
def copy_directory(copy):
    copies = os.path.join(copy_base(), "copies")
    not_a_copy = f"{show(copy)} is not a copy made by copy_repo.py make"
    if os.path.dirname(copy) != copies or not os.path.basename(copy).startswith(PREFIX):
        die(not_a_copy)
    with root_directory(copy) as fd:
        st = os.fstat(fd)
        if st.st_uid != os.getuid() or st.st_mode & 0o077:
            die(not_a_copy)
        yield fd


def run(copy, args):
    if "--" not in args:
        die(f"usage: copy_repo.py {RUN_USAGE}")
    split = args.index("--")
    mounts, command = args[:split], args[split + 1:]
    if (not command or len(mounts) % 2 or any(flag != "--ro" for flag in mounts[::2])
            or not all(mounts[1::2])):
        die(f"usage: copy_repo.py {RUN_USAGE}")

    copy = os.path.normpath(copy)
    with copy_directory(copy):
        home = os.path.expanduser("~")
        home_path = os.path.abspath(home)
        real_home = os.path.realpath(home)
        protected = (copy, home_path, real_home, "/tmp", "/run", "/mnt", "/media")
        readonly = []
        for path in mounts[1::2]:
            path = os.path.abspath(os.path.expanduser(path))
            # commonpath also normalizes an absolute path starting with two slashes.
            candidates = (os.path.commonpath((path,)), os.path.realpath(path))
            if any(os.path.commonpath((candidate, target)) == candidate
                   for candidate in candidates for target in protected):
                die(f"refused --ro {show(path)}: it would shadow a protected sandbox mount")
            readonly.append(path)

        bwrap = shutil.which("bwrap")
        if bwrap is None:
            die("run requires bwrap")
        sandbox = [
            bwrap, "--die-with-parent", "--unshare-pid", "--unshare-ipc", "--unshare-net",
            "--new-session", "--ro-bind", "/", "/", "--dev", "/dev", "--proc", "/proc",
            "--tmpfs", "/tmp", "--tmpfs", home_path, "--tmpfs", "/run",
        ]
        if real_home != home_path:
            sandbox.extend(("--tmpfs", real_home))
        for path in ("/mnt", "/media"):
            if os.path.exists(path):
                sandbox.extend(("--tmpfs", path))
        sandbox.extend(("--bind", copy, copy))
        for path in readonly:
            sandbox.extend(("--ro-bind", path, path))
        sandbox.extend((
            "--chdir", copy, "--clearenv", "--setenv", "HOME", home,
            "--setenv", "PATH", "/usr/local/bin:/usr/bin:/bin",
            "--setenv", "LANG", os.environ.get("LANG", "C"), "--setenv", "TERM", "dumb",
            "--", *command,
        ))
        os.execv(bwrap, sandbox)


def entry_stat(parent, name):
    if parent is not None:
        with suppress(FileNotFoundError):
            return os.stat(name, dir_fd=parent, follow_symlinks=False)
    return None


def regular_stat(parent, name, rel, label):
    st = entry_stat(parent, name)
    if st is not None and not stat.S_ISREG(st.st_mode):
        die(f"refused '{show(rel)}': in the {label} it is not a regular file")
    return st


@contextmanager
def open_regular(parent, name, rel, label):
    # NONBLOCK and fstat catch a file swapped for a FIFO or device since the stat.
    fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent)
    with os.fdopen(fd, "rb") as fh:
        if not stat.S_ISREG(os.fstat(fh.fileno()).st_mode):
            die(f"refused '{show(rel)}': in the {label} it is not a regular file")
        yield fh


def unlink_temp(parent, name):
    with suppress(FileNotFoundError):
        os.unlink(name, dir_fd=parent)


def stage_output(stack, parent, mode, write):
    name = f".copy_repo-{secrets.token_hex(16)}"
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW
    fd = os.open(name, flags, 0o600, dir_fd=parent)
    stack.callback(unlink_temp, parent, name)
    with os.fdopen(fd, "wb") as out:
        write(out)
        out.flush()
        os.fchmod(out.fileno(), mode)
    return name


def replace(parent, source, destination):
    os.replace(source, destination, src_dir_fd=parent, dst_dir_fd=parent)


def fingerprint(fh, out=None):
    digest = hashlib.sha256()
    size = 0
    while chunk := fh.read(1 << 20):
        digest.update(chunk)
        size += len(chunk)
        if out is not None:
            out.write(chunk)
    return digest.hexdigest(), size


def snap(repo, snapdir, files):
    if not snapdir:
        die("give a snapshot directory")
    repo = repo_dir(repo)
    files = list(dict.fromkeys(relative_path(f, repo) for f in files))
    reject_ancestors(files)
    parent_path, name = os.path.split(os.path.abspath(snapdir))
    old_umask = os.umask(0o077)
    try:
        with root_directory(repo) as repo_fd, root_directory(parent_path) as parent:
            os.mkdir(name, 0o700, dir_fd=parent)
            complete = False
            try:
                with directory(parent, name) as snap_fd:
                    save_snapshot(repo_fd, snap_fd, files)
                complete = True
            finally:
                if not complete:
                    shutil.rmtree(name, dir_fd=parent)
    finally:
        os.umask(old_umask)


def save_snapshot(repo, snapdir, files):
    saved = []
    for f in files:
        head, _, name = f.rpartition("/")
        with directory(repo, head) as parent:
            if regular_stat(parent, name, f, "repo") is None:
                saved.append({"path": f, "state": "absent"})
                continue
            with open_regular(parent, name, f, "repo") as fh:
                mode = stat.S_IMODE(os.fstat(fh.fileno()).st_mode)
                saved_head = f"files/{f}".rpartition("/")[0]
                with directory(snapdir, saved_head, mode=0o700) as dest, ExitStack() as stack:
                    def save(out):
                        sha256, size = fingerprint(fh, out)
                        saved.append({"path": f, "state": "present", "mode": mode, "sha256": sha256, "size": size})

                    tmp = stage_output(stack, dest, 0o600, save)
                    replace(dest, tmp, name)
    data = (json.dumps({"files": saved}, indent=2) + "\n").encode("utf-8")
    with ExitStack() as stack:
        replace(snapdir, stage_output(stack, snapdir, 0o600, lambda out: out.write(data)), "manifest.json")


@contextmanager
def manifest(snapdir):
    if not snapdir:
        die("give a snapshot directory")
    with root_directory(snapdir) as fd:
        yield fd, read_manifest(snapdir, fd)


def read_manifest(snapdir, fd):
    name = "manifest.json"
    if regular_stat(fd, name, name, "snapshot") is None:
        die(f"refused snapshot {show(snapdir)}: missing manifest")
    try:
        with open_regular(fd, name, name, "snapshot") as fh:
            data = json.load(fh)
    except ValueError:
        die(f"refused snapshot {show(snapdir)}: invalid manifest")
    if not isinstance(data, dict) or not isinstance(data.get("files"), list):
        die(f"refused snapshot {show(snapdir)}: invalid manifest")
    entries = {}
    for entry in data["files"]:
        if not isinstance(entry, dict) or not isinstance(entry.get("path"), str):
            die(f"refused snapshot {show(snapdir)}: invalid manifest entry")
        f = relative_path(entry["path"])
        state = entry.get("state")
        if f in entries or state not in ("present", "absent"):
            die(f"refused snapshot {show(snapdir)}: invalid manifest entry for {show(f)}")
        if state == "present":
            mode, sha256, size = entry.get("mode"), entry.get("sha256"), entry.get("size")
            if (type(mode) is not int or not 0 <= mode <= 0o7777
                    or not isinstance(sha256, str) or not re.fullmatch(r"[0-9a-f]{64}", sha256)
                    or type(size) is not int or size < 0):
                die(f"refused snapshot {show(snapdir)}: invalid manifest entry for {show(f)}")
        entries[f] = entry
    reject_ancestors(entries)
    return entries


def drift_reason(parent, name, entry, st):
    if entry["state"] == "absent":
        return "created" if st is not None else None
    if st is None:
        return "deleted"
    if stat.S_IMODE(st.st_mode) != entry["mode"]:
        return "mode changed"
    if st.st_size != entry["size"]:
        return "contents changed"
    f = entry["path"]
    with open_regular(parent, name, f, "repo") as fh:
        before = os.fstat(fh.fileno())
        actual = fingerprint(fh)
        current = regular_stat(parent, name, f, "repo")
    if current is None:
        return "deleted"
    if stat.S_IMODE(current.st_mode) != entry["mode"]:
        return "mode changed"
    if (actual != (entry["sha256"], entry["size"]) or not os.path.samestat(before, current)
            or (before.st_ctime_ns, before.st_mtime_ns) != (current.st_ctime_ns, current.st_mtime_ns)):
        return "contents changed"
    return None


def drift_line(f, reason):
    return f"drift: {show(f)} ({reason})"


def report_drift(lines, cap=False):
    if lines:
        if cap:
            print_listing(lines, "paths with drift")
        else:
            for line in lines:
                print(line)
        sys.exit(3)


def drift(repo, entries, cap=False):
    lines = []
    for entry in entries:
        f = entry["path"]
        head, _, name = f.rpartition("/")
        with directory(repo, head) as parent:
            reason = drift_reason(parent, name, entry, regular_stat(parent, name, f, "repo"))
        if reason:
            lines.append(drift_line(f, reason))
    report_drift(lines, cap)


def check(snapdir, repo):
    with manifest(snapdir) as (_, entries), root_directory(repo_dir(repo)) as repo_fd:
        drift(repo_fd, entries.values())


@contextmanager
def repo_staging():
    created = []
    try:
        with ExitStack() as stack:
            yield stack, created
    finally:
        # Remove newly created directories if they stayed empty, after removing staged files.
        for parent, name in reversed(created):
            with suppress(OSError):
                os.rmdir(name, dir_fd=parent)
            os.close(parent)


def stage_change(repo, stack, created, entry, write=None, mode=None):
    f = entry["path"]
    head, _, name = f.rpartition("/")
    parent = stack.enter_context(directory(repo, head, mode=0o777 if write is not None else None, created=created))
    regular_stat(parent, name, f, "repo")
    tmp = stage_output(stack, parent, mode, write) if write is not None else None
    return entry, parent, tmp


@contextmanager
def checked_target(repo, change, verify_base):
    entry, staged_parent, tmp = change
    f = entry["path"]
    head, _, name = f.rpartition("/")
    with directory(repo, head) as parent:
        if (parent is None) != (staged_parent is None) or (
                parent is not None and not os.path.samestat(os.fstat(parent), os.fstat(staged_parent))):
            die(f"refused '{show(f)}': its parent directory changed during staging")
        st = regular_stat(parent, name, f, "repo")
        if st is not None or tmp is not None:
            if not os.access(".", os.W_OK | os.X_OK, dir_fd=parent):
                die(f"refused '{show(f)}': its parent directory is not writable")
            if st is not None:
                parent_st = os.fstat(parent)
                if parent_st.st_mode & stat.S_ISVTX and os.geteuid() not in (0, st.st_uid, parent_st.st_uid):
                    die(f"refused '{show(f)}': its parent directory has the sticky bit set")
        if verify_base:
            reason = drift_reason(parent, name, entry, st)
            if reason:
                report_drift([drift_line(f, reason)])
        yield parent, name, st


def apply_changes(repo, changes, *, verify_base=False):
    for change in changes:
        with checked_target(repo, change, verify_base):
            pass
    for change in changes:
        with checked_target(repo, change, verify_base) as (parent, name, st):
            tmp = change[2]
            if tmp is not None:
                replace(parent, tmp, name)
            elif st is not None:
                os.unlink(name, dir_fd=parent)


def restore(snapdir, repo):
    with manifest(snapdir) as (snap_fd, entries), root_directory(repo_dir(repo)) as repo_fd, repo_staging() as staging:
        changes = []
        for f, entry in entries.items():
            if entry["state"] == "absent":
                continue
            head, _, name = f"files/{f}".rpartition("/")
            with directory(snap_fd, head) as parent:
                if regular_stat(parent, name, f, "snapshot") is None:
                    die(f"refused snapshot {show(snapdir)}: missing saved file {show(f)}")
                with open_regular(parent, name, f, "snapshot") as fh:
                    def restore_file(out):
                        if fingerprint(fh, out) != (entry["sha256"], entry["size"]):
                            die(f"refused snapshot {show(snapdir)}: saved file {show(f)} does not match its manifest")

                    changes.append(stage_change(repo_fd, *staging, entry, restore_file, entry["mode"]))
        # Writes can recreate a parent shared with a path that was absent.
        for entry in entries.values():
            if entry["state"] == "absent":
                changes.append(stage_change(repo_fd, *staging, entry))
        apply_changes(repo_fd, changes)


def plan(copy, entry):
    f = entry["path"]
    head, _, name = f.rpartition("/")
    present = entry["state"] == "present"
    with directory(copy, head) as parent:
        st = regular_stat(parent, name, f, "copy")
        if st is None:
            return ("deleted" if present else "absent in both",)
        if st.st_size > MAX_FILE:
            die(f"refused '{show(f)}': over {MAX_FILE >> 20} MiB")
        with open_regular(parent, name, f, "copy") as fh:
            copy_mode = stat.S_IMODE(os.fstat(fh.fileno()).st_mode)
            data = fh.read(MAX_FILE + 1)
    if len(data) > MAX_FILE:
        die(f"refused '{show(f)}': over {MAX_FILE >> 20} MiB")
    if not present:
        return "created", data, copy_mode & 0o777
    # Existing files keep the repo's read and write bits. The copy's owner exec
    # bit, which git tracks, is given wherever read is.
    base = entry["mode"] & 0o666
    mode = base | ((base & 0o444) >> 2 if copy_mode & 0o100 else 0)
    if entry["mode"] in (copy_mode, mode) and entry["sha256"] == hashlib.sha256(data).hexdigest():
        return ("unchanged",)
    return "updated", data, mode


def cached(rel):
    parts = rel.split("/")
    return any(part in CACHES for part in parts) or any(
        parent == "node_modules" and part == ".cache" for parent, part in zip(parts, parts[1:]))


def list_tree(top, visit, unreadable, *, skip_git=False):
    # Reopen each queued directory from the root so the walk uses bounded descriptors.
    pending = [""]
    while pending:
        head = pending.pop()
        try:
            with directory(top, head) as parent:
                if parent is None:
                    continue
                for name in os.listdir(parent):
                    rel = os.path.join(head, name)
                    if cached(rel) or (skip_git and name == ".git"):
                        continue
                    try:
                        st = entry_stat(parent, name)
                    except OSError:
                        unreadable(rel)
                        continue
                    if st is not None and visit(rel, st) and stat.S_ISDIR(st.st_mode):
                        pending.append(rel)
        except OSError:
            unreadable(head or ".")


def differs(copy, repo, named):
    """List other differences by type, size or mtime. A change that keeps size and mtime is missed."""
    out, seen = [], set()

    def copy_entry(rel, st):
        seen.add(rel)
        if rel in named:
            return True
        head, _, name = rel.rpartition("/")
        with suppress(OSError):
            with directory(repo, head) as parent:
                other = entry_stat(parent, name)
            if other is None or stat.S_IFMT(st.st_mode) != stat.S_IFMT(other.st_mode) or (
                    stat.S_ISREG(st.st_mode) and (st.st_size, st.st_mtime_ns) != (other.st_size, other.st_mtime_ns)):
                out.append(f"not copied: {show(rel)}")
                return False  # List a new directory once.
            return True
        out.append(f"unreadable: {show(rel)}")
        return False

    def repo_entry(rel, st):
        if not stat.S_ISDIR(st.st_mode) and rel not in seen and rel not in named:
            out.append(f"not in the copy (left as is): {show(rel)}")
        return True

    list_tree(copy, copy_entry, lambda rel: out.append(f"unreadable: {show(rel)}"))
    list_tree(repo, repo_entry, lambda rel: None, skip_git=True)
    return out


def print_listing(lines, suffix):
    for line in lines[:MAX_LIST]:
        print(line)
    if len(lines) > MAX_LIST:
        print(f"... and {len(lines) - MAX_LIST} more {suffix}")


def back(copy, repo, snapdir, files):
    if not files:
        die("name the files to copy back (the brief's Files)")
    copy, repo = os.path.normpath(copy), repo_dir(repo)
    with copy_directory(copy) as copy_fd, root_directory(repo) as repo_fd, manifest(snapdir) as (_, entries):
        files = list(dict.fromkeys(relative_path(f, repo) for f in files))
        for f in files:
            if f not in entries:
                die(f"refused '{show(f)}': it is not in the base snapshot")
        drift(repo_fd, (entries[f] for f in files), cap=True)
        lines = []
        with repo_staging() as staging:
            changes = []
            for f in files:
                entry = entries[f]
                action, *payload = plan(copy_fd, entry)
                if payload:
                    data, mode = payload
                    changes.append(stage_change(repo_fd, *staging, entry, lambda out: out.write(data), mode))
                elif action == "deleted":
                    changes.append(stage_change(repo_fd, *staging, entry))
                lines.append(f"{action}: {show(f)}")
            apply_changes(repo_fd, changes, verify_base=True)
        print_listing(lines, "named files")
        print_listing(differs(copy_fd, repo_fd, set(files)), "not copied")


def main(a):
    if a[:1] == ["make"] and len(a) == 3:
        make(a[1], a[2])
    elif a[:1] == ["run"] and len(a) >= 2:
        run(a[1], a[2:])
    elif a[:1] == ["snap"] and len(a) >= 4:
        snap(a[1], a[2], a[3:])
    elif a[:1] == ["check"] and len(a) == 3:
        check(a[1], a[2])
    elif a[:1] == ["back"] and len(a) >= 5 and a[3] == "--base":
        back(a[1], a[2], a[4], a[5:])
    elif a[:1] == ["restore"] and len(a) == 3:
        restore(a[1], a[2])
    else:
        die(f"usage: copy_repo.py make <repo> <task> | {RUN_USAGE} | snap <repo> <snapdir> <file>... | check <snapdir> <repo> | "
            "back <copy> <repo> --base <snapdir> <file>... | restore <snapdir> <repo>")


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except OSError as e:
        die(f"refused: {show(str(e))}")

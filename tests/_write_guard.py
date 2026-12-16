#!/usr/bin/env python3
"""Test-suite write guard: refuse any test-driven mutation of the real repo.

A single permanent ``sys.addaudithook`` per process raises ``RuntimeError``
the moment a test (or code under test) would modify a path inside the
repository under test, instead of writing to its own temp directory.

Background (2026-11-30 incident): one unit test invoked a script in apply
mode without pinning its input path, and a full battery run rotated rows out
of the real ``.agents/project_knowledge/tasks.md``. The single call site was
fixed; this guard makes the *next* one fail immediately.

Design constraints:
- Self-contained: imports NOTHING from ``scripts/`` (a guard must not depend
  on the code it watches). Python 3.10+ standard library only.
- Exactly one hook per process. Audit hooks cannot be removed in CPython, so
  ``install`` is idempotent: the second call adds no second hook and returns
  False.
- The hook itself must never raise for events it does not understand: any
  unexpected argument shape is ignored. Reads are never blocked.

Path resolution: a relative path is resolved against ``os.getcwd()`` at EVENT
time, then ``os.path.realpath`` + ``os.path.normcase``; a leading Windows
``\\\\?\\`` prefix is stripped; ``repo_root`` is normalized the same way.
Membership is ``path == root or path.startswith(root + os.sep)``, so a
sibling directory whose name merely *starts with* the repository name is not
inside.

Lane G (defect 10): an audit event that CARRIES a ``dir_fd`` (the removal
family, ``os.mkdir``/``os.chmod``, the rename/link family, ``os.symlink`` —
positions per the CPython audit table, docs.python.org/3/library/audit_events.html)
resolves a RELATIVE candidate path against the directory the descriptor
points at (``/proc/self/fd/<n>`` on Linux), not against the cwd. An
absolute path ignores the descriptor, as the OS does. A descriptor the
guard cannot resolve makes the event a violation — a false alarm, never a
blind eye. Events without a descriptor keep the cwd semantics above.

Allowed (never blocked): paths with a suffix from ``allowed_suffixes`` and
paths whose final component IS one of ``allowed_dir_names`` (so creating or
removing the bytecode-cache directory itself is fine). Everything else inside
the repo — including e.g. a ``.txt`` dropped into ``__pycache__`` — is a
violation.

Semantics note for two-path events: the hook fires when the event would
*modify* a path inside the repo. Rename-family events (``os.rename``,
``os.replace``, ``shutil.move``) modify BOTH endpoints (the source is
vacated), so source and destination are both checked. Copy/link-family events
(``shutil.copyfile``, ``shutil.copymode``, ``shutil.copystat``, ``os.link``,
``os.symlink``) only write their destination; their source is read or
referenced, so only the destination is checked (copying FROM the repo into a
test's temp dir is a legitimate read).
"""

from __future__ import annotations

import os
import sys
import threading

__all__ = ["install"]

_MESSAGE_TEMPLATE = (
    "test-suite write guard: {event} on {path} is inside the repository "
    "({repo_root}); tests must write to a temp directory"
)

# Windows extended-length / extended-UNC path prefixes produced by realpath.
_WIN_PREFIX = "\\\\?\\"
_WIN_UNC_PREFIX = "\\\\?\\UNC\\"

# Audit events whose first argument is the (single) modified path.
_SINGLE_PATH_EVENTS = frozenset(
    {
        "os.remove",
        "os.rmdir",
        "os.mkdir",
        "os.chmod",
        "os.truncate",
        "shutil.rmtree",
    }
)

# Audit events that move a path: BOTH endpoints modify the tree (the source
# path is vacated, the destination is created).
_RENAME_SEMANTICS_EVENTS = frozenset(
    {
        "os.rename",
        "os.replace",
        "shutil.move",
    }
)

# Audit events that write only their second argument (destination); the
# first argument is read or referenced, never modified.
_COPY_SEMANTICS_EVENTS = frozenset(
    {
        "shutil.copyfile",
        "shutil.copymode",
        "shutil.copystat",
        "os.link",
        "os.symlink",
    }
)

# Lane G (defect 10): position of the dir_fd argument(s) in the audit
# payloads that carry them (CPython audit table,
# docs.python.org/3/library/audit_events.html):
#   os.remove / os.rmdir: (path, dir_fd)                     -> fd at 1
#   os.mkdir / os.chmod:  (path, mode, dir_fd)               -> fd at 2
#   os.rename (os.replace emits the same event) / os.link:
#                         (src, dst, src_dir_fd, dst_dir_fd) -> 2 and 3
#   os.symlink:           (src, dst, dir_fd)                 -> fd at 2 (dst)
#   open, os.truncate and every shutil.* event carry no dir_fd.
# An entry that is absent, None or not a plain int means the event carries
# no descriptor -> today's cwd semantics.
_DIR_FD_POSITIONS = {
    "os.remove": (1,),
    "os.rmdir": (1,),
    "os.mkdir": (2,),
    "os.chmod": (2,),
    "os.truncate": (),
    "shutil.rmtree": (),
    "os.rename": (2, 3),
    "os.link": (2, 3),
    "os.symlink": (2,),
}


def _dir_fd_at(args: tuple, pos: int):
    """The plain-int dir_fd argument at ``pos``, else None."""
    if 0 <= pos < len(args):
        value = args[pos]
        if isinstance(value, int) and not isinstance(value, bool):
            return value
    return None


def _candidates_with_dir_fds(event: str, args: tuple) -> list:
    """(path candidate, its dir_fd or None) pairs for one audit event.

    The copy-family keeps its destination-only view (the source is read or
    referenced, never modified): for those events the pair is the
    destination plus the destination's descriptor.
    """
    if event == "open":
        return [(args[0], None)] if args else []
    if event in _SINGLE_PATH_EVENTS:
        positions = _DIR_FD_POSITIONS.get(event, ())
        fd = _dir_fd_at(args, positions[0]) if positions else None
        return [(args[0], fd)] if args else []
    if event in _RENAME_SEMANTICS_EVENTS:
        if len(args) < 2:
            return []
        return [(args[0], _dir_fd_at(args, 2)), (args[1], _dir_fd_at(args, 3))]
    if event in _COPY_SEMANTICS_EVENTS:
        if len(args) < 2:
            return []
        if event == "os.link":
            return [(args[1], _dir_fd_at(args, 3))]
        if event == "os.symlink":
            return [(args[1], _dir_fd_at(args, 2))]
        return [(args[1], None)]  # shutil.copy*: no dir_fd in the payload
    return []


def _resolve_dir_fd(dir_fd):
    """Resolve an open directory descriptor to its path (Lane G, defect 10).

    On Linux ``/proc/self/fd/<n>`` reads back as a symlink to the open
    directory. Any other outcome (no /proc, stale or foreign descriptor)
    returns None — the caller then treats the event as INSIDE the
    repository: a false alarm, never a blind eye.
    """
    if not isinstance(dir_fd, int) or isinstance(dir_fd, bool) or dir_fd < 0:
        return None
    try:
        return os.readlink(f"/proc/self/fd/{dir_fd}")
    except (OSError, ValueError):
        return None


# Characters in an ``open`` mode string that mean "not a pure read".
_WRITE_OPEN_MODE_CHARS = ("w", "a", "x", "+")

# fd-level ``open`` audit events carry an int flags bitmask instead of a mode
# string; any of these bits means the fd can be (or is being) written.
_WRITE_OPEN_FLAG_MASK = (
    os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND
)

_install_lock = threading.Lock()
_installed = False


def _open_mode_writes(mode: object, flags: object) -> bool:
    """True when an ``open`` audit event's mode/flags indicate a write.

    Text-level opens carry a mode string ("w", "a", "rb+", ...); fd-level
    opens (os.open) carry mode=None and an int flags bitmask instead.
    """
    if isinstance(mode, str):
        return any(ch in mode for ch in _WRITE_OPEN_MODE_CHARS)
    if isinstance(flags, int) and not isinstance(flags, bool):
        return bool(flags & _WRITE_OPEN_FLAG_MASK)
    return False


def _strip_win_prefix(path: str) -> str:
    """Drop a leading Windows ``\\\\?\\`` (or ``\\\\?\\UNC\\``) prefix."""
    if path.startswith(_WIN_UNC_PREFIX):
        return "\\\\" + path[len(_WIN_UNC_PREFIX):]
    if path.startswith(_WIN_PREFIX):
        return path[len(_WIN_PREFIX):]
    return path


def _normalize(path: object) -> "str | None":
    """Event-time absolute normalization of one path argument.

    Returns None for anything that is not a usable path (None, ints / fd
    numbers, non-path types, empty strings). Never raises and never touches
    the filesystem beyond stat-class syscalls made by ``realpath`` (which
    fire only read-class audit events the hook ignores, so there is no
    hook re-entry).
    """
    if path is None or isinstance(path, (int, bool)):
        return None
    try:
        text = os.fsdecode(path)
    except (TypeError, ValueError):
        return None
    if not text:
        return None
    # Resolve against os.getcwd() AT EVENT TIME (abspath), then resolve links.
    absolute = os.path.abspath(text)
    try:
        real = os.path.realpath(absolute)
    except (OSError, ValueError):
        real = absolute
    return os.path.normcase(_strip_win_prefix(real))


def _is_allowed(norm_path: str, dir_names: frozenset, suffixes: frozenset) -> bool:
    """Bytecode-cache style allowlist.

    A path is allowed when its suffix is in ``suffixes`` (e.g. ``.pyc``) or
    when its final component IS one of ``dir_names`` (so creating/removing
    the cache directory itself is fine). Anything else inside the repo —
    including a ``.txt`` inside ``__pycache__`` — is not allowed.
    """
    base = os.path.basename(norm_path)
    if base in dir_names:
        return True
    _, ext = os.path.splitext(base)
    return ext in suffixes


def _evaluate(event: str, args: tuple, root_norm: str, dir_names: frozenset,
              suffixes: frozenset, root_display: str) -> "str | None":
    """Return the violation message for this event, or None when allowed."""
    if event == "open":
        mode = args[1] if len(args) > 1 else None
        flags = args[2] if len(args) > 2 else None
        if not _open_mode_writes(mode, flags):
            return None

    for candidate, dir_fd in _candidates_with_dir_fds(event, args):
        norm = None
        if dir_fd is not None:
            try:
                cand_text = os.fsdecode(candidate) if candidate is not None else None
            except (TypeError, ValueError):
                cand_text = None
            if cand_text and not os.path.isabs(cand_text):
                base = _resolve_dir_fd(dir_fd)
                if base is None:
                    # A dir_fd the guard cannot resolve is treated as inside
                    # the repository — a false alarm, never a blind eye.
                    return (
                        _MESSAGE_TEMPLATE.format(
                            event=event, path=candidate, repo_root=root_display
                        )
                        + " (the event's dir_fd could not be resolved; "
                        "treated as inside the repository)"
                    )
                norm = _normalize(os.path.join(base, cand_text))
        if norm is None:
            # No descriptor, or an absolute path / undecodable candidate the
            # descriptor cannot apply to: resolve as before Lane G.
            norm = _normalize(candidate)
        if norm is None:
            continue
        inside = norm == root_norm or norm.startswith(root_norm + os.sep)
        if inside and not _is_allowed(norm, dir_names, suffixes):
            return _MESSAGE_TEMPLATE.format(
                event=event, path=candidate, repo_root=root_display
            )
    return None


def install(
    repo_root: "str | os.PathLike[str]",
    allowed_dir_names: "tuple[str, ...] | list[str]" = ("__pycache__",),
    allowed_suffixes: "tuple[str, ...] | list[str]" = (".pyc",),
) -> bool:
    """Install the write-guard audit hook for ``repo_root``.

    Returns True when this call installed the hook, False when a hook was
    already installed in this process (idempotent: audit hooks cannot be
    removed, so a second install must never add a second hook — the FIRST
    root wins).
    """
    global _installed
    with _install_lock:
        if _installed:
            return False
        root_norm = _normalize(os.fspath(repo_root))
        if root_norm is None:
            raise ValueError(f"invalid repo_root: {repo_root!r}")
        dir_names = frozenset(name.lower() for name in allowed_dir_names)
        suffixes = frozenset(suffix.lower() for suffix in allowed_suffixes)
        root_display = os.fspath(repo_root)

        def _hook(event: str, args: tuple) -> None:
            # An event with an unexpected shape must never raise from the
            # hook itself; the deliberate RuntimeError is raised outside the
            # guarded region so it always propagates.
            message = None
            try:
                message = _evaluate(
                    event, args, root_norm, dir_names, suffixes, root_display
                )
            except Exception:
                return
            if message is not None:
                raise RuntimeError(message)

        sys.addaudithook(_hook)
        _installed = True
        return True

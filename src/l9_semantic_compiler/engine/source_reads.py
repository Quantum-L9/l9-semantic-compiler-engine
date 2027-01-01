"""Which files a compilation reads, observed and not declared by each pass.

A list kept by hand of what every pass reads would be wrong as soon as a pass changed. This asks the
interpreter: while a recording is open, every file opened for reading is noted. A step that only takes a
digest runs under :func:`digests_only`, so its reads do not count as use of the content.

The interpreter's audit hook cannot be removed. It is installed with the first recording and does nothing
outside one. Threads count, because a pass may run on its own stack (``engine/own_stack.py``). Two
recordings at once see each other's reads, so each may report too few unread files, never too many.
"""

from __future__ import annotations

import os
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

_open: list[SourceReads] = []
_muted = 0
_installed = False


class SourceReads:
    """The files read so far, as resolved paths."""

    def __init__(self) -> None:
        self._paths: set[str] = set()

    def note(self, path: str) -> None:
        self._paths.add(path)

    def covers(self, path: Path) -> bool:
        """Whether *path*, or a file in it when it is a directory, was read."""
        wanted = os.path.realpath(path)
        inside = wanted.rstrip(os.sep) + os.sep
        return any(p == wanted or p.startswith(inside) for p in self._paths)

    def below(self, directory: Path) -> set[Path]:
        """The files read in *directory*, relative to it."""
        root = Path(os.path.realpath(directory))
        return {
            path.relative_to(root)
            for path in map(Path, self._paths)
            if path.is_relative_to(root) and path.is_file()
        }


def _observe(event: str, args: tuple[Any, ...]) -> None:
    if event != "open" or not _open or _muted:
        return
    target, mode = args[0], args[1] if len(args) > 1 else None
    if isinstance(target, int) or (isinstance(mode, str) and "r" not in mode):
        return
    try:
        path = os.path.realpath(os.fsdecode(target))
    except (TypeError, ValueError, OSError):
        return
    for reads in tuple(_open):
        reads.note(path)


@contextmanager
def recording() -> Iterator[SourceReads]:
    """Note every file read until the block ends."""
    global _installed
    if not _installed:
        sys.addaudithook(_observe)
        _installed = True
    reads = SourceReads()
    _open.append(reads)
    try:
        yield reads
    finally:
        _open.remove(reads)


@contextmanager
def digests_only() -> Iterator[None]:
    """Reads in this block bind bytes and use no content, so no recording notes them."""
    global _muted
    _muted += 1
    try:
        yield
    finally:
        _muted -= 1


__all__ = ["SourceReads", "digests_only", "recording"]

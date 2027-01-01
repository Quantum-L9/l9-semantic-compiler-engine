"""Which compiler this is: a digest over its own installed source and packaged data (docs/adr/0045).

Two working copies can state one version. What they do is decided by the files of this package, so those are
what the digest covers. It says nothing about where the package lies, the interpreter or the dependencies.
"""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

from .canonical import digest, digest_bytes
from .errors import UnsatisfiedPrecondition
from .source_reads import digests_only

PACKAGE_ROOT = Path(__file__).resolve().parents[1]

_COMPILED = (".pyc", ".pyo")
_CACHE = "__pycache__"


def source_files(root: Path) -> dict[str, Path]:
    """Every file of the package in *root* that counts, by its relative name.

    Left out is only what a tool or the interpreter leaves behind: ``__pycache__``, compiled modules and names
    that begin with a dot. Any other file counts, so a new sort of packaged data is never left out unseen.
    """

    def unreadable(exc: OSError) -> None:
        raise exc

    found: dict[str, Path] = {}
    for folder, directories, names in os.walk(
        root, followlinks=True, onerror=unreadable
    ):
        directories[:] = [
            d for d in directories if d != _CACHE and not d.startswith(".")
        ]
        for name in names:
            if not name.startswith(".") and not name.endswith(_COMPILED):
                path = Path(folder) / name
                found[path.relative_to(root).as_posix()] = path
    return found


def digest_of_source(root: Path) -> str:
    """The digest of the package in *root*: equal for equal files under equal names, wherever it lies.

    A file or folder that cannot be read, such as a link that leads nowhere, is refused by name.
    """
    try:
        with digests_only():
            return digest(
                {
                    name: digest_bytes(path.read_bytes())
                    for name, path in source_files(root).items()
                }
            )
    except OSError as exc:
        raise UnsatisfiedPrecondition(
            "the installed compiler is damaged: a file of its package cannot be read",
            diagnostics={"file": str(exc.filename), "detail": exc.strerror},
        ) from exc


@lru_cache(maxsize=1)
def compiler_source_digest() -> str:
    """The digest of the running compiler, taken once in a process."""
    return digest_of_source(PACKAGE_ROOT)


__all__ = ["PACKAGE_ROOT", "compiler_source_digest", "digest_of_source", "source_files"]

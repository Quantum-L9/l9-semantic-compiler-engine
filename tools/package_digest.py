"""Compute the compiler's package digest at a commit: one sha256 over ``src/l9_semantic_compiler``.

L8-PKGDIGEST (CONSTELLATION-ADVANCE-2, SCE issue 76; master ruling MC-A448, option a). A consumer
that pins the compiler by commit also pins the content of the package it imports at that commit
(Website-Bot ``config/semantic-compiler.json`` ``package_digest``, checked by
``src/realization/semanticCompiler.ts`` ``packageDigest``). This tool computes that value from git
objects alone, so a release can publish it and a consumer can compare against it without trusting
a checkout.

The canonicalization is Website-Bot's ``digestDirectory`` (``src/services/hashing.ts``), with one
deliberate difference ruled by the master (MC-A448):

* **Input:** the regular files of ``git archive <commit> src/l9_semantic_compiler``, read from git
  objects and never from a working tree. A symbolic link is refused, as ``collectRegularFiles``
  refuses one.
* **Excluded:** any path with a ``__pycache__`` segment, and any path ending in ``.pyc``
  (``isPackageNoise``).
* **Path:** relative to the package directory, with ``/`` separators.
* **Per file:** ``<path>\\0<sha256 hex of the bytes>\\0<byte length>\\n``.
* **Order:** code-unit order, which is ``comparePaths`` in the same ``hashing.ts``. It is *not*
  ``localeCompare``, which ``digestDirectory`` still uses today. That ICU collation depends on
  the runtime locale and puts ``_`` before ``.``, so ``passes/conformance_ir.py`` sorts before
  ``passes/conformance.py``. Code-unit order puts ``.`` (U+002E) first. Website-Bot's owner
  switches ``digestDirectory`` to ``comparePaths`` in the same ruling; until then the two
  computations differ on this package (at ``9294e4ef``: ``sha256:0ab8c712…`` under
  ``localeCompare``, ``sha256:f426a7c5…`` here).
* **Digest:** ``sha256:`` plus the sha256 hex of the UTF-8 concatenation of every line.

Code-unit order is UTF-16 order (JavaScript's ``<`` on strings), so paths are sorted by their
UTF-16-BE encoding. For the ASCII paths this package holds, that equals plain byte order.

Usage::

    python tools/package_digest.py [--repo .] [--commit HEAD]

It prints one JSON object (``l9.semantic-compiler.package-digest/v1``, sorted keys) and exits 0.
It exits 2, with the reason on stderr, if the commit or the package path cannot be read or the
tree holds a symbolic link. It writes nothing.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import subprocess
import sys
import tarfile
from collections.abc import Iterable
from pathlib import Path

SCHEMA = "l9.semantic-compiler.package-digest/v1"
PACKAGE = "l9_semantic_compiler"
PACKAGE_PATH = f"src/{PACKAGE}"


class PackageDigestError(RuntimeError):
    """The digest cannot be computed as specified; nothing is reported."""


def is_package_noise(path: str) -> bool:
    """Website-Bot ``isPackageNoise``: interpreter bytecode caches are not package content."""
    return "__pycache__" in path.split("/") or path.endswith(".pyc")


def code_unit_key(path: str) -> bytes:
    """Sort key equal to JavaScript's code-unit comparison (``comparePaths``)."""
    return path.encode("utf-16-be")


def digest_entries(entries: Iterable[tuple[str, bytes]]) -> dict[str, object]:
    """Digest ``(relative path, content)`` pairs exactly as the module docstring specifies."""
    files = []
    for path, content in entries:
        if is_package_noise(path):
            continue
        files.append((path, hashlib.sha256(content).hexdigest(), len(content)))
    files.sort(key=lambda item: code_unit_key(item[0]))
    paths = [path for path, _, _ in files]
    if len(set(paths)) != len(paths):
        raise PackageDigestError("duplicate path in the package tree")
    lines = "".join(f"{path}\0{sha}\0{size}\n" for path, sha, size in files)
    return {
        "digest": "sha256:" + hashlib.sha256(lines.encode("utf-8")).hexdigest(),
        "files": len(files),
        "bytes": sum(size for _, _, size in files),
    }


def _git(repo: Path, *args: str) -> bytes:
    try:
        return subprocess.run(
            ["git", "-C", str(repo), *args], check=True, capture_output=True
        ).stdout
    except subprocess.CalledProcessError as exc:
        detail = exc.stderr.decode(errors="replace").strip()
        raise PackageDigestError(f"git {' '.join(args)} failed: {detail}") from exc


def resolve_commit(repo: Path, revision: str) -> str:
    return (
        _git(repo, "rev-parse", "--verify", f"{revision}^{{commit}}").decode().strip()
    )


def archive_entries(repo: Path, commit: str) -> list[tuple[str, bytes]]:
    """The package's regular files at *commit*, from ``git archive``; a symlink is refused."""
    raw = _git(repo, "archive", "--format=tar", commit, "--", PACKAGE_PATH)
    prefix = f"{PACKAGE_PATH}/"
    entries: list[tuple[str, bytes]] = []
    with tarfile.open(fileobj=io.BytesIO(raw), mode="r:") as archive:
        for member in archive.getmembers():
            if member.isdir() or member.name == "pax_global_header":
                continue
            if not member.name.startswith(prefix):
                raise PackageDigestError(
                    f"archive member outside {PACKAGE_PATH}: {member.name}"
                )
            relative = member.name[len(prefix) :]
            if member.issym() or member.islnk():
                raise PackageDigestError(f"symbolic links are forbidden: {relative}")
            if not member.isfile():
                raise PackageDigestError(f"unsupported archive entry: {relative}")
            handle = archive.extractfile(member)
            if handle is None:
                raise PackageDigestError(f"unreadable archive entry: {relative}")
            entries.append((relative, handle.read()))
    if not entries:
        raise PackageDigestError(f"{PACKAGE_PATH} holds no files at {commit}")
    return entries


def package_digest(repo: Path, revision: str) -> dict[str, object]:
    commit = resolve_commit(repo, revision)
    report = digest_entries(archive_entries(repo, commit))
    return {
        "schema": SCHEMA,
        "commit": commit,
        "package": PACKAGE,
        "path": PACKAGE_PATH,
        "order": "code_unit",
        **report,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n", 1)[0])
    parser.add_argument("--repo", type=Path, default=Path("."))
    parser.add_argument("--commit", default="HEAD")
    args = parser.parse_args(argv)
    try:
        report = package_digest(args.repo, args.commit)
    except PackageDigestError as exc:
        print(f"package-digest: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(report, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())

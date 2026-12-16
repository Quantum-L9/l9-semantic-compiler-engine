"""Compute the compiler's package digest at a commit: one sha256 over ``src/l9_semantic_compiler``.

L8-PKGDIGEST (CONSTELLATION-ADVANCE-2, SCE issue 76; master ruling MC-A448, option a). A consumer
that pins the compiler by commit also pins the content of the package it imports at that commit
(Website-Bot ``config/semantic-compiler.json`` ``package_digest``, checked by
``src/realization/semanticCompiler.ts`` ``packageDigest``). This tool computes that value from git
objects alone, so a release can publish it and a consumer can compare against it without trusting
a checkout.

The canonicalization is Website-Bot's ``digestDirectory`` (``src/services/hashing.ts``), with one
deliberate difference ruled by the master (MC-A448):

* **Input:** the regular files under ``src/l9_semantic_compiler`` in the commit's tree. They are
  read as raw tree and blob objects (``git ls-tree -r -z`` and ``git cat-file --batch``), never
  from a working tree. Neither command applies gitattributes or filters. ``git archive`` does
  apply them, including ``$GIT_DIR/info/attributes``, so a local ``export-ignore`` could drop a
  file and change the digest of the same commit. With no export attributes, the file set is
  exactly ``git archive``'s (for example, there is no ``.gitattributes`` at ``9294e4ef``). A
  symbolic link (mode 120000) is refused, as ``collectRegularFiles`` refuses one, and so is a
  submodule entry.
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
import json
import subprocess
import sys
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


_REGULAR_MODES = frozenset({"100644", "100755"})


def tree_entries(repo: Path, commit: str) -> list[tuple[str, bytes]]:
    """The package's regular files at *commit*, read as raw git objects.

    ``ls-tree`` and ``cat-file`` apply no gitattributes and no filters, so nothing outside the
    commit (``$GIT_DIR/info/attributes``, ``core.attributesFile``) can add or drop a file or change
    its bytes. A symbolic link or a submodule entry is refused.
    """
    prefix = f"{PACKAGE_PATH}/"
    listing = _git(
        repo, "ls-tree", "-r", "-z", "--full-tree", commit, "--", PACKAGE_PATH
    )
    blobs: list[tuple[str, str]] = []
    for record in listing.split(b"\0"):
        if not record:
            continue
        meta, _, raw_path = record.partition(b"\t")
        mode, kind, oid = meta.decode().split(" ")
        path = raw_path.decode("utf-8")
        if not path.startswith(prefix):
            raise PackageDigestError(f"tree entry outside {PACKAGE_PATH}: {path}")
        relative = path[len(prefix) :]
        if mode == "120000":
            raise PackageDigestError(f"symbolic links are forbidden: {relative}")
        if kind != "blob" or mode not in _REGULAR_MODES:
            raise PackageDigestError(
                f"unsupported tree entry ({mode} {kind}): {relative}"
            )
        blobs.append((relative, oid))
    if not blobs:
        raise PackageDigestError(f"{PACKAGE_PATH} holds no files at {commit}")
    try:
        batch = subprocess.run(
            ["git", "-C", str(repo), "cat-file", "--batch"],
            input="".join(f"{oid}\n" for _, oid in blobs).encode(),
            check=True,
            capture_output=True,
        ).stdout
    except subprocess.CalledProcessError as exc:
        detail = exc.stderr.decode(errors="replace").strip()
        raise PackageDigestError(f"git cat-file --batch failed: {detail}") from exc
    entries: list[tuple[str, bytes]] = []
    offset = 0
    for relative, oid in blobs:
        end = batch.index(b"\n", offset)
        header = batch[offset:end].decode().split(" ")
        if len(header) != 3 or header[0] != oid or header[1] != "blob":
            raise PackageDigestError(
                f"unreadable blob for {relative}: {' '.join(header)}"
            )
        size = int(header[2])
        start = end + 1
        entries.append((relative, batch[start : start + size]))
        offset = start + size + 1
    return entries


def package_digest(repo: Path, revision: str) -> dict[str, object]:
    commit = resolve_commit(repo, revision)
    report = digest_entries(tree_entries(repo, commit))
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

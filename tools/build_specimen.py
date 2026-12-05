"""Build an acceptance specimen, or an own-lock copy, from a product repository's git objects.

Two commands (W4 T1; retires FRONTIER manual steps M1 and M7):

``build``
    From ``--repo`` at ``--revision`` and a build spec, write a specimen directory: the carried
    plain files, one deterministic ``source.tar.gz`` holding the archive roots (USTAR, sorted
    members, mode 0644, uid/gid 0, empty owner names, mtime 0; gzip level 9, mtime 0, no name),
    and ``SPECIMEN.yaml`` (``l9.semantic-compiler-acceptance-specimen/v1``) recording the
    resolved commit, the archive digest and every carried file's git blob sha1.

``copy``
    Write the whole tree at ``--revision`` into ``--out``, for a run over the product's own lock.
    It replaces the manual ``git archive`` copy: the source repository is never written.

Every byte comes from the object store (``git ls-tree`` / ``git cat-file``), never from the
working tree, and the source repository is only read. An output inside the source repository, a
non-empty output, an unknown revision, a missing carried path, a symlink or submodule in the carried
set, or a malformed spec is refused (``SpecimenError``; exit 2 from the CLI).

The build spec (``l9.specimen-build-spec/v1``, YAML) carries only what git cannot supply:

    schema: l9.specimen-build-spec/v1
    specimen_schema: l9.semantic-compiler-acceptance-specimen/v1
    purpose_lines: [...]          # the purpose, wrapped exactly as it is to be written
    authority_class: evidence
    semantic_owner: <owner>
    rules: [...]
    provenance:
      source_repository: <owner/name>
      source_pull_request: <owner/name#n>
      source_root: <path inside the repository, or .>
      not_carried: <optional; derived from the tree, sorted, when absent>
    plain: [<paths under source_root carried as plain files>]
    archive_roots: [<paths under source_root carried inside source.tar.gz>]

Stdlib plus PyYAML (a declared dependency of this package).
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import io
import os
import subprocess
import sys
import tarfile
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any

import yaml

SPEC_SCHEMA = "l9.specimen-build-spec/v1"
SPECIMEN_FILE = "SPECIMEN.yaml"
ARCHIVE_FILE = "source.tar.gz"
RETRIEVAL = (
    "git show <source_revision>:<source_root>/<path> (object store, not a working tree)"
)
YAML_WIDTH = 102
_BLOB_MODES = {"100644": 0o644, "100755": 0o755}
_REQUIRED = (
    "specimen_schema",
    "purpose_lines",
    "authority_class",
    "semantic_owner",
    "rules",
    "provenance",
    "plain",
    "archive_roots",
)
_PROVENANCE_REQUIRED = ("source_repository", "source_pull_request", "source_root")


class SpecimenError(Exception):
    """A refused build or copy; the message names the cause."""


@dataclass(frozen=True)
class Entry:
    mode: str
    kind: str
    sha1: str
    path: str


def _git(repo: Path, *args: str) -> bytes:
    proc = subprocess.run(
        ["git", "-C", str(repo), *args], capture_output=True, check=False
    )
    if proc.returncode != 0:
        detail = proc.stderr.decode("utf-8", "replace").strip()
        raise SpecimenError(f"git {' '.join(args[:2])} failed: {detail}")
    return proc.stdout


def _commit(repo: Path, revision: str) -> str:
    proc = subprocess.run(
        [
            "git",
            "-C",
            str(repo),
            "rev-parse",
            "--verify",
            "-q",
            f"{revision}^{{commit}}",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0 or not proc.stdout.strip():
        raise SpecimenError(f"unknown revision {revision!r} in {repo}")
    return proc.stdout.strip()


def _toplevel(repo: Path) -> Path:
    return Path(_git(repo, "rev-parse", "--show-toplevel").decode().strip()).resolve()


def _ls_tree(repo: Path, treeish: str, *, recursive: bool) -> list[Entry]:
    args = ["ls-tree", "-z", *(["-r"] if recursive else []), treeish]
    out: list[Entry] = []
    for record in _git(repo, *args).split(b"\0"):
        if not record:
            continue
        meta, path = record.split(b"\t", 1)
        mode, kind, sha1 = meta.decode().split(" ")
        out.append(Entry(mode, kind, sha1, path.decode("utf-8")))
    return out


def _blob(repo: Path, sha1: str) -> bytes:
    return _git(repo, "cat-file", "blob", sha1)


def _prepare_out(repo: Path, out: Path) -> None:
    target = out.resolve()
    top = _toplevel(repo)
    if target == top or top in target.parents:
        raise SpecimenError(f"output {out} is inside the source repository {top}")
    if target.exists():
        if not target.is_dir() or any(target.iterdir()):
            raise SpecimenError(f"output {out} exists and is not empty")
    target.mkdir(parents=True, exist_ok=True)


def _treeish(commit: str, root: str) -> str:
    root = PurePosixPath(root).as_posix()
    return commit if root in (".", "") else f"{commit}:{root}"


def _select(entries: list[Entry], prefixes: Sequence[str]) -> dict[str, Entry]:
    chosen: dict[str, Entry] = {}
    for prefix in prefixes:
        prefix = PurePosixPath(prefix).as_posix()
        hits = [
            e for e in entries if e.path == prefix or e.path.startswith(prefix + "/")
        ]
        if not hits:
            raise SpecimenError(f"carried path {prefix!r} is not in the tree")
        for entry in hits:
            if entry.mode not in _BLOB_MODES or entry.kind != "blob":
                raise SpecimenError(
                    f"carried path {entry.path!r} is not a regular file (mode {entry.mode})"
                )
            chosen[entry.path] = entry
    return dict(sorted(chosen.items()))


def load_spec(path: Path) -> dict[str, Any]:
    try:
        spec = yaml.safe_load(path.read_text("utf-8"))
    except (OSError, yaml.YAMLError) as exc:
        raise SpecimenError(f"build spec {path} is unreadable: {exc}") from exc
    return spec


def _check_spec(spec: Any) -> None:
    if not isinstance(spec, dict) or spec.get("schema") != SPEC_SCHEMA:
        raise SpecimenError(f"build spec schema must be {SPEC_SCHEMA}")
    missing = [k for k in _REQUIRED if k not in spec]
    if missing:
        raise SpecimenError(f"build spec lacks {', '.join(missing)}")
    provenance = spec["provenance"]
    if not isinstance(provenance, dict) or any(
        k not in provenance for k in _PROVENANCE_REQUIRED
    ):
        raise SpecimenError(
            f"build spec provenance must name {', '.join(_PROVENANCE_REQUIRED)}"
        )
    lines = spec["purpose_lines"]
    if (
        not isinstance(lines, list)
        or not lines
        or not all(isinstance(x, str) for x in lines)
    ):
        raise SpecimenError(
            "build spec purpose_lines must be a non-empty list of strings"
        )
    for key in ("plain", "archive_roots", "rules"):
        if not isinstance(spec[key], list) or not all(
            isinstance(x, str) for x in spec[key]
        ):
            raise SpecimenError(f"build spec {key} must be a list of strings")
    if not spec["archive_roots"]:
        raise SpecimenError("build spec archive_roots must not be empty")


def _archive(files: dict[str, bytes]) -> bytes:
    tar_bytes = io.BytesIO()
    with tarfile.open(
        fileobj=tar_bytes, mode="w", format=tarfile.USTAR_FORMAT
    ) as archive:
        for name in sorted(files):
            info = tarfile.TarInfo(name)
            info.size = len(files[name])
            info.mode = 0o644
            info.mtime = 0
            info.uid = info.gid = 0
            info.uname = info.gname = ""
            archive.addfile(info, io.BytesIO(files[name]))
    gz = io.BytesIO()
    with gzip.GzipFile(
        filename="", mode="wb", fileobj=gz, compresslevel=9, mtime=0
    ) as stream:
        stream.write(tar_bytes.getvalue())
    return gz.getvalue()


def _purpose(lines: list[str]) -> str:
    quoted = [line.replace("'", "''") for line in lines]
    text = "purpose: '" + "\n  ".join(quoted) + "'\n"
    expected = " ".join(lines)
    if yaml.safe_load(text)["purpose"] != expected:
        raise SpecimenError(
            "purpose_lines do not round-trip as a single-quoted YAML scalar"
        )
    return text


def _specimen_yaml(
    spec: dict[str, Any],
    commit: str,
    not_carried: str,
    archive_sha256: str,
    sha1s: dict[str, str],
) -> str:
    source = spec["provenance"]
    head = yaml.safe_dump(
        {"schema": spec["specimen_schema"]}, sort_keys=False, width=YAML_WIDTH
    )
    body = {
        "authority_class": spec["authority_class"],
        "semantic_owner": spec["semantic_owner"],
        "rules": list(spec["rules"]),
        "provenance": {
            "source_repository": source["source_repository"],
            "source_pull_request": source["source_pull_request"],
            "source_revision": commit,
            "source_root": source["source_root"],
            "retrieval": RETRIEVAL,
            "not_carried": not_carried,
        },
        "archive": {"path": ARCHIVE_FILE, "sha256": archive_sha256},
        "git_blob_sha1": sha1s,
    }
    rest = yaml.safe_dump(body, sort_keys=False, width=YAML_WIDTH)
    return head + _purpose(list(spec["purpose_lines"])) + rest


def build(repo: Path, revision: str, spec: dict[str, Any], out: Path) -> dict[str, Any]:
    """Write the specimen for *repo* at *revision* into *out*; return a summary."""
    _check_spec(spec)
    commit = _commit(repo, revision)
    treeish = _treeish(commit, spec["provenance"]["source_root"])
    entries = _ls_tree(repo, treeish, recursive=True)
    plain = _select(entries, spec["plain"])
    archived = _select(entries, spec["archive_roots"])
    overlap = sorted(set(plain) & set(archived))
    if overlap:
        raise SpecimenError(f"paths both plain and archived: {', '.join(overlap)}")
    reserved = sorted(
        rel
        for rel in plain
        if PurePosixPath(rel).parts[0] in (SPECIMEN_FILE, ARCHIVE_FILE)
    )
    if reserved:
        # The generated SPECIMEN.yaml and source.tar.gz would overwrite these while their
        # blob sha1s stayed recorded.
        raise SpecimenError(
            f"carried paths collide with reserved specimen outputs: {', '.join(reserved)}"
        )
    _prepare_out(repo, out)

    for rel, entry in plain.items():
        target = out / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(_blob(repo, entry.sha1))
    archive_bytes = _archive({rel: _blob(repo, e.sha1) for rel, e in archived.items()})
    (out / ARCHIVE_FILE).write_bytes(archive_bytes)
    archive_sha256 = "sha256:" + hashlib.sha256(archive_bytes).hexdigest()

    given = spec["provenance"].get("not_carried")
    if given is None:
        carried_tops = {
            PurePosixPath(p).parts[0] for p in [*spec["plain"], *spec["archive_roots"]]
        }
        tops = [e.path for e in _ls_tree(repo, treeish, recursive=False)]
        given = ", ".join(sorted(t for t in tops if t not in carried_tops))
    sha1s = {rel: e.sha1 for rel, e in plain.items()} | {
        rel: e.sha1 for rel, e in archived.items()
    }
    text = _specimen_yaml(spec, commit, given, archive_sha256, sha1s)
    (out / SPECIMEN_FILE).write_text(text, encoding="utf-8")
    return {
        "source_revision": commit,
        "plain_files": len(plain),
        "archive_members": len(archived),
        "archive_sha256": archive_sha256,
        "out": str(out),
    }


def copy_tree(repo: Path, revision: str, out: Path, root: str = ".") -> dict[str, Any]:
    """Write every file of *repo* at *revision* (under *root*) into *out*, from git objects."""
    commit = _commit(repo, revision)
    _prepare_out(repo, out)
    entries = _ls_tree(repo, _treeish(commit, root), recursive=True)
    for entry in entries:
        if entry.kind != "blob":
            raise SpecimenError(
                f"{entry.path!r} is a {entry.kind} (submodule); not copied"
            )
    written = 0
    for entry in entries:
        target = out / entry.path
        target.parent.mkdir(parents=True, exist_ok=True)
        data = _blob(repo, entry.sha1)
        if entry.mode == "120000":
            os.symlink(data.decode("utf-8"), target)
        else:
            target.write_bytes(data)
            target.chmod(_BLOB_MODES.get(entry.mode, 0o644))
        written += 1
    return {"source_revision": commit, "files": written, "out": str(out)}


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    b = commands.add_parser("build", help="write an acceptance specimen")
    b.add_argument("--repo", type=Path, required=True)
    b.add_argument("--revision", required=True)
    b.add_argument("--spec", type=Path, required=True)
    b.add_argument("--out", type=Path, required=True)
    c = commands.add_parser(
        "copy", help="write the tree at a revision, for an own-lock run"
    )
    c.add_argument("--repo", type=Path, required=True)
    c.add_argument("--revision", required=True)
    c.add_argument("--out", type=Path, required=True)
    c.add_argument("--root", default=".")
    args = parser.parse_args(argv)
    try:
        if args.command == "build":
            summary = build(args.repo, args.revision, load_spec(args.spec), args.out)
        else:
            summary = copy_tree(args.repo, args.revision, args.out, args.root)
    except SpecimenError as exc:
        print(f"build_specimen: refused: {exc}", file=sys.stderr)
        return 2
    print(yaml.safe_dump(summary, sort_keys=False), end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

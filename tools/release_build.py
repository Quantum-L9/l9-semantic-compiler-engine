"""Build the release wheel and sdist twice from one commit and record whether the bytes agree.

Release v0.19.0, lane W4-REL. Before this tool the wheel's zip bytes differed between rebuilds of
the same commit (docs/evidence/realization-gap-2026-12/F02-shadow-compile.md, section 2), so the
artifact identity could only be asserted through the wheel ``RECORD``. The fix is in the build
inputs, never in the comparison:

* **Pinned backend.** ``[build-system].requires`` in ``pyproject.toml`` names each requirement
  with ``==``. An unpinned requirement is refused (``ReleaseBuildError``), and a backend
  interpreter whose installed versions differ from the pins is refused too.
* **One source tree per build, from git objects.** Each build gets a fresh ``git archive`` export
  of the commit in its own temporary directory. ``git archive`` stamps every file with the commit
  time, so no working-tree state, cache or earlier ``build/`` directory reaches the artifact.
* **SOURCE_DATE_EPOCH = the commit time** (``git log -1 --format=%ct``). The setuptools wheel
  writer clamps every zip entry time to it and already writes entries in sorted order.
* **Canonical sdist archive.** The setuptools sdist writer ignores SOURCE_DATE_EPOCH: it stamps
  the generated ``PKG-INFO``, ``setup.cfg`` and directory entries with the wall clock, and the gzip
  header with the build time. The sdist is therefore re-serialized with the same members and the
  same bytes, sorted by name, every mtime set to SOURCE_DATE_EPOCH, uid/gid 0 with empty owner
  names, and a gzip header whose mtime is SOURCE_DATE_EPOCH and whose file name is empty. The
  member contents are not touched.

The tool writes nothing outside one temporary directory and its own ``--output`` path. The source
repository is only read (``git rev-parse``, ``git log``, ``git archive``).

Record (``l9.semantic-compiler.release-build/v1``, JSON, sorted keys)::

    schema, commit, version, authority_revision, source_date_epoch,
    builds: [{wheel: {file, sha256}, sdist: {file, sha256}}, {...}],
    toolchain: {python, pip, setuptools, wheel, backend_requires},
    identical: true | false

``version`` is ``[project].version`` and ``authority_revision`` is
``_CANONICAL_AUTHORITY_REVISION`` in ``src/l9_semantic_compiler/product/compiler.py``, both read
from the exported commit, not from the working tree. Exit status: 0 identical, 1 not identical,
2 refused.

Stdlib only.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import io
import json
import os
import re
import subprocess
import sys
import tarfile
import tempfile
import tomllib
from collections.abc import Sequence
from pathlib import Path
from typing import Any

SCHEMA = "l9.semantic-compiler.release-build/v1"
REPO_ROOT = Path(__file__).resolve().parents[1]
AUTHORITY_SOURCE = Path("src/l9_semantic_compiler/product/compiler.py")
_AUTHORITY_REVISION = re.compile(
    r'^_CANONICAL_AUTHORITY_REVISION = "([0-9a-f]{40})"$', re.MULTILINE
)
_PINNED = re.compile(r"^([A-Za-z0-9][A-Za-z0-9._-]*)==([A-Za-z0-9.+!-]+)\Z")
_BUILD_HOOKS = (
    "import json, sys\n"
    "import setuptools.build_meta as backend\n"
    "out = sys.argv[1]\n"
    "print(json.dumps({'sdist': backend.build_sdist(out), 'wheel': backend.build_wheel(out)}))\n"
)
_VERSIONS = (
    "import json, platform\n"
    "from importlib.metadata import version\n"
    "print(json.dumps({'python': platform.python_version(),"
    " 'pip': version('pip'), 'setuptools': version('setuptools'), 'wheel': version('wheel')}))\n"
)


class ReleaseBuildError(RuntimeError):
    """The release build cannot run as specified; nothing is recorded."""


def _git(repo: Path, *args: str) -> bytes:
    try:
        return subprocess.run(
            ["git", "-C", str(repo), *args], check=True, capture_output=True
        ).stdout
    except subprocess.CalledProcessError as exc:
        detail = exc.stderr.decode(errors="replace").strip()
        raise ReleaseBuildError(f"git {' '.join(args)} failed: {detail}") from exc


def resolve_commit(repo: Path, revision: str) -> str:
    return (
        _git(repo, "rev-parse", "--verify", f"{revision}^{{commit}}").decode().strip()
    )


def commit_epoch(repo: Path, commit: str) -> int:
    return int(_git(repo, "log", "-1", "--format=%ct", commit).decode().strip())


def export_tree(repo: Path, commit: str, dest: Path) -> Path:
    """Write the tree of ``commit`` into the empty directory ``dest`` from git objects."""
    dest.mkdir(parents=True, exist_ok=False)
    archive = _git(repo, "archive", "--format=tar", commit)
    with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
        tar.extractall(dest, filter="data")
    return dest


def _pyproject(tree: Path) -> dict[str, Any]:
    return tomllib.loads((tree / "pyproject.toml").read_text())


def backend_requirements(tree: Path) -> list[str]:
    """The ``[build-system].requires`` of ``tree``; every entry must be an exact ``==`` pin."""
    requires = _pyproject(tree).get("build-system", {}).get("requires")
    if not isinstance(requires, list) or not requires:
        raise ReleaseBuildError("pyproject.toml declares no [build-system].requires")
    unpinned = [r for r in requires if not isinstance(r, str) or not _PINNED.match(r)]
    if unpinned:
        raise ReleaseBuildError(f"build backend is not pinned exactly: {unpinned}")
    return list(requires)


def project_version(tree: Path) -> str:
    return str(_pyproject(tree)["project"]["version"])


def authority_revision(tree: Path) -> str:
    match = _AUTHORITY_REVISION.search((tree / AUTHORITY_SOURCE).read_text())
    if match is None:
        raise ReleaseBuildError(
            f"no _CANONICAL_AUTHORITY_REVISION literal in {AUTHORITY_SOURCE}"
        )
    return match.group(1)


def toolchain(python: Path) -> dict[str, str]:
    out = subprocess.run(
        [str(python), "-c", _VERSIONS], check=True, capture_output=True, text=True
    ).stdout
    return dict(json.loads(out))


def create_backend(workdir: Path, requirements: Sequence[str]) -> Path:
    """A fresh virtual environment under ``workdir`` holding exactly the pinned backend."""
    venv = workdir / "backend"
    subprocess.run([sys.executable, "-m", "venv", str(venv)], check=True)
    python = venv / "bin" / "python"
    subprocess.run(
        [
            str(python),
            "-m",
            "pip",
            "install",
            "--quiet",
            "--only-binary",
            ":all:",
            *requirements,
        ],
        check=True,
    )
    return python


def verify_backend(python: Path, requirements: Sequence[str]) -> dict[str, str]:
    """Refuse a backend interpreter whose installed versions are not the pins."""
    installed = toolchain(python)
    for requirement in requirements:
        match = _PINNED.match(requirement)
        assert match is not None  # backend_requirements() refused anything else
        name, pinned = match.group(1).lower(), match.group(2)
        if installed.get(name) != pinned:
            raise ReleaseBuildError(
                f"backend {python} has {name} {installed.get(name)!r}, pin is {pinned!r}"
            )
    return installed


def canonicalize_sdist(path: Path, epoch: int) -> None:
    """Re-serialize ``path`` with sorted members, clamped times and neutral ownership."""
    with tarfile.open(path, "r:gz") as source:
        members = []
        for member in source.getmembers():
            data = source.extractfile(member).read() if member.isfile() else None  # type: ignore[union-attr]
            members.append((member, data))
    members.sort(key=lambda item: item[0].name)
    raw = io.BytesIO()
    with tarfile.open(fileobj=raw, mode="w", format=tarfile.PAX_FORMAT) as target:
        for member, data in members:
            member.mtime = epoch
            member.uid = member.gid = 0
            member.uname = member.gname = ""
            member.pax_headers = {}
            target.addfile(member, io.BytesIO(data) if data is not None else None)
    with path.open("wb") as handle:
        with gzip.GzipFile(
            filename="", mode="wb", fileobj=handle, compresslevel=9, mtime=epoch
        ) as zipped:
            zipped.write(raw.getvalue())


def sha256_file(path: Path) -> str:
    return "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()


def build_artifacts(
    python: Path, tree: Path, out_dir: Path, epoch: int
) -> dict[str, Path]:
    """Build the sdist and wheel of ``tree`` into ``out_dir`` with the pinned backend."""
    out_dir.mkdir(parents=True, exist_ok=False)
    env = {**os.environ, "SOURCE_DATE_EPOCH": str(epoch), "PYTHONHASHSEED": "0"}
    env.pop("PYTHONPATH", None)
    result = subprocess.run(
        [str(python), "-c", _BUILD_HOOKS, str(out_dir)],
        cwd=tree,
        env=env,
        check=True,
        capture_output=True,
        text=True,
    )
    names = json.loads(result.stdout.strip().splitlines()[-1])
    sdist, wheel = out_dir / names["sdist"], out_dir / names["wheel"]
    canonicalize_sdist(sdist, epoch)
    return {"sdist": sdist, "wheel": wheel}


def release_build(
    repo: Path, revision: str, output: Path, backend_python: Path | None = None
) -> dict[str, Any]:
    """Build ``revision`` twice in a temporary tree, write the record to ``output``, return it."""
    commit = resolve_commit(repo, revision)
    epoch = commit_epoch(repo, commit)
    with tempfile.TemporaryDirectory(prefix="l9-release-build-") as tmp:
        work = Path(tmp)
        trees = [
            export_tree(repo, commit, work / f"build-{index}" / "src")
            for index in (1, 2)
        ]
        requirements = backend_requirements(trees[0])
        version = project_version(trees[0])
        revision_of_authority = authority_revision(trees[0])
        # absolute(), not resolve(): the builds run with cwd set to the exported tree, so a
        # relative path must be anchored here, and resolving would follow a venv's symlink
        # to the base interpreter, which does not hold the pinned backend.
        python = (
            backend_python.absolute()
            if backend_python is not None
            else create_backend(work, requirements)
        )
        if not python.is_file():
            raise ReleaseBuildError(f"backend interpreter {python} does not exist")
        tools = verify_backend(python, requirements)
        builds = []
        for index, tree in enumerate(trees, start=1):
            artifacts = build_artifacts(
                python, tree, work / f"build-{index}" / "dist", epoch
            )
            builds.append(
                {
                    kind: {"file": path.name, "sha256": sha256_file(path)}
                    for kind, path in sorted(artifacts.items())
                }
            )
    record: dict[str, Any] = {
        "schema": SCHEMA,
        "commit": commit,
        "version": version,
        "authority_revision": revision_of_authority,
        "source_date_epoch": epoch,
        "builds": builds,
        "toolchain": {**tools, "backend_requires": requirements},
        "identical": builds[0] == builds[1],
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(record, indent=2, sort_keys=True) + "\n")
    return record


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n", 1)[0])
    parser.add_argument("--repo", type=Path, default=REPO_ROOT)
    parser.add_argument("--revision", default="HEAD")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument(
        "--backend-python",
        type=Path,
        help="an interpreter that already holds exactly the pinned backend (default: a fresh venv)",
    )
    args = parser.parse_args(argv)
    try:
        record = release_build(
            args.repo, args.revision, args.output, args.backend_python
        )
    except (ReleaseBuildError, subprocess.CalledProcessError) as exc:
        print(f"release_build: refused: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(record, indent=2, sort_keys=True))
    return 0 if record["identical"] else 1


if __name__ == "__main__":
    sys.exit(main())

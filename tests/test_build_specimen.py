"""tools/build_specimen.py: build an acceptance specimen from git objects (W4 T1, FRONTIER M1/M7).

The committed specimens ``tests/specimens/l9-state-354a177`` and ``tests/specimens/l9-state-711da68``
are the golden fixtures. No network: each test rebuilds a product repository in a temporary
directory from the golden bytes (plain files plus the archive members, at the recorded
``source_root``, with stub entries for what the specimen does not carry), commits it, and runs the
tool over that repository's object store. Git blob sha1s depend only on content, so every blob
sha1, every plain file, the archive and the derived ``not_carried`` list are reproduced from git
objects, not copied from the golden record.

The one coordinate a local rebuild cannot reproduce is the commit id: the fixture commit is not
the product's commit. ``SPECIMEN.yaml`` is therefore compared byte for byte after substituting the
fixture commit for the recorded ``source_revision`` (exactly one occurrence). Everything else is
compared byte for byte unmodified.
"""

from __future__ import annotations

import gzip
import importlib.util
import io
import os
import subprocess
import sys
import tarfile
from pathlib import Path
from typing import Any

import pytest
import yaml

_ROOT = Path(__file__).resolve().parents[1]
_SPEC = importlib.util.spec_from_file_location(
    "build_specimen", _ROOT / "tools" / "build_specimen.py"
)
assert _SPEC is not None and _SPEC.loader is not None
build_specimen = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = build_specimen
_SPEC.loader.exec_module(build_specimen)

SPECIMENS = _ROOT / "tests" / "specimens"
GOLDEN = ("l9-state-354a177", "l9-state-711da68")


def git(root: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(root), *args], check=True, capture_output=True, text=True
    ).stdout.strip()


def _golden(name: str) -> tuple[Path, str, dict[str, Any]]:
    directory = SPECIMENS / name
    text = (directory / "SPECIMEN.yaml").read_text("utf-8")
    return directory, text, yaml.safe_load(text)


def _purpose_lines(text: str) -> list[str]:
    """The hand-wrapped purpose lines exactly as the golden record writes them."""
    lines = text.splitlines()
    start = next(i for i, line in enumerate(lines) if line.startswith("purpose: '"))
    out = [lines[start][len("purpose: '") :]]
    i = start
    while not out[-1].endswith("'"):
        i += 1
        out.append(lines[i][2:])
    out[-1] = out[-1][:-1]
    return out


def _archive_members(directory: Path) -> dict[str, bytes]:
    raw = gzip.decompress((directory / "source.tar.gz").read_bytes())
    with tarfile.open(fileobj=io.BytesIO(raw)) as archive:
        return {m.name: archive.extractfile(m).read() for m in archive.getmembers()}  # type: ignore[union-attr]


def _recorded_plain(directory: Path, doc: dict[str, Any]) -> dict[str, bytes]:
    """The golden specimen's plain files: exactly those its record names outside src/.

    Read by name, never by walking the directory: tools such as ruff leave untracked caches
    (``.ruff_cache/``) inside specimen directories that carry a ``pyproject.toml``.
    """
    return {
        rel: (directory / rel).read_bytes()
        for rel in doc["git_blob_sha1"]
        if not rel.startswith("src/")
    }


def _plain_files(directory: Path) -> dict[str, bytes]:
    return {
        p.relative_to(directory).as_posix(): p.read_bytes()
        for p in sorted(directory.rglob("*"))
        if p.is_file() and p.name not in ("SPECIMEN.yaml", "source.tar.gz")
    }


def _not_carried(doc: dict[str, Any]) -> list[str]:
    return [n.strip() for n in doc["provenance"]["not_carried"].split(",")]


def _spec_from_golden(
    text: str, doc: dict[str, Any], *, explicit_not_carried: bool
) -> dict[str, Any]:
    """Only the prose and provenance a tool cannot derive; never a digest, sha1 or file list."""
    directory_tops = sorted(
        {p.split("/")[0] for p in doc["git_blob_sha1"] if not p.startswith("src/")}
    )
    provenance = {
        k: doc["provenance"][k]
        for k in ("source_repository", "source_pull_request", "source_root")
    }
    if explicit_not_carried:
        provenance["not_carried"] = doc["provenance"]["not_carried"]
    return {
        "schema": build_specimen.SPEC_SCHEMA,
        "specimen_schema": doc["schema"],
        "purpose_lines": _purpose_lines(text),
        "authority_class": doc["authority_class"],
        "semantic_owner": doc["semantic_owner"],
        "rules": doc["rules"],
        "provenance": provenance,
        "plain": directory_tops,
        "archive_roots": ["src"],
    }


def _product_repo(tmp: Path, name: str) -> tuple[Path, str]:
    """A product repository rebuilt from the golden bytes; returns (repo, commit)."""
    directory, _text, doc = _golden(name)
    repo = tmp / f"product-{name}"
    root = repo / doc["provenance"]["source_root"]
    files = {**_recorded_plain(directory, doc), **_archive_members(directory)}
    for rel, data in files.items():
        target = root / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    for entry in _not_carried(doc):
        (root / entry).write_text(f"stub {entry}\n")
    git(repo, "init", "-q")
    git(repo, "add", "-A")
    git(
        repo,
        "-c",
        "user.email=t@example.com",
        "-c",
        "user.name=t",
        "commit",
        "-qm",
        "fixture",
    )
    return repo, git(repo, "rev-parse", "HEAD")


def _snapshot(repo: Path) -> dict[str, Any]:
    files = {
        p.relative_to(repo).as_posix(): p.read_bytes()
        for p in repo.rglob("*")
        if p.is_file() and ".git" not in p.relative_to(repo).parts
    }
    return {
        "files": files,
        "status": git(repo, "status", "--porcelain", "--ignored"),
        "refs": git(repo, "for-each-ref"),
        "head": git(repo, "rev-parse", "HEAD"),
    }


# --- golden reproduction (acceptance) ----------------------------------------------------


@pytest.mark.parametrize("name", GOLDEN)
def test_reproduces_the_committed_specimen_byte_for_byte(
    tmp_path: Path, name: str
) -> None:
    directory, text, doc = _golden(name)
    repo, commit = _product_repo(tmp_path, name)
    # 354a177 carries a sorted, derivable not_carried list; 711da68's was written by hand.
    spec = _spec_from_golden(text, doc, explicit_not_carried=name.endswith("711da68"))
    out = tmp_path / "out"
    build_specimen.build(repo, commit, spec, out)

    assert (out / "source.tar.gz").read_bytes() == (
        directory / "source.tar.gz"
    ).read_bytes()
    assert _plain_files(out) == _recorded_plain(directory, doc)
    recorded = doc["provenance"]["source_revision"]
    assert text.count(recorded) == 1
    assert (out / "SPECIMEN.yaml").read_text("utf-8") == text.replace(recorded, commit)
    expected_top = {rel.split("/")[0] for rel in _recorded_plain(directory, doc)}
    expected_top |= {"SPECIMEN.yaml", "source.tar.gz"}
    assert sorted(p.name for p in out.iterdir()) == sorted(expected_top)


def test_not_carried_is_derived_from_the_tree_when_not_given(tmp_path: Path) -> None:
    _directory, text, doc = _golden("l9-state-354a177")
    repo, commit = _product_repo(tmp_path, "l9-state-354a177")
    spec = _spec_from_golden(text, doc, explicit_not_carried=False)
    assert "not_carried" not in spec["provenance"]
    out = tmp_path / "out"
    build_specimen.build(repo, commit, spec, out)
    built = yaml.safe_load((out / "SPECIMEN.yaml").read_text("utf-8"))
    assert built["provenance"]["not_carried"] == doc["provenance"]["not_carried"]


def test_blob_sha1s_come_from_git_objects(tmp_path: Path) -> None:
    _directory, text, doc = _golden("l9-state-354a177")
    repo, commit = _product_repo(tmp_path, "l9-state-354a177")
    out = tmp_path / "out"
    build_specimen.build(
        repo, commit, _spec_from_golden(text, doc, explicit_not_carried=False), out
    )
    built = yaml.safe_load((out / "SPECIMEN.yaml").read_text("utf-8"))
    for path, sha1 in built["git_blob_sha1"].items():
        assert git(repo, "rev-parse", f"{commit}:{path}") == sha1


def test_the_build_is_deterministic(tmp_path: Path) -> None:
    _directory, text, doc = _golden("l9-state-711da68")
    repo, commit = _product_repo(tmp_path, "l9-state-711da68")
    spec = _spec_from_golden(text, doc, explicit_not_carried=True)
    first, second = tmp_path / "a", tmp_path / "b"
    build_specimen.build(repo, commit, spec, first)
    build_specimen.build(repo, commit, spec, second)
    assert _plain_files(first) == _plain_files(second)
    for name in ("SPECIMEN.yaml", "source.tar.gz"):
        assert (first / name).read_bytes() == (second / name).read_bytes()


def test_the_build_reads_objects_not_the_working_tree(tmp_path: Path) -> None:
    _directory, text, doc = _golden("l9-state-354a177")
    repo, commit = _product_repo(tmp_path, "l9-state-354a177")
    (repo / "invariants.yaml").write_text("uncommitted edit\n")
    out = tmp_path / "out"
    build_specimen.build(
        repo, commit, _spec_from_golden(text, doc, explicit_not_carried=False), out
    )
    assert (out / "invariants.yaml").read_bytes() == git(
        repo, "show", f"{commit}:invariants.yaml"
    ).encode() + b"\n"


def test_the_source_repository_is_never_written(tmp_path: Path) -> None:
    _directory, text, doc = _golden("l9-state-354a177")
    repo, commit = _product_repo(tmp_path, "l9-state-354a177")
    before = _snapshot(repo)
    build_specimen.build(
        repo,
        commit,
        _spec_from_golden(text, doc, explicit_not_carried=False),
        tmp_path / "s",
    )
    build_specimen.copy_tree(repo, commit, tmp_path / "c")
    assert _snapshot(repo) == before


# --- refusals ----------------------------------------------------------------------------


def test_an_output_inside_the_source_repository_is_refused(tmp_path: Path) -> None:
    _directory, text, doc = _golden("l9-state-354a177")
    repo, commit = _product_repo(tmp_path, "l9-state-354a177")
    spec = _spec_from_golden(text, doc, explicit_not_carried=False)
    with pytest.raises(
        build_specimen.SpecimenError, match="inside the source repository"
    ):
        build_specimen.build(repo, commit, spec, repo / "specimen")
    with pytest.raises(
        build_specimen.SpecimenError, match="inside the source repository"
    ):
        build_specimen.copy_tree(repo, commit, repo / "copy")


def test_a_non_empty_output_is_refused(tmp_path: Path) -> None:
    _directory, text, doc = _golden("l9-state-354a177")
    repo, commit = _product_repo(tmp_path, "l9-state-354a177")
    out = tmp_path / "out"
    out.mkdir()
    (out / "keep").write_text("x")
    with pytest.raises(build_specimen.SpecimenError, match="not empty"):
        build_specimen.build(
            repo, commit, _spec_from_golden(text, doc, explicit_not_carried=False), out
        )
    assert (out / "keep").read_text() == "x"


def test_a_missing_carried_path_is_refused(tmp_path: Path) -> None:
    _directory, text, doc = _golden("l9-state-354a177")
    repo, commit = _product_repo(tmp_path, "l9-state-354a177")
    spec = _spec_from_golden(text, doc, explicit_not_carried=False)
    spec["plain"] = [*spec["plain"], "no-such-file.yaml"]
    with pytest.raises(build_specimen.SpecimenError, match="no-such-file.yaml"):
        build_specimen.build(repo, commit, spec, tmp_path / "out")


def test_an_unknown_revision_is_refused(tmp_path: Path) -> None:
    _directory, text, doc = _golden("l9-state-354a177")
    repo, _commit = _product_repo(tmp_path, "l9-state-354a177")
    with pytest.raises(build_specimen.SpecimenError, match="revision"):
        build_specimen.build(
            repo,
            "0" * 40,
            _spec_from_golden(text, doc, explicit_not_carried=False),
            tmp_path / "out",
        )


def test_a_spec_of_another_schema_is_refused(tmp_path: Path) -> None:
    _directory, text, doc = _golden("l9-state-354a177")
    repo, commit = _product_repo(tmp_path, "l9-state-354a177")
    spec = _spec_from_golden(text, doc, explicit_not_carried=False)
    spec["schema"] = "something/else"
    with pytest.raises(build_specimen.SpecimenError, match="schema"):
        build_specimen.build(repo, commit, spec, tmp_path / "out")


# --- own-lock copy (M7) ------------------------------------------------------------------


def test_copy_writes_the_whole_tree_at_the_revision(tmp_path: Path) -> None:
    repo, commit = _product_repo(tmp_path, "l9-state-711da68")
    script = repo / "run.sh"
    script.write_text("#!/bin/sh\necho ok\n")
    script.chmod(0o755)
    git(repo, "add", "run.sh")
    git(
        repo,
        "-c",
        "user.email=t@example.com",
        "-c",
        "user.name=t",
        "commit",
        "-qm",
        "exec",
    )
    head = git(repo, "rev-parse", "HEAD")
    (repo / "run.sh").write_text(
        "#!/bin/sh\necho dirty\n"
    )  # working tree differs from the commit

    out = tmp_path / "copy"
    build_specimen.copy_tree(repo, head, out)

    listed = git(repo, "ls-tree", "-r", "--name-only", head).splitlines()
    copied = sorted(
        p.relative_to(out).as_posix() for p in out.rglob("*") if p.is_file()
    )
    assert copied == sorted(listed)
    for rel in listed:
        assert (out / rel).read_bytes() == subprocess.run(
            ["git", "-C", str(repo), "show", f"{head}:{rel}"],
            check=True,
            capture_output=True,
        ).stdout
    assert os.access(out / "run.sh", os.X_OK)
    assert (out / "run.sh").read_text() == "#!/bin/sh\necho ok\n"
    assert not (out / ".git").exists()


def test_copy_of_an_earlier_revision_excludes_later_files(tmp_path: Path) -> None:
    repo, first = _product_repo(tmp_path, "l9-state-711da68")
    (repo / "later.txt").write_text("later\n")
    git(repo, "add", "later.txt")
    git(
        repo,
        "-c",
        "user.email=t@example.com",
        "-c",
        "user.name=t",
        "commit",
        "-qm",
        "later",
    )
    out = tmp_path / "copy"
    build_specimen.copy_tree(repo, first, out)
    assert not (out / "later.txt").exists()


# --- CLI ---------------------------------------------------------------------------------


def test_cli_build_and_copy(tmp_path: Path) -> None:
    directory, text, doc = _golden("l9-state-354a177")
    repo, commit = _product_repo(tmp_path, "l9-state-354a177")
    spec_path = tmp_path / "spec.yaml"
    spec_path.write_text(
        yaml.safe_dump(_spec_from_golden(text, doc, explicit_not_carried=False))
    )
    assert (
        build_specimen.main(
            [
                "build",
                "--repo",
                str(repo),
                "--revision",
                commit,
                "--spec",
                str(spec_path),
                "--out",
                str(tmp_path / "s"),
            ]
        )
        == 0
    )
    assert (tmp_path / "s" / "source.tar.gz").read_bytes() == (
        directory / "source.tar.gz"
    ).read_bytes()
    assert (
        build_specimen.main(
            [
                "copy",
                "--repo",
                str(repo),
                "--revision",
                commit,
                "--out",
                str(tmp_path / "c"),
            ]
        )
        == 0
    )
    assert (tmp_path / "c" / "invariants.yaml").exists()
    assert (
        build_specimen.main(
            [
                "copy",
                "--repo",
                str(repo),
                "--revision",
                commit,
                "--out",
                str(repo / "x"),
            ]
        )
        == 2
    )


@pytest.mark.parametrize(
    "reserved", ["SPECIMEN.yaml", "source.tar.gz", "SPECIMEN.yaml/inner.txt"]
)
def test_a_carried_path_colliding_with_a_generated_file_is_refused(
    tmp_path: Path, reserved: str
) -> None:
    # PR #102 review: a carried SPECIMEN.yaml or source.tar.gz would be overwritten by the
    # generated file while its blob sha1 stayed recorded.
    _directory, text, doc = _golden("l9-state-354a177")
    repo, _commit = _product_repo(tmp_path, "l9-state-354a177")
    (repo / reserved).parent.mkdir(parents=True, exist_ok=True)
    (repo / reserved).write_text("tracked\n")
    git(repo, "add", reserved)
    git(
        repo,
        "-c",
        "user.email=t@example.com",
        "-c",
        "user.name=t",
        "commit",
        "-qm",
        "r",
    )
    spec = _spec_from_golden(text, doc, explicit_not_carried=False)
    spec["plain"] = [*spec["plain"], reserved.split("/")[0]]
    out = tmp_path / "out"
    with pytest.raises(build_specimen.SpecimenError, match="reserved"):
        build_specimen.build(repo, git(repo, "rev-parse", "HEAD"), spec, out)
    assert not out.exists() or not any(out.iterdir())

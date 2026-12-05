"""tools/release_build.py: the release wheel and sdist are byte-reproducible from one commit.

Release v0.19.0, lane W4-REL. The F02 shadow compile recorded that the wheel's zip bytes differed
between two builds of one commit. These tests hold the fix in the build inputs: the same commit
built twice gives byte-identical artifacts and a byte-identical record, a changed input changes the
digests, an unpinned or mismatched backend is refused, and the source repository is never written.

The backend is the exact ``[build-system].requires`` pins, installed once per session into a
temporary virtual environment (it needs the package index, as ``make setup`` does).
"""

from __future__ import annotations

import gzip
import importlib.util
import json
import subprocess
import sys
import tarfile
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parents[1]
_SPEC = importlib.util.spec_from_file_location(
    "release_build", _ROOT / "tools" / "release_build.py"
)
assert _SPEC is not None and _SPEC.loader is not None
release_build = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = release_build
_SPEC.loader.exec_module(release_build)


def _status() -> str:
    return subprocess.run(
        ["git", "-C", str(_ROOT), "status", "--porcelain", "--ignored"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout


@pytest.fixture(scope="module")
def backend(tmp_path_factory: pytest.TempPathFactory) -> Path:
    head = release_build.resolve_commit(_ROOT, "HEAD")
    tree = release_build.export_tree(
        _ROOT, head, tmp_path_factory.mktemp("pins") / "src"
    )
    requirements = release_build.backend_requirements(tree)
    return release_build.create_backend(tmp_path_factory.mktemp("venv"), requirements)


def test_same_commit_twice_gives_identical_artifacts_and_record(
    backend: Path, tmp_path: Path
) -> None:
    before = _status()
    first = release_build.release_build(_ROOT, "HEAD", tmp_path / "a.json", backend)
    second = release_build.release_build(_ROOT, "HEAD", tmp_path / "b.json", backend)

    assert first["schema"] == "l9.semantic-compiler.release-build/v1"
    assert first["identical"] is True and second["identical"] is True
    assert first["builds"][0] == first["builds"][1]
    assert (tmp_path / "a.json").read_bytes() == (tmp_path / "b.json").read_bytes()
    assert json.loads((tmp_path / "a.json").read_text()) == first

    head = release_build.resolve_commit(_ROOT, "HEAD")
    tree = release_build.export_tree(_ROOT, head, tmp_path / "src")
    assert first["commit"] == head
    assert first["version"] == release_build.project_version(tree)
    assert first["authority_revision"] == release_build.authority_revision(tree)
    assert first["source_date_epoch"] == release_build.commit_epoch(_ROOT, head)
    assert first["toolchain"]["backend_requires"] == release_build.backend_requirements(
        tree
    )
    for build in first["builds"]:
        assert build["wheel"]["file"].endswith("-py3-none-any.whl")
        assert build["sdist"]["file"].endswith(".tar.gz")
        assert build["wheel"]["sha256"].startswith("sha256:")
    # Nothing outside the temporary directory and the two record paths was written.
    assert _status() == before
    assert sorted(p.name for p in tmp_path.iterdir()) == ["a.json", "b.json", "src"]


def test_a_tampered_input_changes_both_digests(backend: Path, tmp_path: Path) -> None:
    head = release_build.resolve_commit(_ROOT, "HEAD")
    epoch = release_build.commit_epoch(_ROOT, head)
    clean = release_build.export_tree(_ROOT, head, tmp_path / "clean")
    tampered = release_build.export_tree(_ROOT, head, tmp_path / "tampered")
    target = tampered / "src" / "l9_semantic_compiler" / "__init__.py"
    target.write_text(target.read_text() + "# tampered\n")

    digests = {}
    for name, tree in (("clean", clean), ("tampered", tampered)):
        artifacts = release_build.build_artifacts(
            backend, tree, tmp_path / f"{name}-dist", epoch
        )
        digests[name] = {k: release_build.sha256_file(p) for k, p in artifacts.items()}
    assert digests["clean"]["wheel"] != digests["tampered"]["wheel"]
    assert digests["clean"]["sdist"] != digests["tampered"]["sdist"]


def test_the_canonical_sdist_is_sorted_clamped_and_owner_neutral(
    backend: Path, tmp_path: Path
) -> None:
    head = release_build.resolve_commit(_ROOT, "HEAD")
    epoch = release_build.commit_epoch(_ROOT, head)
    tree = release_build.export_tree(_ROOT, head, tmp_path / "src")
    sdist = release_build.build_artifacts(backend, tree, tmp_path / "dist", epoch)[
        "sdist"
    ]

    raw = sdist.read_bytes()
    assert int.from_bytes(raw[4:8], "little") == epoch  # gzip header mtime
    with tarfile.open(sdist, "r:gz") as tar:
        members = tar.getmembers()
    names = [m.name for m in members]
    assert names == sorted(names)
    assert {m.mtime for m in members} == {epoch}
    assert {(m.uid, m.gid, m.uname, m.gname) for m in members} == {(0, 0, "", "")}
    with gzip.open(sdist) as handle:
        assert handle.read()  # decompresses


def test_an_unpinned_backend_is_refused(tmp_path: Path) -> None:
    (tmp_path / "pyproject.toml").write_text(
        '[build-system]\nrequires = ["setuptools>=75", "wheel"]\n'
    )
    with pytest.raises(release_build.ReleaseBuildError, match="not pinned exactly"):
        release_build.backend_requirements(tmp_path)


def test_a_backend_that_does_not_hold_the_pins_is_refused(backend: Path) -> None:
    with pytest.raises(release_build.ReleaseBuildError, match="pin is '0.0.1'"):
        release_build.verify_backend(backend, ["setuptools==0.0.1"])


def test_the_repository_backend_is_pinned_exactly() -> None:
    requirements = release_build.backend_requirements(_ROOT)
    assert all("==" in r for r in requirements)


def test_a_relative_backend_path_is_anchored_before_the_build_changes_directory(
    backend: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(backend.parents[2])
    relative = backend.relative_to(backend.parents[2])
    assert not relative.is_absolute()
    record = release_build.release_build(_ROOT, "HEAD", tmp_path / "r.json", relative)
    assert record["identical"] is True


def test_a_missing_backend_interpreter_is_refused(tmp_path: Path) -> None:
    with pytest.raises(release_build.ReleaseBuildError, match="does not exist"):
        release_build.release_build(
            _ROOT, "HEAD", tmp_path / "r.json", tmp_path / "no" / "python"
        )

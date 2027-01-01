"""Two working copies of the compiler that state one version are told apart (docs/adr/0045).

The other compiler is a copy of this one in another folder, run by its own interpreter.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path
from typing import Any

import pytest
import synthetic_behavior_node as sbn
import synthetic_layers as sl
import yaml
from test_product import _canonical_authority_store
from test_recovery import _request
from test_stage_handover import ALPHA, STAGE, Case, _files, _quiet

from l9_semantic_compiler.cli import main
from l9_semantic_compiler.engine import source_identity, stages
from l9_semantic_compiler.engine.compiler import SemanticCompiler
from l9_semantic_compiler.engine.registry import SemanticRegistry
from l9_semantic_compiler.engine.source_identity import (
    PACKAGE_ROOT,
    compiler_source_digest,
    digest_of_source,
    source_files,
)
from l9_semantic_compiler.engine.source_reads import recording

REPOSITORY = Path(__file__).resolve().parents[1]
_BUILD = (
    "import sys; from setuptools import build_meta; build_meta.build_wheel(sys.argv[1])"
)
_NOT_SOURCE = shutil.ignore_patterns("__pycache__", "*.pyc")


def _copy(target: Path) -> Path:
    """The package alone, in ``target/l9_semantic_compiler``."""
    package = target / PACKAGE_ROOT.name
    shutil.copytree(PACKAGE_ROOT, package, ignore=_NOT_SOURCE)
    return package


def _by(compiler: Path, *argv: Any) -> tuple[int, str]:
    """One command of the compiler whose package lies in *compiler*."""
    done = subprocess.run(
        [sys.executable, "-m", "l9_semantic_compiler", *map(str, argv)],
        capture_output=True,
        text=True,
        check=False,
        env={**os.environ, "PYTHONPATH": str(compiler)},
    )
    assert done.stdout, done.stderr
    return done.returncode, done.stdout


# ── what the digest is over ──────────────────────────────────────────────────


def test_another_folder_gives_the_same_digest(tmp_path):
    assert digest_of_source(_copy(tmp_path)) == compiler_source_digest()


def test_an_installed_wheel_gives_the_digest_of_the_checkout(tmp_path):
    """A wheel holds only declared package data, so a file that is not packaged is seen here."""
    tree = tmp_path / "tree"
    _copy(tree / "src")
    for name in ("pyproject.toml", "README.md"):
        if (REPOSITORY / name).is_file():
            shutil.copy(REPOSITORY / name, tree / name)
    wheels = tmp_path / "wheels"
    wheels.mkdir()
    built = subprocess.run(
        [sys.executable, "-c", _BUILD, str(wheels)],
        cwd=tree,
        capture_output=True,
        text=True,
        check=False,
    )
    assert built.returncode == 0, built.stderr
    (wheel,) = wheels.glob("*.whl")
    with zipfile.ZipFile(wheel) as archive:
        archive.extractall(tmp_path / "site")
    installed = tmp_path / "site" / PACKAGE_ROOT.name
    assert source_files(installed).keys() == source_files(PACKAGE_ROOT).keys()
    assert digest_of_source(installed) == compiler_source_digest()


@pytest.mark.parametrize("suffix", [".py", ".yaml", ".json", ".txt"])
def test_one_changed_byte_gives_another_digest(tmp_path, suffix):
    package = _copy(tmp_path)
    changed = [p for p in source_files(package).values() if p.suffix == suffix]
    assert changed, suffix
    for path in (changed[0], changed[-1]):
        before = path.read_bytes()
        path.write_bytes(before[:-1] + bytes([before[-1] ^ 1]))
        assert digest_of_source(package) != compiler_source_digest(), path
        path.write_bytes(before)
    assert digest_of_source(package) == compiler_source_digest()


def test_a_new_a_missing_and_a_renamed_file_give_another_digest(tmp_path):
    package = _copy(tmp_path)
    (package / "later.py").write_text("")
    assert digest_of_source(package) != compiler_source_digest()
    (package / "later.py").unlink()
    (package / "cli.py").rename(package / "cli_.py")
    assert digest_of_source(package) != compiler_source_digest()
    (package / "cli_.py").unlink()
    assert digest_of_source(package) != compiler_source_digest()


def test_caches_and_compiled_files_do_not_count(tmp_path):
    package = _copy(tmp_path)
    for name in (
        "__pycache__/cli.cpython-311.pyc",
        "engine/__pycache__/left.txt",
        "cli.pyc",
        "engine/models.pyo",
        ".mypy_cache/3.11/cli.data.json",
        "resources/.DS_Store",
    ):
        (package / name).parent.mkdir(parents=True, exist_ok=True)
        (package / name).write_bytes(b"left behind")
    assert digest_of_source(package) == compiler_source_digest()


def test_the_digest_is_taken_once_in_a_process(monkeypatch):
    compiler_source_digest()

    def again(root: Path) -> str:
        raise AssertionError("taken a second time")

    monkeypatch.setattr(source_identity, "digest_of_source", again)
    assert compiler_source_digest() == compiler_source_digest()


def test_taking_the_digest_is_no_use_of_the_source():
    """The compiler builds itself too: its files must not count as read by a pass because of this."""
    with recording() as reads:
        digest_of_source(PACKAGE_ROOT)
    assert not reads.covers(PACKAGE_ROOT)


def test_the_version_option_names_both(capsys):
    with pytest.raises(SystemExit) as stopped:
        main(["--version"])
    assert stopped.value.code == 0
    assert capsys.readouterr().out == (
        f"l9-semantic-compiler {SemanticCompiler.version} source {compiler_source_digest()}\n"
    )


# ── two compilers of one version ─────────────────────────────────────────────


@pytest.fixture(scope="module")
def other(tmp_path_factory) -> Path:
    """A working copy with one more comment: the same version, the same output, other source."""
    package = _copy(tmp_path_factory.mktemp("other"))
    with (package / "product/compiler.py").open("a") as source:
        source.write("# one more line\n")
    return package.parent


@pytest.fixture(scope="module")
def case(tmp_path_factory) -> Case:
    base = tmp_path_factory.mktemp("product")
    authority = _canonical_authority_store(base / "authority")
    return Case(_quiet(lambda: sl.write(ALPHA, base / "alpha", authority)), authority)


def test_a_reader_tells_the_two_apart(other):
    _, said = _by(other, "--version")
    name, version, _, source = said.split()
    assert (name, version) == ("l9-semantic-compiler", SemanticCompiler.version)
    assert source == digest_of_source(other / PACKAGE_ROOT.name)
    assert source != compiler_source_digest()


def test_a_record_of_another_working_copy_is_refused_by_name(other, case, tmp_path):
    recorded = case.recorded(tmp_path)
    held = _files(recorded.store)
    out = tmp_path / "out"
    argv = sl.arguments("birth-closure", case.product, case.authority, out)
    code, printed = _by(other, *argv, "--stage-store", recorded.store)
    told = yaml.safe_load(printed)["diagnostics"]
    assert code == 2
    assert told["problem"] == "predecessor_stale"
    assert told["differs_in"] == {
        "compiler_source": {
            "recorded": compiler_source_digest(),
            "expected": digest_of_source(other / PACKAGE_ROOT.name),
        }
    }
    assert not out.exists()
    assert _files(recorded.store) == held
    code, report = recorded.close(out)
    assert code == 0 and list(report["reused_stages"]) == [STAGE]


def test_a_record_from_before_the_digest_is_refused_by_name(
    case, tmp_path, monkeypatch
):
    """Such a record has no entry for it. It stays readable, and nobody takes it for their own."""
    with monkeypatch.context() as patch:
        patch.setattr(stages, "compiler_source_digest", lambda: None)
        recorded = case.recorded(tmp_path)
    code, report = recorded.close(tmp_path / "out")
    assert code == 2
    assert report["diagnostics"]["differs_in"] == {
        "compiler_source": {"recorded": None, "expected": compiler_source_digest()}
    }


def test_a_projection_compile_makes_the_stages_of_another_working_copy_again(
    tmp_path, monkeypatch
):
    """That pipeline falls back instead of refusing, so what it may not use it makes anew."""

    def compiled(mode: str) -> Any:
        request = _request(tmp_path / "out", cache=tmp_path / "store", mode=mode)
        return SemanticCompiler().compile(request, registry=SemanticRegistry())

    with monkeypatch.context() as patch:
        patch.setattr(stages, "compiler_source_digest", lambda: "sha256:another")
        compiled("record_only")
        theirs = compiled("reuse")
    assert theirs.provenance["recovery"]["stage_reuse"] is True
    made = compiled("reuse")
    assert made.provenance["recovery"]["stage_reuse"] is False
    assert made.receipt.receipt_digest == theirs.receipt.receipt_digest


@pytest.mark.parametrize(
    "command",
    [
        "product-build",
        "implementation-build",
        "package-build",
        "birth-closure",
        "node-build",
    ],
)
def test_only_the_printed_report_names_the_compiler(
    other, case, command, tmp_path, capsys
):
    """Every written file of a build is the same by both compilers, and so is the rest of the report."""
    out = tmp_path / "out"
    if command == "node-build":
        root = tmp_path / "node"
        sbn.write_product(root, "orders")
        argv = [command, "--source-root", str(root), "--output-dir", str(out)]
        argv += ["--target-binding", sbn.BINDING]
    else:
        argv = sl.arguments(command, case.product, case.authority, out)
        if command == "product-build":
            argv += ["--pattern-obligations-out", str(out / "obligations.yaml")]
    assert main(argv) == 0
    said = yaml.safe_load(capsys.readouterr().out)
    written = _files(out)
    assert written
    shutil.rmtree(out)
    code, printed = _by(other, *argv)
    theirs = yaml.safe_load(printed)
    assert code == 0
    assert _files(out) == written
    assert said.pop("compiler_source") == compiler_source_digest()
    assert theirs.pop("compiler_source") == digest_of_source(other / PACKAGE_ROOT.name)
    assert theirs == said
    sources = (compiler_source_digest().encode(), b"compiler_source")
    assert not [n for n, data in written.items() if any(s in data for s in sources)]


def test_a_node_build_that_stays_unresolved_names_the_compiler(tmp_path, capsys):
    """Audit F295-1. ADR-0045, point 2: every report with unrealized declarations names it. This one does not."""

    def open_adapter(t: dict[str, Any]) -> None:
        del t["adapters"]["integration"][0]["implementation_ref"]

    root = tmp_path / "node"
    sbn.write_product(root, "orders", topology=open_adapter)
    argv = ["node-build", "--source-root", str(root)]
    argv += ["--output-dir", str(tmp_path / "out"), "--target-binding", sbn.BINDING]
    assert main(argv) == 2
    report = yaml.safe_load(capsys.readouterr().out)
    assert report["status"] == "unresolved"
    assert "unrealized_declarations" in report
    assert report.get("compiler_source") == compiler_source_digest()

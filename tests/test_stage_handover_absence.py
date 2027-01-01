"""What a stage did not find is part of what it was made from (docs/adr/0043, audit F291-1).

Stages 14 and 15 decide some things from the absence of a file. No record can name a file nobody read, so the
record holds what stands in every directory of the product.
"""

from __future__ import annotations

import os
import shutil
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
import yaml
from test_stage_handover import Case, _object, _refused, authority, cases, dependency

from l9_semantic_compiler import cli
from l9_semantic_compiler.product import compiler as pc

__all__ = ["authority", "cases", "dependency"]


def _write(name: str) -> Callable[[Path], None]:
    def write(root: Path) -> None:
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text("later\n")

    return write


def _folder_for_file(root: Path) -> None:
    (root / "notes.txt").unlink()
    (root / "notes.txt").mkdir()


def _other_target(root: Path) -> None:
    (root / "link").unlink()
    (root / "link").symlink_to("contracts/alpha.yaml")


@pytest.mark.parametrize(
    ("change", "directory"),
    [
        (_write("support.py"), "product"),
        (_write("docs/support.py"), "product/docs"),
        (_write("evidence/behavior-contracts/behavior_alpha.yaml"), "product"),
        (lambda root: (root / "docs/guide.txt").unlink(), "product/docs"),
        (_folder_for_file, "product"),
        (_other_target, "product"),
    ],
    ids=[
        "root",
        "folder",
        "generated path",
        "taken away",
        "other sort",
        "other target",
    ],
)
def test_a_change_of_what_stands_in_a_directory_is_stale(
    dependency, tmp_path, change, directory
):
    root = dependency.product.root
    _write("docs/guide.txt")(root)
    _write("notes.txt")(root)
    (root / "link").symlink_to("notes.txt")
    case = replace(dependency, store=None).recorded(tmp_path / "again")
    change(root)
    told = _refused(case, tmp_path / "out")
    assert told["problem"] == "predecessor_stale"
    assert directory in told["differs_in"]["directory"]


def test_history_bytecode_and_the_text_of_an_unread_file_are_no_input(
    dependency, tmp_path
):
    root = dependency.product.root
    _write("notes.txt")(root)
    case = replace(dependency, store=None).recorded(tmp_path / "again")
    _write(".git/later")(root)
    _write("src/layer_alpha/__pycache__/calls.pyc")(root)
    (root / "notes.txt").write_text("other\n")
    code, report = case.close(tmp_path / "out")
    assert code == 0, report


def test_source_in_a_folder_named_like_the_bytecode_cache_counts(dependency, tmp_path):
    """Python imports from it like from any other. Bytecode beside that source still does not count."""
    root = dependency.product.root
    _write("__pycache__/a.cpython-312.pyc")(root)
    case = replace(dependency, store=None).recorded(tmp_path / "again")
    _write("__pycache__/support.py")(root)
    told = _refused(case, tmp_path / "out")
    assert told["differs_in"] == {"directory": ["product", "product/__pycache__"]}
    case = replace(case, store=None).recorded(tmp_path / "with")
    _write("__pycache__/b.cpython-312.pyc.140")(root)
    code, report = case.close(tmp_path / "closed")
    assert code == 0, report
    (root / "__pycache__/support.py").rename(root / "__pycache__/other.py")
    assert _refused(case, tmp_path / "out")["problem"] == "predecessor_stale"


def test_an_adapter_based_on_source_in_such_a_folder_is_not_recorded(cases, tmp_path):
    """Stage 14 reads the base class there, and the record would hold no bytes of it."""
    held: Case = cases["composed"]
    root = tmp_path / "product"
    shutil.copytree(held.product.root, root)
    (root / "__pycache__").mkdir()
    (root / "__pycache__/support.py").write_text("class Base:\n    pass\n")
    (root / "src/layer_beta/adapters.py").write_text(
        "from __pycache__.support import Base\n\n\nclass AlphaPort(Base):\n"
        "    async def answer(self, *, units):\n        return units\n"
    )
    case = replace(held, product=replace(held.product, root=root))
    code, report, _ = case.run(
        "package-build", tmp_path / "out", "--stage-store", tmp_path / "never"
    )
    assert code == 2, report
    assert report["diagnostics"]["problem"] == "stage_input_not_bound"
    assert not (tmp_path / "never").exists()


@pytest.mark.parametrize("part", ["objects", "index"])
def test_recording_over_a_damaged_file_names_it_and_what_to_do(
    dependency, tmp_path, part
):
    """The store replaces nothing, so the same build is refused until the file is gone."""
    (path,) = (p for p in (dependency.store / part).rglob("*") if p.is_file())
    path.write_text("damaged\n")
    store = ("--stage-store", dependency.store)
    code, report, _ = dependency.run("package-build", tmp_path / "out", *store)
    assert code == 2
    told = report["diagnostics"]
    assert told["problem"] == "predecessor_damaged"
    assert told["damaged"] == str(path)
    assert str(path) in told["remedy"]
    path.unlink()
    assert dependency.run("package-build", tmp_path / "out", *store)[0] == 0
    assert dependency.close(tmp_path / "closed")[0] == 0


def test_a_link_to_a_file_outside_counts_with_its_bytes(dependency, tmp_path):
    (tmp_path / "shared.py").write_text("class Base:\n    pass\n")
    (dependency.product.root / "support.py").symlink_to(tmp_path / "shared.py")
    case = replace(dependency, store=None).recorded(tmp_path / "again")
    (tmp_path / "shared.py").write_text("class Base:\n    later = 1\n")
    assert _refused(case, tmp_path / "out")["differs_in"] == {"directory": ["product"]}


def test_modules_linked_in_from_outside_are_not_recorded(dependency, tmp_path):
    """No listing sees a change in there. A name no import can have is no module directory."""
    (tmp_path / "elsewhere").mkdir()
    root = dependency.product.root
    (root / ".tool-links").symlink_to(tmp_path / "elsewhere")
    replace(dependency, store=None).recorded(tmp_path / "again")
    (root / "tools").symlink_to(tmp_path / "elsewhere")
    code, report, _ = dependency.run(
        "package-build", tmp_path / "out", "--stage-store", tmp_path / "never"
    )
    assert code == 2
    assert report["diagnostics"] == {
        "problem": "stage_input_not_bound",
        "files": ["tools"],
    }
    assert not (tmp_path / "never").exists()


def test_a_directory_that_cannot_be_listed_is_not_recorded(
    dependency, tmp_path, monkeypatch
):
    def walk(top: Any, *, onerror: Any = None, **kwargs: Any) -> Any:
        if onerror is not None:
            onerror(PermissionError(13, "denied", str(top)))
        return iter(())

    monkeypatch.setattr(pc.os, "walk", walk)
    code, report, _ = dependency.run(
        "package-build", tmp_path / "out", "--stage-store", tmp_path / "never"
    )
    assert code == 2
    assert report["diagnostics"]["problem"] == "stage_input_not_bound"


def test_a_catalog_the_lock_names_counts_as_soon_as_it_is_there(tmp_path):
    """Also outside the directory of the lock."""
    catalog = tmp_path / "elsewhere/catalog.yaml"
    (tmp_path / "product").mkdir()
    lock = tmp_path / "product/semantics.lock.yaml"
    lock.write_text(yaml.safe_dump({"path": str(catalog)}))
    empty: dict[str, Any] = {"payload": {}}
    product: Any = SimpleNamespace(
        product_topology_ir=empty,
        repository_ir=empty,
        workflow_ir=empty,
    )
    before = pc._stage_sources(product, lock, lock.parent)
    catalog.parent.mkdir()
    catalog.write_text("a: 1\n")
    after = pc._stage_sources(product, lock, lock.parent)
    assert set(after) - set(before) == {f"authority/{catalog.as_posix()}"}


@pytest.mark.parametrize("name", ["dependency", "composed", "service"])
def test_both_stages_look_only_where_a_listing_or_the_lock_answers(
    cases, name, tmp_path, monkeypatch
):
    """A look-up that missed outside the product would again be an input nobody names."""
    case: Case = cases[name]
    root = case.product.root.resolve()
    missed: set[Path] = set()
    watching = [False]

    def watched(look: Callable[..., bool]) -> Callable[..., bool]:
        def answer(self: Path, *args: Any, **kwargs: Any) -> bool:
            hit = look(self, *args, **kwargs)
            if watching[0] and not hit:
                missed.add(Path(os.path.abspath(self)))
            return hit

        return answer

    def stage(run: Callable[..., Any]) -> Callable[..., Any]:
        def observed(*args: Any, **kwargs: Any) -> Any:
            watching[0] = True
            try:
                return run(*args, **kwargs)
            finally:
                watching[0] = False

        return observed

    for look in ("is_file", "is_dir", "exists"):
        monkeypatch.setattr(Path, look, watched(getattr(Path, look)))
    for run in ("compile_implementation", "compile_package"):
        monkeypatch.setattr(cli, run, stage(getattr(cli, run)))
    assert case.run("package-build", tmp_path / "out")[0] == 0
    assert missed
    assert [p for p in missed if not p.is_relative_to(root)] == []
    assert not any(
        {".git", "__pycache__"} & set(p.relative_to(root).parts) for p in missed
    )


def _aliases() -> str:
    """Few characters that stand for more than can be read."""
    lines = ["a0: &a0 [x, x, x, x, x, x, x, x, x]"]
    lines += [f"a{n}: &a{n} [{', '.join([f'*a{n - 1}'] * 9)}]" for n in range(1, 12)]
    return "\n".join(lines) + "\n"


@pytest.mark.parametrize("text", [b"\xff\xfe", _aliases().encode()])
def test_an_object_that_is_no_text_or_expands_without_end_is_refused(
    dependency, tmp_path, text
):
    _object(dependency).write_bytes(text)
    assert _refused(dependency, tmp_path / "out")["problem"] == "predecessor_damaged"


def test_a_whole_object_without_the_fields_of_a_checkpoint_is_refused(
    dependency, tmp_path
):
    """Its digests are right, so the store takes it, and then a field is not there."""
    path = _object(dependency)
    document = yaml.safe_load(path.read_text())
    for name in ("checkpoint_digest", "exact_subject_coordinates"):
        del document[name]
    document["compilation_key"] = "sha256:" + "0" * 64
    document["checkpoint_digest"] = pc.digest(document)
    path.write_text(yaml.safe_dump(document))
    assert _refused(dependency, tmp_path / "out")["problem"] == "predecessor_damaged"

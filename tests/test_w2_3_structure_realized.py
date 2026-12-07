"""W2-3: ``repository_structure_realized`` requires realization evidence, not directory existence.

Lane W2-3 (campaign scu-2026-12). Spec: ``docs/campaigns/scu-2026-12/W2-3.spec.md``.

The predicate is compiler-local (``product/compiler.py`` ``declared_root_failures``): the admitted
``resolved_manifest_gate.all_of`` (``.github`` ``semantics/product_manifest.schema.yaml``) does not
list it. Each declared semantic, implementation and validation root must hold at least one regular
file that is not a placeholder; every failure is named ``<reason>:<declared root>``.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from l9_semantic_compiler.product.compiler import (
    _declared_roots_exist,
    declared_root_failures,
)

REAL_MODULE = "def mission_demand(x: int) -> int:\n    return x + 1\n"


def _spec(**roots: list[str]) -> dict:
    return {"repository_structure": {k: v for k, v in roots.items()}}


def _write(root: Path, rel: str, data: bytes | str) -> None:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data.encode("utf-8") if isinstance(data, str) else data)


# -- negative witnesses --------------------------------------------------------------------------


def test_missing_root_fails_with_its_name(tmp_path: Path) -> None:
    spec = _spec(implementation_roots=["src/"])
    assert declared_root_failures(spec, tmp_path) == ["missing_root:src/"]


def test_empty_root_fails_and_the_old_existence_check_passed_it(tmp_path: Path) -> None:
    (tmp_path / "src").mkdir()
    spec = _spec(implementation_roots=["src/"])
    assert (
        _declared_roots_exist(spec, tmp_path) is True
    )  # the false positive W2-3 removes
    assert declared_root_failures(spec, tmp_path) == ["empty_root:src/"]


def test_a_root_holding_only_bytecode_caches_is_empty(tmp_path: Path) -> None:
    _write(tmp_path, "src/__pycache__/m.cpython-313.pyc", b"\x00\x01")
    assert declared_root_failures(_spec(implementation_roots=["src/"]), tmp_path) == [
        "empty_root:src/"
    ]


@pytest.mark.parametrize(
    ("name", "content"),
    [
        (".gitkeep", ""),
        (".keep", "kept"),
        ("__init__.py", ""),
        ("whitespace.py", "\n   \n"),
        ("docstring.py", '"""Module docstring only."""\n'),
        ("pass.py", '"""Doc."""\npass\n'),
        ("ellipsis.py", "...\n"),
        ("todo.py", "raise NotImplementedError('later')\n"),
        ("todo_bare.py", "raise NotImplementedError\n"),
        ("comments.py", "# TODO: implement\n# nothing here\n"),
        ("notes.txt", "# placeholder\n\n"),
    ],
)
def test_a_placeholder_file_alone_fails(
    tmp_path: Path, name: str, content: str
) -> None:
    _write(tmp_path, f"tests/{name}", content)
    assert declared_root_failures(_spec(validation_roots=["tests/"]), tmp_path) == [
        "placeholder_only_root:tests/"
    ]


def test_placeholders_in_every_subdirectory_still_fail(tmp_path: Path) -> None:
    _write(tmp_path, "src/pkg/__init__.py", "")
    _write(tmp_path, "src/pkg/core/__init__.py", '"""Core."""\n')
    _write(tmp_path, "src/.gitkeep", "")
    assert declared_root_failures(_spec(implementation_roots=["src/"]), tmp_path) == [
        "placeholder_only_root:src/"
    ]


def test_a_file_declared_as_a_root_fails(tmp_path: Path) -> None:
    _write(tmp_path, "src", REAL_MODULE)
    assert declared_root_failures(_spec(implementation_roots=["src"]), tmp_path) == [
        "not_a_directory:src"
    ]


def test_a_root_outside_the_repository_fails(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    _write(tmp_path, "outside/m.py", REAL_MODULE)
    assert declared_root_failures(
        _spec(implementation_roots=["../outside/"]), repo
    ) == ["root_escapes_repository:../outside/"]


def test_a_symlink_to_real_code_is_not_realization(tmp_path: Path) -> None:
    _write(tmp_path, "elsewhere.py", REAL_MODULE)
    (tmp_path / "src").mkdir()
    (tmp_path / "src/m.py").symlink_to(tmp_path / "elsewhere.py")
    assert declared_root_failures(_spec(implementation_roots=["src/"]), tmp_path) == [
        "empty_root:src/"
    ]


def test_every_failing_root_is_named_in_declaration_order(tmp_path: Path) -> None:
    (tmp_path / "tests").mkdir()
    _write(tmp_path, "contracts/x.yaml", "# none\n")
    spec = _spec(
        semantic_roots=["contracts/"],
        implementation_roots=["src/"],
        validation_roots=["tests/"],
    )
    assert declared_root_failures(spec, tmp_path) == [
        "placeholder_only_root:contracts/",
        "missing_root:src/",
        "empty_root:tests/",
    ]


# -- positive witnesses --------------------------------------------------------------------------


def test_a_root_with_real_code_passes(tmp_path: Path) -> None:
    _write(tmp_path, "src/pkg/__init__.py", "")
    _write(tmp_path, "src/pkg/core.py", REAL_MODULE)
    _write(tmp_path, "tests/test_core.py", "def test_x():\n    assert 1 + 1 == 2\n")
    spec = _spec(implementation_roots=["src/"], validation_roots=["tests/"])
    assert declared_root_failures(spec, tmp_path) == []


@pytest.mark.parametrize(
    ("name", "content"),
    [
        ("schema.yaml", "type: object\n"),
        ("data.json", "{}\n"),
        ("blob.bin", b"\xff\xfe\x00"),
        ("constant.py", "LIMIT = 3\n"),
        ("unparsable.py", "def (:\n"),
    ],
)
def test_one_non_placeholder_file_realizes_the_root(
    tmp_path: Path, name: str, content: str | bytes
) -> None:
    _write(tmp_path, "contracts/.gitkeep", "")
    _write(tmp_path, f"contracts/{name}", content)
    assert declared_root_failures(_spec(semantic_roots=["contracts/"]), tmp_path) == []


def test_undeclared_root_groups_are_not_judged(tmp_path: Path) -> None:
    spec = _spec(fixture_roots=["fixtures/"], generated_roots=[".l9/"])
    assert declared_root_failures(spec, tmp_path) == []


def test_the_compiler_self_host_roots_are_realized() -> None:
    """The compiler's own RepositorySpec passes today and keeps passing."""
    import yaml

    root = Path(__file__).resolve().parents[1]
    spec = yaml.safe_load((root / "repository-spec.yaml").read_text("utf-8"))
    assert declared_root_failures(spec, root) == []

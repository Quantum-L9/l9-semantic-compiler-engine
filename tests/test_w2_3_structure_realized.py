"""W2-3: ``repository_structure_realized`` requires realization evidence, not directory existence.

Lane W2-3 (campaign scu-2026-12). Spec: ``docs/campaigns/scu-2026-12/W2-3.spec.md``.

The predicate is compiler-local (``product/compiler.py`` ``declared_root_failures``): the admitted
``resolved_manifest_gate.all_of`` (``.github`` ``semantics/product_manifest.schema.yaml``) does not
list it. Each declared semantic, implementation and validation root must hold at least one regular
file that is not a placeholder, and every content file must be attested by path in an existing
compiler receipt in the repository (CTO ruling c2: the node artifact manifest). A product-owned
residual file has no admitted classification record, so it is unprovenanced. Every failure is
named ``<reason>:<declared root>``. No digest is compared (master ruling U-07).
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest
import yaml

from l9_semantic_compiler.passes import product_authored_source as pas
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


def _attest(root: Path, generated: list[str] = (), bound: list[str] = ()) -> None:
    """A node artifact manifest attesting *generated* files and *bound* (included) sources."""
    _write(
        root,
        "evidence/artifact-manifest.yaml",
        yaml.safe_dump(
            {
                "generated": [{"path": p} for p in generated],
                "packaging": {"included_bound_sources": [{"path": p} for p in bound]},
            }
        ),
    )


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


def test_compiled_artifacts_with_provenance_realize_the_root(tmp_path: Path) -> None:
    _write(tmp_path, "src/pkg/__init__.py", "")
    _write(tmp_path, "src/pkg/core.py", REAL_MODULE)
    _attest(tmp_path, generated=["src/pkg/__init__.py", "src/pkg/core.py"])
    assert declared_root_failures(_spec(implementation_roots=["src/"]), tmp_path) == []


def test_bound_sources_with_provenance_realize_the_root(tmp_path: Path) -> None:
    _write(tmp_path, "src/state/service.py", REAL_MODULE)
    _write(tmp_path, "src/state_node/composition.py", REAL_MODULE)
    _attest(
        tmp_path,
        generated=["src/state_node/composition.py"],
        bound=["src/state/service.py"],
    )
    assert declared_root_failures(_spec(implementation_roots=["src/"]), tmp_path) == []


def test_a_keep_marker_beside_attested_content_needs_no_provenance(
    tmp_path: Path,
) -> None:
    _write(tmp_path, "src/.gitkeep", "")
    _write(tmp_path, "src/m.py", REAL_MODULE)
    _attest(tmp_path, generated=["src/m.py"])
    assert declared_root_failures(_spec(implementation_roots=["src/"]), tmp_path) == []


# -- unprovenanced (CTO ruling c2) -----------------------------------------------------------------


def test_an_unprovenanced_file_fails(tmp_path: Path) -> None:
    """Real, hand-written code with no receipt attesting it: product-owned residual, UNRESOLVED."""
    _write(tmp_path, "src/pkg/core.py", REAL_MODULE)
    _write(tmp_path, "tests/test_core.py", "def test_x():\n    assert 1 + 1 == 2\n")
    spec = _spec(implementation_roots=["src/"], validation_roots=["tests/"])
    assert declared_root_failures(spec, tmp_path) == [
        "unprovenanced_root:src/",
        "unprovenanced_root:tests/",
    ]


def test_one_unattested_file_beside_attested_ones_fails(tmp_path: Path) -> None:
    _write(tmp_path, "src/pkg/core.py", REAL_MODULE)
    _write(tmp_path, "src/pkg/extra.py", REAL_MODULE)
    _attest(tmp_path, generated=["src/pkg/core.py"])
    assert declared_root_failures(_spec(implementation_roots=["src/"]), tmp_path) == [
        "unprovenanced_root:src/"
    ]


@pytest.mark.parametrize("manifest", ["generated: [\n", "- not a mapping\n", ""])
def test_an_unreadable_receipt_attests_nothing(tmp_path: Path, manifest: str) -> None:
    _write(tmp_path, "src/m.py", REAL_MODULE)
    _write(tmp_path, "evidence/artifact-manifest.yaml", manifest)
    assert declared_root_failures(_spec(implementation_roots=["src/"]), tmp_path) == [
        "unprovenanced_root:src/"
    ]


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
    _attest(tmp_path, generated=[f"contracts/{name}"])
    assert declared_root_failures(_spec(semantic_roots=["contracts/"]), tmp_path) == []


def test_undeclared_root_groups_are_not_judged(tmp_path: Path) -> None:
    spec = _spec(fixture_roots=["fixtures/"], generated_roots=[".l9/"])
    assert declared_root_failures(spec, tmp_path) == []


def test_the_compiler_self_host_is_unprovenanced_product_owned_residual(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The compiler passed the existence check. Without an admitted classification record (CTO
    ruling c2) its hand-written roots are residual, so each one is named unprovenanced."""
    monkeypatch.setitem(pas.ADMISSION, "status", pas.PENDING)
    root = Path(__file__).resolve().parents[1]
    spec = yaml.safe_load((root / "repository-spec.yaml").read_text("utf-8"))
    assert _declared_roots_exist(spec, root) is True
    assert declared_root_failures(spec, root) == [
        "unprovenanced_root:contracts/",
        "unprovenanced_root:src/",
        "unprovenanced_root:tests/",
    ]


def test_the_compiler_self_host_is_product_authored_once_cnv17_is_admitted() -> None:
    """CNV-17 is admitted (Semantic Foundation v3.57.0, f2e8d0a5): a root whose files are all
    committed at HEAD with unchanged bytes is provenanced as product_authored_source. A root holding
    an untracked (ignored included) or modified file stays unprovenanced, so the expectation is the
    working tree's own state, read with git, never assumed clean."""
    root = Path(__file__).resolve().parents[1]
    spec = yaml.safe_load((root / "repository-spec.yaml").read_text("utf-8"))
    assert pas.admission_record()["status"] == pas.ADMITTED
    dirty_roots = []
    for rel in ("contracts/", "src/", "tests/"):
        status = subprocess.run(
            [
                "git",
                "status",
                "--porcelain",
                "-z",
                "--untracked-files=all",
                "--ignored=matching",
                "--",
                rel,
            ],
            cwd=root,
            check=True,
            capture_output=True,
            text=True,
        ).stdout
        fields = status.split("\0")
        paths = []
        while fields:
            entry = fields.pop(0)
            if not entry:
                continue
            paths.append(entry[3:])
            if entry[0] in "RC":
                fields.pop(0)  # -z puts a rename's source path in the next field

        # Only files still on disk are judged (a deleted tracked file is not, and the rest of its
        # root keeps its provenance). Ignored residue (an editable install's *.egg-info, say) is
        # untracked too, so it fails the class like any untracked file. Bytecode caches and
        # symlinks are not judged.
        def judged_files(path: str) -> list[Path]:
            # An ignored directory is listed once, with a trailing slash: its files are judged.
            target = root / path
            found = sorted(target.rglob("*")) if target.is_dir() else [target]
            return [
                f
                for f in found
                if "__pycache__" not in f.relative_to(root).parts
                and f.is_file()
                and not f.is_symlink()
            ]

        judged = [f for path in paths for f in judged_files(path)]
        if judged:
            dirty_roots.append(f"unprovenanced_root:{rel}")
    assert declared_root_failures(spec, root) == dirty_roots

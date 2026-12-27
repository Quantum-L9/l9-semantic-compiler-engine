"""tools/runner_workdir.py: the independent runner's work directory, assembled by one command (M3).

The layout is the runner's, not ours: l9-conformance@af00129c ``l9_conformance/runner.py:809-820``
fixes ``<work>/closure/closure.json`` (the compiler's ``<out>/conformance/``) and ``<work>/product``
(the product checkout holding the driver harness), and ``l9_conformance/closure.py:210-252`` resolves
every closure path relative to ``closure.json``'s directory, contained in it. Nothing here imports
l9-conformance or product code.
"""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parents[1]
_SPEC = importlib.util.spec_from_file_location(
    "runner_workdir", _ROOT / "tools" / "runner_workdir.py"
)
tool = importlib.util.module_from_spec(_SPEC)  # type: ignore[arg-type]
_SPEC.loader.exec_module(tool)  # type: ignore[union-attr]

_HARNESS = "src/demo_harness"


def _closure_document(**overrides: object) -> dict[str, object]:
    document: dict[str, object] = {
        "schema": "l9.conformance-closure/v1",
        "ir": "conformance-ir.json",
        "fixture_ir": "fixture-ir.json",
        "suite_dir": "suite",
        "artifact_dir": "node",
        "artifact_manifest": "node/evidence/artifact-manifest.yaml",
        "driver_factory": {
            "driver": "demo_harness.driver:create_driver",
            "module_path": "src/demo_harness/driver.py",
            "harness_root": _HARNESS,
            "import_root": "src",
        },
    }
    document.update(overrides)
    return document


def _birth_closure_out(tmp_path: Path, **overrides: object) -> Path:
    out = tmp_path / "bc-out"
    conformance = out / "conformance"
    (conformance / "suite").mkdir(parents=True)
    (conformance / "node" / "evidence").mkdir(parents=True)
    (out / "birth-requirements.json").write_text("{}\n")
    (conformance / "conformance-ir.json").write_text("{}\n")
    (conformance / "fixture-ir.json").write_text("{}\n")
    (conformance / "suite" / "test_cases.py").write_text("# suite\n")
    (conformance / "node" / "evidence" / "artifact-manifest.yaml").write_text("x: 1\n")
    (conformance / "closure.json").write_text(
        json.dumps(_closure_document(**overrides), sort_keys=True, indent=1) + "\n"
    )
    return out


def _product(tmp_path: Path) -> Path:
    product = tmp_path / "copy" / "demo"
    (product / _HARNESS).mkdir(parents=True)
    (product / _HARNESS / "driver.py").write_text(
        "def create_driver():\n    return None\n"
    )
    (product / "product-topology.yaml").write_text("product: demo\n")
    return product


def _tree(root: Path) -> dict[str, bytes]:
    return {
        p.relative_to(root).as_posix(): p.read_bytes()
        for p in sorted(root.rglob("*"))
        if p.is_file()
    }


def test_the_work_dir_holds_the_closure_and_the_product_where_the_runner_reads_them(
    tmp_path,
):
    out = _birth_closure_out(tmp_path)
    product = _product(tmp_path)
    work = tmp_path / "run"
    assert tool.main([str(out), str(product), str(work)]) == 0
    assert sorted(p.name for p in work.iterdir()) == ["closure", "product"]
    assert _tree(work / "closure") == _tree(out / "conformance")
    assert _tree(work / "product") == _tree(product)
    # the runner's fixed names (runner.py WORK_CLOSURE_FILE / WORK_PRODUCT_DIR)
    assert (work / tool.WORK_CLOSURE_FILE).is_file()
    assert (work / tool.WORK_PRODUCT_DIR / _HARNESS).is_dir()
    # birth-requirements.json is the compiler's, not the runner's
    assert not (work / "closure" / "birth-requirements.json").exists()


def test_the_work_dir_holds_copies_not_links(tmp_path):
    work = tmp_path / "run"
    assert (
        tool.main(
            [str(_birth_closure_out(tmp_path)), str(_product(tmp_path)), str(work)]
        )
        == 0
    )
    assert not any(p.is_symlink() for p in work.rglob("*"))


def test_an_existing_work_dir_is_refused_and_left_untouched(tmp_path, capsys):
    work = tmp_path / "run"
    work.mkdir()
    (work / "keep.txt").write_text("mine\n")
    code = tool.main(
        [str(_birth_closure_out(tmp_path)), str(_product(tmp_path)), str(work)]
    )
    assert code == 2
    assert "already exists" in capsys.readouterr().err
    assert _tree(work) == {"keep.txt": b"mine\n"}


def test_a_birth_closure_without_a_closure_is_refused(tmp_path, capsys):
    out = _birth_closure_out(tmp_path)
    (out / "conformance" / "closure.json").unlink()
    work = tmp_path / "run"
    assert tool.main([str(out), str(_product(tmp_path)), str(work)]) == 2
    assert "closure.json" in capsys.readouterr().err
    assert not work.exists()


@pytest.mark.parametrize(
    ("overrides", "needle"),
    [
        ({"schema": "l9.conformance-closure/v0"}, "schema"),
        ({"artifact_manifest": "node/evidence/missing.yaml"}, "artifact_manifest"),
        ({"suite_dir": "../suite"}, "suite_dir"),
        ({"fixture_ir": "/abs/fixture-ir.json"}, "fixture_ir"),
    ],
    ids=["schema", "missing-path", "escaping-path", "absolute-path"],
)
def test_a_closure_the_runner_would_refuse_is_refused_before_anything_is_written(
    tmp_path, capsys, overrides, needle
):
    out = _birth_closure_out(tmp_path, **overrides)
    work = tmp_path / "run"
    assert tool.main([str(out), str(_product(tmp_path)), str(work)]) == 2
    assert needle in capsys.readouterr().err
    assert not work.exists()


def test_a_product_without_the_declared_harness_root_is_refused(tmp_path, capsys):
    product = _product(tmp_path)
    (product / _HARNESS / "driver.py").unlink()
    (product / _HARNESS).rmdir()
    work = tmp_path / "run"
    assert tool.main([str(_birth_closure_out(tmp_path)), str(product), str(work)]) == 2
    assert "harness_root" in capsys.readouterr().err
    assert not work.exists()


@pytest.mark.parametrize("inside", ["product", "closure"])
def test_a_work_dir_inside_a_source_tree_is_refused_before_anything_is_written(
    tmp_path, capsys, inside
):
    # Codex P2 on #104: a WORK inside PRODUCT_ROOT (or the closure directory) passed the checks,
    # then copytree copied its own destination into itself until RecursionError.
    out = _birth_closure_out(tmp_path)
    product = _product(tmp_path)
    source = product if inside == "product" else out / "conformance"
    work = source / "run"
    assert tool.main([str(out), str(product), str(work)]) == 2
    assert "inside" in capsys.readouterr().err
    assert not work.exists()


@pytest.mark.parametrize(
    ("raw", "needle"),
    [
        (b"{not json\n", "unparseable JSON"),
        (b"\xff\xfe{}", "unparseable JSON"),
        (b'{"schema": NaN}', "non-finite"),
    ],
    ids=["invalid-json", "invalid-utf8", "non-finite"],
)
def test_an_unparseable_closure_is_a_typed_refusal(tmp_path, capsys, raw, needle):
    # F104-1 class: every parse of an input refuses with a typed error, never a traceback.
    out = _birth_closure_out(tmp_path)
    (out / "conformance" / "closure.json").write_bytes(raw)
    work = tmp_path / "run"
    assert tool.main([str(out), str(_product(tmp_path)), str(work)]) == 2
    assert needle in capsys.readouterr().err
    assert not work.exists()


def _dependency_closure_out(tmp_path: Path, **subject: object) -> Path:
    out = tmp_path / "dep-out"
    conformance = out / "conformance"
    (conformance / "suite").mkdir(parents=True)
    (conformance / "subject").mkdir()
    for name in ("conformance-ir.json", "fixture-ir.json", "subject-manifest.yaml"):
        (conformance / name).write_text("{}\n")
    document = {
        "schema": "l9.conformance-closure/v2",
        "ir": "conformance-ir.json",
        "fixture_ir": "fixture-ir.json",
        "suite_dir": "suite",
        "subject": {
            "kind": "dependency",
            "dir": "subject",
            "manifest": "subject-manifest.yaml",
            **subject,
        },
    }
    (conformance / "closure.json").write_text(json.dumps(document))
    return out


def test_a_dependency_closure_needs_no_node_artifact_and_no_harness(
    tmp_path: Path,
) -> None:
    product = tmp_path / "product"
    product.mkdir()
    work = tool.assemble(_dependency_closure_out(tmp_path), product, tmp_path / "work")
    assert (work / "closure/closure.json").is_file()
    assert (work / "closure/subject-manifest.yaml").is_file()


@pytest.mark.parametrize("field", ["dir", "manifest"])
def test_a_dependency_subject_path_outside_the_closure_is_refused(
    tmp_path: Path, field: str
) -> None:
    product = tmp_path / "product"
    product.mkdir()
    out = _dependency_closure_out(tmp_path, **{field: "../elsewhere"})
    with pytest.raises(tool.Refused, match=f"closure.subject.{field}"):
        tool.assemble(out, product, tmp_path / "work")
    assert not (tmp_path / "work").exists()


@pytest.mark.parametrize(
    ("bound", "refusal"),
    [
        (
            {"package": {"dir": "package"}, "consumed_packages": [{"dir": "suite"}]},
            None,
        ),
        ({"package": {"dir": "package"}}, "closure.consumed_packages is missing"),
        ({"consumed_packages": []}, "closure.package is missing"),
        (
            {"package": {"dir": "package"}, "consumed_packages": [{"dir": "gone"}]},
            r"closure.consumed_packages\[0\].dir",
        ),
    ],
)
def test_a_v3_closure_holds_every_package_it_names(
    tmp_path: Path, bound: dict, refusal: str | None
) -> None:
    product = tmp_path / "product"
    product.mkdir()
    out = _dependency_closure_out(tmp_path)
    (out / "conformance/package").mkdir()
    path = out / "conformance/closure.json"
    document = {**json.loads(path.read_text()), "schema": tool.CLOSURE_SCHEMA_V3}
    path.write_text(json.dumps({**document, **bound}))
    if refusal is None:
        assert tool.assemble(out, product, tmp_path / "work").is_dir()
        return
    with pytest.raises(tool.Refused, match=refusal):
        tool.assemble(out, product, tmp_path / "work")

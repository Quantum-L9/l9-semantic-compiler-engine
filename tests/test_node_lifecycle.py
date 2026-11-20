"""The declared lifecycle object, and the two CLI boundaries the review found unenforced.

A node that must initialize something before it serves declares one object as its lifecycle hook.
The compiler knows only that the object satisfies the SDK protocol: it constructs it, hands it to
``create_app``, and records it in the runtime contract. Everything about *what* startup does stays
in the product.
"""

from __future__ import annotations

import copy
from pathlib import Path

import pytest
import yaml
from test_birth_ready import STATE_RUNTIME, _compile, _declared, _strict_cli

from l9_semantic_compiler.engine.errors import UnresolvedReference

LIFECYCLE_OBJECT = {
    "id": "store_lifecycle",
    # Any declared callable proves the wiring; the specimen predates State's real hook.
    "call": "src/l9_state/catalog.py::ConfiguredContractCatalog",
}


def _runtime(*, lifecycle=None, extra_object=None) -> dict:
    runtime = copy.deepcopy(STATE_RUNTIME)
    if extra_object:
        runtime["objects"].append(extra_object)
    if lifecycle is not None:
        runtime["lifecycle"] = lifecycle
    return runtime


def _artifact(node, suffix: str):
    for artifact in node.plan.artifacts:
        if artifact.relative_path.endswith(suffix):
            return artifact
    raise AssertionError(f"no {suffix} was generated")


def _source(node) -> str:
    return _artifact(node, "asgi.py").content.decode()


def test_a_declared_lifecycle_object_is_constructed_and_passed_to_the_app(tmp_path):
    args = _declared(
        tmp_path,
        runtime=_runtime(
            lifecycle={"ref": "store_lifecycle"}, extra_object=LIFECYCLE_OBJECT
        ),
    )
    node = _compile(args)
    source = _source(node)
    assert "obj_store_lifecycle = _Construct_store_lifecycle()" in source
    assert "lifecycle_hook=obj_store_lifecycle" in source
    contract = yaml.safe_load(_artifact(node, ".l9/node-runtime.json").content)
    assert contract["lifecycle"]["object"] == "store_lifecycle"
    assert "never becomes ready" in contract["lifecycle"]["on_failure"]


def test_no_lifecycle_declaration_leaves_the_entrypoint_unchanged(tmp_path):
    args = _declared(tmp_path, runtime=_runtime())
    node = _compile(args)
    assert "lifecycle_hook" not in _source(node)


def test_a_lifecycle_naming_an_undeclared_object_is_refused(tmp_path):
    args = _declared(tmp_path, runtime=_runtime(lifecycle={"ref": "absent"}))
    with pytest.raises(UnresolvedReference) as refused:
        _compile(args)
    assert "does not declare" in str(refused.value)


def test_a_lifecycle_with_extra_fields_is_refused(tmp_path):
    args = _declared(
        tmp_path,
        runtime=_runtime(
            lifecycle={"ref": "store_lifecycle", "startup": "ensure_indexes"},
            extra_object=LIFECYCLE_OBJECT,
        ),
    )
    with pytest.raises(UnresolvedReference) as refused:
        _compile(args)
    assert "exactly" in str(refused.value)


def test_an_explicit_input_outside_the_source_root_is_refused(tmp_path):
    """`--source-root` bounds every input, not just the defaults."""
    args = _declared(tmp_path, runtime=STATE_RUNTIME, driver=True)
    outside = tmp_path / "outside.yaml"
    outside.write_text("product: {}\n")
    exit_code = _strict_cli(
        Path(args["repository_path"]).parent,
        tmp_path / "out",
        extra=("--topology", str(outside)),
    )
    assert exit_code == 2


def test_an_explicit_input_inside_the_source_root_is_rebased(tmp_path):
    args = _declared(tmp_path, runtime=STATE_RUNTIME, driver=True)
    source_root = Path(args["repository_path"]).parent
    exit_code = _strict_cli(
        source_root, tmp_path / "out", extra=("--topology", "product-topology.yaml")
    )
    assert exit_code == 0, "a relative input inside the root must resolve, not refuse"


def test_the_command_reports_how_the_target_binding_was_chosen(tmp_path):
    args = _declared(tmp_path, runtime=STATE_RUNTIME, driver=True)
    source_root = Path(args["repository_path"]).parent
    report = _strict_report(source_root, tmp_path / "out")
    selection = report["target_binding_selection"]
    assert selection["selection"] == "unique_applicable_catalog_entry"
    assert selection["binding"] == report["target_binding"]
    assert selection["candidates"] == [report["target_binding"]]
    assert selection["catalog_revision"]


def _strict_report(source_root: Path, out: Path) -> dict:
    import contextlib
    import io

    from l9_semantic_compiler.cli import main

    buffer = io.StringIO()
    with contextlib.redirect_stdout(buffer):
        exit_code = main(
            [
                "node-build",
                "--source-root",
                str(source_root),
                "--output-dir",
                str(out),
                "--birth-ready",
                "--source-revision",
                "a" * 40,
            ]
        )
    assert exit_code == 0
    return yaml.safe_load(buffer.getvalue())

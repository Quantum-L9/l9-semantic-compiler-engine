"""SCE-02 (CONSTELLATION-ADVANCE): the unsupported-schema/authority negative controls not yet pinned.

The five SCE-02 controls are mapped to their tests in
docs/campaigns/CONSTELLATION-ADVANCE/SCE.md. Four were already pinned by the modules that
introduced the capabilities (#171, #175, #167). This module adds the control-5 refusals that no
test reached:

* a v2 fixture IR with no ``l9.fixture-ir/v2`` schema bound is the typed refusal
  ``fixture_ir_schema_unbound`` and never falls back to the v1 schema
  (``product/rehearsal.py`` ``rehearse``);
* vendored schema bytes that no longer match their binding pin are an ``UnsatisfiedPrecondition``,
  never a silent load (``product/birth_closure.py`` ``bound_schemas`` / ``bound_fixture_ir_v2`` /
  ``bound_harness_surface_v2``).

Each test fails if its refusal is removed or weakened to a fallback. No authority bytes are altered:
tampering happens on a temporary copy of the package resources.
"""

from __future__ import annotations

import shutil
from importlib import resources
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml
from test_fixture_ir_v2 import _declare_fixture_v2
from test_harness_data_files import REVISION, _prepared

from l9_semantic_compiler.cli import main
from l9_semantic_compiler.engine.errors import UnsatisfiedPrecondition
from l9_semantic_compiler.product import birth_closure
from l9_semantic_compiler.product.birth_closure import (
    FIXTURE_IR_V2_KEY,
    HARNESS_SURFACE_V2_KEY,
    bound_fixture_ir_v2,
    bound_harness_surface_v2,
    bound_schemas,
)

_CONFORMANCE = ("resources", "conformance")


def _tampered_resources(tmp_path: Path, schema_file: str) -> SimpleNamespace:
    """A copy of the package's conformance resources with one schema file's bytes changed."""
    source = resources.files("l9_semantic_compiler").joinpath(*_CONFORMANCE)
    copy = tmp_path.joinpath(*_CONFORMANCE)
    shutil.copytree(Path(str(source)), copy)
    target = copy / schema_file
    target.write_bytes(target.read_bytes() + b"\n# tampered\n")
    return SimpleNamespace(files=lambda _package: tmp_path)


def test_the_shipped_schema_bytes_match_every_pin():
    # Positive control: the untouched package verifies, so the refusals below are caused by the
    # tampering alone.
    binding, schemas = bound_schemas()
    assert set(schemas) == set(binding["schemas"])
    assert bound_fixture_ir_v2()[0]["binding_ref"] == "l9.binding/conformance-closure@2"
    assert bound_harness_surface_v2()[1]


@pytest.mark.parametrize(
    "schema_file",
    [
        "fixture_ir.schema.yaml",
        "conformance_ir.schema.yaml",
        "harness_surface.schema.yaml",
    ],
)
def test_tampered_v1_schema_bytes_are_refused(tmp_path, monkeypatch, schema_file):
    monkeypatch.setattr(
        birth_closure, "resources", _tampered_resources(tmp_path, schema_file)
    )
    with pytest.raises(UnsatisfiedPrecondition) as refused:
        bound_schemas()
    assert (
        refused.value.diagnostics["observed"] != refused.value.diagnostics["expected"]
    )


def test_tampered_fixture_ir_v2_schema_bytes_are_refused(tmp_path, monkeypatch):
    monkeypatch.setattr(
        birth_closure,
        "resources",
        _tampered_resources(tmp_path, "fixture_ir_v2.schema.yaml"),
    )
    with pytest.raises(UnsatisfiedPrecondition) as refused:
        bound_fixture_ir_v2()
    assert refused.value.diagnostics["schema"] == FIXTURE_IR_V2_KEY


def test_tampered_harness_surface_v2_schema_bytes_are_refused(tmp_path, monkeypatch):
    monkeypatch.setattr(
        birth_closure,
        "resources",
        _tampered_resources(tmp_path, "harness_surface_v2.schema.yaml"),
    )
    with pytest.raises(UnsatisfiedPrecondition) as refused:
        bound_harness_surface_v2()
    assert refused.value.diagnostics["schema"] == HARNESS_SURFACE_V2_KEY


def test_a_v2_fixture_ir_with_no_v2_schema_bound_is_refused_not_downgraded(
    tmp_path, monkeypatch, capsys
):
    root = _prepared(tmp_path / "v2")
    _declare_fixture_v2(root)
    unbound = birth_closure.rehearsal_schemas

    def without_v2(schemas):
        bound = dict(unbound(schemas))
        del bound[FIXTURE_IR_V2_KEY]
        return bound

    monkeypatch.setattr(birth_closure, "rehearsal_schemas", without_v2)
    out = tmp_path / "out"
    code = main(
        [
            "birth-closure",
            "--output-dir",
            str(out),
            "--source-root",
            str(root),
            "--source-revision",
            REVISION,
        ]
    )
    assert code != 0
    refused = yaml.safe_load(capsys.readouterr().out)
    assert refused["status"] == "refused"
    assert refused["typed_failure"].endswith("/UNSATISFIED_PRECONDITION")
    codes = {r["code"] for r in refused["diagnostics"]["refusals"]}
    assert codes == {"fixture_ir_schema_unbound"}
    # No v2 fixture IR was validated against, or emitted under, the v1 schema.
    assert not (out / "conformance/fixture-ir.json").exists()

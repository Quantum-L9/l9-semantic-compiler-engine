"""Compilation Stages 8 (fixtures) and 12 (conformance) in canonical position.

The schema files written here are test-only pin mechanics, not fixture-IR or conformance-IR
schemas: the candidate F1 schemas are bound only once their bytes are relayed and admitted.
"""

from __future__ import annotations

from pathlib import Path

import yaml
from test_acceptance_l9_state import _specimen_args

from l9_semantic_compiler.engine.canonical import digest_bytes
from l9_semantic_compiler.passes.conformance import (
    CONFORMANCE_IR_VALID,
    FIXTURE_IR_VALID,
    LOCK_BLOCK,
    NONE_DECLARED,
    REFUSED,
    SCHEMA_UNBOUND,
    STAGE_12_NOT_COMPILED,
)
from l9_semantic_compiler.product.compiler import compile_product


def _pin_test_lock(args, *, tamper=False):
    lock_path = Path(args["authority_lock_path"])
    lock = yaml.safe_load(lock_path.read_text())
    block = {}
    for name in ("fixture_ir_schema", "conformance_ir_schema"):
        schema = lock_path.parent / "test-only" / f"{name}.placeholder.yaml"
        schema.parent.mkdir(exist_ok=True)
        schema.write_bytes(f"placeholder: {name}\n".encode())
        block[name] = {
            "path": schema.relative_to(lock_path.parent).as_posix(),
            "digest": digest_bytes(b"other" if tamper else schema.read_bytes()),
        }
    lock[LOCK_BLOCK] = block
    lock_path.write_text(yaml.safe_dump(lock, sort_keys=False))


def _stages(build):
    return build.product_manifest["conformance"]["compilation"]


def test_production_lock_records_schema_unbound_without_gate_effect():
    build = compile_product()
    stages = _stages(build)
    assert stages["fixtures"]["status"] == SCHEMA_UNBOUND
    assert stages["conformance"]["status"] == STAGE_12_NOT_COMPILED
    assert stages["fixtures"]["fixture_ir_digest"] is None
    assert stages["conformance"]["cases"] == {"required": 0, "unresolved": 0}
    gate = build.product_manifest["resolved_manifest_gate"]
    assert FIXTURE_IR_VALID not in gate and CONFORMANCE_IR_VALID not in gate


def test_state_specimen_stays_resolved_with_schema_unbound(tmp_path):
    build = compile_product(**_specimen_args(tmp_path))
    assert build.resolved is True, build.unresolved
    assert _stages(build)["fixtures"]["status"] == SCHEMA_UNBOUND


def test_pinned_schemas_without_fixture_cases_record_none_declared(tmp_path):
    args = _specimen_args(tmp_path)
    _pin_test_lock(args)
    build = compile_product(**args)
    assert build.resolved is True, build.unresolved
    assert _stages(build)["fixtures"]["status"] == NONE_DECLARED
    assert _stages(build)["conformance"]["status"] == STAGE_12_NOT_COMPILED


def test_declared_fixtures_that_cannot_be_lowered_are_refused_and_gate_fails(tmp_path):
    args = _specimen_args(tmp_path)
    _pin_test_lock(args)
    fixtures = Path(args["repository_path"]).parent / "fixtures"
    fixtures.mkdir()
    (fixtures / "case.yaml").write_text("case: one\n")
    build = compile_product(**args)
    stages = _stages(build)
    assert stages["fixtures"]["status"] == REFUSED
    assert stages["fixtures"]["refusals"] == [
        "fixture_lowering_unavailable_until_fixture_ir_schema_bytes_are_bound"
    ]
    assert build.resolved is False
    assert f"resolved_manifest_gate:{FIXTURE_IR_VALID}" in build.unresolved
    assert f"resolved_manifest_gate:{CONFORMANCE_IR_VALID}" in build.unresolved


def test_schema_pin_digest_mismatch_is_refused(tmp_path):
    args = _specimen_args(tmp_path)
    _pin_test_lock(args, tamper=True)
    stages = _stages(compile_product(**args))
    assert stages["fixtures"]["status"] == REFUSED
    assert stages["fixtures"]["refusals"] == [
        "fixture_ir_schema:digest_mismatch",
        "conformance_ir_schema:digest_mismatch",
    ]

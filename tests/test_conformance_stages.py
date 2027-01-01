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
from l9_semantic_compiler.passes.implementation import (
    manifest_gate_failures,
    post_build_gate_failures,
)
from l9_semantic_compiler.product.compiler import (
    compile_implementation,
    compile_product,
)

REALIZATION_GAP = "resolved_manifest_gate:repository_structure_realized"  # W2-3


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
    assert "compilation" not in build.product_manifest["conformance"]
    return build.conformance_stages


def test_production_lock_records_schema_unbound_without_gate_effect():
    build = compile_product()
    stages = _stages(build)
    assert stages["fixtures"]["status"] == SCHEMA_UNBOUND
    assert stages["conformance"]["status"] == STAGE_12_NOT_COMPILED
    # A null is no digest: a stage that compiled nothing has no key for one.
    assert "fixture_ir_digest" not in stages["fixtures"]
    assert "conformance_ir_digest" not in stages["conformance"]
    assert stages["conformance"]["cases"] == {"required": 0, "unresolved": 0}
    gate = build.product_manifest["resolved_manifest_gate"]
    assert FIXTURE_IR_VALID not in gate and CONFORMANCE_IR_VALID not in gate


def test_state_specimen_stays_resolved_with_schema_unbound(tmp_path):
    build = compile_product(**_specimen_args(tmp_path))
    # W2-3: the specimen's declared roots are unrealized; that named gap is its only one.
    assert build.unresolved == (REALIZATION_GAP,), build.unresolved
    assert _stages(build)["fixtures"]["status"] == SCHEMA_UNBOUND


def test_pinned_schemas_without_fixture_cases_record_none_declared(tmp_path):
    args = _specimen_args(tmp_path)
    _pin_test_lock(args)
    build = compile_product(**args)
    assert build.unresolved == (REALIZATION_GAP,), build.unresolved  # W2-3
    assert _stages(build)["fixtures"]["status"] == NONE_DECLARED
    assert _stages(build)["conformance"]["status"] == STAGE_12_NOT_COMPILED


def test_declared_fixtures_that_cannot_be_lowered_are_refused_and_gate_fails(tmp_path):
    """Stage 8/12 is refused and its gates fail; acceptance is refused, the build is not (F1-1).

    The refusal sits at the acceptance boundary: ``resolved`` stays false, and final conformance
    and admission are refused naming both gates. ``implementation-build`` proceeds, because the
    fixture-IR and conformance-IR are phase-3 apparatus, not a precondition of the build.
    """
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
    manifest = build.product_manifest
    both = sorted([CONFORMANCE_IR_VALID, FIXTURE_IR_VALID])
    # W2-3: the specimen's declared roots are also unrealized, a third post-build gate by name.
    named = sorted([*both, REALIZATION_GAP.removeprefix("resolved_manifest_gate:")])
    assert (
        post_build_gate_failures(manifest, build.resolved, "final_conformance") == named
    )
    assert post_build_gate_failures(manifest, build.resolved, "product_admission") == [
        *named,
        "manifest_not_resolved",
    ]
    # The build boundary: neither gate refuses implementation-build.
    assert manifest_gate_failures(manifest, build.resolved) == []
    compile_implementation(
        build,
        authority_lock_path=args["authority_lock_path"],
        repository_path=args["repository_path"],
        target_binding="l9.binding/python-gate-node@1",
    )


def test_schema_pin_digest_mismatch_is_refused(tmp_path):
    args = _specimen_args(tmp_path)
    _pin_test_lock(args, tamper=True)
    stages = _stages(compile_product(**args))
    assert stages["fixtures"]["status"] == REFUSED
    assert stages["fixtures"]["refusals"] == [
        "fixture_ir_schema:digest_mismatch",
        "conformance_ir_schema:digest_mismatch",
    ]

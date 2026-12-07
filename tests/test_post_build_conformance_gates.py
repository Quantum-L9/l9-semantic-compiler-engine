"""PHASE-F1-1: the Stage 8/12 gates block acceptance, not the build.

PHASE-AUDIT finding F1-1 (``docs/campaigns/scu-2026-12/PHASE-AUDIT-lifecycle-boundary.md``): when
the lock pins the fixture-IR and conformance-IR schemas and the product declares fixture cases,
Stage 8/12 is ``refused`` and sets ``fixture_ir_valid`` and ``conformance_ir_valid`` false. Those
two gates judge the conformance apparatus, which is phase 3. They no longer refuse
``implementation-build`` or ``node-build``. They still keep ``resolved`` false and refuse
``final_conformance`` and ``product_admission`` by name. Every other gate refuses the build exactly
as before.
"""

from __future__ import annotations

import pytest
from test_birth_ready import STATE_RUNTIME, _declared
from test_build_stage_gate import LATER, _implementation, _product, _record
from test_conformance_stages import _pin_test_lock

from l9_semantic_compiler.engine.errors import InvalidSpec
from l9_semantic_compiler.passes.conformance import (
    CONFORMANCE_IR_VALID,
    FIXTURE_IR_VALID,
    POST_BUILD_GATES,
    REFUSED,
    REPOSITORY_STRUCTURE_REALIZED,
)
from l9_semantic_compiler.passes.implementation import (
    POST_BUILD_STAGES,
    UNKNOWNS_GATE,
    manifest_gate_failures,
    post_build_gate_failures,
)
from l9_semantic_compiler.passes.packaging import INCLUDE_VERIFIED_BOUND_SOURCE
from l9_semantic_compiler.product.compiler import compile_node

BOTH = [CONFORMANCE_IR_VALID, FIXTURE_IR_VALID]
ENTRIES = [f"resolved_manifest_gate:{g}" for g in BOTH]
PASSING = {
    "product_kind_resolved": True,
    "repository_structure_realized": True,
    UNKNOWNS_GATE: True,
}


def _failing(**extra):
    """A hand-built manifest shaped as compile_product emits it with Stage 8/12 refused."""
    gate = dict(PASSING, **{g: False for g in BOTH}, **extra)
    failed = sorted(k for k, v in gate.items() if v is not True)
    return {
        "resolved_manifest_gate": gate,
        "unresolved": [f"resolved_manifest_gate:{k}" for k in failed],
    }


def test_the_post_build_gates_are_exactly_the_stage_8_and_12_gates():
    # W2-3 (CTO ruling): repository_structure_realized is post-realization evidence too.
    assert POST_BUILD_GATES == {
        FIXTURE_IR_VALID,
        CONFORMANCE_IR_VALID,
        REPOSITORY_STRUCTURE_REALIZED,
    }
    assert POST_BUILD_STAGES == {"final_conformance", "product_admission"}


def test_failing_stage_8_and_12_gates_alone_do_not_refuse_the_build():
    assert manifest_gate_failures(_failing(), resolved=False) == []


def test_failing_stage_8_and_12_gates_refuse_final_conformance_and_admission_by_name():
    manifest = _failing()
    assert post_build_gate_failures(manifest, False, "final_conformance") == BOTH
    assert post_build_gate_failures(manifest, False, "product_admission") == [
        *BOTH,
        "manifest_not_resolved",
    ]


def test_any_other_failing_gate_still_refuses_the_build_as_before():
    # W2-3: repository_structure_realized is now a post-build gate; another gate stands in.
    manifest = _failing(capability_closure_resolved=False)
    assert manifest_gate_failures(manifest, resolved=False) == [
        "product_build_unresolved",
        "capability_closure_resolved",
        "manifest_unresolved_not_empty",
    ]


def test_an_unexplained_unresolved_entry_still_refuses_the_build():
    manifest = _failing()
    manifest["unresolved"].append("authority-lock: authority.effective_revision")
    assert manifest_gate_failures(manifest, resolved=False) == [
        "product_build_unresolved",
        "manifest_unresolved_not_empty",
    ]


def test_a_resolved_claim_beside_a_failing_stage_gate_is_a_contradiction():
    manifest = _failing()
    manifest["unresolved"] = []
    assert manifest_gate_failures(manifest, resolved=True) == [
        "product_build_resolved_contradiction"
    ]


def test_staged_unknown_records_and_failing_stage_gates_build_but_never_admit():
    manifest = _failing(**{UNKNOWNS_GATE: False})
    record = _record(LATER)
    manifest["unresolved"].append(record["entry"])
    manifest["unresolved_unknowns"] = [record]
    assert manifest_gate_failures(manifest, resolved=False) == []
    assert post_build_gate_failures(manifest, False, "product_admission") == [
        *BOTH,
        UNKNOWNS_GATE,
        "manifest_not_resolved",
    ]


def test_a_stage_outside_the_post_build_stages_is_refused():
    with pytest.raises(InvalidSpec):
        post_build_gate_failures(_failing(), False, "node_build")


def test_a_missing_gate_refuses_every_post_build_stage():
    for stage in sorted(POST_BUILD_STAGES):
        assert post_build_gate_failures({}, False, stage) == [
            "resolved_manifest_gate_missing"
        ]


def test_node_build_proceeds_while_acceptance_stays_refused(tmp_path):
    """Through the real compiler: the State specimen declares fixture cases; pin the schemas."""
    args = _declared(tmp_path, runtime=STATE_RUNTIME)
    _pin_test_lock(args)
    product = _product(args)
    manifest = product.product_manifest
    assert manifest["conformance"]["compilation"]["fixtures"]["status"] == REFUSED
    assert product.resolved is False
    assert set(ENTRIES) <= set(product.unresolved)
    assert manifest_gate_failures(manifest, product.resolved) == []
    implementation = _implementation(args, product)
    assert implementation.realizable, implementation.blockers
    node = compile_node(
        product,
        implementation,
        authority_lock_path=args["authority_lock_path"],
        repository_path=args["repository_path"],
        packaging_mode=INCLUDE_VERIFIED_BOUND_SOURCE,
        topology_path=args["topology_path"],
        workflow_path=args["workflow_path"],
    )
    assert node.manifest["realized"] is False
    # W2-3: this fixture's declared roots are unrealized, a third post-build failure by name.
    unrealized = sorted([*BOTH, REPOSITORY_STRUCTURE_REALIZED])
    assert (
        post_build_gate_failures(manifest, product.resolved, "final_conformance")
        == unrealized
    )
    assert post_build_gate_failures(
        manifest, product.resolved, "product_admission"
    ) == [*unrealized, "manifest_not_resolved"]

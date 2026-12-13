"""C2 base (merge-early, candidate-independent): fixture-IR schema dispatch with only v1 bound.

The lowering takes the fixture IR's ``schema`` from the product fixture document's declared
``schema`` (absent means v1) instead of a literal, and refuses any schema this compiler does not
bind. With only ``l9.fixture-ir/v1`` bound, every v1 input lowers byte-identically to before, and a
successor such as the Quantum-L9/.github#346 candidate ``l9.fixture-ir/v2`` is refused until its
binding is pinned (lane C2, held for admission).
"""

from __future__ import annotations

import copy

import pytest
from test_fixture_lowering import CLOSURE, SURFACE, _document, _lower, _repo

from l9_semantic_compiler.engine.canonical import digest
from l9_semantic_compiler.passes.fixture_ir import (
    FixtureEvidence,
    fixture_ir_violations,
)
from l9_semantic_compiler.passes.fixture_lowering import (
    FIXTURE_IR_SCHEMA_V1,
    FIXTURE_IR_SCHEMAS,
)
from l9_semantic_compiler.product.birth_closure import _schema_bindings, bound_schemas

# v1 lowering of the synthetic counter document (test_fixture_lowering): the semantic digest the
# unmodified compiler (main c45df60) produces, measured there for both a schema-less and an explicit
# v1 document. A v1 regression changes this value.
V1_GOLDEN_DIGEST = (
    "sha256:2d6bced7ef2e5187f7e8ced22653954de44c6d894f9a267a5d7dcc2e189a85ae"
)
NO_LAW = "fixture_ir_adds_no_law_and_is_never_semantic_authority"


def _v1_schema() -> dict:
    _, schemas = bound_schemas()
    return schemas["fixture_ir"]


def _evidence(ir: dict) -> FixtureEvidence:
    surface = ir["interface_surface"]
    return FixtureEvidence(
        closure_digest=CLOSURE,
        interface_surface={
            k: surface[k]
            for k in (
                "actions",
                "problem_contract_refs",
                "setup_ports",
                "forbidden_actions",
            )
        },
        law_closure={
            e["law_ref"]: {"law_kind": e["law_kind"], "source": e["source"]}
            for e in ir["law_index"]
        },
        harness_surface=SURFACE,
    )


def test_v1_is_bound_first_and_v2_only_with_its_binding():
    # C2: l9.fixture-ir/v2 joins the dispatch together with l9.binding/conformance-closure@2
    # (test_fixture_ir_v2 proves that binding); v1 stays the default.
    assert FIXTURE_IR_SCHEMAS == (FIXTURE_IR_SCHEMA_V1, "l9.fixture-ir/v2")
    assert FIXTURE_IR_SCHEMA_V1 == "l9.fixture-ir/v1"
    assert _v1_schema()["properties"]["schema"]["const"] == FIXTURE_IR_SCHEMA_V1


@pytest.mark.parametrize("declared", [{}, {"schema": FIXTURE_IR_SCHEMA_V1}])
def test_v1_lowering_is_unchanged(tmp_path, declared):
    repository, root = _repo(tmp_path)
    lowering = _lower(tmp_path, _document(tmp_path, **declared), repository, root)
    assert lowering.refusals == []
    ir = lowering.fixture_ir
    assert ir["schema"] == FIXTURE_IR_SCHEMA_V1
    assert digest(ir) == V1_GOLDEN_DIGEST
    assert fixture_ir_violations(ir, _v1_schema(), evidence=_evidence(ir)) == []


@pytest.mark.parametrize("declared", ["l9.fixture-ir/v3", "", None, 2])
def test_a_schema_this_compiler_does_not_bind_is_a_typed_refusal(tmp_path, declared):
    repository, root = _repo(tmp_path)
    lowering = _lower(tmp_path, _document(tmp_path, schema=declared), repository, root)
    assert lowering.fixture_ir is None
    assert [(r.code, r.field) for r in lowering.refusals] == [
        ("fixture_document_schema_unknown", "schema")
    ]


def test_a_v1_document_carrying_an_undeclared_context_member_is_refused(tmp_path):
    # v1's context member set is closed; an undeclared member adds meaning and is refused.
    repository, root = _repo(tmp_path)
    document = copy.deepcopy(_document(tmp_path))
    document["fixture_cases"][0]["when"]["context"] = {
        "tenant_ref": "tenant.a",
        "principal_ref": "agent.a",
        "idempotency_key": "op.1.transport-mismatch",
    }
    ir = _lower(tmp_path, document, repository, root).fixture_ir
    assert ir["schema"] == FIXTURE_IR_SCHEMA_V1
    violations = fixture_ir_violations(ir, _v1_schema(), evidence=_evidence(ir))
    assert {v["rule"] for v in violations} == {NO_LAW}
    assert any("when.context.idempotency_key" in v["detail"] for v in violations)


def test_the_v1_closure_binding_record_is_unchanged():
    binding, _ = bound_schemas()
    record = _schema_bindings(binding)
    assert record["binding_ref"] == "l9.binding/conformance-closure@1"
    assert record["authority_status"] == binding["authority_status"]
    assert set(record["schemas"]) == {"conformance_ir", "fixture_ir", "harness_surface"}
    assert record["schemas"]["fixture_ir"] == {
        "ref": FIXTURE_IR_SCHEMA_V1,
        "digest": binding["schemas"]["fixture_ir"]["digest"],
    }

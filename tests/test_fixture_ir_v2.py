"""SCE-FIXIR2 (lane C2): ``l9.fixture-ir/v2`` emission under ``l9.binding/conformance-closure@2``.

Semantic Foundation v3.57.0 (Quantum-L9/.github#369; option A, CNV-18; candidate #346/#356) proposes ``l9.schema/fixture-ir@2``: ``@1`` plus the
optional Gate invocation-context ``idempotency_key: string`` on the four context descriptors, with
``@1`` byte-identical. The candidate schema bytes are carried verbatim at
``resources/conformance/fixture_ir_v2.schema.yaml`` (candidate text, not admitted). The compiler:

* lowers a product fixture document declaring ``schema: l9.fixture-ir/v2`` to a v2 fixture IR and
  validates it against the bound v2 schema; nothing else in the derivation changes;
* lowers a v1 (or schema-less) document exactly as before: same bytes, same closure binding @1;
* refuses a declared schema that is neither.

The structural witnesses mirror the candidate's section 4 (P2, N1-N4), run through this engine's
own validator. The State witness P1 needs a State-authored literal and is not authored here.
"""

from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path

import pytest
import yaml
from test_fixture_ir import POSITIVE, _evidence_for
from test_fixture_ir import SCHEMA as SPECIMEN_V1_SCHEMA
from test_fixture_lowering import CLOSURE, SURFACE, _document, _lower, _repo
from test_harness_data_files import REVISION, _prepared

from l9_semantic_compiler.cli import main
from l9_semantic_compiler.engine.canonical import digest
from l9_semantic_compiler.passes.fixture_ir import (
    FixtureEvidence,
    fixture_ir_violations,
)
from l9_semantic_compiler.passes.fixture_lowering import (
    FIXTURE_IR_SCHEMA_V1,
    FIXTURE_IR_SCHEMA_V2,
    FIXTURE_IR_V2_KEY,
)
from l9_semantic_compiler.passes.pytest_suite import CASES_FILE as SUITE_CASES
from l9_semantic_compiler.passes.pytest_suite import render_pytest_suite
from l9_semantic_compiler.product.birth_closure import (
    _schema_bindings,
    bound_fixture_ir_v2,
    bound_schemas,
    rehearsal_schemas,
)
from l9_semantic_compiler.product.rehearsal import combine_fixture_sets

RESOURCES = (
    Path(__file__).resolve().parents[1]
    / "src/l9_semantic_compiler/resources/conformance"
)
# The release file's sha256 at the v3.57.0 admission commit f2e8d0a (unchanged since #369 head d8ad145, #346/#356/#367; equal to HASHES.sha256).
CANDIDATE_SHA256 = "e513d69947877ac90c1d533f080ec80ecf87ec6ddf901ffd7e4d733ef5e3550f"
KEY = "idempotency_key"
NO_LAW = "fixture_ir_adds_no_law_and_is_never_semantic_authority"
CONTEXT_RULE = (
    "invocation_context_appears_only_on_gate_action_steps_and_interface_action_observations_"
    "and_its_values_are_fixture_literals_and_budget_ms_is_a_non_negative_integer"
)
# v1 lowering of the synthetic counter document (test_fixture_lowering): the semantic digest the
# unmodified compiler (main c45df60) produces, measured there for both a schema-less and an explicit
# v1 document. A v1 regression changes this value.
V1_GOLDEN_DIGEST = (
    "sha256:2d6bced7ef2e5187f7e8ced22653954de44c6d894f9a267a5d7dcc2e189a85ae"
)
# The same document declared v2 with MISMATCHED_KEY on the first case's when.context.
V2_GOLDEN_DIGEST = (
    "sha256:226ef98209d7e1aa29933980f5184fb9bf830382b163bf6cfadc5e12877033e1"
)
MISMATCHED_KEY = "op.1.transport-mismatch"


def _v1_schema() -> dict:
    _, schemas = bound_schemas()
    return schemas["fixture_ir"]


def _v2_schema() -> dict:
    _, schema = bound_fixture_ir_v2()
    return schema


def _rules(violations) -> set[str]:
    return {v["rule"] for v in violations}


def _lowered_evidence(ir: dict) -> FixtureEvidence:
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


def _with_key(document: dict, key=MISMATCHED_KEY) -> dict:
    doc = copy.deepcopy(document)
    doc["fixture_cases"][0]["when"]["context"] = {
        "tenant_ref": "tenant.a",
        "principal_ref": "agent.a",
        KEY: key,
    }
    return doc


def _first_when_context_case(doc: dict) -> int:
    return next(
        i for i, c in enumerate(doc["fixture_cases"]) if "context" in c.get("when", {})
    )


# --- the @2 binding ----------------------------------------------------------------------------


def test_the_v2_pin_is_byte_exact_candidate_text():
    record, schema = bound_fixture_ir_v2()
    pin = record["schemas"][FIXTURE_IR_V2_KEY]
    raw = (RESOURCES / pin["path"]).read_bytes()
    blob = hashlib.sha1(
        b"blob %d\0" % len(raw) + raw, usedforsecurity=False
    ).hexdigest()
    assert blob == pin["git_blob_sha1"]
    assert hashlib.sha256(raw).hexdigest() == CANDIDATE_SHA256
    assert pin["digest"] == "sha256:" + CANDIDATE_SHA256
    assert record["binding_ref"] == "l9.binding/conformance-closure@2"
    assert record["successor_of"] == "l9.binding/conformance-closure@1"
    assert record["authority_status"] == "admitted"
    assert record["source"]["repository"] == "Quantum-L9/.github"
    assert record["source"]["pull_request"] == "369"
    assert schema["artifact_id"] == "l9.schema/fixture-ir@2"
    assert schema["successor_of"] == "l9.schema/fixture-ir@1"
    assert schema["properties"]["schema"]["const"] == FIXTURE_IR_SCHEMA_V2


def test_the_v1_binding_is_unchanged():
    binding, schemas = bound_schemas()
    assert binding["binding_ref"] == "l9.binding/conformance-closure@1"
    assert binding["schemas"]["fixture_ir"]["ref"] == FIXTURE_IR_SCHEMA_V1
    assert FIXTURE_IR_V2_KEY not in schemas
    # The bound @1 bytes are the F1 specimen's: the v1 contract is untouched.
    assert schemas["fixture_ir"] == SPECIMEN_V1_SCHEMA
    both = rehearsal_schemas(schemas)
    assert both["fixture_ir"]["properties"]["schema"]["const"] == FIXTURE_IR_SCHEMA_V1
    assert (
        both[FIXTURE_IR_V2_KEY]["properties"]["schema"]["const"] == FIXTURE_IR_SCHEMA_V2
    )


def _strip_v2(schema: dict) -> dict:
    """The v2 schema with exactly the candidate's declared deltas removed (section 3.2 table)."""
    doc = copy.deepcopy(schema)
    for name in (
        "artifact_id",
        "successor_of",
        "canonical_source",
        "purpose",
        "witness",
    ):
        doc.pop(name)
    doc["interim_law_input"].pop("follow_up")
    doc["harness"].pop("context")
    doc["properties"]["schema"].pop("const")
    cases = doc["properties"]["fixture_cases"]["items"]["properties"]
    contexts = [
        cases["given"]["properties"]["steps"]["items"]["properties"]["context"],
        cases["when"]["properties"]["context"],
        cases["when"]["properties"]["steps"]["items"]["properties"]["context"],
        cases["expect"]["properties"]["observations"]["items"]["properties"]["context"],
    ]
    for context in contexts:
        assert context["properties"].pop(KEY) == {"type": "string"}
    return doc


def test_v2_is_v1_plus_the_optional_key_and_nothing_else():
    v1, v2 = _v1_schema(), _v2_schema()
    assert _strip_v2(v2) == _strip_v2_v1(v1)
    assert v2["semantic_rules"] == v1["semantic_rules"]
    assert v2["enforcement"] == v1["enforcement"]


def _strip_v2_v1(schema: dict) -> dict:
    doc = copy.deepcopy(schema)
    for name in ("artifact_id", "canonical_source", "purpose"):
        doc.pop(name)
    doc["interim_law_input"].pop("follow_up")
    doc["harness"].pop("context")
    doc["properties"]["schema"].pop("const")
    return doc


# --- golden v2 lowering ------------------------------------------------------------------------


def test_v2_lowering_carries_the_key_verbatim_and_validates(tmp_path):
    repository, root = _repo(tmp_path)
    document = _with_key(_document(tmp_path, schema=FIXTURE_IR_SCHEMA_V2))
    lowering = _lower(tmp_path, document, repository, root)
    assert lowering.refusals == []
    ir = lowering.fixture_ir
    assert ir["schema"] == FIXTURE_IR_SCHEMA_V2
    assert ir["fixture_cases"][0]["when"]["context"][KEY] == MISMATCHED_KEY
    assert digest(ir) == V2_GOLDEN_DIGEST
    assert fixture_ir_violations(ir, _v2_schema(), evidence=_lowered_evidence(ir)) == []


def test_v2_lowering_differs_from_v1_only_in_its_schema_and_the_declared_key(tmp_path):
    repository, root = _repo(tmp_path)
    v1 = _lower(tmp_path, _document(tmp_path), repository, root).fixture_ir
    v2 = _lower(
        tmp_path,
        _with_key(_document(tmp_path, schema=FIXTURE_IR_SCHEMA_V2)),
        repository,
        root,
    ).fixture_ir
    del v2["fixture_cases"][0]["when"]["context"][KEY]
    v1["fixture_cases"][0]["when"]["context"] = v2["fixture_cases"][0]["when"][
        "context"
    ]
    assert {**v2, "schema": FIXTURE_IR_SCHEMA_V1} == v1


def test_the_rendered_suite_hands_the_key_to_the_driver_unchanged(tmp_path):
    # pytest/v2 context rule: the step's context is the Gate invocation context, passed verbatim.
    repository, root = _repo(tmp_path)
    ir = _lower(
        tmp_path,
        _with_key(_document(tmp_path, schema=FIXTURE_IR_SCHEMA_V2)),
        repository,
        root,
    ).fixture_ir
    suite = render_pytest_suite(ir, SURFACE)
    cases = json.loads(suite[SUITE_CASES])["cases"]
    assert cases == ir["fixture_cases"]
    assert cases[0]["when"]["context"][KEY] == MISMATCHED_KEY


def test_v2_without_the_key_lowers_and_validates(tmp_path):
    repository, root = _repo(tmp_path)
    lowering = _lower(
        tmp_path, _document(tmp_path, schema=FIXTURE_IR_SCHEMA_V2), repository, root
    )
    assert lowering.refusals == []
    ir = lowering.fixture_ir
    assert ir["schema"] == FIXTURE_IR_SCHEMA_V2
    assert fixture_ir_violations(ir, _v2_schema(), evidence=_lowered_evidence(ir)) == []


@pytest.mark.parametrize("declared", ["l9.fixture-ir/v3", "", None, 2])
def test_an_unknown_declared_schema_is_a_typed_refusal(tmp_path, declared):
    repository, root = _repo(tmp_path)
    lowering = _lower(tmp_path, _document(tmp_path, schema=declared), repository, root)
    assert lowering.fixture_ir is None
    assert [(r.code, r.field) for r in lowering.refusals] == [
        ("fixture_document_schema_unknown", "schema")
    ]


# --- v1 unchanged ------------------------------------------------------------------------------


@pytest.mark.parametrize("declared", [{}, {"schema": FIXTURE_IR_SCHEMA_V1}])
def test_v1_lowering_is_unchanged(tmp_path, declared):
    repository, root = _repo(tmp_path)
    lowering = _lower(tmp_path, _document(tmp_path, **declared), repository, root)
    assert lowering.refusals == []
    ir = lowering.fixture_ir
    assert ir["schema"] == FIXTURE_IR_SCHEMA_V1
    assert digest(ir) == V1_GOLDEN_DIGEST
    assert fixture_ir_violations(ir, _v1_schema(), evidence=_lowered_evidence(ir)) == []


def test_a_v1_document_carrying_the_key_is_still_refused_by_the_no_law_rule(tmp_path):
    # F-304-1: v1 never gains the key; this engine refuses it as an undeclared field.
    repository, root = _repo(tmp_path)
    ir = _lower(tmp_path, _with_key(_document(tmp_path)), repository, root).fixture_ir
    assert ir["schema"] == FIXTURE_IR_SCHEMA_V1
    violations = fixture_ir_violations(ir, _v1_schema(), evidence=_lowered_evidence(ir))
    assert _rules(violations) == {NO_LAW}
    assert any(f"when.context.{KEY}" in v["detail"] for v in violations)


def test_the_v1_closure_binding_record_is_unchanged():
    binding, _ = bound_schemas()
    record = _schema_bindings(binding)
    assert record == _schema_bindings(binding, fixture_ir_v2=False)
    assert record["binding_ref"] == "l9.binding/conformance-closure@1"
    assert "successor_of" not in record
    assert set(record["schemas"]) == {"conformance_ir", "fixture_ir", "harness_surface"}


def test_the_v2_closure_binding_record_rebinds_fixture_ir_to_the_successor_pin():
    # SCE-CLOSURE-FIXIR2-REF: `fixture_ir` names the v2 pin; no separate fixture_ir_v2 entry.
    binding, _ = bound_schemas()
    v1 = _schema_bindings(binding)
    v2 = _schema_bindings(binding, fixture_ir_v2=True)
    assert v2["binding_ref"] == "l9.binding/conformance-closure@2"
    assert v2["successor_of"] == "l9.binding/conformance-closure@1"
    assert FIXTURE_IR_V2_KEY not in v2["schemas"]
    assert set(v2["schemas"]) == set(v1["schemas"])
    pin = v2["schemas"].pop("fixture_ir")
    assert pin["ref"] == FIXTURE_IR_SCHEMA_V2
    assert pin["digest"] == "sha256:" + CANDIDATE_SHA256
    assert pin["authority_status"] == "admitted"
    v1["schemas"].pop("fixture_ir")
    assert {
        k: v for k, v in v2.items() if k not in ("binding_ref", "successor_of")
    } == {k: v for k, v in v1.items() if k != "binding_ref"}


# --- structural witnesses (candidate section 4, through this engine's validator) ---------------


def _p2(key=MISMATCHED_KEY) -> dict:
    doc = copy.deepcopy(POSITIVE)
    doc["schema"] = FIXTURE_IR_SCHEMA_V2
    if key is not None:
        i = _first_when_context_case(doc)
        doc["fixture_cases"][i]["when"]["context"][KEY] = key
    return doc


def test_p2_v2_with_and_without_the_key_passes_every_rule():
    for doc in (_p2(), _p2(key=None)):
        assert (
            fixture_ir_violations(doc, _v2_schema(), evidence=_evidence_for(doc)) == []
        )


@pytest.mark.parametrize(
    "value",
    [
        pytest.param({"$from": {"step": "x", "path": "operation_id"}}, id="N1-from"),
        pytest.param(7, id="N3-int"),
        pytest.param("", id="N3-empty"),
    ],
)
def test_n1_n3_a_non_string_or_empty_key_is_a_shape_refusal(value):
    doc = _p2(key=value)
    assert _rules(
        fixture_ir_violations(doc, _v2_schema(), evidence=_evidence_for(doc))
    ) == {"shape"}


def test_n2_the_key_on_a_harness_control_step_is_refused_by_the_context_rule():
    doc = _p2(key=None)
    case, step = next(
        (c, s)
        for c in doc["fixture_cases"]
        for s in c["given"]["steps"]
        if s["kind"] == "harness_control"
    )
    step["context"] = {"tenant_ref": "tenant.a", "principal_ref": "agent.a", KEY: "k"}
    assert case is not None
    violations = fixture_ir_violations(doc, _v2_schema(), evidence=_evidence_for(doc))
    assert CONTEXT_RULE in _rules(violations)


def test_n4_a_v1_document_against_v2_is_a_const_refusal():
    doc = copy.deepcopy(POSITIVE)
    violations = fixture_ir_violations(doc, _v2_schema(), evidence=_evidence_for(doc))
    assert _rules(violations) == {"shape"}
    assert "l9.fixture-ir/v2" in violations[0]["detail"]


# --- birth-closure on a State copy declaring v2 ------------------------------------------------

CASES_FILE = "fixtures/conformance/STATE_FIXTURE_CASES.yaml"


def _declare_fixture_v2(root: Path) -> None:
    """The product declaring its fixture document v2: rebind the fixture and topology digests."""
    from l9_semantic_compiler.engine.loader import load_document  # noqa: PLC0415

    text = (root / CASES_FILE).read_text()
    assert text.count(f"\nschema: {FIXTURE_IR_SCHEMA_V1}\n") == 1
    raw = text.replace(
        f"\nschema: {FIXTURE_IR_SCHEMA_V1}\n", f"\nschema: {FIXTURE_IR_SCHEMA_V2}\n"
    ).encode()
    old = "sha256:" + hashlib.sha256((root / CASES_FILE).read_bytes()).hexdigest()
    (root / CASES_FILE).write_bytes(raw)
    topology = (root / "product-topology.yaml").read_text()
    assert old in topology
    (root / "product-topology.yaml").write_text(
        topology.replace(old, "sha256:" + hashlib.sha256(raw).hexdigest())
    )
    spec = (root / "repository-spec.yaml").read_text()
    old_t = yaml.safe_load(spec)["product_binding"]["topology"]["digest"]
    new_t = load_document(root / "product-topology.yaml").digest
    (root / "repository-spec.yaml").write_text(spec.replace(old_t, new_t))


def _birth(root: Path, out: Path) -> dict:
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
    assert code == 0, (
        (out / "birth-requirements.json").read_text() if out.exists() else code
    )
    return {
        "closure": json.loads((out / "conformance/closure.json").read_text()),
        "fixture_ir": json.loads((out / "conformance/fixture-ir.json").read_text()),
    }


@pytest.fixture(scope="module")
def state_closures(tmp_path_factory) -> tuple[dict, dict]:
    base = tmp_path_factory.mktemp("fixir2")
    v1_root = _prepared(base / "v1")
    v2_root = _prepared(base / "v2")
    _declare_fixture_v2(v2_root)
    return _birth(v1_root, base / "out-v1"), _birth(v2_root, base / "out-v2")


def test_the_state_v1_closure_binds_conformance_closure_1(state_closures):
    v1, _ = state_closures
    assert v1["fixture_ir"]["schema"] == FIXTURE_IR_SCHEMA_V1
    binding, _ = bound_schemas()
    assert v1["closure"]["schema_binding"] == _schema_bindings(binding)


def test_the_state_v2_closure_binds_conformance_closure_2(state_closures):
    v1, v2 = state_closures
    assert v2["fixture_ir"]["schema"] == FIXTURE_IR_SCHEMA_V2
    # The product closure moves only because the fixture document's bytes (and so its topology
    # digest) changed; each IR binds its own closure's digest.
    for build in (v1, v2):
        closure = build["closure"]["product_manifest_closure_digest"]
        assert build["fixture_ir"]["subject"]["closure_digest"] == closure
        assert build["fixture_ir"]["provenance"]["closure_digest"] == closure
    # Nothing else in the lowered IR changes: the cases carry no key until State authors one.
    normalized = copy.deepcopy(v2["fixture_ir"])
    normalized["schema"] = FIXTURE_IR_SCHEMA_V1
    for block in ("subject", "provenance"):
        normalized[block]["closure_digest"] = v1["fixture_ir"][block]["closure_digest"]
    assert normalized == v1["fixture_ir"]
    binding, _ = bound_schemas()
    assert v2["closure"]["schema_binding"] == _schema_bindings(
        binding, fixture_ir_v2=True
    )
    assert v2["closure"]["authority_status"] == "candidate_not_admitted"


def test_closure_fixture_ir_binding_names_the_emitted_fixture_ir_schema(state_closures):
    # SCE-CLOSURE-FIXIR2-REF: l9-conformance (K2 CONF-FIXIR2) requires the fixture IR's schema to
    # equal schema_binding.schemas.fixture_ir.ref. Both v1 and v2 builds must satisfy it, each at
    # the digest of the schema bytes the compiler bound for that version.
    v1_binding, _ = bound_schemas()
    v2_record, _ = bound_fixture_ir_v2()
    expected = {
        FIXTURE_IR_SCHEMA_V1: v1_binding["schemas"]["fixture_ir"]["digest"],
        FIXTURE_IR_SCHEMA_V2: v2_record["schemas"][FIXTURE_IR_V2_KEY]["digest"],
    }
    seen = set()
    for build in state_closures:
        emitted = build["fixture_ir"]["schema"]
        bound = build["closure"]["schema_binding"]["schemas"]["fixture_ir"]
        assert bound["ref"] == emitted
        assert bound["digest"] == expected[emitted]
        assert FIXTURE_IR_V2_KEY not in build["closure"]["schema_binding"]["schemas"]
        seen.add(emitted)
    assert seen == {FIXTURE_IR_SCHEMA_V1, FIXTURE_IR_SCHEMA_V2}


# --- per-class sets (ADR-0008): one class never opts another into v2 ---------------------------


def _class_set(case: str, **declared) -> dict:
    return {
        "law_index": [{"law_ref": f"L-{case}"}],
        "fixture_cases": [{"id": case, "source_law_refs": [f"L-{case}"]}],
        "unresolved": [],
        **declared,
    }


@pytest.mark.parametrize(
    "first, second",
    [
        pytest.param({}, {"schema": FIXTURE_IR_SCHEMA_V2}, id="undeclared-then-v2"),
        pytest.param({"schema": FIXTURE_IR_SCHEMA_V2}, {}, id="v2-then-undeclared"),
        pytest.param(
            {"schema": FIXTURE_IR_SCHEMA_V1},
            {"schema": FIXTURE_IR_SCHEMA_V2},
            id="v1-then-v2",
        ),
    ],
)
def test_sets_of_different_effective_schemas_are_refused(first, second):
    combined, _, refusals = combine_fixture_sets(
        [("core", _class_set("c1", **first)), ("runtime", _class_set("c2", **second))]
    )
    assert combined is None
    assert [(r["code"], r["field"]) for r in refusals] == [
        ("fixture_case_sets_block_differs", "fixture_case_set[runtime].schema")
    ]


@pytest.mark.parametrize(
    "first, second, expected",
    [
        pytest.param({}, {}, None, id="both-undeclared"),
        pytest.param(
            {}, {"schema": FIXTURE_IR_SCHEMA_V1}, FIXTURE_IR_SCHEMA_V1, id="v1"
        ),
        pytest.param(
            {"schema": FIXTURE_IR_SCHEMA_V2},
            {"schema": FIXTURE_IR_SCHEMA_V2},
            FIXTURE_IR_SCHEMA_V2,
            id="both-v2",
        ),
    ],
)
def test_sets_of_one_effective_schema_combine(first, second, expected):
    combined, _, refusals = combine_fixture_sets(
        [("core", _class_set("c1", **first)), ("runtime", _class_set("c2", **second))]
    )
    assert refusals == []
    assert combined.get("schema") == expected

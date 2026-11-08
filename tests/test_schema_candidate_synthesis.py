"""Synthetic, non-authoritative tests for the candidate synthesis pass."""

from copy import deepcopy
import hashlib
import json

import pytest

from l9_semantic_compiler.passes import schema_candidate_synthesis as synthesis_pass
from l9_semantic_compiler.engine.canonical import digest
from l9_semantic_compiler.engine.errors import (
    AmbiguousSemantics,
    InvalidProfile,
    RevisionMismatch,
    StructuralValidationFailed,
    UnknownSemanticOperator,
)
from l9_semantic_compiler.engine.selectors import select_records
from l9_semantic_compiler.passes.schema_candidate_synthesis import (
    candidate_bytes,
    _synthesize_candidate_pair,
    verify_candidate_pair,
)
from l9_semantic_compiler.passes.schema_candidate_v2 import (
    validate_candidate_composition,
    validate_candidate_projection,
)


SELECTOR_FINGERPRINT = (
    "sha256:2c2e221c3e5455f3359723d0e1b4da2cdbd02542782b7cd4bb22bfb7cd5aad56"
)


def _coord(ref, *, revision="b" * 40):
    return {
        "ref": ref,
        "path": "drafts/" + ref.rsplit("/", 1)[-1].replace("@", "-") + ".yaml",
        "revision": revision,
        "digest": "sha256:" + "d" * 64,
        "owner": "asserted-owner",
        "approval_status": "candidate",
    }


def _resolved():
    selectors_a = ['$.records[?(@.category=="keep")]']
    selectors_b = ["$"]
    projection = {
        "id": "l9.projection/synthetic@1",
        "sources": {
            "ledger_b": {"selectors": selectors_a.copy()},
            "ledger_a": {"selectors": selectors_b.copy()},
        },
        "output": {"schema": "l9.synthetic/projection/v1"},
    }
    composition = {
        "id": "l9.composition/synthetic@1",
        "composes": {"projection_profile": projection["id"]},
        "merge_strategy": {
            "placement": "source_class_namespace",
            "source_coverage": "exact",
            "duplicate_source": "conflict",
            "semantic_identity_collision": "require_equivalence",
        },
        "output": {"schema": "l9.synthetic/composition/v1"},
    }
    sources = [
        {
            "source_class": "ledger_b",
            "source_ref": "l9.source/ledger-b@1",
            "source_path": "semantics/b.yaml",
            "source_revision": "a" * 40,
            "source_digest": "sha256:" + "1" * 64,
            "document": {
                "records": [
                    {"id": "one", "category": "keep", "shared": "ready"},
                    {"id": "two", "category": "drop", "shared": "ready"},
                ],
                "schema": "source-data-not-a-schema-definition",
            },
            "selectors": selectors_a,
            "grammar": {
                "type": "object",
                "additional_properties": False,
                "required": ["records", "schema"],
                "fields": {
                    "records": {
                        "type": "array",
                        "min_items": 2,
                        "items": {
                            "type": "object",
                            "additional_properties": False,
                            "required": ["id"],
                            "fields": {
                                "id": {"type": "string"},
                                "category": {
                                    "type": "string",
                                    "enum": ["keep", "drop"],
                                },
                                "shared": {"type": "string", "const": "ready"},
                            },
                        },
                    },
                    "schema": {"type": "string"},
                },
            },
            "grammar_coordinate": _coord("l9.grammar/b@1", revision="c" * 40),
            "applicability": selectors_a.copy(),
        },
        {
            "source_class": "ledger_a",
            "source_ref": "l9.source/ledger-a@1",
            "source_path": "semantics/a.yaml",
            "source_revision": "a" * 40,
            "source_digest": "sha256:" + "2" * 64,
            "document": {"schema": "data", "shared": 3, "flags": ["x", "y"]},
            "selectors": selectors_b,
            "grammar": {
                "type": "object",
                "additional_properties": False,
                "required": ["schema", "shared"],
                "fields": {
                    "schema": {"type": "string", "const": "data"},
                    "shared": {"type": "integer", "enum": [3, 5]},
                    "flags": {"type": "string_list", "min_items": 2},
                },
            },
            "grammar_coordinate": _coord("l9.grammar/a@1", revision="c" * 40),
            "applicability": selectors_b.copy(),
        },
    ]
    return {
        "authority": {
            "repository": "example/authority",
            "revision": "a" * 40,
            "repository_identity_basis": "caller_asserted",
            "parser_scope": "candidate_strict_preflight_legacy_parser_equivalence_bounded_aliases",
        },
        "projection": {
            "ref": projection["id"],
            "digest": digest(projection),
            "record": projection,
        },
        "composition": {
            "ref": composition["id"],
            "digest": digest(composition),
            "record": composition,
        },
        "selector_model": {
            "ref": "l9.selector-model/global@1",
            "path": "semantics/selector_model.yaml",
            "revision": "a" * 40,
            "digest": SELECTOR_FINGERPRINT,
            "digest_basis": "raw_git_blob_bytes",
            "fingerprint_basis": "raw_git_blob_bytes_implementation_compatibility_only",
        },
        "source_order": ["ledger_b", "ledger_a"],
        "sources": sources,
        "operation": _coord("l9.operation/synthesize@1"),
        "dialect": _coord("l9.schema-dialect/candidate-v2@1"),
        "bindings": _coord("l9.bindings/candidate@1"),
        "compiler": {
            "repository": "example/compiler",
            "revision": "e" * 40,
            "executable_digest": "sha256:" + "f" * 64,
            "verification_basis": "caller_asserted_not_independently_verified",
        },
    }


def _repin_profile(resolved, which):
    resolved[which]["digest"] = digest(resolved[which]["record"])


def test_candidate_pair_dispatch_exact_namespace_and_selected_data():
    resolved = _resolved()
    before = deepcopy(resolved)
    input_digest = digest(resolved)
    result = _synthesize_candidate_pair(resolved)
    assert resolved == before
    assert result["status"] == "candidate"
    assert result["canonical"] is False and result["admission"] == "not_granted"
    projection, composition = result["projection_schema"], result["composition_schema"]
    assert projection["dialect"] == resolved["dialect"] == composition["dialect"]
    assert projection["document_kind"] == "projection_schema_candidate"
    assert composition["document_kind"] == "composition_schema_candidate"
    assert composition["required_namespaces"] == ["ledger_b", "ledger_a"]
    assert projection["schema_id"] == "l9.synthetic/projection/v1"
    assert composition["schema_id"] == "l9.synthetic/composition/v1"
    shapes = projection["source_shapes"]
    assert [s["source_class"] for s in shapes] == ["ledger_b", "ledger_a"]
    assert shapes == composition["source_shapes"]
    b = shapes[0]["descriptor"]
    assert b["required"] == ["records"]
    assert "min_items" not in b["fields"]["records"]
    assert b["fields"]["records"]["items"]["fields"]["shared"]["type"] == "string"
    assert shapes[1]["descriptor"]["fields"]["shared"]["type"] == "integer"
    assert shapes[1]["descriptor"]["fields"]["schema"]["const"] == "data"
    assert shapes[1]["descriptor"]["fields"]["flags"]["min_items"] == 2
    payloads = {}
    for source in resolved["sources"]:
        payload, _ = select_records(source["document"], source["selectors"])
        payloads[source["source_class"]] = payload
        validate_candidate_projection(
            projection,
            payload,
            source_class=source["source_class"],
            source_ref=source["source_ref"],
        )
    validate_candidate_composition(composition, payloads)
    # No mutable candidate output can mutate the resolved input or its sibling.
    shapes[1]["descriptor"]["fields"]["schema"]["const"] = "mutated"
    assert digest(resolved) == input_digest
    assert (
        composition["source_shapes"][1]["descriptor"]["fields"]["schema"]["const"]
        == "data"
    )


def test_deterministic_bytes_digests_and_exact_bases():
    resolved = _resolved()
    one = _synthesize_candidate_pair(deepcopy(resolved))
    two = _synthesize_candidate_pair(deepcopy(resolved))
    assert candidate_bytes(one) == candidate_bytes(two)
    assert candidate_bytes(one).endswith(b"\n")
    assert json.loads(candidate_bytes(one)) == one
    for key in ("projection_schema", "composition_schema", "provenance"):
        raw = candidate_bytes(one[key])
        assert one["output_digests"][key] == "sha256:" + hashlib.sha256(raw).hexdigest()
    provenance = one["provenance"]
    assert provenance["authority"]["repository_identity_basis"] == "caller_asserted"
    assert provenance["selector_model"] == resolved["selector_model"]
    assert provenance["source_order"] == resolved["source_order"]
    assert (
        provenance["selector_model_verification_basis"]
        == "resolver_verified_not_reread_or_reauthenticated_by_synthesis"
    )
    assert (
        provenance["source_order_verification_basis"]
        == "resolver_verified_not_reauthenticated_by_synthesis"
    )
    assert (
        provenance["compiler"]["verification_basis"]
        == "caller_asserted_not_independently_verified"
    )
    assert (
        provenance["projection_profile"]["digest_basis"]
        == "canonical_profile_record_json_utf8_no_newline"
    )
    assert provenance["bindings"]["digest_basis"] == "raw_git_blob_bytes"
    assert provenance["sources"][0]["grammar_coordinate"]["revision"] == "c" * 40
    for source, recorded in zip(resolved["sources"], provenance["sources"]):
        selected, _ = select_records(source["document"], source["selectors"])
        assert recorded["selected_payload_digest"] == digest(selected)
        assert recorded["source_digest"] == source["source_digest"]
        assert recorded["source_digest_basis"] == "raw_git_blob_bytes"
    assert b"/home/" not in candidate_bytes(one)


def test_each_constraint_has_grammar_and_output_json_pointer_and_cardinality_disclosure():
    result = _synthesize_candidate_pair(_resolved())
    traces = result["provenance"]["constraint_traces"]
    assert {t["constraint"] for t in traces} == {
        "type",
        "required",
        "additional_properties",
        "const",
        "enum",
        "min_items",
    }
    assert {candidate for t in traces for candidate in t["candidates"]} == {
        "projection_schema",
        "composition_schema",
    }
    coordinates = {
        (s["source_class"], s["source_ref"]): s["grammar_coordinate"]
        for s in result["provenance"]["sources"]
    }
    for trace in traces:
        assert trace["grammar_constraint_path"].startswith("/grammar/")
        assert trace["grammar_constraint_path"].endswith("/" + trace["constraint"])
        assert trace["candidate_constraint_path"].endswith("/" + trace["constraint"])
        assert "grammar_coordinate" not in trace
        assert (
            coordinates[(trace["source_class"], trace["source_ref"])]["revision"]
            == "c" * 40
        )
        assert trace["source_class"] in {"ledger_a", "ledger_b"}
        assert trace["candidate_constraint_path"].startswith("/source_shapes/")
    root_required = next(
        t
        for t in traces
        if t["source_class"] == "ledger_b"
        and t["grammar_constraint_path"] == "/grammar/required"
    )
    assert root_required["derivation"] == "filtered_to_projected_fields"
    dropped = result["provenance"]["dropped_constraints"]
    assert len(dropped) == 1
    assert dropped[0]["grammar_constraint_path"] == "/grammar/fields/records/min_items"
    assert dropped[0]["declared_value"] == 2
    assert "grammar_coordinate" not in dropped[0]
    assert (dropped[0]["source_class"], dropped[0]["source_ref"]) in coordinates
    assert (
        dropped[0]["reason"]
        == "partial_array_projection_does_not_entail_source_min_items"
    )


def test_partial_string_list_reports_dropped_cardinality():
    resolved = _resolved()
    source = resolved["sources"][1]
    source["selectors"] = ["$.flags[*]"]
    source["applicability"] = source["selectors"].copy()
    resolved["projection"]["record"]["sources"]["ledger_a"]["selectors"] = source[
        "selectors"
    ].copy()
    _repin_profile(resolved, "projection")
    result = _synthesize_candidate_pair(resolved)
    flags = result["projection_schema"]["source_shapes"][1]["descriptor"]["fields"][
        "flags"
    ]
    assert flags == {"type": "string_list"}
    assert any(
        d["grammar_constraint_path"] == "/grammar/fields/flags/min_items"
        for d in result["provenance"]["dropped_constraints"]
    )


@pytest.mark.parametrize(
    "case", ["uncovered", "operator", "missing_selector", "coverage", "wrong_path"]
)
def test_unsupported_or_missing_grammar_returns_no_pair(case):
    resolved = _resolved()
    source = resolved["sources"][1]
    if case == "uncovered":
        del source["grammar"]["fields"]["schema"]
        source["grammar"]["required"].remove("schema")
    elif case == "operator":
        source["grammar"]["fields"]["schema"]["pattern"] = "data"
    elif case == "missing_selector":
        source["selectors"] = ["$.missing"]
        source["applicability"] = source["selectors"].copy()
        resolved["projection"]["record"]["sources"]["ledger_a"]["selectors"] = source[
            "selectors"
        ].copy()
        _repin_profile(resolved, "projection")
    elif case == "coverage":
        source["applicability"] = []
    else:
        source["grammar_coordinate"]["path"] = "/private/checkout/draft.yaml"
    with pytest.raises((UnknownSemanticOperator, InvalidProfile)):
        _synthesize_candidate_pair(resolved)


def test_mismatched_profile_and_source_coordinates_fail_closed():
    r = _resolved()
    r["projection"]["record"]["output"]["schema"] = "tampered"
    with pytest.raises(RevisionMismatch):
        _synthesize_candidate_pair(r)
    r = _resolved()
    r["sources"][1]["source_ref"] = r["sources"][0]["source_ref"]
    with pytest.raises(AmbiguousSemantics):
        _synthesize_candidate_pair(r)
    r = _resolved()
    r["sources"].reverse()
    with pytest.raises(InvalidProfile):
        _synthesize_candidate_pair(r)
    r = _resolved()
    r["sources"][1]["source_revision"] = "e" * 40
    with pytest.raises(RevisionMismatch):
        _synthesize_candidate_pair(r)


@pytest.mark.parametrize(
    "case",
    [
        "missing_model",
        "model_not_mapping",
        "missing_ref",
        "missing_path",
        "missing_revision",
        "missing_digest",
        "missing_digest_basis",
        "missing_fingerprint_basis",
        "extra_field",
        "wrong_ref",
        "absolute_path",
        "relative_traversal",
        "colon_path",
        "padded_path",
        "invalid_revision",
        "wrong_revision",
        "malformed_digest",
        "unsupported_digest",
        "wrong_digest_basis",
        "authority_fingerprint_basis",
    ],
)
def test_selector_model_metadata_is_required_and_fails_closed(case):
    resolved = _resolved()
    model = resolved["selector_model"]
    if case == "missing_model":
        del resolved["selector_model"]
    elif case == "model_not_mapping":
        resolved["selector_model"] = []
    elif case.startswith("missing_"):
        del model[case.removeprefix("missing_")]
    elif case == "extra_field":
        model["canonical"] = True
    elif case == "wrong_ref":
        model["ref"] = "l9.selector-model/global@2"
    elif case == "absolute_path":
        model["path"] = "/semantics/selector_model.yaml"
    elif case == "relative_traversal":
        model["path"] = "semantics/../selector_model.yaml"
    elif case == "colon_path":
        model["path"] = "semantics/selector:model.yaml"
    elif case == "padded_path":
        model["path"] = " semantics/selector_model.yaml"
    elif case == "invalid_revision":
        model["revision"] = "a" * 39
    elif case == "wrong_revision":
        model["revision"] = "b" * 40
    elif case == "malformed_digest":
        model["digest"] = "sha256:BAD"
    elif case == "unsupported_digest":
        model["digest"] = "sha256:" + "0" * 64
    elif case == "wrong_digest_basis":
        model["digest_basis"] = "canonical_json_utf8_no_newline"
    else:
        model["fingerprint_basis"] = "raw_git_blob_bytes_establishes_authority"
    expected_error = (
        RevisionMismatch if case == "wrong_revision" else UnknownSemanticOperator
    )
    with pytest.raises(expected_error):
        _synthesize_candidate_pair(resolved)


@pytest.mark.parametrize(
    "order",
    [
        None,
        (),
        [],
        ["ledger_b"],
        ["ledger_a", "ledger_b"],
        ["ledger_b", "fake"],
        ["ledger_b", "ledger_b"],
        ["ledger_b", 1],
        ["ledger_b", " ledger_a"],
        ["ledger_b", "ledger_a\n"],
    ],
)
def test_missing_malformed_or_false_source_order_fails_closed(order):
    resolved = _resolved()
    if order is None:
        del resolved["source_order"]
    else:
        resolved["source_order"] = order
    with pytest.raises((UnknownSemanticOperator, InvalidProfile)):
        _synthesize_candidate_pair(resolved)


def test_independent_order_pin_cannot_be_replaced_by_matching_reordered_inputs():
    resolved = _resolved()
    declarations = resolved["projection"]["record"]["sources"]
    original_digest = resolved["projection"]["digest"]
    resolved["projection"]["record"]["sources"] = dict(
        reversed(list(declarations.items()))
    )
    _repin_profile(resolved, "projection")
    # Canonical JSON sorts mapping keys, so its profile pin alone loses this order.
    assert resolved["projection"]["digest"] == original_digest
    resolved["sources"].reverse()
    with pytest.raises(InvalidProfile):
        _synthesize_candidate_pair(resolved)
    # A source-order pin matching the reordered declarations is accepted and retained.
    resolved["source_order"].reverse()
    assert _synthesize_candidate_pair(resolved)["provenance"]["source_order"] == [
        "ledger_a",
        "ledger_b",
    ]


def test_selector_coordinate_is_preserved_and_bound_by_provenance_digest():
    resolved = _resolved()
    original = _synthesize_candidate_pair(resolved)
    # This private component test uses fabricated inputs: the helper cannot
    # reread blobs or authenticate its caller's purported coordinate.
    resolved["selector_model"]["path"] = "other/selector_model.yaml"
    modified = _synthesize_candidate_pair(resolved)
    assert original["projection_schema"] == modified["projection_schema"]
    assert original["composition_schema"] == modified["composition_schema"]
    assert modified["provenance"]["selector_model"] == resolved["selector_model"]
    assert (
        original["output_digests"]["provenance"]
        != modified["output_digests"]["provenance"]
    )
    resolved["selector_model"]["path"] = "mutated/after-return.yaml"
    resolved["source_order"].reverse()
    assert (
        modified["provenance"]["selector_model"]["path"] == "other/selector_model.yaml"
    )
    assert modified["provenance"]["source_order"] == ["ledger_b", "ledger_a"]


def test_non_json_serialization_is_typed_unknown():
    with pytest.raises(UnknownSemanticOperator):
        candidate_bytes({"nan": float("nan")})


def test_public_pair_byte_cap_counts_full_canonical_json_and_newline(monkeypatch):
    # Supply a synthetic resolved value to exercise the public wrapper's size
    # guard without constructing megabytes of committed authority fixtures.
    resolved = _resolved()
    original_size = len(candidate_bytes(_synthesize_candidate_pair(resolved)))
    limit = 2_000_000
    assert original_size < limit
    resolved["compiler"]["repository"] += "x" * (limit - original_size)
    monkeypatch.setattr(synthesis_pass, "_resolve_candidate_inputs", lambda _: resolved)

    result = synthesis_pass.synthesize_candidate({"synthetic_fixture": True})
    assert len(candidate_bytes(result)) == limit
    assert verify_candidate_pair(result) is None

    resolved["compiler"]["repository"] += "x"
    with pytest.raises(UnknownSemanticOperator) as caught:
        synthesis_pass.synthesize_candidate({"synthetic_fixture": True})
    assert caught.value.diagnostics == {
        "context": "candidate_output",
        "reason": "candidate_pair_exceeds_size_limit",
    }
    # Individual documents or trace fragments are not subject to the pair cap.
    assert len(candidate_bytes({"trace": "x" * limit})) > limit


def test_shared_trace_provenance_fits_cap_without_raising_it():
    # A large grammar coordinate is stored once per source, and each keyword
    # applies to both identical source_shapes. The 2 MB bound stays unchanged.
    resolved = _resolved()
    source = resolved["sources"][1]
    resolved["sources"] = [source]
    resolved["source_order"] = [source["source_class"]]
    resolved["projection"]["record"]["sources"] = {
        source["source_class"]: {"selectors": ["$"]}
    }
    _repin_profile(resolved, "projection")
    source["document"] = {f"field{i}": "ready" for i in range(1_000)}
    source["grammar"] = {
        "type": "object",
        "additional_properties": False,
        "fields": {f"field{i}": {"type": "string"} for i in range(1_000)},
    }
    source["grammar_coordinate"]["owner"] = "owner-" + "x" * 1_200
    result = _synthesize_candidate_pair(resolved)
    traces = result["provenance"]["constraint_traces"]
    assert len(traces) == 1_002
    assert all(
        t["candidates"] == ["projection_schema", "composition_schema"] for t in traces
    )
    assert all("grammar_coordinate" not in t for t in traces)
    assert len(candidate_bytes(result)) <= synthesis_pass._MAX_CANDIDATE_PAIR_BYTES
    assert (
        len(candidate_bytes(result)) + 2 * len(traces) * 1_200
        > synthesis_pass._MAX_CANDIDATE_PAIR_BYTES
    )
    verify_candidate_pair(result)


def test_strict_validator_checks_each_dispatch_and_composition(monkeypatch):
    calls = []
    projection_check = synthesis_pass.validate_candidate_projection
    composition_check = synthesis_pass.validate_candidate_composition

    def check_projection(candidate, payload, **identity):
        calls.append(("projection", identity["source_class"]))
        return projection_check(candidate, payload, **identity)

    def check_composition(candidate, payload):
        calls.append(("composition", tuple(payload)))
        return composition_check(candidate, payload)

    monkeypatch.setattr(
        synthesis_pass, "validate_candidate_projection", check_projection
    )
    monkeypatch.setattr(
        synthesis_pass, "validate_candidate_composition", check_composition
    )
    result = _synthesize_candidate_pair(_resolved())
    assert calls == [
        ("projection", "ledger_b"),
        ("projection", "ledger_a"),
        ("composition", ("ledger_b", "ledger_a")),
    ]
    assert (
        result["provenance"]["validation_scope"]
        == "candidate_dialect_and_selected_payload_instances_only"
    )


def test_no_candidate_returned_when_selected_payload_fails_strict_instance_check(
    monkeypatch,
):
    resolved = _resolved()
    # A deliberately broken kernel stands in for any future projection-core bug:
    # the trace still points to grammar but its returned candidate is too strict.
    resolved["sources"][1]["document"]["flags"] = ["one"]
    real_project = synthesis_pass.project_selected_grammar

    def faulty_project(document, selectors, grammar):
        if "flags" in document:
            return deepcopy(grammar)
        return real_project(document, selectors, grammar)

    monkeypatch.setattr(synthesis_pass, "project_selected_grammar", faulty_project)
    with pytest.raises(UnknownSemanticOperator) as caught:
        _synthesize_candidate_pair(resolved)
    assert (
        caught.value.diagnostics["reason"]
        == "selected_payload_does_not_conform_to_candidate"
    )


def test_unsupported_dialect_fails_before_any_candidate():
    resolved = _resolved()
    resolved["dialect"]["ref"] = "unknown.dialect/v9@1"
    with pytest.raises(UnknownSemanticOperator) as caught:
        _synthesize_candidate_pair(resolved)
    assert caught.value.diagnostics["reason"] == "unsupported_candidate_dialect"


def test_pair_integrity_verifier_rejects_tampering_partial_and_unsupported_pairs():
    result = _synthesize_candidate_pair(_resolved())
    assert verify_candidate_pair(result) is None
    changed = deepcopy(result)
    changed["projection_schema"]["schema_id"] = "different"
    with pytest.raises(RevisionMismatch):
        verify_candidate_pair(changed)
    changed = deepcopy(result)
    changed["output_digests"]["composition_schema"] = "sha256:" + "0" * 64
    with pytest.raises(RevisionMismatch):
        verify_candidate_pair(changed)
    partial = deepcopy(result)
    del partial["composition_schema"]
    with pytest.raises(UnknownSemanticOperator):
        verify_candidate_pair(partial)
    # Even if a manifest is recomputed, unsupported descriptor keywords fail.
    changed = deepcopy(result)
    changed["projection_schema"]["source_shapes"][0]["descriptor"]["pattern"] = "bad"
    changed["output_digests"]["projection_schema"] = (
        "sha256:"
        + hashlib.sha256(candidate_bytes(changed["projection_schema"])).hexdigest()
    )
    with pytest.raises(UnknownSemanticOperator):
        verify_candidate_pair(changed)
    # A recomputed manifest does not excuse a mismatched source-dispatched pair.
    changed = deepcopy(result)
    changed["composition_schema"]["required_namespaces"].reverse()
    changed["output_digests"]["composition_schema"] = (
        "sha256:"
        + hashlib.sha256(candidate_bytes(changed["composition_schema"])).hexdigest()
    )
    with pytest.raises(StructuralValidationFailed):
        verify_candidate_pair(changed)


def test_pair_integrity_does_not_authenticate_provenance():
    result = _synthesize_candidate_pair(_resolved())
    result["provenance"]["authority"]["repository"] = "different/asserted-identity"
    with pytest.raises(RevisionMismatch):
        verify_candidate_pair(result)
    # A self-reported digest is not a signature or an independently trusted pin.
    result["output_digests"]["provenance"] = (
        "sha256:" + hashlib.sha256(candidate_bytes(result["provenance"])).hexdigest()
    )
    assert verify_candidate_pair(result) is None


def test_exact_resolved_dialect_metadata_and_governance_identity_are_preserved():
    resolved = _resolved()
    for coordinate in (
        resolved["operation"],
        resolved["dialect"],
        resolved["bindings"],
        *(source["grammar_coordinate"] for source in resolved["sources"]),
    ):
        coordinate["owner_identity_basis"] = (
            "caller_asserted_not_independently_verified"
        )
        coordinate["approval_status_basis"] = "document_declared_not_authenticated"
    resolved["governance"] = {
        "repository": "example/governance",
        "revision": "b" * 40,
        "repository_identity_basis": "caller_asserted",
        "parser_scope": "strict_candidate_governance_blobs_only",
    }
    result = _synthesize_candidate_pair(resolved)
    assert result["projection_schema"]["dialect"] == resolved["dialect"]
    assert result["composition_schema"]["dialect"] == resolved["dialect"]
    assert result["provenance"]["governance"] == resolved["governance"]
    assert (
        result["provenance"]["operation"]["owner_identity_basis"]
        == "caller_asserted_not_independently_verified"
    )
    assert (
        result["provenance"]["legacy_protocol_safety"]
        == "unsafe_until_independent_compatibility_is_proven"
    )

"""Reference integrity: explicitly declared ``<ledger>.yaml#anchor`` references resolve only against
exact P2-resolved canonical sources.

The specimen under tests/specimens/github-semantics-1a62544e carries the canonical Quantum-L9/.github
ledgers at revision 1a62544ea5f3d1a1e7683dfbaa81e5d668f893e3 (the Strategy semantic-root closure).
Every positive case below binds those exact bytes; every negative case is a deliberate deviation.

The checker proves structural resolution only. It never claims that a referenced definition is
complete, non-circular or semantically correct; the last test pins that boundary.
"""

from __future__ import annotations

import hashlib
from dataclasses import asdict
from pathlib import Path

import pytest
import yaml

from l9_semantic_compiler.engine.compiler import CompilationRequest, SemanticCompiler
from l9_semantic_compiler.engine.errors import (
    AmbiguousSemantics,
    DependencyCycle,
    ForbiddenDependency,
    RevisionMismatch,
    UnresolvedReference,
)
from l9_semantic_compiler.engine.loader import load_document
from l9_semantic_compiler.engine.models import CompilationFailure, Coordinate
from l9_semantic_compiler.engine.registry import SemanticRegistry
from l9_semantic_compiler.engine.selectors import select
from l9_semantic_compiler.passes.resolve import (
    REFERENCE_INTEGRITY_CLAIM,
    resolve_dependency_set,
    verify_reference_integrity,
)

_SPECIMEN = Path("tests/specimens/github-semantics-1a62544e")
_SOURCE_REVISION = "1a62544ea5f3d1a1e7683dfbaa81e5d668f893e3"
_REVISION = f"Quantum-L9/.github@{_SOURCE_REVISION}"
_OWNER = "Quantum-L9/.github"
_STRATEGY_REF = "strategic_cognition_model.yaml#concepts.strategy"
_STRATEGY_DIGEST = (
    "sha256:6d60c4426120045841fb8489456625ae0fe65136045aa039db6fd6a71ed8f14d"
)

# Registry refs follow the canonical source ids declared by semantics/canonical_sources.yaml at the
# recorded revision. The checker itself never depends on this naming: it binds a referenced ledger
# file name to the bound document that self-declares that file as its canonical source.
_LEDGERS = {
    "l9.source/strategic-cognition-model@1": "strategic_cognition_model.yaml",
    "l9.source/authority-model@1": "authority_model.yaml",
    "l9.source/vocabulary@1": "vocabulary.yaml",
    "l9.source/strategic-plan-model@1": "strategic_plan_model.yaml",
    "l9.source/lifecycle@1": "lifecycle.yaml",
}


def _ledger_path(name: str) -> Path:
    return _SPECIMEN / "semantics" / name


def _bind(
    registry: SemanticRegistry,
    ref: str,
    path: Path,
    *,
    revision: str = _REVISION,
    owner: str = _OWNER,
    declared_digest: str | None = None,
    declared_revision: str | None = None,
) -> dict:
    loaded = load_document(path)
    registry.add(
        ref,
        path,
        revision=revision,
        semantic_owner=owner,
        expected_digest=loaded.digest,
    )
    return {
        "ref": ref,
        "revision": declared_revision or revision,
        "digest": declared_digest or loaded.digest,
        "semantic_owner": owner,
    }


def _closure(registry: SemanticRegistry, *, only: set[str] | None = None) -> list[dict]:
    return [
        _bind(registry, ref, _ledger_path(name))
        for ref, name in _LEDGERS.items()
        if only is None or ref in only
    ]


def _mutated_ledger(tmp_path: Path, name: str, mutate) -> Path:
    document = yaml.safe_load(_ledger_path(name).read_text())
    mutate(document)
    path = tmp_path / name
    path.write_text(yaml.safe_dump(document, sort_keys=False, allow_unicode=True))
    return path


def _spec(tmp_path: Path, body: dict) -> tuple[Path, str]:
    path = tmp_path / "subject.yaml"
    path.write_text(
        yaml.safe_dump(
            {
                "schema": "l9.semantic-spec/v1",
                "id": "l9.example/strategy-consumer",
                "revision": "l9.revision/strategy-consumer-1",
                "body": body,
                "dimensions": {},
                "semantic_inputs": [],
            },
            sort_keys=False,
        )
    )
    return path, load_document(path).digest


def _request(
    spec_path: Path,
    spec_digest: str,
    out: Path,
    inputs: list[dict],
    *,
    prior: str | None = None,
) -> CompilationRequest:
    return CompilationRequest(
        str(spec_path),
        "l9.example/strategy-consumer",
        "l9.revision/strategy-consumer-1",
        spec_digest,
        {
            "ref": "l9.compilation/example@1",
            "revision": "version:1",
            "digest": "sha256:" + "a" * 64,
        },
        [
            {
                "id": "a",
                "path": "a.yaml",
                "target_ir_contract": "l9.target-ir/yaml@1",
                "binding_chain": ["yaml/v1"],
            }
        ],
        True,
        inputs,
        "STRUCTURAL",
        str(out),
        prior,
    )


def test_specimen_bytes_match_recorded_provenance():
    record = yaml.safe_load((_SPECIMEN / "SPECIMEN.yaml").read_text())
    assert record["provenance"]["source_revision"] == _SOURCE_REVISION
    carried = {
        p.relative_to(_SPECIMEN).as_posix(): "sha256:"
        + hashlib.sha256(p.read_bytes()).hexdigest()
        for p in _SPECIMEN.rglob("*")
        if p.is_file() and p.name != "SPECIMEN.yaml"
    }
    assert carried == record["files"]
    assert carried["semantics/strategic_cognition_model.yaml"] == _STRATEGY_DIGEST
    # The carried ledgers self-declare the file names the references use; nothing was renamed.
    for name in _LEDGERS.values():
        document = yaml.safe_load(_ledger_path(name).read_text())
        assert document["canonical_source"] == {"format": "yaml", "artifact": name}
        assert document["canonical"] is True
        assert document["authority"]["owner"] == _OWNER


def test_p2_resolved_strategy_ledger_feeds_existing_selector_machinery():
    """Step 1 binding proof: no new field, no new stage. P2 freezes the coordinate, the selector reads it."""
    registry = SemanticRegistry()
    inputs = _closure(registry)
    resolved = resolve_dependency_set({"semantic_inputs": inputs}, registry)

    strategy = next(
        c
        for c in resolved.coordinates
        if c.ref == "l9.source/strategic-cognition-model@1"
    )
    assert strategy == Coordinate(
        "l9.source/strategic-cognition-model@1", _STRATEGY_DIGEST, _REVISION, _OWNER
    )

    concept = select(
        registry.resolve(strategy.ref).loaded.document, "$.concepts.strategy"
    )
    assert set(concept) == {"definition"}
    assert "integrated theory of intended change" in concept["definition"]

    report = verify_reference_integrity({}, resolved, registry)
    assert report.claim == REFERENCE_INTEGRITY_CLAIM
    assert report.semantic_meaning_verified is False
    strategy_refs = [r for r in report.references if r.reference == _STRATEGY_REF]
    assert {(r.holder_ref, r.location) for r in strategy_refs} == {
        ("l9.source/authority-model@1", "$.strategic_authority.strategy_concept_ref"),
        ("l9.source/strategic-plan-model@1", "$.reused_concepts.strategy.concept_ref"),
    }
    for item in strategy_refs:
        assert item.selector == "$.concepts.strategy"
        assert item.target == strategy
    # Every ledger reference held by the carried closure resolves inside the closure.
    assert sorted({r.reference for r in report.references}) == [
        "authority_model.yaml#strategic_authority",
        "authority_model.yaml#strategic_cognition_authority",
        "lifecycle.yaml#lifecycle_relations.supersedes",
        "strategic_cognition_model.yaml#concepts.strategic_intent",
        "strategic_cognition_model.yaml#concepts.strategic_plan",
        _STRATEGY_REF,
        "vocabulary.yaml#stage_rules.reasoning_plane_rule",
        "vocabulary.yaml#terms.objective",
    ]
    assert len(report.references) == 10


def test_subject_declared_strategy_reference_compiles_and_replays_no_change(tmp_path):
    registry = SemanticRegistry()
    inputs = _closure(registry)
    spec_path, spec_digest = _spec(
        tmp_path, {"concept_ref": _STRATEGY_REF, "owned_here": False}
    )
    out = tmp_path / "out"

    compiler = SemanticCompiler()
    first = compiler.compile(
        _request(spec_path, spec_digest, out, inputs), registry=registry
    )
    assert first.status == "succeeded"
    assert "P2.exact_dependency_resolution" in [p.pass_id for p in first.passes]
    assert {c.ref for c in first.semantic_ir.source_coordinates} == set(_LEDGERS)
    receipt_refs = {item["ref"]: item.get("digest") for item in first.receipt.inputs}
    assert receipt_refs["l9.source/strategic-cognition-model@1"] == _STRATEGY_DIGEST

    receipt_path = tmp_path / "receipt.yaml"
    receipt_path.write_text(yaml.safe_dump(asdict(first.receipt), sort_keys=True))
    second = compiler.compile(
        _request(spec_path, spec_digest, out, inputs, prior=str(receipt_path)),
        registry=registry,
    )
    assert second.status == "no_change"
    assert second.provenance["incremental"]["rewritten_outputs"] == []


def test_missing_concept_fails_closed_at_p2(tmp_path):
    registry = SemanticRegistry()
    inputs = _closure(registry)
    spec_path, spec_digest = _spec(
        tmp_path,
        {"concept_ref": "strategic_cognition_model.yaml#concepts.strategic_direction"},
    )
    outcome = SemanticCompiler().compile_outcome(
        _request(spec_path, spec_digest, tmp_path / "out", inputs), registry=registry
    )
    assert isinstance(outcome, CompilationFailure)
    assert outcome.status == "blocked"
    assert outcome.typed_failure == "l9.semantic-compiler.error/UNRESOLVED_REFERENCE"
    assert outcome.failing_pass_ref == "P2.exact_dependency_resolution"
    diagnostics = outcome.diagnostic_coordinates
    assert diagnostics["claim"] == REFERENCE_INTEGRITY_CLAIM
    assert diagnostics["reason"] == "missing_anchor"
    assert diagnostics["holder_ref"] == "$root"
    assert diagnostics["location"] == "$.body.concept_ref"
    assert diagnostics["target_ref"] == "l9.source/strategic-cognition-model@1"
    assert outcome.required_resolution
    assert not (tmp_path / "out" / "a.yaml").exists()


def test_unregistered_source_fails_closed_even_when_the_holder_is_bound(tmp_path):
    # Binding the Strategy ledger alone is not enough: its own references to authority_model.yaml
    # and vocabulary.yaml must also be exact P2 dependencies, or the closure is not resolved.
    registry = SemanticRegistry()
    inputs = _closure(registry, only={"l9.source/strategic-cognition-model@1"})
    with pytest.raises(UnresolvedReference) as caught:
        resolve_dependency_set({"semantic_inputs": inputs}, registry)
    assert caught.value.diagnostics["reason"] == "unregistered_source"
    assert caught.value.diagnostics["ledger"] == "vocabulary.yaml"
    assert (
        caught.value.diagnostics["holder_ref"]
        == "l9.source/strategic-cognition-model@1"
    )


def test_subject_reference_to_unbound_ledger_fails_closed(tmp_path):
    registry = SemanticRegistry()
    inputs = _closure(
        registry,
        only={
            "l9.source/authority-model@1",
            "l9.source/strategic-cognition-model@1",
            "l9.source/vocabulary@1",
        },
    )
    spec_path, spec_digest = _spec(
        tmp_path, {"concept_ref": "strategic_plan_model.yaml#primitives.strategic_goal"}
    )
    outcome = SemanticCompiler().compile_outcome(
        _request(spec_path, spec_digest, tmp_path / "out", inputs), registry=registry
    )
    assert isinstance(outcome, CompilationFailure)
    assert outcome.typed_failure == "l9.semantic-compiler.error/UNRESOLVED_REFERENCE"
    assert outcome.failing_pass_ref == "P2.exact_dependency_resolution"
    assert outcome.diagnostic_coordinates["reason"] == "unregistered_source"
    assert outcome.diagnostic_coordinates["ledger"] == "strategic_plan_model.yaml"


@pytest.mark.parametrize("field", ["digest", "revision"])
def test_incorrect_digest_or_revision_blocks_before_any_reference_is_inspected(
    tmp_path, field
):
    registry = SemanticRegistry()
    inputs = _closure(registry)
    target = next(
        i for i in inputs if i["ref"] == "l9.source/strategic-cognition-model@1"
    )
    target[field] = (
        "sha256:" + "0" * 64
        if field == "digest"
        else "Quantum-L9/.github@0000000000000000000000000000000000000000"
    )
    spec_path, spec_digest = _spec(tmp_path, {"concept_ref": _STRATEGY_REF})
    outcome = SemanticCompiler().compile_outcome(
        _request(spec_path, spec_digest, tmp_path / "out", inputs), registry=registry
    )
    assert isinstance(outcome, CompilationFailure)
    assert outcome.typed_failure == "l9.semantic-compiler.error/REVISION_MISMATCH"
    assert outcome.failing_pass_ref == "P2.exact_dependency_resolution"
    assert "claim" not in outcome.diagnostic_coordinates


def test_incorrect_semantic_owner_cannot_be_accepted(tmp_path):
    # Caller-asserted coordinates agree with each other but contradict the ledger's own
    # self-declared canonical owner. P2's existing owner equality check passes; the reference
    # checker refuses to bind a canonical concept to a source whose owner is misdeclared.
    registry = SemanticRegistry()
    inputs = _closure(
        registry, only={"l9.source/authority-model@1", "l9.source/vocabulary@1"}
    )
    inputs.append(
        _bind(
            registry,
            "l9.source/strategic-cognition-model@1",
            _ledger_path("strategic_cognition_model.yaml"),
            owner="Quantum-L9/l9-semantic-compiler",
        )
    )
    with pytest.raises(RevisionMismatch) as caught:
        resolve_dependency_set({"semantic_inputs": inputs}, registry)
    diagnostics = caught.value.diagnostics
    assert diagnostics["reason"] == "owner_mismatch"
    assert diagnostics["source_ref"] == "l9.source/strategic-cognition-model@1"
    assert diagnostics["resolved_semantic_owner"] == "Quantum-L9/l9-semantic-compiler"
    assert diagnostics["declared_semantic_owner"] == _OWNER


def test_forbidden_ownership_transfer_is_rejected_under_the_owned_here_rule(tmp_path):
    # strategic_plan_model.yaml reuses Strategy with owned_here: false (RC-024, ADR-015/016).
    # Flipping that claim asserts ownership of a concept defined in another canonical ledger.
    def transfer(document):
        document["reused_concepts"]["strategy"]["owned_here"] = True

    registry = SemanticRegistry()
    inputs = _closure(
        registry, only=set(_LEDGERS) - {"l9.source/strategic-plan-model@1"}
    )
    inputs.append(
        _bind(
            registry,
            "l9.source/strategic-plan-model@1",
            _mutated_ledger(tmp_path, "strategic_plan_model.yaml", transfer),
        )
    )
    with pytest.raises(ForbiddenDependency) as caught:
        resolve_dependency_set({"semantic_inputs": inputs}, registry)
    diagnostics = caught.value.diagnostics
    assert diagnostics["reason"] == "ownership_transfer"
    assert diagnostics["reference"] == _STRATEGY_REF
    assert diagnostics["location"] == "$.reused_concepts.strategy.concept_ref"
    assert diagnostics["holder_ledger"] == "strategic_plan_model.yaml"


def test_ambiguous_ledger_binding_is_rejected(tmp_path):
    def retitle(document):
        document["purpose"] = "mutated copy"

    registry = SemanticRegistry()
    inputs = _closure(registry)
    inputs.append(
        _bind(
            registry,
            "l9.source/strategic-cognition-model@1-shadow",
            _mutated_ledger(tmp_path, "strategic_cognition_model.yaml", retitle),
        )
    )
    with pytest.raises(AmbiguousSemantics) as caught:
        resolve_dependency_set({"semantic_inputs": inputs}, registry)
    assert caught.value.diagnostics["reason"] == "ambiguous_source"
    assert sorted(caught.value.diagnostics["candidate_refs"]) == [
        "l9.source/strategic-cognition-model@1",
        "l9.source/strategic-cognition-model@1-shadow",
    ]


def test_null_concept_target_fails_closed(tmp_path):
    def null_strategy(document):
        document["concepts"]["strategy"] = None

    registry = SemanticRegistry()
    inputs = _closure(
        registry, only={"l9.source/authority-model@1", "l9.source/vocabulary@1"}
    )
    inputs.append(
        _bind(
            registry,
            "l9.source/strategic-cognition-model@1",
            _mutated_ledger(tmp_path, "strategic_cognition_model.yaml", null_strategy),
        )
    )
    with pytest.raises(UnresolvedReference) as caught:
        resolve_dependency_set({"semantic_inputs": inputs}, registry)
    assert caught.value.diagnostics["reason"] == "null_anchor_target"


def test_non_canonical_target_is_rejected(tmp_path):
    def demote(document):
        document["canonical"] = False

    registry = SemanticRegistry()
    inputs = _closure(
        registry, only={"l9.source/authority-model@1", "l9.source/vocabulary@1"}
    )
    inputs.append(
        _bind(
            registry,
            "l9.source/strategic-cognition-model@1",
            _mutated_ledger(tmp_path, "strategic_cognition_model.yaml", demote),
        )
    )
    with pytest.raises(UnresolvedReference) as caught:
        resolve_dependency_set({"semantic_inputs": inputs}, registry)
    assert caught.value.diagnostics["reason"] == "target_not_canonical"


@pytest.mark.parametrize(
    "reference",
    [
        "strategic_cognition_model.yaml#concepts[0].strategy",
        "strategic_cognition_model.yaml#",
        "semantics/strategic_cognition_model.yaml#concepts.strategy",
        "strategic_cognition_model.yaml#concepts..strategy",
        # A declared `*_ref` field carrying the `.yaml#` marker is a reference and must fully
        # match the admitted form: whitespace inside the anchor, a trailing newline, or
        # surrounding text are malformed declarations, not prose.
        "strategic_cognition_model.yaml#concepts. strategy",
        "strategic_cognition_model.yaml#concepts.strategy\n",
        "see strategic_cognition_model.yaml#concepts.strategy for the root",
    ],
)
def test_unsupported_reference_forms_fail_closed_instead_of_being_guessed(
    tmp_path, reference
):
    registry = SemanticRegistry()
    inputs = _closure(registry)
    with pytest.raises(UnresolvedReference) as caught:
        resolve_dependency_set(
            {"semantic_inputs": inputs, "concept_ref": reference}, registry
        )
    assert caught.value.diagnostics["reason"] == "unsupported_reference_form"


def test_ordinary_dependency_may_hold_a_canonical_reference_without_ledger_shape(
    tmp_path,
):
    # A downstream product's own semantic input (repository-spec shape: top-level
    # identity.semantic_owner, no authority.owner, no canonical_source) may consume a
    # canonical concept. Its owner was already verified by P2; the ledger shape is
    # required only of the referenced target and of holders that are ledgers themselves.
    consumer = tmp_path / "consumer-spec.yaml"
    consumer.write_text(
        yaml.safe_dump(
            {
                "schema": "l9.semantic-spec/v1",
                "id": "l9.consumer/plan-keeper",
                "revision": "r1",
                "identity": {"semantic_owner": "Quantum-L9/l9-consumer"},
                "strategy": {"concept_ref": _STRATEGY_REF, "owned_here": False},
            },
            sort_keys=False,
        )
    )
    registry = SemanticRegistry()
    inputs = _closure(registry)
    inputs.append(
        _bind(
            registry,
            "l9.consumer/plan-keeper",
            consumer,
            revision="r1",
            owner="Quantum-L9/l9-consumer",
        )
    )
    resolved = resolve_dependency_set({"semantic_inputs": inputs}, registry)
    report = verify_reference_integrity({}, resolved, registry)
    held = [r for r in report.references if r.holder_ref == "l9.consumer/plan-keeper"]
    assert len(held) == 1
    assert held[0].location == "$.strategy.concept_ref"
    assert held[0].target.ref == "l9.source/strategic-cognition-model@1"


def test_noncanonical_holder_compiles_against_strategy_through_the_full_pipeline(
    tmp_path,
):
    # Same consumer shape as above, driven through compile(): the ordinary holder is a P2
    # input with no authority.owner, the subject declares nothing, and the result succeeds.
    consumer = tmp_path / "consumer-spec.yaml"
    consumer.write_text(
        yaml.safe_dump(
            {
                "schema": "l9.semantic-spec/v1",
                "id": "l9.consumer/plan-keeper",
                "revision": "r1",
                "identity": {"semantic_owner": "Quantum-L9/l9-consumer"},
                "strategy": {"concept_ref": _STRATEGY_REF, "owned_here": False},
            },
            sort_keys=False,
        )
    )
    registry = SemanticRegistry()
    inputs = _closure(registry)
    inputs.append(
        _bind(
            registry,
            "l9.consumer/plan-keeper",
            consumer,
            revision="r1",
            owner="Quantum-L9/l9-consumer",
        )
    )
    spec_path, spec_digest = _spec(tmp_path, {"greeting": "hello"})
    result = SemanticCompiler().compile(
        _request(spec_path, spec_digest, tmp_path / "out", inputs), registry=registry
    )
    assert result.status == "succeeded"
    assert "l9.consumer/plan-keeper" in {
        c.ref for c in result.semantic_ir.source_coordinates
    }


def test_malformed_concept_ref_with_whitespace_fails_closed_at_p2(tmp_path):
    registry = SemanticRegistry()
    inputs = _closure(registry)
    spec_path, spec_digest = _spec(
        tmp_path, {"concept_ref": "strategic_cognition_model.yaml#concepts. strategy"}
    )
    outcome = SemanticCompiler().compile_outcome(
        _request(spec_path, spec_digest, tmp_path / "out", inputs), registry=registry
    )
    assert isinstance(outcome, CompilationFailure)
    assert outcome.typed_failure == "l9.semantic-compiler.error/UNRESOLVED_REFERENCE"
    assert outcome.failing_pass_ref == "P2.exact_dependency_resolution"
    assert outcome.diagnostic_coordinates["reason"] == "unsupported_reference_form"
    assert outcome.diagnostic_coordinates["location"] == "$.body.concept_ref"
    assert not (tmp_path / "out" / "a.yaml").exists()


def test_literal_strings_resembling_references_are_not_interpreted(tmp_path):
    # Only `*_ref` fields are declared references. Reference-shaped strings under other
    # keys or inside lists are literal content: they are neither resolved nor rejected,
    # even when they name a ledger that is not bound or an anchor that does not exist.
    body = {
        "note": "strategic_cognition_model.yaml#concepts.strategy",
        "description": "see unbound_ledger.yaml#nowhere. at all",
        "examples": ["other.yaml#missing", {"nested": "vocabulary.yaml#terms.nope"}],
        "reference_text": "strategic_cognition_model.yaml#concepts. strategy",
    }
    registry = SemanticRegistry()
    inputs = _closure(registry)
    resolved = resolve_dependency_set({"semantic_inputs": inputs, **body}, registry)
    report = verify_reference_integrity(body, resolved, registry)
    assert [r.holder_ref for r in report.references if r.holder_ref == "$root"] == []
    assert len(report.references) == 10

    spec_path, spec_digest = _spec(tmp_path, body)
    compiler = SemanticCompiler()
    first = compiler.compile(
        _request(spec_path, spec_digest, tmp_path / "out", inputs), registry=registry
    )
    assert first.status == "succeeded"
    rendered = yaml.safe_load((tmp_path / "out" / "a.yaml").read_text())
    assert rendered["body"] == body
    receipt_path = tmp_path / "receipt.yaml"
    receipt_path.write_text(yaml.safe_dump(asdict(first.receipt), sort_keys=True))
    second = compiler.compile(
        _request(
            spec_path, spec_digest, tmp_path / "out", inputs, prior=str(receipt_path)
        ),
        registry=registry,
    )
    assert second.status == "no_change"


def test_ledger_holder_must_agree_with_its_own_coordinate_owner(tmp_path):
    # authority_model.yaml holds the Strategy reference and self-declares its owner; binding
    # it under a different owner is refused on the holder side before the target is read.
    registry = SemanticRegistry()
    inputs = _closure(
        registry,
        only={"l9.source/strategic-cognition-model@1", "l9.source/vocabulary@1"},
    )
    inputs.append(
        _bind(
            registry,
            "l9.source/authority-model@1",
            _ledger_path("authority_model.yaml"),
            owner="Quantum-L9/l9-semantic-compiler",
        )
    )
    with pytest.raises(RevisionMismatch) as caught:
        resolve_dependency_set({"semantic_inputs": inputs}, registry)
    assert caught.value.diagnostics["reason"] == "owner_mismatch"
    assert caught.value.diagnostics["source_ref"] == "l9.source/authority-model@1"
    assert caught.value.diagnostics["holder_ref"] == "l9.source/authority-model@1"


def test_dependency_cycle_detection_is_preserved(tmp_path):
    a = tmp_path / "a.yaml"
    b = tmp_path / "b.yaml"
    b_placeholder = "sha256:" + "0" * 64
    a.write_text(
        yaml.safe_dump(
            {
                "schema": "l9.semantic-spec/v1",
                "id": "l9.dep/a",
                "revision": "r1",
                "semantic_inputs": [
                    {
                        "ref": "l9.dep/b",
                        "revision": "r1",
                        "digest": b_placeholder,
                        "semantic_owner": "o",
                    }
                ],
            }
        )
    )
    a_digest = load_document(a).digest
    b.write_text(
        yaml.safe_dump(
            {
                "schema": "l9.semantic-spec/v1",
                "id": "l9.dep/b",
                "revision": "r1",
                "semantic_inputs": [
                    {
                        "ref": "l9.dep/a",
                        "revision": "r1",
                        "digest": a_digest,
                        "semantic_owner": "o",
                    }
                ],
            }
        )
    )
    b_digest = load_document(b).digest
    a.write_text(a.read_text().replace(b_placeholder, b_digest))
    a_digest = load_document(a).digest
    registry = SemanticRegistry()
    registry.add("l9.dep/a", a, revision="r1", semantic_owner="o")
    registry.add("l9.dep/b", b, revision="r1", semantic_owner="o")
    with pytest.raises(DependencyCycle):
        resolve_dependency_set(
            {
                "semantic_inputs": [
                    {
                        "ref": "l9.dep/a",
                        "revision": "r1",
                        "digest": a_digest,
                        "semantic_owner": "o",
                    }
                ]
            },
            registry,
        )


def test_structural_pass_does_not_claim_semantic_completeness(tmp_path):
    """The v3.17.0 Strategy defect (a circular 'strategic direction' root) is a natural-language
    property. The checker accepts a ledger carrying it, and says so: this is outside proved coverage."""

    def make_circular(document):
        document["concepts"]["strategy"]["definition"] = (
            "The maintained strategic direction of the Strategic Plan."
        )

    registry = SemanticRegistry()
    inputs = _closure(
        registry, only={"l9.source/authority-model@1", "l9.source/vocabulary@1"}
    )
    inputs.append(
        _bind(
            registry,
            "l9.source/strategic-cognition-model@1",
            _mutated_ledger(tmp_path, "strategic_cognition_model.yaml", make_circular),
        )
    )
    resolved = resolve_dependency_set({"semantic_inputs": inputs}, registry)
    report = verify_reference_integrity({}, resolved, registry)
    assert any(r.reference == _STRATEGY_REF for r in report.references)
    assert report.semantic_meaning_verified is False
    circular = select(
        registry.resolve("l9.source/strategic-cognition-model@1").loaded.document,
        "$.concepts.strategy",
    )
    assert "strategic direction" in circular["definition"]

    # The pre-correction authority_model (Quantum-L9/.github@b0424175, once the compiler's admitted
    # copy) names the detailed model with a bare file name and declares no concept reference at all.
    # The checker finds nothing to resolve there, so it proves nothing about whether a Strategy root
    # exists: absence of a reference is not evidence of a definition. The compiler now admits the
    # corrected ledger, so the legacy one is rebuilt here by reverting exactly the canonical
    # correction, and is proven to be that ledger by its recorded semantic digest.
    from l9_semantic_compiler.engine.canonical import digest

    legacy = yaml.safe_load(
        Path("authority/admitted/.github/authority_model.yaml").read_text()
    )
    legacy.pop("strategic_authority")
    legacy["strategic_cognition_authority"]["strategic_plan_authority_source"] = (
        "explicitly_granted_strategic_authority"
    )
    assert digest(legacy) == (
        "sha256:1c5b075e91c910407ed88d2f4dd83a66b1cd8018e42a08b29ec4a95017c5bb1a"
    )
    assert (
        legacy["strategic_cognition_authority"]["detailed_model"]
        == "strategic_cognition_model.yaml"
    )
    assert "strategy_concept_ref" not in legacy.get("strategic_authority", {})
    legacy_path = tmp_path / "authority_model.yaml"
    legacy_path.write_text(yaml.safe_dump(legacy, sort_keys=False, allow_unicode=True))
    legacy_registry = SemanticRegistry()
    legacy_inputs = [
        _bind(
            legacy_registry,
            "l9.source/authority-model@1",
            legacy_path,
            revision="Quantum-L9/.github@b0424175374a99f53a41716f7e079d6426967886",
        )
    ]
    legacy_resolved = resolve_dependency_set(
        {"semantic_inputs": legacy_inputs}, legacy_registry
    )
    assert (
        verify_reference_integrity({}, legacy_resolved, legacy_registry).references
        == ()
    )

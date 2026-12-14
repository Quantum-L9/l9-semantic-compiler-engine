"""SCE-A3 (CONSTELLATION-ADVANCE MC-M09): one bounded continuation witness.

Question: can interrupted compiler work resume independently of the session, account or provider
that started it? This witness uses the only continuation machinery the compiler actually executes:
its own staged compilation (``l9.workflow/semantic-compilation``, ``engine/stages.py``). That means
content-addressed stage checkpoints with stage receipts under a durable ``store_root``, the reuse
of P3-P10, and the ``recovery_frontier`` report.

It does NOT witness product workflow continuation. A product WorkflowSpec is validated and carried
as a raw payload in ``l9.workflow-ir/v1`` (``product/compiler.py`` ``workflow_ir``). No runtime
evaluator exists, so nothing here pretends to resume a product workflow
(``docs/campaigns/CONSTELLATION-ADVANCE/evidence/SCE-A2-workflow-continuation.md``).

The "session" is modelled as a fresh ``SemanticCompiler`` instance with a fresh attempt identity.
Only the durable store is shared between sessions: no in-memory state, environment or account
identity is shared. The smallest existing fixture is ``examples/semantic-spec.yaml`` with a yaml
and a json output, the same request ``tests/test_recovery.py`` uses.
"""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from l9_semantic_compiler.engine import compiler as compiler_module
from l9_semantic_compiler.engine.compiler import CompilationRequest, SemanticCompiler
from l9_semantic_compiler.engine.errors import InternalFailure
from l9_semantic_compiler.engine.loader import load_document
from l9_semantic_compiler.engine.models import CompilationFailure
from l9_semantic_compiler.engine.registry import SemanticRegistry
from l9_semantic_compiler.engine.stages import REUSABLE_STAGE_REFS

SPEC = "examples/semantic-spec.yaml"


def _request(out: Path, *, store: Path, mode: str) -> CompilationRequest:
    loaded = load_document(SPEC)
    return CompilationRequest(
        SPEC,
        "l9.example/hello",
        "l9.revision/example-1",
        loaded.digest,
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
            },
            {
                "id": "b",
                "path": "b.json",
                "target_ir_contract": "l9.target-ir/json@1",
                "binding_chain": ["json/v1"],
            },
        ],
        True,
        [],
        "STRUCTURAL",
        str(out),
        None,
        None,
        {"enabled": True, "mode": mode, "store_root": str(store)},
    )


def _stage_digests(result) -> dict[str, str]:
    return {
        item["stage_ref"]: item["checkpoint_digest"]
        for item in result.provenance["recovery"]["candidate_status"]
        if item["status"]
        in {"current_receipted", "current_nonreusable", "reused_current"}
    }


def _outputs(out: Path) -> dict[str, bytes]:
    return {name: (out / name).read_bytes() for name in ("a.yaml", "b.json")}


def _interrupted(out: Path, store: Path, monkeypatch) -> CompilationFailure:
    """A first session that dies at P11 rendering, after P3-P10 are checkpointed."""

    def interrupted(**_kwargs):
        raise OSError("simulated interruption at render (session lost)")

    with monkeypatch.context() as patch:
        patch.setattr(compiler_module, "_render_transactionally", interrupted)
        outcome = SemanticCompiler().compile_outcome(
            _request(out, store=store, mode="record_only"),
            registry=SemanticRegistry(),
        )
    assert isinstance(outcome, CompilationFailure)
    return outcome


# 1. Deterministic realization: identical digests twice, in independent stores.
def test_realization_is_deterministic_across_independent_stores(tmp_path):
    import shutil

    out = tmp_path / "out"
    first = SemanticCompiler().compile(
        _request(out, store=tmp_path / "s1", mode="record_only"),
        registry=SemanticRegistry(),
    )
    first_outputs = _outputs(out)
    shutil.rmtree(out)
    second = SemanticCompiler().compile(
        _request(out, store=tmp_path / "s2", mode="record_only"),
        registry=SemanticRegistry(),
    )
    assert _stage_digests(first) == _stage_digests(second)
    assert _outputs(out) == first_outputs
    assert first.receipt.receipt_digest == second.receipt.receipt_digest


def test_reusable_stages_do_not_depend_on_where_outputs_are_written(tmp_path):
    """P3-P10 evidence is location-independent, so it can serve a successor writing elsewhere.

    P11 onward (render, reference interpretation, observation, equivalence) binds the output root
    by design, so those checkpoints differ between output locations.
    """
    first = SemanticCompiler().compile(
        _request(tmp_path / "out1", store=tmp_path / "s1", mode="record_only"),
        registry=SemanticRegistry(),
    )
    second = SemanticCompiler().compile(
        _request(tmp_path / "out2", store=tmp_path / "s2", mode="record_only"),
        registry=SemanticRegistry(),
    )
    one, two = _stage_digests(first), _stage_digests(second)
    assert {s: one[s] for s in REUSABLE_STAGE_REFS} == {
        s: two[s] for s in REUSABLE_STAGE_REFS
    }
    assert _outputs(tmp_path / "out1") == _outputs(tmp_path / "out2")
    assert {s for s in one if one[s] != two.get(s)} <= {
        "P10.5.effective_change_detection",
        "P11.rendering",
        "P12.structural_validation",
        "P13.reference_interpretation",
        "P14.target_observation",
        "P15.semantic_equivalence",
        "P16.receipt_and_provenance",
    }


# 2. Interruption: completed history is durable, nothing partial is published, and the frontier
#    names where a successor may continue.
def test_interruption_leaves_durable_checkpoints_and_no_partial_output(
    tmp_path, monkeypatch
):
    store, out = tmp_path / "store", tmp_path / "out"
    failure = _interrupted(out, store, monkeypatch)
    assert not (out / "a.yaml").exists() and not (out / "b.json").exists()
    recovery = failure.diagnostic_coordinates["recovery"]
    frontier = recovery["recovery_frontier"]
    assert frontier["deepest_reusable_stage_ref"] == "P10.artifact_planning"
    assert frontier["authoritative_reuse_eligible"] is True
    assert recovery["cache_grants_authority"] is False
    objects = [
        yaml.safe_load(p.read_text()) for p in (store / "objects").glob("*.yaml")
    ]
    assert {d["stage_ref"] for d in objects if d.get("reusable")} == REUSABLE_STAGE_REFS


# 3-4, 7. Restore from durable refs in a new session, reuse valid evidence, and reach the same
#    successor as an uninterrupted run.
def test_new_session_restores_from_durable_store_and_reaches_the_same_successor(
    tmp_path, monkeypatch
):
    baseline = SemanticCompiler().compile(
        _request(tmp_path / "base", store=tmp_path / "base-store", mode="record_only"),
        registry=SemanticRegistry(),
    )

    store, out = tmp_path / "store", tmp_path / "out"
    failure = _interrupted(out, store, monkeypatch)
    first_attempt = failure.diagnostic_coordinates["recovery"]["attempt_identity"]
    history = {p.name: p.read_bytes() for p in (store / "objects").glob("*.yaml")}

    successor = SemanticCompiler().compile(
        _request(out, store=store, mode="reuse"), registry=SemanticRegistry()
    )
    report = successor.provenance["recovery"]
    assert report["attempt_identity"] != first_attempt
    assert set(report["reused_stage_refs"]) == REUSABLE_STAGE_REFS
    assert report["stage_reuse_count"] == len(REUSABLE_STAGE_REFS)
    restored = _stage_digests(successor)
    for stage in REUSABLE_STAGE_REFS:
        assert restored[stage] == _stage_digests(baseline)[stage]
    for name, payload in history.items():
        assert (store / "objects" / name).read_bytes() == payload
    assert _outputs(out) == _outputs(tmp_path / "base")
    assert successor.receipt.receipt_digest == baseline.receipt.receipt_digest


# 5. Selective invalidation after one input change: only the dependents of the changed binding
#    are recomputed. P3-P7 are reused, P8-P10 are not.
def test_one_binding_change_invalidates_only_its_dependents(tmp_path):
    from l9_semantic_compiler.passes.bind import DEFAULT_BINDINGS_PATH

    store, out = tmp_path / "store", tmp_path / "out"
    SemanticCompiler().compile(
        _request(out, store=store, mode="record_only"), registry=SemanticRegistry()
    )
    before = _outputs(out)
    bindings = yaml.safe_load(DEFAULT_BINDINGS_PATH.read_text())
    for binding in bindings["bindings"]:
        if binding["id"] == "json/v1":
            binding["projection"] = {"shape": {"changed": {"$literal": True}}}
    changed = tmp_path / "bindings.yaml"
    changed.write_text(yaml.safe_dump(bindings, sort_keys=False))
    successor = SemanticCompiler(bindings_path=changed).compile(
        _request(out, store=store, mode="reuse"), registry=SemanticRegistry()
    )
    reused = set(successor.provenance["recovery"]["reused_stage_refs"])
    assert reused == {
        "P3.type_and_dimension_checking",
        "P4.canonical_normalization",
        "P5.domain_calculus_expansion",
        "P6.semantic_ir_construction",
        "P7.dependency_graph_construction",
    }
    after = _outputs(out)
    assert after["a.yaml"] == before["a.yaml"]
    assert after["b.json"] != before["b.json"]


# 6a. Refusal on corrupted evidence: a checkpoint whose bytes no longer match its digest is
#     refused, never consumed.
def test_corrupted_evidence_is_refused(tmp_path, monkeypatch):
    store, out = tmp_path / "store", tmp_path / "out"
    _interrupted(out, store, monkeypatch)
    path = next(
        p
        for p in (store / "objects").glob("*.yaml")
        if yaml.safe_load(p.read_text()).get("reusable")
    )
    document = yaml.safe_load(path.read_text())
    document["output_payload"] = {"tampered": True}
    path.write_text(yaml.safe_dump(document, sort_keys=True))
    with pytest.raises(InternalFailure, match="checkpoint"):
        SemanticCompiler().compile(
            _request(out, store=store, mode="reuse"), registry=SemanticRegistry()
        )


# 6b. Stale evidence (the governing authority changed) is not consumed. Named limitation: it is
#     skipped and recomputed, not refused.
def test_stale_evidence_after_authority_change_is_not_consumed(tmp_path, monkeypatch):
    store, out = tmp_path / "store", tmp_path / "out"
    _interrupted(out, store, monkeypatch)
    successor = SemanticCompiler(
        authority_revision="assumed-admitted-semantic-compiler-foundation@2"
    ).compile(_request(out, store=store, mode="reuse"), registry=SemanticRegistry())
    report = successor.provenance["recovery"]
    assert report["stage_reuse"] is False
    assert report["reused_stage_refs"] == []


# 6c. Missing evidence: with the durable store gone, nothing is restored, and the successor
#     recomputes to the same result.
def test_missing_evidence_restores_nothing_and_recomputes(tmp_path, monkeypatch):
    store, out = tmp_path / "store", tmp_path / "out"
    _interrupted(out, store, monkeypatch)
    successor = SemanticCompiler().compile(
        _request(out, store=tmp_path / "empty-store", mode="reuse"),
        registry=SemanticRegistry(),
    )
    report = successor.provenance["recovery"]
    assert report["stage_reuse"] is False
    assert report["stage_reuse_count"] == 0


# --- The State subject (MC-M12: one realized subject for the coupled loop) -----------------------
#
# The product realization path (``birth-closure`` and ``node-build``) has no stage checkpoint store:
# ``resume_profile`` exists only on ``SemanticCompiler`` requests. On this path continuation is
# deterministic recomputation from digest-bound inputs (limitation L9 in the evidence record).
# These tests witness what that path does guarantee for the State specimen
# ``tests/specimens/l9-state-354a177``, prepared offline exactly as
# ``tests/test_harness_data_files.py`` does: a successor session reaches a byte-identical closure, and
# one input change moves exactly the artifacts that depend on it.


def _state_closure(base: Path) -> dict[str, bytes]:
    from test_fixture_ir_v2 import _birth
    from test_harness_data_files import _prepared

    root = _prepared(base / "src")
    _birth(root, base / "out")
    tree = base / "out" / "conformance"
    return {
        str(p.relative_to(tree)): p.read_bytes()
        for p in sorted(tree.rglob("*"))
        if p.is_file()
    }


def test_state_successor_session_reaches_a_byte_identical_closure(tmp_path):
    first = _state_closure(tmp_path / "session-1")
    second = _state_closure(tmp_path / "session-2")
    assert first.keys() == second.keys()
    assert first == second


def test_state_one_input_change_moves_its_dependents_and_nothing_stale_survives(
    tmp_path,
):
    import json

    from test_fixture_ir_v2 import _birth, _declare_fixture_v2
    from test_harness_data_files import _prepared

    before = _state_closure(tmp_path / "before")
    root = _prepared(tmp_path / "after" / "src")
    _declare_fixture_v2(
        root
    )  # one semantic input change: the fixture document declares v2
    _birth(root, tmp_path / "after" / "out")
    tree = tmp_path / "after" / "out" / "conformance"
    after = {
        str(p.relative_to(tree)): p.read_bytes()
        for p in sorted(tree.rglob("*"))
        if p.is_file()
    }
    assert after.keys() == before.keys()
    changed = {name for name in before if before[name] != after[name]}
    # The fixture IR and the closure record bind the changed input, so they must move.
    assert {"fixture-ir.json", "closure.json"} <= changed
    old = json.loads(before["closure.json"])
    new = json.loads(after["closure.json"])
    assert new["fixture_ir_digest"] != old["fixture_ir_digest"]
    assert (
        new["product_manifest_closure_digest"] != old["product_manifest_closure_digest"]
    )
    # Nothing in the new closure still binds the old product closure: no stale evidence survives.
    stale = old["product_manifest_closure_digest"].encode()
    assert not [name for name, payload in after.items() if stale in payload]

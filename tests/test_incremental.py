from dataclasses import asdict, replace
from pathlib import Path

import pytest
import yaml

from l9_semantic_compiler.engine.canonical import digest
from l9_semantic_compiler.engine.compiler import CompilationRequest, SemanticCompiler
from l9_semantic_compiler.engine.errors import SemanticDivergence
from l9_semantic_compiler.engine.loader import load_document
from l9_semantic_compiler.engine.registry import SemanticRegistry
from l9_semantic_compiler.passes.bind import DEFAULT_BINDINGS_PATH
from l9_semantic_compiler.passes.observe import observation_profile_digest
from l9_semantic_compiler.passes.resolve import resolve_dependency_set


def _request(tmp_path, *, prior=None, semantic_inputs=None):
    loaded = load_document("examples/semantic-spec.yaml")
    return CompilationRequest(
        "examples/semantic-spec.yaml",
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
        semantic_inputs or [],
        "STRUCTURAL",
        str(tmp_path),
        prior,
    )


def _write_receipt(path: Path, result) -> Path:
    path.write_text(yaml.safe_dump(asdict(result.receipt), sort_keys=True))
    return path


def test_recursive_dependency_set_is_resolved_once(tmp_path):
    dep_b = tmp_path / "b.yaml"
    dep_b.write_text("schema: l9.semantic-spec/v1\nid: l9.dep/b\nrevision: r1\n")
    b = load_document(dep_b)
    dep_a = tmp_path / "a.yaml"
    dep_a.write_text(
        yaml.safe_dump(
            {
                "schema": "l9.semantic-spec/v1",
                "id": "l9.dep/a",
                "revision": "r1",
                "semantic_inputs": [
                    {
                        "ref": "l9.dep/b",
                        "revision": "r1",
                        "digest": b.digest,
                        "semantic_owner": "test-owner",
                    }
                ],
            },
            sort_keys=True,
        )
    )
    a = load_document(dep_a)
    registry = SemanticRegistry()
    registry.add(
        "l9.dep/a",
        dep_a,
        revision="r1",
        semantic_owner="test-owner",
        expected_digest=a.digest,
    )
    registry.add(
        "l9.dep/b",
        dep_b,
        revision="r1",
        semantic_owner="test-owner",
        expected_digest=b.digest,
    )
    resolved = resolve_dependency_set(
        {
            "semantic_inputs": [
                {
                    "ref": "l9.dep/a",
                    "revision": "r1",
                    "digest": a.digest,
                    "semantic_owner": "test-owner",
                }
            ]
        },
        registry,
    )
    assert tuple(c.ref for c in resolved.coordinates) == ("l9.dep/a", "l9.dep/b")
    assert resolved.root_dependencies == ("l9.dep/a",)
    assert resolved.edges == (("l9.dep/a", "l9.dep/b"),)


def test_binding_change_invalidates_only_output_using_binding(tmp_path):
    first = SemanticCompiler().compile(_request(tmp_path), registry=SemanticRegistry())
    receipt = _write_receipt(tmp_path / "receipt.yaml", first)
    a_before = (tmp_path / "a.yaml").stat().st_mtime_ns
    b_before = (tmp_path / "b.json").read_bytes()

    bindings = yaml.safe_load(DEFAULT_BINDINGS_PATH.read_text())
    for binding in bindings["bindings"]:
        if binding["id"] == "json/v1":
            binding["projection"] = {"shape": {"changed": {"$literal": True}}}
    changed_bindings = tmp_path / "bindings.yaml"
    changed_bindings.write_text(yaml.safe_dump(bindings, sort_keys=True))

    second = SemanticCompiler(bindings_path=changed_bindings).compile(
        _request(tmp_path, prior=str(receipt)),
        registry=SemanticRegistry(),
    )
    assert second.status == "succeeded"
    assert (
        second.provenance["incremental"]["reason"] == "output_binding_or_plan_changed"
    )
    assert second.provenance["incremental"]["affected_outputs"] == ["b.json"]
    assert second.provenance["incremental"]["rewritten_outputs"] == ["b.json"]
    assert (tmp_path / "a.yaml").stat().st_mtime_ns == a_before
    assert (tmp_path / "b.json").read_bytes() != b_before


def test_missing_output_recompiles_only_missing_artifact(tmp_path):
    first = SemanticCompiler().compile(_request(tmp_path), registry=SemanticRegistry())
    receipt = _write_receipt(tmp_path / "receipt.yaml", first)
    a_before = (tmp_path / "a.yaml").stat().st_mtime_ns
    (tmp_path / "b.json").unlink()
    second = SemanticCompiler().compile(
        _request(tmp_path, prior=str(receipt)), registry=SemanticRegistry()
    )
    assert second.status == "succeeded"
    assert (
        second.provenance["incremental"]["reason"] == "compiled_output_missing_or_stale"
    )
    assert second.provenance["incremental"]["affected_outputs"] == ["b.json"]
    assert second.provenance["incremental"]["rewritten_outputs"] == ["b.json"]
    assert (tmp_path / "a.yaml").stat().st_mtime_ns == a_before
    assert (tmp_path / "b.json").exists()


def _dependency_registry(tmp_path: Path, payload: str):
    b_path = tmp_path / "dep-b.yaml"
    b_path.write_text(
        f"schema: l9.semantic-spec/v1\nid: l9.dep/b\nrevision: r1\nvalue: {payload}\n"
    )
    b = load_document(b_path)
    a_path = tmp_path / "dep-a.yaml"
    a_path.write_text(
        yaml.safe_dump(
            {
                "schema": "l9.semantic-spec/v1",
                "id": "l9.dep/a",
                "revision": "r1",
                "semantic_inputs": [
                    {
                        "ref": "l9.dep/b",
                        "revision": "r1",
                        "digest": b.digest,
                        "semantic_owner": "test-owner",
                    }
                ],
            },
            sort_keys=True,
        )
    )
    a = load_document(a_path)
    registry = SemanticRegistry()
    registry.add(
        "l9.dep/a",
        a_path,
        revision="r1",
        semantic_owner="test-owner",
        expected_digest=a.digest,
    )
    registry.add(
        "l9.dep/b",
        b_path,
        revision="r1",
        semantic_owner="test-owner",
        expected_digest=b.digest,
    )
    return registry, a.digest


def test_changed_transitive_dependency_invalidates_subject_outputs(tmp_path):
    dep_root = tmp_path / "deps"
    dep_root.mkdir()
    reg1, a1 = _dependency_registry(dep_root, "one")
    outputs = tmp_path / "out"
    first = SemanticCompiler().compile(
        _request(
            outputs,
            semantic_inputs=[
                {
                    "ref": "l9.dep/a",
                    "revision": "r1",
                    "digest": a1,
                    "semantic_owner": "test-owner",
                }
            ],
        ),
        registry=reg1,
    )
    receipt = _write_receipt(outputs / "receipt.yaml", first)

    reg2, a2 = _dependency_registry(dep_root, "two")
    second = SemanticCompiler().compile(
        _request(
            outputs,
            prior=str(receipt),
            semantic_inputs=[
                {
                    "ref": "l9.dep/a",
                    "revision": "r1",
                    "digest": a2,
                    "semantic_owner": "test-owner",
                }
            ],
        ),
        registry=reg2,
    )
    assert second.status == "succeeded"
    inc = second.provenance["incremental"]
    assert inc["reason"] == "semantic_inputs_changed"
    assert inc["affected_outputs"] == ["a.yaml", "b.json"]
    assert set(inc["changed_dependency_refs"]) == {"l9.dep/a", "l9.dep/b"}
    assert set(x["ref"] for x in second.receipt.inputs) >= {"l9.dep/a", "l9.dep/b"}


def test_stage_reuse_is_disabled_without_resume_profile(tmp_path):
    result = SemanticCompiler().compile(_request(tmp_path), registry=SemanticRegistry())
    inc = result.provenance["incremental"]
    assert inc["stage_reuse"] is False
    assert inc["stage_reuse_count"] == 0
    assert inc["reused_stage_refs"] == []


# --- a prior receipt lends its verdict only to the compilation it states -----------------------


def _compile(request, *, version=None):
    compiler = SemanticCompiler()
    if version is not None:
        compiler.version = version
    return compiler.compile(request, registry=SemanticRegistry())


@pytest.fixture
def prior(tmp_path):
    """A compiled set, its receipt, and how to offer that receipt (or a changed one) again."""
    out = tmp_path / "out"
    receipt = _write_receipt(tmp_path / "receipt.yaml", _compile(_request(out)))

    def offer(change=None, **fields):
        path = receipt
        if change is not None:
            document = yaml.safe_load(receipt.read_text())
            change(document)
            del document["receipt_digest"]
            document["receipt_digest"] = digest(document)
            path = tmp_path / "changed.yaml"
            path.write_text(yaml.safe_dump(document))
        return replace(_request(out, prior=str(path)), **fields)

    assert _compile(offer()).status == "no_change"
    return offer


def _verified_again(result, reason: str) -> dict:
    assert result.status == "succeeded"
    assert result.provenance.get("no_change") is None
    assert result.provenance["incremental"]["reason"] == reason
    assert result.receipt.verification_basis["semantic_equivalence"]["result"] == "PASS"
    assert result.receipt.verification_basis["incremental_reason"] == reason
    return result.provenance["incremental"]


def test_a_verdict_is_not_inherited_from_another_compiler(prior, tmp_path):
    result = _compile(prior(), version="99.0.0")
    incremental = _verified_again(result, "compiler_version_changed")
    assert incremental["affected_outputs"] == ["a.yaml", "b.json"]
    newer = _write_receipt(tmp_path / "newer.yaml", result)
    again = replace(prior(), prior_receipt_path=str(newer))
    assert _compile(again, version="99.0.0").status == "no_change"


def test_a_verdict_is_not_inherited_from_another_equivalence_mode(prior):
    incremental = _verified_again(
        _compile(prior(equivalence_mode="EXACT")), "equivalence_mode_changed"
    )
    # Only the judgement changes; the files are what they were.
    assert incremental["rewritten_outputs"] == []
    # The older spelling of the same mode is the same mode.
    assert _compile(prior(equivalence_mode="STRUCTURLL")).status == "no_change"


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        (
            lambda r: r["producer_identity"].pop("version"),
            "prior_receipt_missing_compiler_version",
        ),
        (
            lambda r: r["verification_basis"].pop("semantic_equivalence"),
            "prior_receipt_missing_equivalence_mode",
        ),
        (
            lambda r: r["verification_basis"]["semantic_equivalence"].pop(
                "equivalence_mode"
            ),
            "prior_receipt_missing_equivalence_mode",
        ),
    ],
)
def test_a_receipt_that_does_not_state_its_judge_is_not_current(prior, change, reason):
    _verified_again(_compile(prior(change)), reason)


def test_a_verdict_is_inherited_only_for_the_bytes_and_inputs_it_judged(prior):
    def other_bytes(receipt):
        stated = receipt["governing_coordinates"]["incremental"]
        stated["output_content_digests"]["a.yaml"] = "sha256:" + "0" * 64

    incremental = _verified_again(
        _compile(prior(other_bytes)), "output_binding_or_plan_changed"
    )
    assert incremental["affected_outputs"] == ["a.yaml"]
    # A field of the requested output that no fingerprint holds, yet the receipt states it.
    outputs = [dict(out) for out in prior().outputs]
    outputs[0]["variables"] = {"unused": 1}
    _verified_again(_compile(prior(outputs=outputs)), "receipt_inputs_changed")


def test_a_no_change_receipt_states_its_judge_and_lends_the_verdict_on(prior, tmp_path):
    unchanged = _compile(prior())
    basis = unchanged.receipt.verification_basis["semantic_equivalence"]
    assert (basis["result"], basis["equivalence_mode"]) == (
        "NOT_EXECUTED",
        "STRUCTURAL",
    )
    second = _write_receipt(tmp_path / "second.yaml", unchanged)
    assert _compile(prior(prior_receipt_path=str(second))).status == "no_change"
    changed = prior(prior_receipt_path=str(second), equivalence_mode="EXACT")
    _verified_again(_compile(changed), "equivalence_mode_changed")


def _filesystem_profile() -> dict:
    profile = {"ref": "l9.example/observation@1", "observer": "filesystem/v1"}
    return {**profile, "digest": observation_profile_digest(profile)}


@pytest.mark.parametrize("before", [None, _filesystem_profile()])
def test_a_missing_output_is_written_when_only_the_judgement_changed(tmp_path, before):
    """The planner called it preserved, so the compilation succeeded without the file."""
    out = tmp_path / "out"
    first = _compile(replace(_request(out), target_observation_profile=before))
    receipt = _write_receipt(tmp_path / "receipt.yaml", first)
    lost = out / "b.json"
    kept = lost.read_bytes()
    lost.unlink()
    after = _filesystem_profile() if before is None else None
    request = _request(out, prior=str(receipt))
    result = _compile(replace(request, target_observation_profile=after))
    incremental = _verified_again(result, "verification_profile_changed")
    assert lost.read_bytes() == kept
    assert incremental["affected_outputs"] == ["b.json"]
    assert incremental["reused_outputs"] == ["a.yaml"]


@pytest.mark.parametrize("mode", ["NONSENSE", "", None, ["EXACT"]])
def test_an_unknown_mode_is_refused_before_anything_is_reused_or_written(
    prior, tmp_path, mode
):
    with pytest.raises(SemanticDivergence, match="unsupported equivalence mode"):
        _compile(prior(equivalence_mode=mode))
    resume = {
        "enabled": True,
        "mode": "reuse",
        "store_root": str(tmp_path / "ledger"),
    }
    fresh = replace(
        _request(tmp_path / "fresh"), equivalence_mode=mode, resume_profile=resume
    )
    for _ in range(2):
        outcome = SemanticCompiler().compile_outcome(fresh, registry=SemanticRegistry())
        assert outcome.typed_failure.endswith("/SEMANTIC_DIVERGENCE")
        assert outcome.passes == ()
    assert not (tmp_path / "fresh").exists()
    assert not list((tmp_path / "ledger").rglob("*.json"))


@pytest.mark.parametrize("change", ["nothing", "version", "mode", "observation"])
def test_a_stage_is_reused_only_by_the_compiler_and_mode_that_ran_it(tmp_path, change):
    """Stage checkpoints never had the gap of the receipt; this keeps it so."""
    resume = {"enabled": True, "mode": "reuse", "store_root": str(tmp_path / "ledger")}
    request = replace(_request(tmp_path / "out"), resume_profile=resume)
    assert not _compile(request).provenance["recovery"]["stage_reuse"]
    fields = {
        "mode": {"equivalence_mode": "EXACT"},
        "observation": {"target_observation_profile": _filesystem_profile()},
    }.get(change, {})
    version = "99.0.0" if change == "version" else None
    again = _compile(replace(request, **fields), version=version)
    assert again.provenance["recovery"]["stage_reuse"] is (change == "nothing")

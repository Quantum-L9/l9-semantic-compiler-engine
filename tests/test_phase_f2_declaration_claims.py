"""PHASE-F2: the compiler's receipts claim only what the producer witnessed (PHASE-AUDIT F2-1..F2-4).

Spec: docs/campaigns/scu-2026-12/PHASE-F2.spec.md; findings:
docs/campaigns/scu-2026-12/PHASE-AUDIT-lifecycle-boundary.md, sections F2-1..F2-4.
F2-3 (A4 DECLARED) is tested beside its module, in
tests/test_scu_a4_obligation_binding_satisfaction.py.
"""

from __future__ import annotations

import shutil
from dataclasses import asdict
from pathlib import Path

import yaml
from test_compile import _req
from test_projection import GAR, _project
from test_projection import authority as authority  # noqa: F401  (pytest fixture)
from test_selfhost import _copy_tree

from l9_semantic_compiler.engine.canonical import digest
from l9_semantic_compiler.engine.compiler import SemanticCompiler, load_artifact_file
from l9_semantic_compiler.engine.registry import SemanticRegistry
from l9_semantic_compiler.passes.projection import verify_projection_artifact
from l9_semantic_compiler.selfhost.reconcile import reconcile


def _forge_prior(receipt: dict, path: Path, **changes) -> Path:
    """Write ``receipt`` with ``changes`` applied and its unkeyed self-digest recomputed, as the
    audit's reproduction does: anyone can produce such a file."""
    forged = {**receipt, **changes}
    forged["receipt_digest"] = digest(
        {k: v for k, v in forged.items() if k != "receipt_digest"}
    )
    path.write_text(yaml.safe_dump(forged, sort_keys=True))
    return path


# ── F2-4: the no-change compile reuses only a prior verdict of pass ────────────


def test_a_forged_prior_fail_no_longer_yields_a_no_change_validation_pass(tmp_path):
    """F2-4, the audit's reproduction: a prior receipt whose result is fail (self-digest
    recomputed) must not turn into `no_change` / `validation` / `pass`. Byte currency still holds,
    so before the fix the no-change branch inherited a verdict it never read."""
    compiler = SemanticCompiler()
    first = compiler.compile(_req(tmp_path), registry=SemanticRegistry())
    prior = _forge_prior(
        asdict(first.receipt), tmp_path / "receipt.yaml", result="fail"
    )

    second = compiler.compile(_req(tmp_path, str(prior)), registry=SemanticRegistry())

    assert second.status != "no_change"
    assert second.receipt.operation != "validation"
    assert "no_change" not in second.receipt.verification_basis
    assert "validation_inherited_from" not in second.receipt.verification_basis
    assert second.receipt.operation == "rendering"
    assert second.receipt.verification_basis["incremental_reason"] == (
        "prior_receipt_not_pass"
    )


def test_a_prior_pass_still_reuses_and_names_the_inherited_verdict(tmp_path):
    """F2-4, the unchanged case: a prior receipt that passed is still reused when its outputs are
    current, and the no-change receipt names the receipt whose verdict it inherits."""
    compiler = SemanticCompiler()
    first = compiler.compile(_req(tmp_path), registry=SemanticRegistry())
    prior = tmp_path / "receipt.yaml"
    prior.write_text(yaml.safe_dump(asdict(first.receipt), sort_keys=True))

    second = compiler.compile(_req(tmp_path, str(prior)), registry=SemanticRegistry())

    assert second.status == "no_change"
    assert second.receipt.operation == "validation"
    assert second.receipt.result == "pass"
    basis = second.receipt.verification_basis
    assert basis["no_change"] == "pass"
    assert basis["outputs_current"] is True
    assert basis["validation_inherited_from"] == first.receipt.receipt_digest


def test_an_unknown_prior_result_is_not_inherited(tmp_path):
    """F2-4: only the literal verdict pass is inherited; unknown or invalid runs the full pipeline."""
    compiler = SemanticCompiler()
    first = compiler.compile(_req(tmp_path), registry=SemanticRegistry())
    for verdict in ("unknown", "invalid"):
        prior = _forge_prior(
            asdict(first.receipt), tmp_path / f"{verdict}.yaml", result=verdict
        )
        second = compiler.compile(
            _req(tmp_path, str(prior)), registry=SemanticRegistry()
        )
        assert second.status != "no_change", verdict


# ── F2-2: semantic_equivalence names its producer-derived reference ────────────


def test_a_generic_compile_records_a_producer_self_check_against_its_interpreter(
    tmp_path,
):
    """F2-2, no output projection: P13's reference is the producer's own reference interpreter, so
    the receipt names that source and calls the verdict a producer self-check. `result` keeps the
    self-consistency verdict unchanged."""
    result = SemanticCompiler().compile(_req(tmp_path), registry=SemanticRegistry())
    equivalence = result.receipt.verification_basis["semantic_equivalence"]
    assert equivalence["reference_source"] == "producer_reference_interpreter"
    assert equivalence["independence"] == "producer_self_check"
    assert equivalence["result"] == result.equivalence_result
    assert {k: v for k, v in equivalence.items() if k not in _F2_2_KEYS} == (
        result.equivalence_report
    )


_F2_2_KEYS = {"reference_source", "independence"}


def test_an_output_projection_compile_names_its_own_target_ir_as_the_reference(
    tmp_path,
):
    """F2-2, with an output projection (self-host's repository-readme-regions): the reference is
    the target IR the same compiler rendered, so the receipt says producer_target_ir."""
    for name in (
        "product-topology.yaml",
        "repository-spec.yaml",
        "workflow-spec.yaml",
        "README.md",
        "semantics.lock.yaml",
    ):
        shutil.copy(name, tmp_path / name)
    for tree in ("profiles", "authority", "contracts", "src", "tests"):
        _copy_tree(Path(tree), tmp_path / tree)
    reconcile(tmp_path)
    receipts = tmp_path / ".l9/compiler/receipts/selfhost"
    sources = {}
    for path in sorted(receipts.glob("*.receipt.yaml")):
        equivalence = yaml.safe_load(path.read_text())["verification_basis"][
            "semantic_equivalence"
        ]
        assert equivalence["independence"] == "producer_self_check", path.name
        assert equivalence["result"] == "PASS", path.name
        sources[path.name] = equivalence["reference_source"]
    assert sources["repository-projection.receipt.yaml"] == "producer_target_ir"
    assert set(sources.values()) == {
        "producer_target_ir",
        "producer_reference_interpreter",
    }


# ── F2-1: a projection receipt names its re-check as the producer's own ────────


def test_a_projection_receipt_calls_its_re_resolution_a_producer_check(
    authority, tmp_path
):
    """F2-1: `_deliver` re-verifies the delivered artifact in the producer's own process, so the
    receipt says producer_reresolution_from_governing_authority (successor of
    independent_reresolution_from_governing_authority) and names verify-projection, which a
    non-producer runs, as the independent check. That check verifies the same artifact."""
    result = _project(authority, GAR, tmp_path / "out")
    emitted = result.artifacts[0]
    basis = load_artifact_file(emitted.receipt_path)["verification_basis"]
    assert (
        basis["verification_mode"] == "producer_reresolution_from_governing_authority"
    )
    assert basis["independent_check"] == "verify-projection"
    assert "independent_reresolution_from_governing_authority" not in str(basis)
    report = verify_projection_artifact(
        authority.open(), load_artifact_file(emitted.path)
    )
    assert report["criteria"]

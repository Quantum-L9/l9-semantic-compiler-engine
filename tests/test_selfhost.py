import shutil
from pathlib import Path

import pytest
import yaml

from l9_semantic_compiler.selfhost.reconcile import reconcile


def _copy_tree(src: Path, dst: Path):
    if src.is_dir():
        shutil.copytree(src, dst)
    else:
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(src, dst)


def test_self_host_compiles_own_three_contracts_and_reaches_fixed_point(tmp_path):
    for n in (
        "product-topology.yaml",
        "repository-spec.yaml",
        "workflow-spec.yaml",
        "README.md",
        "semantics.lock.yaml",
    ):
        shutil.copy(n, tmp_path / n)
    _copy_tree(Path("profiles"), tmp_path / "profiles")
    _copy_tree(Path("authority"), tmp_path / "authority")
    _copy_tree(Path("contracts"), tmp_path / "contracts")
    _copy_tree(Path("src"), tmp_path / "src")
    _copy_tree(Path("tests"), tmp_path / "tests")
    original = (tmp_path / "README.md").read_text()
    (tmp_path / "README.md").write_text("UNOWNED PREFIX\n\n" + original)

    first = reconcile(tmp_path)
    second = reconcile(tmp_path)

    assert set(first.compiler_statuses.values()) == {"succeeded"}
    assert set(second.compiler_statuses.values()) == {"no_change"}
    assert second.changed == ()
    assert (tmp_path / "SELF_HOST_PROOF.yaml").exists()
    assert (tmp_path / ".l9/architecture.yaml").exists()
    assert (tmp_path / ".l9/compiler/selfhost/seeds/product-topology.yaml").exists()
    assert (tmp_path / ".l9/compiler/selfhost/seeds/repository-spec.yaml").exists()
    assert (tmp_path / ".l9/compiler/selfhost/seeds/workflow-spec.yaml").exists()
    assert (
        tmp_path / ".l9/compiler/receipts/selfhost/repository-projection.receipt.yaml"
    ).exists()
    assert (tmp_path / "README.md").read_text().startswith("UNOWNED PREFIX\n\n")

    proof = yaml.safe_load((tmp_path / "SELF_HOST_PROOF.yaml").read_text())
    assert proof["mode"] == "generic_compiler_repository_projection"
    # W2-3 (c2): the proof records the manifest honestly: unresolved only on the realization
    # gate (unprovenanced product-owned residual), which the projection does not wait on.
    assert proof["resolved_manifest_gate"] is False


def test_selfhost_module_contains_no_surface_templates():
    source = Path("src/l9_semantic_compiler/selfhost/reconcile.py").read_text()
    assert "_upsert_marker" not in source
    assert "_marker_block" not in source
    assert "Generated L9 Semantic Compiler Agent Contract" not in source
    assert "Generated Claude Contract" not in source
    assert "'.l9/architecture.yaml':" not in source


def test_self_host_receipts_bind_current_root_contract_revision_not_donor_revision(
    tmp_path,
):
    for n in (
        "product-topology.yaml",
        "repository-spec.yaml",
        "workflow-spec.yaml",
        "README.md",
        "semantics.lock.yaml",
    ):
        shutil.copy(n, tmp_path / n)
    _copy_tree(Path("profiles"), tmp_path / "profiles")
    _copy_tree(Path("authority"), tmp_path / "authority")
    _copy_tree(Path("contracts"), tmp_path / "contracts")
    _copy_tree(Path("src"), tmp_path / "src")
    _copy_tree(Path("tests"), tmp_path / "tests")
    reconcile(tmp_path)
    for name in ("product-topology.yaml", "repository-spec.yaml", "workflow-spec.yaml"):
        seed = yaml.safe_load((tmp_path / name).read_text())
        receipt = yaml.safe_load(
            (
                tmp_path / ".l9/compiler/receipts/selfhost" / f"{name}.receipt.yaml"
            ).read_text()
        )
        current = seed["provenance"]["current_revision"]
        donor = seed["provenance"].get("source_revision")
        assert receipt["inputs"][0]["revision"] == current
        assert current != donor


def test_self_host_rejects_missing_current_revision_instead_of_falling_back(tmp_path):
    import pytest

    for n in (
        "product-topology.yaml",
        "repository-spec.yaml",
        "workflow-spec.yaml",
        "README.md",
        "semantics.lock.yaml",
    ):
        shutil.copy(n, tmp_path / n)
    _copy_tree(Path("profiles"), tmp_path / "profiles")
    _copy_tree(Path("authority"), tmp_path / "authority")
    _copy_tree(Path("contracts"), tmp_path / "contracts")
    _copy_tree(Path("src"), tmp_path / "src")
    _copy_tree(Path("tests"), tmp_path / "tests")
    topology = yaml.safe_load((tmp_path / "product-topology.yaml").read_text())
    topology["provenance"].pop("current_revision", None)
    (tmp_path / "product-topology.yaml").write_text(
        yaml.safe_dump(topology, sort_keys=False)
    )
    with pytest.raises(
        ValueError, match="requires non-empty provenance.current_revision"
    ):
        reconcile(tmp_path)


# --- ProductManifest-governed implementation lowering (l9.compiler/generic@1, ADR-008) ----------
#
# The repository projection is implementation lowering: it may start only from the current,
# gate-resolved ProductManifest, and that manifest's exact coordinate is bound into the receipt and
# the incremental snapshot. Generic serialization (the seed compiles) carries no realization claim
# and is never gated by the manifest.

_IMPLEMENTATION_ARTIFACTS = (
    "AGENTS.md",
    "CLAUDE.md",
    ".l9/architecture.yaml",
    ".l9/ownership.yaml",
)
_PROJECTION_RECEIPT = (
    ".l9/compiler/receipts/selfhost/repository-projection.receipt.yaml"
)
_GENERIC_SEED_OUTPUT = ".l9/compiler/selfhost/seeds/product-topology.yaml"
_MANIFEST_REF = "l9.product-manifest/l9.semantic-compiler"


def _repo_root(tmp_path):
    for n in (
        "product-topology.yaml",
        "repository-spec.yaml",
        "workflow-spec.yaml",
        "README.md",
        "semantics.lock.yaml",
    ):
        shutil.copy(n, tmp_path / n)
    for d in ("profiles", "authority", "contracts", "src", "tests"):
        _copy_tree(Path(d), tmp_path / d)
    return tmp_path


def _projection_receipt(root):
    return yaml.safe_load((root / _PROJECTION_RECEIPT).read_text())


def _assert_nothing_lowered(root, readme_before):
    for rel in (
        *_IMPLEMENTATION_ARTIFACTS,
        _PROJECTION_RECEIPT,
        "SELF_HOST_PROOF.yaml",
    ):
        assert not (root / rel).exists(), rel
    assert (root / "README.md").read_bytes() == readme_before


def test_implementation_lowering_binds_the_resolved_manifest_coordinate(tmp_path):
    from l9_semantic_compiler.passes.bind import DEFAULT_BINDINGS_PATH
    from l9_semantic_compiler.product.compiler import compile_product

    root = _repo_root(tmp_path)
    result = reconcile(root)
    assert set(result.compiler_statuses.values()) == {"succeeded"}
    manifest = compile_product(
        topology_path=root / "product-topology.yaml",
        repository_path=root / "repository-spec.yaml",
        workflow_path=root / "workflow-spec.yaml",
        authority_lock_path=root / "semantics.lock.yaml",
        contract_catalog_path=root / "contracts/compiler-core.yaml",
    ).product_manifest
    proof = yaml.safe_load((root / "SELF_HOST_PROOF.yaml").read_text())
    assert proof["product_manifest_digest"] == manifest["manifest_digest"]

    receipt = _projection_receipt(root)
    inputs = {item["ref"]: item for item in receipt["inputs"]}
    topology = yaml.safe_load((root / "product-topology.yaml").read_text())
    assert inputs[_MANIFEST_REF] == {
        "ref": _MANIFEST_REF,
        "digest": manifest["manifest_digest"],
        "revision": topology["provenance"]["current_revision"],
        "semantic_owner": "Quantum-L9/l9-semantic-compiler",
    }
    assert (
        _MANIFEST_REF
        in receipt["governing_coordinates"]["incremental"]["dependency_coordinates"]
    )
    # Generated artifacts carry the exact manifest they were realized under.
    architecture = yaml.safe_load((root / ".l9/architecture.yaml").read_text())
    assert (
        architecture["_l9_projection_metadata"]["semantic_input_digests"][_MANIFEST_REF]
        == manifest["manifest_digest"]
    )
    assert (
        f"**{_MANIFEST_REF}**: {manifest['manifest_digest']}"
        in (root / "AGENTS.md").read_text()
    )
    # The manifest binds currentness only: no binding selects from it, and the receipt claims
    # compilation against exact inputs, never admission, runtime readiness or conformance.
    assert "source: l9.product-manifest" not in DEFAULT_BINDINGS_PATH.read_text()
    assert (
        receipt["claim"]
        == "declared semantic compilation executed against exact inputs and profile"
    )
    assert receipt["result"] == "pass"


def test_unresolved_manifest_fails_closed_before_any_implementation_artifact(tmp_path):
    from l9_semantic_compiler.engine.errors import UnsatisfiedPrecondition

    root = _repo_root(tmp_path)
    lock_path = root / "semantics.lock.yaml"
    lock = yaml.safe_load(lock_path.read_text())
    lock["resolved_product_closure"]["conformance_profile"]["path"] = (
        "authority/does-not-exist.yaml"
    )
    lock_path.write_text(yaml.safe_dump(lock, sort_keys=False))
    readme_before = (root / "README.md").read_bytes()
    with pytest.raises(UnsatisfiedPrecondition) as failure:
        reconcile(root)
    assert (
        failure.value.typed_ref == "l9.semantic-compiler.error/UNSATISFIED_PRECONDITION"
    )
    assert failure.value.diagnostics["precondition"] == "resolved_product_manifest"
    assert failure.value.diagnostics["product"] == "l9.semantic-compiler"
    assert (
        "resolved_manifest_gate:conformance_profile_artifact_current"
        in failure.value.diagnostics["unresolved"]
    )
    _assert_nothing_lowered(root, readme_before)
    # Generic serialization of the seeds is not product realization and is not gated.
    assert (root / _GENERIC_SEED_OUTPUT).exists()


def test_unresolved_foreign_product_cannot_be_lowered_through_the_self_host_profile(
    tmp_path,
):
    from l9_semantic_compiler.engine.errors import UnsatisfiedPrecondition

    # The l9-state specimen with one State-owned port contract withheld: its manifest is honestly
    # unresolved (the outbound StateStore port and the adapters realizing it cannot resolve). The
    # gate fires before any binding is composed, so no implementation artifact is ever published.
    root = tmp_path / "l9-state"
    shutil.copytree("tests/specimens/l9-state", root)
    (root / "contracts/schemas/StateStorePort.schema.json").unlink()
    shutil.copytree("authority/admitted/.github", root / "authority/admitted/.github")
    shutil.copytree("profiles", root / "profiles")
    lock = yaml.safe_load(Path("semantics.lock.yaml").read_text())
    authority = {
        k: lock["authority"][k]
        for k in ("repository", "baseline_revision", "current_global_sources")
    }
    authority["effective_revision"] = (
        f"Quantum-L9/.github@{lock['authority']['baseline_revision']}"
    )
    (root / "semantics.lock.yaml").write_text(
        yaml.safe_dump(
            {"schema": lock["schema"], "authority": authority}, sort_keys=False
        )
    )
    with pytest.raises(UnsatisfiedPrecondition) as failure:
        reconcile(root)
    assert failure.value.diagnostics["product"] == "l9.state"
    assert {
        "resolved_manifest_gate:required_ports_resolved",
        "resolved_manifest_gate:required_adapters_resolved",
    } <= set(failure.value.diagnostics["unresolved"])
    for rel in (
        *_IMPLEMENTATION_ARTIFACTS,
        "README.md",
        _PROJECTION_RECEIPT,
        "SELF_HOST_PROOF.yaml",
    ):
        assert not (root / rel).exists(), rel


def test_manifest_of_other_inputs_is_contradictory_and_fails_closed(
    tmp_path, monkeypatch
):
    from dataclasses import replace

    from l9_semantic_compiler.engine.errors import RevisionMismatch
    from l9_semantic_compiler.selfhost import reconcile as reconcile_module

    root = _repo_root(tmp_path)
    real = reconcile_module.compile_product

    def manifest_of_other_topology(**kwargs):
        build = real(**kwargs)
        manifest = dict(build.product_manifest)
        manifest["provenance"] = {
            **manifest["provenance"],
            "product_topology_digest": "sha256:" + "0" * 64,
        }
        return replace(build, product_manifest=manifest)

    monkeypatch.setattr(reconcile_module, "compile_product", manifest_of_other_topology)
    readme_before = (root / "README.md").read_bytes()
    with pytest.raises(
        RevisionMismatch, match="does not realize the exact inputs being lowered"
    ):
        reconcile(root)
    _assert_nothing_lowered(root, readme_before)


def test_manifest_change_invalidates_implementation_artifacts_but_not_generic_seeds(
    tmp_path,
):
    root = _repo_root(tmp_path)
    reconcile(root)
    first_receipt = _projection_receipt(root)
    first_proof = yaml.safe_load((root / "SELF_HOST_PROOF.yaml").read_text())

    # A governing input of the manifest alone moves: the three root documents are byte-identical.
    lock_path = root / "semantics.lock.yaml"
    lock = yaml.safe_load(lock_path.read_text())
    lock["authority"]["effective_revision"] = (
        "l9-semantic-compiler-product-closure@2-test"
    )
    lock_path.write_text(yaml.safe_dump(lock, sort_keys=False))

    second = reconcile(root)
    assert second.compiler_statuses == {
        "product-topology.yaml": "no_change",
        "repository-spec.yaml": "no_change",
        "workflow-spec.yaml": "no_change",
        "repository_projection": "succeeded",
    }
    assert {
        "AGENTS.md",
        "CLAUDE.md",
        ".l9/architecture.yaml",
        ".l9/ownership.yaml",
        _PROJECTION_RECEIPT,
    } <= set(second.changed)
    second_receipt = _projection_receipt(root)
    second_proof = yaml.safe_load((root / "SELF_HOST_PROOF.yaml").read_text())
    assert (
        second_receipt["verification_basis"]["incremental_reason"]
        == "semantic_inputs_changed"
    )
    before = first_receipt["governing_coordinates"]["incremental"][
        "dependency_coordinates"
    ]
    after = second_receipt["governing_coordinates"]["incremental"][
        "dependency_coordinates"
    ]
    assert {ref for ref in before if before[ref] != after.get(ref)} == {_MANIFEST_REF}
    inputs = {item["ref"]: item["digest"] for item in second_receipt["inputs"]}
    assert (
        first_proof["product_manifest_digest"]
        != second_proof["product_manifest_digest"]
    )
    assert inputs[_MANIFEST_REF] == second_proof["product_manifest_digest"]

    # Identical effective inputs and bindings afterwards: a byte-stable NO_CHANGE fixed point.
    third = reconcile(root)
    assert set(third.compiler_statuses.values()) == {"no_change"}
    assert third.changed == ()


def test_implementation_receipt_is_checkout_location_independent(tmp_path):
    digests = []
    for side in ("left", "right"):
        (tmp_path / side).mkdir()
        root = _repo_root(tmp_path / side)
        reconcile(root)
        receipt = _projection_receipt(root)
        proof = yaml.safe_load((root / "SELF_HOST_PROOF.yaml").read_text())
        digests.append((receipt["receipt_digest"], proof["product_manifest_digest"]))
    assert digests[0] == digests[1]

"""Real cross-repository acceptance: the l9-state candidate product through the generic compiler.

The specimen under tests/specimens/l9-state is evidence carried from Quantum-L9/l9-wip#25 at
e40a7cb96fac353c20bbbcc9e2a1a5258bc0c060 (see SPECIMEN.yaml). The acceptance target is not a green
State: it is proof that the compiler resolves another product's target-owned contracts through
that product's own declared authority, applies none of the compiler's private self-host closure,
and enumerates the remaining unresolved gates honestly.
"""

import hashlib
import shutil
from pathlib import Path

import yaml

from l9_semantic_compiler.cli import main
from l9_semantic_compiler.product.compiler import (
    _target_contract_index,
    compile_product,
)

_SPECIMEN = Path("tests/specimens/l9-state")
_ADMITTED_GITHUB = Path("authority/admitted/.github")
_SELF_HOST_GATES = {
    "local_contract_catalog_valid",
    "local_composition_boundary_resolved",
    "repository_ledger_paths_resolved",
    "conformance_profile_coordinate_bound",
    "conformance_profile_artifact_current",
    "state_boundary_resolved",
}
_EXPECTED_FAILED_GATES = {
    "admission_authority_resolved",  # admission.authority_ref is an explicit Unknown
    "required_adapters_resolved",  # every adapter_ref is Unknown; Gate transport is unresolvable here
    "required_ports_resolved",  # every port_ref is Unknown
    "unresolved_hard_semantic_gaps_empty",  # State declares five material unknowns
}
_EXPECTED_MATERIAL_UNKNOWNS = {
    "STATE_PORT_SEMANTIC_REFS",
    "STATE_ADAPTER_SEMANTIC_REFS",
    "STATE_CONFORMANCE_PROFILE",
    "STATE_RUNTIME_HEALTH_READINESS_CONTRACTS",
    "STATE_ADMISSION_AUTHORITY_REF",
}


def _specimen_args(tmp_path):
    root = tmp_path / "l9-state"
    shutil.copytree(_SPECIMEN, root)
    shutil.copytree(_ADMITTED_GITHUB, root / _ADMITTED_GITHUB)
    lock = yaml.safe_load(Path("semantics.lock.yaml").read_text())
    # The target's lock pins only the admitted global catalogs; it declares no resolved product closure.
    authority = {
        key: lock["authority"][key]
        for key in ("repository", "baseline_revision", "current_global_sources")
    }
    authority["effective_revision"] = (
        f"Quantum-L9/.github@{lock['authority']['baseline_revision']}"
    )
    (root / "semantics.lock.yaml").write_text(
        yaml.safe_dump(
            {"schema": lock["schema"], "authority": authority}, sort_keys=False
        )
    )
    return {
        "topology_path": root / "product-topology.yaml",
        "repository_path": root / "repository-spec.yaml",
        "workflow_path": root / "workflow-spec.yaml",
        "authority_lock_path": root / "semantics.lock.yaml",
        "contract_catalog_path": root / "contracts/compiler-core.yaml",
    }


def test_specimen_bytes_match_recorded_provenance():
    record = yaml.safe_load((_SPECIMEN / "SPECIMEN.yaml").read_text())
    assert record["provenance"]["source_revision"] == (
        "e40a7cb96fac353c20bbbcc9e2a1a5258bc0c060"
    )
    carried = {
        p.relative_to(_SPECIMEN).as_posix(): "sha256:"
        + hashlib.sha256(p.read_bytes()).hexdigest()
        for p in _SPECIMEN.rglob("*")
        if p.is_file() and p.name not in {"SPECIMEN.yaml", ".gitkeep"}
    }
    assert carried == record["files"]
    # The specimen's own exact topology binding is current: nothing was edited to make it compile.
    repository = yaml.safe_load((_SPECIMEN / "repository-spec.yaml").read_text())
    assert (
        repository["product_binding"]["topology"]["digest"]
        == carried["product-topology.yaml"]
    )


def test_l9_state_target_owned_contracts_resolve_without_state_specific_code(tmp_path):
    args = _specimen_args(tmp_path)
    build = compile_product(**args)
    topology = yaml.safe_load(Path(args["topology_path"]).read_text())
    declared = set(topology["capabilities"]["provides"][0]["contract_refs"])
    index = _target_contract_index(
        yaml.safe_load(Path(args["repository_path"]).read_text()),
        Path(args["repository_path"]).parent,
    )
    assert index is not None
    assert declared <= set(index)
    assert len(declared) == 24
    gate = build.product_manifest["resolved_manifest_gate"]
    assert gate["capability_closure_resolved"] is True
    assert gate["repository_source_surfaces_resolved"] is True
    assert gate["product_kind_resolved"] is True
    assert gate["product_archetype_resolved"] is True
    assert gate["architecture_obligations_resolved"] is True
    assert build.product_manifest["provenance"][
        "target_contract_closure_digest"
    ].startswith("sha256:")
    # No conformance profile is declared: archetype-required classes are the obligation, and the
    # compiler's private profile, state boundary and ledgers never become applicable.
    assert topology["conformance"]["profile_refs"] == []
    assert gate["conformance_requirements_resolved"] is True
    assert build.product_manifest["conformance"]["resolved_profile_binding"] is None
    assert not _SELF_HOST_GATES & set(gate)


def test_l9_state_remaining_gates_are_enumerated_honestly(tmp_path):
    build = compile_product(**_specimen_args(tmp_path))
    assert build.resolved is False
    gate = build.product_manifest["resolved_manifest_gate"]
    assert {
        name for name, passed in gate.items() if not passed
    } == _EXPECTED_FAILED_GATES
    material = {
        item["id"]
        for item in build.product_topology_ir["payload"]["unknowns"]["material"]
    }
    assert material == _EXPECTED_MATERIAL_UNKNOWNS
    assert build.product_manifest["admission"]["authority_ref"] == "Unknown"
    assert all(
        port["port_ref"] == "Unknown"
        for group in ("inbound", "outbound")
        for port in build.product_manifest["ports"][group]
    )


def test_l9_state_manifest_is_deterministic_and_cli_reports_unresolved(tmp_path):
    args = _specimen_args(tmp_path)
    first = compile_product(**args).product_manifest["manifest_digest"]
    second = compile_product(**args).product_manifest["manifest_digest"]
    assert first == second
    code = main(
        [
            "product-build",
            "--topology",
            str(args["topology_path"]),
            "--repository-spec",
            str(args["repository_path"]),
            "--workflow-spec",
            str(args["workflow_path"]),
            "--authority-lock",
            str(args["authority_lock_path"]),
            "--contract-catalog",
            str(args["contract_catalog_path"]),
            "--output-dir",
            str(tmp_path / "out"),
        ]
    )
    assert code == 2
    manifest = yaml.safe_load((tmp_path / "out/product-manifest.yaml").read_text())
    assert manifest["product"] == {
        "id": "l9.state",
        "kind": "node",
        "archetype_ref": "l9.node-archetype/authoritative-state@1",
    }
    assert manifest["manifest_digest"] == first

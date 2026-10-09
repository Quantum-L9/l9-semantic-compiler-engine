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
from l9_semantic_compiler.engine.loader import load_document
from l9_semantic_compiler.passes.observe import observation_profile_digest
from l9_semantic_compiler.product.compiler import (
    _target_contract_index,
    compile_product,
)

_SPECIMEN = Path("tests/specimens/l9-state")
_ADMITTED_GITHUB = Path("authority/admitted/.github")
_CONSUMER_OUTPUTS = [
    {
        "id": "repository.yaml",
        "path": "repository-spec.compiled.yaml",
        "target_ir_contract": "l9.target-ir/yaml@1",
        "binding_chain": ["yaml/v1"],
    },
    {
        "id": "repository.json",
        "path": "repository-spec.compiled.json",
        "target_ir_contract": "l9.target-ir/json@1",
        "binding_chain": ["json/v1"],
    },
]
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


# --- Real-consumer path through the public `compile` command -------------------------------------
#
# The same specimen is driven from its exact admitted upstream catalogs, through the ProductManifest,
# into the generic pipeline: explicit target bindings, artifact rendering, digest-bound filesystem
# observation, semantic equivalence, receipt emission, and a second-run NO_CHANGE replay. The
# consumer's RepositorySpec is the subject and its ProductTopology and WorkflowSpec are exact
# semantic inputs, so the manifest and the receipt are bound to each other only through digests.


def _root_identity(path: Path) -> dict:
    loaded = load_document(path)
    document = loaded.document
    revision = document["provenance"]["current_revision"]
    if document["schema"] == "l9.product-topology/v1":
        ref, owner = document["product"]["id"], document["identity"]["semantic_owner"]
    elif document["schema"] == "l9.repository-semantics/v1":
        ref, owner = (
            document["repository"]["id"],
            document["identity"]["semantic_owner"],
        )
    else:
        ref, owner = document["workflow"]["id"], document["workflow"]["semantic_owner"]
    return {
        "ref": ref,
        "path": str(path),
        "revision": revision,
        "digest": loaded.digest,
        "semantic_owner": owner,
    }


def _observation_profile() -> dict:
    profile = {
        "ref": "l9.semantic-compiler.target-observation/consumer-filesystem@1",
        "observer": "filesystem/v1",
    }
    profile["digest"] = observation_profile_digest(profile)
    return profile


def _write_consumer_request(
    args: dict, out_root: Path, name: str, *, prior=None, outputs=None, inputs=None
) -> Path:
    root = Path(args["repository_path"]).parent
    subject = _root_identity(root / "repository-spec.yaml")
    request = {
        "schema": "l9.semantic-compile-request/v1",
        "authorized": True,
        "semantic_spec": {
            key: subject[key] for key in ("path", "ref", "revision", "digest")
        },
        "compilation_profile": {
            "ref": "l9.compilation/consumer-roots@1",
            "revision": "version:1",
            "digest": "sha256:" + "b" * 64,
        },
        "semantic_inputs": inputs
        if inputs is not None
        else [
            _root_identity(root / "product-topology.yaml"),
            _root_identity(root / "workflow-spec.yaml"),
        ],
        "outputs": outputs or _CONSUMER_OUTPUTS,
        "equivalence_mode": "STRUCTURAL",
        "output_root": str(out_root),
        "target_observation_profile": _observation_profile(),
    }
    if prior is not None:
        request["prior_compilation_receipt"] = str(prior)
    path = root.parent / f"{name}.request.yaml"
    path.write_text(yaml.safe_dump(request, sort_keys=False))
    return path


def _cli_compile(request: Path, capsys) -> tuple[int, dict]:
    capsys.readouterr()
    code = main(["compile", str(request)])
    return code, yaml.safe_load(capsys.readouterr().out)


def _mtimes(root: Path) -> dict[str, int]:
    return {p.name: p.stat().st_mtime_ns for p in root.rglob("*") if p.is_file()}


def test_l9_state_consumer_path_is_proven_end_to_end_through_the_cli(tmp_path, capsys):
    args = _specimen_args(tmp_path)
    manifest = compile_product(**args).product_manifest
    out_root = tmp_path / "compiled"
    code, first = _cli_compile(_write_consumer_request(args, out_root, "first"), capsys)
    assert code == 0
    assert first["status"] == "succeeded"
    receipt = first["receipt"]
    verification = receipt["verification_basis"]
    assert verification["semantic_equivalence"]["result"] == "PASS"
    assert verification["target_observation"]["runtime_observation_executed"] is True
    assert verification["target_observation"]["mode"] == "runtime_observation"
    assert {
        a["relative_path"]
        for a in verification["semantic_equivalence"]["evaluated_artifacts"]
    } == {out["path"] for out in _CONSUMER_OUTPUTS}
    assert verification["semantic_equivalence"]["skipped_artifacts"] == []
    assert sorted(verification["rewritten_outputs"]) == sorted(
        out["path"] for out in _CONSUMER_OUTPUTS
    )

    # The receipt binds exactly the digests the ProductManifest proved: no other coupling exists.
    receipt_inputs = {item["ref"]: item["digest"] for item in receipt["inputs"]}
    assert (
        receipt_inputs["l9.state"] == manifest["provenance"]["product_topology_digest"]
    )
    assert (
        receipt_inputs["Quantum-L9/l9-state"]
        == manifest["provenance"]["repository_spec_digest"]
    )
    assert (
        receipt_inputs["l9.state.workflow/gate-invocation"]
        == manifest["provenance"]["workflow_spec_digest"]
    )
    assert receipt["exact_subject_ref"] == "Quantum-L9/l9-state"
    assert (
        receipt_inputs["l9.semantic-compiler.target-observation/consumer-filesystem@1"]
        == (_observation_profile()["digest"])
    )

    # Only exact coordinates enter the artifacts: the request's transport paths never do.
    compiled = yaml.safe_load((out_root / "repository-spec.compiled.yaml").read_text())
    assert compiled["semantic_inputs"] == [
        {
            key: value
            for key, value in _root_identity(Path(args[name])).items()
            if key != "path"
        }
        for name in ("topology_path", "workflow_path")
    ]
    for path in (
        out_root / "repository-spec.compiled.yaml",
        out_root / "repository-spec.compiled.json",
    ):
        assert str(tmp_path) not in path.read_text()
    assert str(tmp_path) not in yaml.safe_dump(receipt)

    # Second run against the emitted receipt is a byte-stable NO_CHANGE validation.
    prior = tmp_path / "receipt.yaml"
    prior.write_text(yaml.safe_dump(receipt, sort_keys=True))
    before = _mtimes(out_root)
    code, second = _cli_compile(
        _write_consumer_request(args, out_root, "replay", prior=prior), capsys
    )
    assert code == 0
    assert second["status"] == "no_change"
    assert second["provenance"]["incremental"]["reason"] == (
        "effective_inputs_unchanged_and_outputs_current"
    )
    assert second["receipt"]["operation"] == "validation"
    assert second["receipt"]["output"]["digest"] == receipt["output"]["digest"]
    assert _mtimes(out_root) == before

    # A tampered target is detected by the receipt-bound content digest and repaired alone.
    (out_root / "repository-spec.compiled.json").write_text("{}\n")
    code, third = _cli_compile(
        _write_consumer_request(args, out_root, "repair", prior=prior), capsys
    )
    assert code == 0
    assert third["status"] == "succeeded"
    assert (
        third["provenance"]["incremental"]["reason"]
        == "compiled_output_missing_or_stale"
    )
    assert third["provenance"]["incremental"]["rewritten_outputs"] == [
        "repository-spec.compiled.json"
    ]
    assert third["provenance"]["incremental"]["byte_preserved_outputs"] == [
        "repository-spec.compiled.yaml"
    ]
    assert third["receipt"]["output"]["digest"] == receipt["output"]["digest"]
    assert (
        _mtimes(out_root)["repository-spec.compiled.yaml"]
        == before["repository-spec.compiled.yaml"]
    )


def test_l9_state_consumer_artifacts_and_receipt_are_checkout_location_independent(
    tmp_path, capsys
):
    results = []
    for side in ("left", "right"):
        args = _specimen_args(tmp_path / side)
        out_root = tmp_path / side / "compiled"
        code, result = _cli_compile(
            _write_consumer_request(args, out_root, side), capsys
        )
        assert code == 0 and result["status"] == "succeeded"
        results.append(
            (
                result["receipt"]["receipt_digest"],
                result["receipt"]["output"]["digest"],
                {
                    out["path"]: (out_root / out["path"]).read_bytes()
                    for out in _CONSUMER_OUTPUTS
                },
            )
        )
    assert results[0] == results[1]


def test_l9_state_wrong_input_digest_blocks_at_p2_before_any_artifact(tmp_path, capsys):
    args = _specimen_args(tmp_path)
    root = Path(args["repository_path"]).parent
    topology = _root_identity(root / "product-topology.yaml")
    topology["digest"] = "sha256:" + "0" * 64
    out_root = tmp_path / "compiled"
    code, failure = _cli_compile(
        _write_consumer_request(
            args,
            out_root,
            "bad-digest",
            inputs=[topology, _root_identity(root / "workflow-spec.yaml")],
        ),
        capsys,
    )
    assert code == 2
    assert failure["status"] == "blocked"
    assert failure["typed_failure"] == "l9.semantic-compiler.error/REVISION_MISMATCH"
    assert failure["failing_pass_ref"] == "P2.exact_dependency_resolution"
    assert failure["exact_subject_coordinates"]["ref"] == "Quantum-L9/l9-state"
    assert not out_root.exists()


def test_compiler_self_projection_binding_fails_closed_on_a_foreign_consumer(
    tmp_path, capsys
):
    args = _specimen_args(tmp_path)
    out_root = tmp_path / "compiled"
    code, failure = _cli_compile(
        _write_consumer_request(
            args,
            out_root,
            "foreign-binding",
            outputs=[
                {
                    "id": "architecture.machine",
                    "path": ".l9/architecture.yaml",
                    "target_ir_contract": "l9.target-ir/yaml@1",
                    "binding_chain": ["l9.binding/repository-architecture@1"],
                }
            ],
        ),
        capsys,
    )
    assert code == 2
    assert failure["status"] == "blocked"
    assert failure["typed_failure"] == "l9.semantic-compiler.error/UNRESOLVED_REFERENCE"
    assert failure["failing_pass_ref"] == "P9.target_lowering"
    assert "l9.semantic-compiler" in failure["diagnostic_coordinates"]["message"]
    assert not out_root.exists()

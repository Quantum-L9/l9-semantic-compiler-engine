"""Real cross-repository acceptance: the l9-state candidate product through the generic compiler.

The specimen under tests/specimens/l9-state is evidence carried from Quantum-L9/l9-wip#27 at
ce0c4973af31aa68741014febef1364ba58f3e3f (see SPECIMEN.yaml). The acceptance target is not a green
State: it is proof that the compiler resolves another product's target-owned contracts through
that product's own declared authority, applies none of the compiler's private self-host closure,
reports the resolved-manifest gate honestly, and lowers a Node wiring projection only from the
exact resolved ProductManifest. The lock and the empty declared roots are fixture inputs; nothing
here is evidence of runtime admission.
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
    write_product_build,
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
_STATE_PRODUCT = {
    "id": "l9.state",
    "kind": "node",
    "archetype_ref": "l9.node-archetype/authoritative-state@1",
}
_NODE_WIRING_BINDING = "l9.binding/node-wiring@1"
_NODE_WIRING_OUTPUT = {
    "id": "node.wiring",
    "path": "node-wiring.yaml",
    "target_ir_contract": "l9.target-ir/yaml@1",
    "binding_chain": [_NODE_WIRING_BINDING],
}

REALIZATION_GAP = "resolved_manifest_gate:repository_structure_realized"  # W2-3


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
    assert record["provenance"]["source_pull_request"] == "Quantum-L9/l9-wip#27"
    assert record["provenance"]["source_revision"] == (
        "ce0c4973af31aa68741014febef1364ba58f3e3f"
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
    # #27 declares its three outbound port contracts as State-owned JSON Schemas too.
    assert len(index) == 27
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


def test_l9_state_manifest_is_resolved_under_exact_wip27_evidence(tmp_path):
    # #25 left ports, adapters and the admission authority as explicit Unknowns; #26 and #27 bound
    # them as State-owned coordinates. The gate reports that, and nothing was edited to make it so.
    build = compile_product(**_specimen_args(tmp_path))
    assert build.unresolved == (REALIZATION_GAP,), build.unresolved  # W2-3
    assert build.unresolved == (
        REALIZATION_GAP,
    )  # W2-3: unrealized declared roots only
    gate = build.product_manifest["resolved_manifest_gate"]
    assert {name for name, passed in gate.items() if not passed} == {
        "repository_structure_realized"
    }  # W2-3: src/ and tests/ hold only .gitkeep (placeholder_only_root)
    assert build.product_topology_ir["payload"]["unknowns"]["material"] == []
    manifest = build.product_manifest
    assert manifest["product"] == _STATE_PRODUCT
    # State declares no product-kind exception: Node kind law applies unmodified, the claim gate is
    # not evaluated, and the manifest carries no exception coordinate.
    assert "kind_exception_ref" not in build.product_topology_ir["payload"]["product"]
    assert "product_kind_exception_absent_or_exactly_bound_and_admitted" not in gate
    assert gate["product_kind_resolved"] is True
    assert gate["dependency_identity_dimensions_resolved"] is True
    assert manifest["admission"]["authority_ref"] == "l9.authority/product-admission"
    assert gate["admission_authority_resolved"] is True
    ports = {
        group: [port["port_ref"] for port in manifest["ports"][group]]
        for group in ("inbound", "outbound")
    }
    assert ports == {
        "inbound": ["urn:l9:state:port:GateActions:1.0"],
        "outbound": [
            "urn:l9:state:port:StateStore:1.0",
            "urn:l9:state:port:ContractCatalog:1.0",
            "urn:l9:state:port:ScopeAuthorization:1.0",
        ],
    }
    assert all("Unknown" not in str(group) for group in manifest["adapters"].values())
    assert gate["required_ports_resolved"] is True
    assert gate["required_adapters_resolved"] is True


def test_l9_state_manifest_is_deterministic_and_cli_reports_resolved(tmp_path):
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
    # W2-3: product-build reports the unresolved realization gate (exit 2) and still emits.
    assert code == 2
    manifest = yaml.safe_load((tmp_path / "out/product-manifest.yaml").read_text())
    assert manifest["unresolved"] == [REALIZATION_GAP]
    assert manifest["product"] == _STATE_PRODUCT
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


def test_l9_state_consumer_path_compiles_and_self_checks_end_to_end_through_the_cli(
    tmp_path, capsys
):
    """PHASE-AUDIT F2-2: the CLI compiles the State consumer path, the producer's own render and
    observation agree (semantic_equivalence is a producer self-check against a producer-derived
    reference), and the runtime observation ran. It does not prove independent semantic
    equivalence: that is a phase-3 conformance receipt from a non-producer."""
    args = _specimen_args(tmp_path)
    manifest = compile_product(**args).product_manifest
    out_root = tmp_path / "compiled"
    code, first = _cli_compile(_write_consumer_request(args, out_root, "first"), capsys)
    assert code == 0
    assert first["status"] == "succeeded"
    receipt = first["receipt"]
    verification = receipt["verification_basis"]
    assert verification["semantic_equivalence"]["result"] == "PASS"
    assert verification["semantic_equivalence"]["independence"] == "producer_self_check"
    assert verification["semantic_equivalence"]["reference_source"] in {
        "producer_target_ir",
        "producer_reference_interpreter",
    }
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


# --- Node wiring projection from the resolved ProductManifest ------------------------------------
#
# The resolved ProductManifest written by product-build is the compilation subject, and the one
# generic Node wiring binding selects the declared wiring from it ($root only: no product identity
# is named in the binding). The manifest's own declared source topology enters as the exact P2
# dependency, so the receipt and the artifact bind the manifest bytes and the topology bytes they
# were realized from, and the lowering is refused when either moved. The artifact is a derived
# compilation output, not a runnable Node and not an admitted runtime manifest.


def _product_manifest(args) -> Path:
    build = compile_product(**args)
    out_dir = Path(args["repository_path"]).parent / "build/product"
    write_product_build(build, out_dir)
    return out_dir / "product-manifest.yaml"


def _source_topology_input(root: Path, manifest: dict) -> dict:
    # The dependency is exactly what the manifest declares as its source topology: ref and digest
    # come from the manifest; revision and owner from the topology document itself.
    ref = manifest["source_topology"]["ref"]
    loaded = load_document(root / ref)
    return {
        "ref": ref,
        "path": str(root / ref),
        "revision": loaded.document["provenance"]["current_revision"],
        "digest": loaded.digest,
        "semantic_owner": loaded.document["identity"]["semantic_owner"],
    }


def _write_wiring_request(
    manifest_path: Path,
    out_root: Path,
    name: str,
    *,
    prior=None,
    output=None,
    inputs=None,
) -> Path:
    root = manifest_path.parent.parent.parent
    loaded = load_document(manifest_path)
    manifest = loaded.document
    request = {
        "schema": "l9.semantic-compile-request/v1",
        "authorized": True,
        "semantic_spec": {
            "path": str(manifest_path),
            "ref": "l9.product-manifest/" + manifest["product"]["id"],
            "revision": manifest["source_topology"]["digest"],
            "digest": loaded.digest,
        },
        "compilation_profile": {
            "ref": "l9.compilation/node-wiring@1",
            "revision": "version:1",
            "digest": "sha256:" + "d" * 64,
        },
        "semantic_inputs": inputs
        if inputs is not None
        else [_source_topology_input(root, manifest)],
        "outputs": [output or _NODE_WIRING_OUTPUT],
        "equivalence_mode": "STRUCTURAL",
        "output_root": str(out_root),
    }
    if prior is not None:
        request["prior_compilation_receipt"] = str(prior)
    path = root / "build" / f"{name}.request.yaml"
    path.write_text(yaml.safe_dump(request, sort_keys=False))
    return path


def test_node_wiring_projection_is_lowered_from_the_resolved_manifest_through_the_cli(
    tmp_path, capsys
):
    args = _specimen_args(tmp_path)
    root = Path(args["repository_path"]).parent
    manifest_path = _product_manifest(args)
    manifest = load_document(manifest_path).document
    assert manifest["unresolved"] == [REALIZATION_GAP]  # W2-3
    out_root = root / "build/node"
    code, result = _cli_compile(
        _write_wiring_request(manifest_path, out_root, "wiring"), capsys
    )
    assert code == 0, result
    assert result["status"] == "succeeded"
    artifact_path = out_root / "node-wiring.yaml"
    artifact = yaml.safe_load(artifact_path.read_text())

    # B3/B4: exactly the declared wiring, taken from the manifest through the binding.
    assert set(artifact) == {
        "schema",
        "product",
        "capabilities",
        "ports",
        "adapters",
        "provenance",
        "_l9_projection_metadata",
    }
    assert artifact["schema"] == "l9.generated-node-wiring-projection/v1"
    assert artifact["product"] == manifest["product"] == _STATE_PRODUCT
    assert artifact["capabilities"] == {
        "provides": manifest["capabilities"]["provides"]
    }
    assert artifact["ports"] == manifest["ports"]
    assert artifact["adapters"] == manifest["adapters"]
    assert [port["port_ref"] for port in artifact["ports"]["inbound"]] == [
        "urn:l9:state:port:GateActions:1.0"
    ]
    assert len(artifact["ports"]["inbound"][0]["contract_refs"]) == 13
    assert [port["port_ref"] for port in artifact["ports"]["outbound"]] == [
        "urn:l9:state:port:StateStore:1.0",
        "urn:l9:state:port:ContractCatalog:1.0",
        "urn:l9:state:port:ScopeAuthorization:1.0",
    ]
    assert {
        adapter["adapter_ref"]: adapter["realizes_port"]
        for group in ("inbound", "outbound", "provider", "integration")
        for adapter in artifact["adapters"][group]
    } == {
        "urn:l9:state:adapter:GateSDK:1.0": "urn:l9:state:port:GateActions:1.0",
        "urn:l9:state:adapter:MongoStateStore:1.0": "urn:l9:state:port:StateStore:1.0",
        "urn:l9:state:adapter:MemoryStateStore:1.0": "urn:l9:state:port:StateStore:1.0",
        "urn:l9:state:adapter:ConfiguredContractCatalog:1.0": (
            "urn:l9:state:port:ContractCatalog:1.0"
        ),
    }
    assert (
        artifact["capabilities"]["provides"][0]["capability_ref"]
        == "l9.capability/state"
    )
    assert len(artifact["capabilities"]["provides"][0]["contract_refs"]) == 24

    # Provenance: the exact manifest and the exact topology it realizes, through to the receipt.
    assert artifact["provenance"]["manifest_digest"] == manifest["manifest_digest"]
    assert artifact["provenance"]["source_topology"] == manifest["source_topology"]
    assert (
        artifact["provenance"]["product_topology_digest"]
        == (manifest["source_topology"]["digest"])
    )
    assert artifact["provenance"]["compiler"] == manifest["compiler"]
    metadata = artifact["_l9_projection_metadata"]
    assert metadata["projection_profile_ref"] == _NODE_WIRING_BINDING
    assert metadata["source_semantic_digest"] == load_document(manifest_path).digest
    assert metadata["semantic_input_digests"] == {
        manifest["source_topology"]["ref"]: manifest["source_topology"]["digest"]
    }
    receipt = result["receipt"]
    receipt_inputs = {item["ref"]: item["digest"] for item in receipt["inputs"]}
    assert (
        receipt_inputs["l9.product-manifest/l9.state"]
        == metadata["source_semantic_digest"]
    )
    assert (
        receipt_inputs["product-topology.yaml"] == manifest["source_topology"]["digest"]
    )
    assert receipt["exact_subject_ref"] == "l9.state"
    assert receipt["claim"] == (
        "declared semantic compilation executed against exact inputs and profile"
    )

    # B10: nothing admitted, registered, ready or conformant is claimed, and no transport paths.
    for section in (
        "admission",
        "conformance",
        "lifecycle",
        "resolved_manifest_gate",
        "state",
    ):
        assert section not in artifact
    text = artifact_path.read_text()
    assert str(tmp_path) not in text
    assert "resolved_manifest_gate" not in text and "admission" not in text

    # B6: a replay against the receipt is a byte-stable NO_CHANGE validation.
    prior = root / "build/wiring.receipt.yaml"
    prior.write_text(yaml.safe_dump(receipt, sort_keys=True))
    before = artifact_path.stat().st_mtime_ns
    code, replay = _cli_compile(
        _write_wiring_request(manifest_path, out_root, "replay", prior=prior), capsys
    )
    assert code == 0
    assert replay["status"] == "no_change"
    assert replay["provenance"]["incremental"]["reason"] == (
        "effective_inputs_unchanged_and_outputs_current"
    )
    assert artifact_path.stat().st_mtime_ns == before


def test_node_wiring_artifact_is_byte_identical_across_checkouts(tmp_path, capsys):
    results = []
    for side in ("left", "right"):
        args = _specimen_args(tmp_path / side)
        manifest_path = _product_manifest(args)
        out_root = Path(args["repository_path"]).parent / "build/node"
        code, result = _cli_compile(
            _write_wiring_request(manifest_path, out_root, side), capsys
        )
        assert code == 0 and result["status"] == "succeeded"
        results.append(
            (
                result["receipt"]["receipt_digest"],
                (out_root / "node-wiring.yaml").read_bytes(),
            )
        )
    assert results[0] == results[1]


def test_unresolved_manifest_blocks_node_wiring_before_any_artifact(tmp_path, capsys):
    args = _specimen_args(tmp_path)
    root = Path(args["repository_path"]).parent
    # Withhold one State-owned port contract: the manifest is honestly unresolved.
    (root / "contracts/schemas/StateStorePort.schema.json").unlink()
    manifest_path = _product_manifest(args)
    manifest = yaml.safe_load(manifest_path.read_text())
    assert manifest["unresolved"]
    out_root = root / "build/node"
    code, failure = _cli_compile(
        _write_wiring_request(manifest_path, out_root, "unresolved"), capsys
    )
    assert code == 2
    assert failure["status"] == "blocked"
    assert failure["typed_failure"] == (
        "l9.semantic-compiler.error/UNSATISFIED_PRECONDITION"
    )
    assert failure["failing_pass_ref"] == "P1.contract_validation"
    assert failure["diagnostic_coordinates"]["message"] == "resolved_product_manifest"
    assert {"required_ports_resolved", "required_adapters_resolved"} <= set(
        failure["diagnostic_coordinates"]["failed_gates"]
    )
    assert not out_root.exists()

    # Self-declared success is not resolution: flipping the gate without the digest is a mismatch.
    manifest["unresolved"] = []
    manifest["resolved_manifest_gate"] = {
        name: True for name in manifest["resolved_manifest_gate"]
    }
    forged = manifest_path.with_name("forged-manifest.yaml")
    forged.write_text(yaml.safe_dump(manifest, sort_keys=True))
    code, failure = _cli_compile(
        _write_wiring_request(forged, out_root, "forged"), capsys
    )
    assert code == 2
    assert failure["typed_failure"] == "l9.semantic-compiler.error/REVISION_MISMATCH"
    assert failure["failing_pass_ref"] == "P1.contract_validation"
    assert "manifest_digest" in failure["diagnostic_coordinates"]["message"]
    assert not out_root.exists()


def test_stale_manifest_is_refused_until_recompiled_from_the_changed_topology(
    tmp_path, capsys
):
    args = _specimen_args(tmp_path)
    root = Path(args["repository_path"]).parent
    manifest_path = _product_manifest(args)
    stale_digest = yaml.safe_load(manifest_path.read_text())["manifest_digest"]
    # The topology moves and its exact binding is kept current; the manifest on disk is not rebuilt.
    topology_path = root / "product-topology.yaml"
    topology = yaml.safe_load(topology_path.read_text())
    topology["purpose"]["statement"] += " changed"
    topology_path.write_text(yaml.safe_dump(topology, sort_keys=False))
    repository_path = root / "repository-spec.yaml"
    repository = yaml.safe_load(repository_path.read_text())
    repository["product_binding"]["topology"]["digest"] = (
        "sha256:" + hashlib.sha256(topology_path.read_bytes()).hexdigest()
    )
    repository_path.write_text(yaml.safe_dump(repository, sort_keys=False))
    out_root = root / "build/node"
    code, failure = _cli_compile(
        _write_wiring_request(manifest_path, out_root, "stale"), capsys
    )
    assert code == 2
    assert failure["typed_failure"] == "l9.semantic-compiler.error/REVISION_MISMATCH"
    assert failure["failing_pass_ref"] == "P9.target_lowering"
    assert "not a resolved dependency" in failure["diagnostic_coordinates"]["message"]
    assert not out_root.exists()
    # Recompiling the manifest from the changed topology restores a current, lowerable realization.
    fresh_path = _product_manifest(args)
    fresh = yaml.safe_load(fresh_path.read_text())
    assert fresh["unresolved"] == [REALIZATION_GAP]  # W2-3
    assert fresh["manifest_digest"] != stale_digest
    code, result = _cli_compile(
        _write_wiring_request(fresh_path, out_root, "fresh"), capsys
    )
    assert code == 0 and result["status"] == "succeeded"
    assert (
        yaml.safe_load((out_root / "node-wiring.yaml").read_text())["provenance"][
            "manifest_digest"
        ]
        == fresh["manifest_digest"]
    )


def test_dependency_manifest_cannot_impersonate_a_node(tmp_path, capsys):
    # The compiler's own resolved ProductManifest is a Dependency realization: the generic yaml
    # binding serializes it, the Node wiring binding refuses it before any artifact is planned.
    build = compile_product()
    root = tmp_path / "compiler"
    root.mkdir()
    shutil.copy("product-topology.yaml", root / "product-topology.yaml")
    write_product_build(build, root / "build/product")
    manifest_path = root / "build/product/product-manifest.yaml"
    assert build.product_manifest["product"]["kind"] == "dependency"
    out_root = root / "build/node"
    code, failure = _cli_compile(
        _write_wiring_request(manifest_path, out_root, "dependency"), capsys
    )
    assert code == 2
    assert failure["status"] == "blocked"
    assert failure["typed_failure"] == (
        "l9.semantic-compiler.error/TARGET_CAPABILITY_INSUFFICIENT"
    )
    assert failure["failing_pass_ref"] == "P9.target_lowering"
    assert failure["diagnostic_coordinates"]["observed_product_kind"] == "dependency"
    assert not out_root.exists()
    generic = {
        "id": "manifest.yaml",
        "path": "product-manifest.compiled.yaml",
        "target_ir_contract": "l9.target-ir/yaml@1",
        "binding_chain": ["yaml/v1"],
    }
    code, result = _cli_compile(
        _write_wiring_request(
            manifest_path, root / "build/generic", "generic", output=generic
        ),
        capsys,
    )
    assert code == 0 and result["status"] == "succeeded"


def test_source_topology_must_resolve_under_the_coordinate_the_manifest_declares(
    tmp_path, capsys
):
    # The same topology bytes resolved under another ref are not the manifest's declared source
    # coordinate: the receipt would name a dependency the manifest never declared.
    args = _specimen_args(tmp_path)
    root = Path(args["repository_path"]).parent
    manifest_path = _product_manifest(args)
    manifest = yaml.safe_load(manifest_path.read_text())
    alias = {**_source_topology_input(root, manifest), "ref": "l9.state.topology-alias"}
    out_root = root / "build/node"
    code, failure = _cli_compile(
        _write_wiring_request(manifest_path, out_root, "alias", inputs=[alias]), capsys
    )
    assert code == 2
    assert failure["typed_failure"] == "l9.semantic-compiler.error/REVISION_MISMATCH"
    assert failure["failing_pass_ref"] == "P9.target_lowering"
    assert (
        failure["diagnostic_coordinates"]["source_topology"]
        == manifest["source_topology"]
    )
    assert failure["diagnostic_coordinates"]["resolved_dependencies"] == [
        {
            "ref": "l9.state.topology-alias",
            "digest": manifest["source_topology"]["digest"],
        }
    ]
    assert not out_root.exists()


def test_manifest_wiring_edited_behind_a_recomputed_digest_is_refused(tmp_path, capsys):
    from l9_semantic_compiler.engine.canonical import digest

    # Self-consistency is not realization: a manifest whose wiring was edited and whose
    # manifest_digest was recomputed passes P1 but no longer carries its resolved topology's own
    # declarations, so the Node binding refuses it before any artifact is planned.
    args = _specimen_args(tmp_path)
    root = Path(args["repository_path"]).parent
    manifest_path = _product_manifest(args)
    manifest = yaml.safe_load(manifest_path.read_text())
    manifest["ports"]["inbound"].append(
        {
            "port_ref": "urn:l9:state:port:Invented:1.0",
            "contract_refs": ["urn:l9:state:StateReadRequest:1.0"],
        }
    )
    manifest["manifest_digest"] = digest(
        {key: value for key, value in manifest.items() if key != "manifest_digest"}
    )
    edited = manifest_path.with_name("edited-manifest.yaml")
    edited.write_text(yaml.safe_dump(manifest, sort_keys=True))
    out_root = root / "build/node"
    code, failure = _cli_compile(
        _write_wiring_request(edited, out_root, "edited"), capsys
    )
    assert code == 2
    assert failure["typed_failure"] == "l9.semantic-compiler.error/REVISION_MISMATCH"
    assert failure["failing_pass_ref"] == "P9.target_lowering"
    assert (
        "disagrees with its resolved source topology"
        in (failure["diagnostic_coordinates"]["message"])
    )
    assert failure["diagnostic_coordinates"]["disagreeing_sections"] == ["ports"]
    assert not out_root.exists()


def test_manifest_interfaces_or_effects_edited_behind_a_recomputed_digest_are_refused(
    tmp_path, capsys
):
    from l9_semantic_compiler.engine.canonical import digest

    # v3.29.0: interfaces and effects are carried exactly from the source topology, so an edited
    # action surface or consequential set is fabricated realization evidence, refused like ports.
    args = _specimen_args(tmp_path)
    root = Path(args["repository_path"]).parent
    manifest_path = _product_manifest(args)
    for section, edit in (
        ("interfaces", lambda m: m["interfaces"]["forbidden_actions"].clear()),
        ("effects", lambda m: m["effects"]["consequential_operations"].pop()),
    ):
        manifest = yaml.safe_load(manifest_path.read_text())
        edit(manifest)
        manifest["manifest_digest"] = digest(
            {key: value for key, value in manifest.items() if key != "manifest_digest"}
        )
        edited = manifest_path.with_name(f"edited-{section}.yaml")
        edited.write_text(yaml.safe_dump(manifest, sort_keys=True))
        out_root = root / f"build/node-{section}"
        code, failure = _cli_compile(
            _write_wiring_request(edited, out_root, f"edited-{section}"), capsys
        )
        assert code == 2
        assert (
            failure["typed_failure"] == "l9.semantic-compiler.error/REVISION_MISMATCH"
        )
        assert failure["diagnostic_coordinates"]["disagreeing_sections"] == [section]
        assert not out_root.exists()


def _declare_kind_exception_ref(args, value):
    """Declare product.kind_exception_ref on the specimen topology and rebind its exact digest."""
    topology_path = Path(args["topology_path"])
    repository_path = Path(args["repository_path"])
    topology = yaml.safe_load(topology_path.read_text())
    topology["product"]["kind_exception_ref"] = value
    topology_path.write_text(yaml.safe_dump(topology, sort_keys=False))
    repository = yaml.safe_load(repository_path.read_text())
    repository["product_binding"]["topology"]["digest"] = (
        "sha256:" + hashlib.sha256(topology_path.read_bytes()).hexdigest()
    )
    repository_path.write_text(yaml.safe_dump(repository, sort_keys=False))


def test_declared_null_exception_claim_lowers_from_the_resolved_manifest(
    tmp_path, capsys
):
    # A null claim is no claim: the manifest resolves and preserves the declared coordinate, and the
    # realization comparison carries the same field, so lowering succeeds instead of refusing the
    # manifest's product section.
    args = _specimen_args(tmp_path)
    _declare_kind_exception_ref(args, None)
    root = Path(args["repository_path"]).parent
    manifest_path = _product_manifest(args)
    manifest = load_document(manifest_path).document
    assert manifest["unresolved"] == [REALIZATION_GAP]  # W2-3
    assert manifest["product"]["kind_exception_ref"] is None
    out_root = root / "build/node"
    code, result = _cli_compile(
        _write_wiring_request(manifest_path, out_root, "null-claim"), capsys
    )
    assert code == 0, result
    assert result["status"] == "succeeded"
    assert (out_root / "node-wiring.yaml").is_file()


def test_exception_ref_absent_from_the_topology_is_refused_at_lowering(
    tmp_path, capsys
):
    from l9_semantic_compiler.engine.canonical import digest

    # The comparison is exact in both directions: a manifest that gains an exception coordinate its
    # resolved topology never declared no longer realizes that topology.
    args = _specimen_args(tmp_path)
    root = Path(args["repository_path"]).parent
    manifest_path = _product_manifest(args)
    manifest = yaml.safe_load(manifest_path.read_text())
    manifest["product"]["kind_exception_ref"] = (
        "l9.product-kind-exception/memory-hosted-service@1"
    )
    manifest["manifest_digest"] = digest(
        {key: value for key, value in manifest.items() if key != "manifest_digest"}
    )
    edited = manifest_path.with_name("edited-manifest.yaml")
    edited.write_text(yaml.safe_dump(manifest, sort_keys=True))
    out_root = root / "build/node"
    code, failure = _cli_compile(
        _write_wiring_request(edited, out_root, "edited-claim"), capsys
    )
    assert code == 2
    assert failure["typed_failure"] == "l9.semantic-compiler.error/REVISION_MISMATCH"
    assert failure["failing_pass_ref"] == "P9.target_lowering"
    assert failure["diagnostic_coordinates"]["disagreeing_sections"] == ["product"]
    assert not out_root.exists()


def _derived_lock_cli_build(base: Path, capsys) -> tuple[Path, dict]:
    """Specimen → product-lock → product-build --authority-root, through the engine's own CLI."""
    from test_product import (
        _DERIVED_LOCK,
        _canonical_authority_store,
    )

    root = base / "l9-state"
    shutil.copytree(_SPECIMEN, root)
    authority = _canonical_authority_store(base)
    inputs = [
        "--topology",
        str(root / "product-topology.yaml"),
        "--repository-spec",
        str(root / "repository-spec.yaml"),
        "--workflow-spec",
        str(root / "workflow-spec.yaml"),
    ]
    assert (
        main(
            [
                "product-lock",
                *inputs,
                "--authority-root",
                str(authority),
                "--authority-revision",
                "88f6f96c2c1d7b61d7be3ede05df603f2174110b",
                "--output",
                str(root / _DERIVED_LOCK),
            ]
        )
        == 0
    )
    capsys.readouterr()
    out = base / "build"
    code = main(
        [
            "product-build",
            *inputs,
            "--authority-lock",
            str(root / _DERIVED_LOCK),
            "--contract-catalog",
            str(root / "contracts/compiler-core.yaml"),
            "--authority-root",
            str(authority),
            "--output-dir",
            str(out),
        ]
    )
    # W2-3: the specimen's declared roots are unrealized, so product-build exits 2 (unresolved)
    # with that one named gap and still emits the manifest.
    assert code == 2, capsys.readouterr().out
    capsys.readouterr()
    return root, yaml.safe_load((out / "product-manifest.yaml").read_text())


def test_l9_state_resolves_through_a_derived_authority_lock(tmp_path, capsys):
    # The specimen is a regression fixture: the real-source currentness proof runs against the full
    # tree exported from Quantum-L9/l9-wip#27, outside this repository.
    root, manifest = _derived_lock_cli_build(tmp_path, capsys)
    assert manifest["product"] == _STATE_PRODUCT
    assert manifest["unresolved"] == [REALIZATION_GAP]  # W2-3
    gate = manifest["resolved_manifest_gate"]
    assert {k for k, v in gate.items() if not v} == {
        "repository_structure_realized"
    }  # W2-3
    assert gate["derived_authority_lock_verified"] is True
    assert not _SELF_HOST_GATES & set(gate)
    assert manifest["authority"]["authority_revision"] == (
        "Quantum-L9/.github@88f6f96c2c1d7b61d7be3ede05df603f2174110b"
    )
    assert manifest["provenance"]["authority_lock_path"] == (
        ".l9/authority-lock/semantics.lock.yaml"
    )
    index = _target_contract_index(
        yaml.safe_load((root / "repository-spec.yaml").read_text()), root
    )
    assert index is not None and len(index) == 27
    assert (
        manifest["source_topology"]["digest"]
        == yaml.safe_load((root / "repository-spec.yaml").read_text())[
            "product_binding"
        ]["topology"]["digest"]
    )


def test_l9_state_derived_lock_build_replays_identically(tmp_path, capsys):
    first = _derived_lock_cli_build(tmp_path / "a", capsys)[1]
    second = _derived_lock_cli_build(tmp_path / "b" / "nested", capsys)[1]
    assert first == second
    assert first["manifest_digest"] == second["manifest_digest"]

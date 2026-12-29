from pathlib import Path

import pytest
import yaml

from l9_semantic_compiler.engine.errors import InvalidSpec
from l9_semantic_compiler.product.compiler import (
    compile_product,
    declared_root_failures,
    write_product_build,
)

REALIZATION_GATE = "repository_structure_realized"  # W2-3
REALIZATION_GAP = f"resolved_manifest_gate:{REALIZATION_GATE}"


def _self_realized() -> bool:
    """Whether the self-host's declared roots realize in this checkout.

    W2-3 (c2) + CNV-17 (product_authored_source, admitted at Foundation v3.57.0 f2e8d0a5): a root
    whose files are all committed at HEAD with unchanged bytes is product-authored source. A root
    holding an untracked (ignored included, e.g. an editable install's *.egg-info) or modified file
    stays unprovenanced residual. Read from the gate on this checkout, never assumed.
    """
    spec = yaml.safe_load(Path("repository-spec.yaml").read_text("utf-8"))
    return not declared_root_failures(spec, Path.cwd())


def _self_gaps() -> tuple[str, ...]:
    return () if _self_realized() else (REALIZATION_GAP,)


def test_product_build_consumes_all_three_contracts(tmp_path):
    b = compile_product()
    paths = write_product_build(b, tmp_path)
    assert len(paths) == 4
    assert b.product_manifest["provenance"]["product_topology_digest"]
    assert b.product_manifest["provenance"]["repository_spec_digest"]
    assert b.product_manifest["provenance"]["workflow_spec_digest"]


def test_product_manifest_gate_is_fully_resolved():
    b = compile_product()
    assert b.unresolved == _self_gaps()  # only the realization gate may be unresolved
    gate = b.product_manifest["resolved_manifest_gate"]
    assert {k for k, v in gate.items() if not v} == (
        set() if _self_realized() else {REALIZATION_GATE}
    )
    assert b.product_manifest["unresolved"] == list(_self_gaps())
    assert (
        b.product_manifest["conformance"]["resolved_profile_binding"]["semantic_ref"]
        == "l9.semantic-compiler.conformance/compiler-core@1"
    )
    assert b.product_manifest["state"]["state_semantic_refs"]
    assert (
        b.product_manifest["repository_runtime"]["compiler_domain_ledgers"]["root"]
        == ".l9/compiler/"
    )


def test_tampered_conformance_profile_reopens_manifest_gate(tmp_path):
    original = Path(
        "authority/admitted/l9-assurance/semantic-compiler-core.profile.yaml"
    )
    tampered = tmp_path / "profile.yaml"
    doc = yaml.safe_load(original.read_text())
    doc["title"] = "tampered"
    tampered.write_text(yaml.safe_dump(doc, sort_keys=False))

    lock = yaml.safe_load(Path("semantics.lock.yaml").read_text())
    lock["resolved_product_closure"]["conformance_profile"]["path"] = str(tampered)
    lock_path = tmp_path / "lock.yaml"
    lock_path.write_text(yaml.safe_dump(lock, sort_keys=False))

    b = compile_product(authority_lock_path=lock_path)
    assert b.resolved is False
    assert (
        b.product_manifest["resolved_manifest_gate"][
            "conformance_profile_artifact_current"
        ]
        is False
    )


def test_product_manifest_is_dependency_core_and_contract_catalog_is_real():
    b = compile_product()
    assert b.product_manifest["product"]["kind"] == "dependency"
    assert (
        b.product_manifest["product"]["archetype_ref"]
        == "l9.dependency-archetype/semantic-subsystem@1"
    )
    gate = b.product_manifest["resolved_manifest_gate"]
    assert gate["local_contract_catalog_valid"] is True
    assert gate["local_composition_boundary_resolved"] is True
    assert gate["repository_structure_realized"] is _self_realized()
    assert (
        b.product_manifest["compiler_contracts"]["declared_refs"]
        == b.product_manifest["compiler_contracts"]["resolved_refs"]
    )


def test_missing_required_core_contract_reopens_manifest_gate(tmp_path):
    source = yaml.safe_load(Path("contracts/compiler-core.yaml").read_text())
    source["contracts"] = [
        item
        for item in source["contracts"]
        if item["id"] != "l9.semantic-compiler.contract/compile@1"
    ]
    broken = tmp_path / "contracts.yaml"
    broken.write_text(yaml.safe_dump(source, sort_keys=False))
    b = compile_product(contract_catalog_path=broken)
    assert b.resolved is False
    assert (
        b.product_manifest["resolved_manifest_gate"]["local_contract_catalog_valid"]
        is False
    )
    assert any("local_contract_catalog_valid" in x for x in b.unresolved)


def test_node_body_claims_are_not_in_core_manifest():
    b = compile_product()
    topo = b.product_topology_ir["payload"]
    assert topo["runtime"]["participation_model"] == "consumer_bound_dependency"
    assert topo["communication"]["constellation_boundary_required"] is False
    assert topo["adapters"]["inbound"] == []
    assert (
        "l9.pattern/runnable-node@1"
        not in topo["architecture"]["required_pattern_refs"]
    )


def _product_fixture(tmp_path):
    import shutil

    for name in (
        "product-topology.yaml",
        "repository-spec.yaml",
        "workflow-spec.yaml",
        "semantics.lock.yaml",
    ):
        shutil.copy(name, tmp_path / name)
    (tmp_path / "contracts").mkdir()
    shutil.copy(
        "contracts/compiler-core.yaml", tmp_path / "contracts/compiler-core.yaml"
    )
    schema_dir = tmp_path / "authority/admitted/.github"
    schema_dir.mkdir(parents=True)
    shutil.copy(
        "authority/admitted/.github/product_topology.schema.yaml",
        schema_dir / "product_topology.schema.yaml",
    )
    for name in (
        "product_kinds.yaml",
        "node_archetypes.yaml",
        "dependency_archetypes.yaml",
        "authority_model.yaml",
        "repository_registry.yaml",
        # The two optional groups of the lock (docs/adr/0015, 0017): a catalog it names must load.
        "compilation_profiles.yaml",
        "solver_catalog.yaml",
        "architecture_patterns.yaml",
        "derivation_profiles.yaml",
        "port_obligation_ir.schema.yaml",
    ):
        shutil.copy(f"authority/admitted/.github/{name}", schema_dir / name)
    return {
        "topology_path": tmp_path / "product-topology.yaml",
        "repository_path": tmp_path / "repository-spec.yaml",
        "workflow_path": tmp_path / "workflow-spec.yaml",
        "authority_lock_path": tmp_path / "semantics.lock.yaml",
        "contract_catalog_path": tmp_path / "contracts/compiler-core.yaml",
    }


def test_stale_repository_topology_binding_reopens_manifest_gate(tmp_path):
    args = _product_fixture(tmp_path)
    topology = yaml.safe_load(Path(args["topology_path"]).read_text())
    topology["purpose"]["statement"] += " changed"
    Path(args["topology_path"]).write_text(yaml.safe_dump(topology, sort_keys=False))
    build = compile_product(**args)
    assert build.resolved is False
    assert (
        build.product_manifest["resolved_manifest_gate"][
            "product_topology_exact_binding_current"
        ]
        is False
    )
    assert (
        build.product_manifest["resolved_manifest_gate"][
            "source_product_topology_valid"
        ]
        is False
    )


def test_schema_invalid_product_topology_reopens_manifest_even_with_current_digest(
    tmp_path,
):
    import hashlib

    args = _product_fixture(tmp_path)
    topology_path = Path(args["topology_path"])
    topology = yaml.safe_load(topology_path.read_text())
    del topology["identity"]["semantic_scope"]
    topology_path.write_text(yaml.safe_dump(topology, sort_keys=False))
    current_digest = "sha256:" + hashlib.sha256(topology_path.read_bytes()).hexdigest()
    repo_path = Path(args["repository_path"])
    repo = yaml.safe_load(repo_path.read_text())
    repo["product_binding"]["topology"]["digest"] = current_digest
    repo_path.write_text(yaml.safe_dump(repo, sort_keys=False))
    build = compile_product(**args)
    assert build.resolved is False
    assert (
        build.product_manifest["resolved_manifest_gate"][
            "product_topology_exact_binding_current"
        ]
        is True
    )
    assert (
        build.product_manifest["resolved_manifest_gate"][
            "product_topology_schema_valid"
        ]
        is False
    )
    assert (
        build.product_manifest["resolved_manifest_gate"][
            "source_product_topology_valid"
        ]
        is False
    )


def test_core_contract_catalog_is_machine_consumable_for_body_builder():
    catalog = yaml.safe_load(Path("contracts/compiler-core.yaml").read_text())
    assert catalog["schema"] == "l9.semantic-compiler-core-contracts/v2"
    for contract in catalog["contracts"]:
        assert contract["purpose"]
        assert contract["inputs"]
        assert contract["requires"]
        assert contract["guarantees"]
    assert catalog["semantic_algebra"]["primitive_operators"]
    assert catalog["domain_calculi"][0]["admitted_operators"]


def test_runtime_metrics_and_budget_deadline_policy_are_downstream_owned():
    topology = yaml.safe_load(Path("product-topology.yaml").read_text())
    workflow = yaml.safe_load(Path("workflow-spec.yaml").read_text())
    catalog = yaml.safe_load(Path("contracts/compiler-core.yaml").read_text())
    assert topology["observability"]["capability_metrics"] == []
    assert (
        "downstream_node_body_owns_operational_metrics"
        in topology["observability"]["audit_requirement_refs"]
    )
    assert (
        catalog["boundary"]["budget_deadline_owner"] == "downstream_node_body_or_caller"
    )
    assert (
        workflow["failure_semantics"]["runtime_limit_boundary"]["core_enforcement"]
        == "none"
    )
    transitions = workflow["transitions"]["global"]
    assert all(
        item.get("when") not in {"budget_exhausted", "deadline_exceeded"}
        for item in transitions
    )
    assert "budget_exhaustion" not in workflow["failure_semantics"]["block_on"]


def test_product_topology_full_schema_rejects_wrong_field_type_even_with_current_binding(
    tmp_path,
):
    import hashlib

    args = _product_fixture(tmp_path)
    topology_path = Path(args["topology_path"])
    topology = yaml.safe_load(topology_path.read_text())
    # A field that no reader of the compiler needs; those are refused before the schema is asked.
    topology["product"]["versioning_family"] = ["NOT_A_TEXT"]
    topology_path.write_text(yaml.safe_dump(topology, sort_keys=False))
    repo_path = Path(args["repository_path"])
    repo = yaml.safe_load(repo_path.read_text())
    repo["product_binding"]["topology"]["digest"] = (
        "sha256:" + hashlib.sha256(topology_path.read_bytes()).hexdigest()
    )
    repo_path.write_text(yaml.safe_dump(repo, sort_keys=False))
    build = compile_product(**args)
    assert build.resolved is False
    assert (
        build.product_manifest["resolved_manifest_gate"][
            "product_topology_schema_valid"
        ]
        is False
    )


def test_missing_current_root_revision_reopens_manifest_gate(tmp_path):
    import hashlib

    args = _product_fixture(tmp_path)
    topology_path = Path(args["topology_path"])
    topology = yaml.safe_load(topology_path.read_text())
    topology["provenance"].pop("current_revision", None)
    topology_path.write_text(yaml.safe_dump(topology, sort_keys=False))
    repo_path = Path(args["repository_path"])
    repo = yaml.safe_load(repo_path.read_text())
    repo["product_binding"]["topology"]["revision_ref"] = None
    repo["product_binding"]["topology"]["digest"] = (
        "sha256:" + hashlib.sha256(topology_path.read_bytes()).hexdigest()
    )
    repo_path.write_text(yaml.safe_dump(repo, sort_keys=False))
    build = compile_product(**args)
    assert build.resolved is False
    assert (
        build.product_manifest["resolved_manifest_gate"][
            "self_host_current_root_revisions_resolved"
        ]
        is False
    )
    assert (
        build.product_manifest["resolved_manifest_gate"][
            "product_topology_exact_binding_current"
        ]
        is False
    )


def test_compile_contract_requires_outputs_and_errors(tmp_path):
    source = yaml.safe_load(Path("contracts/compiler-core.yaml").read_text())
    contract = next(
        item
        for item in source["contracts"]
        if item["id"] == "l9.semantic-compiler.contract/compile@1"
    )
    contract.pop("outputs", None)
    contract.pop("errors", None)
    broken = tmp_path / "contracts.yaml"
    broken.write_text(yaml.safe_dump(source, sort_keys=False))
    build = compile_product(contract_catalog_path=broken)
    assert build.resolved is False
    assert (
        build.product_manifest["resolved_manifest_gate"]["local_contract_catalog_valid"]
        is False
    )


def _rebind_topology_digest(args):
    import hashlib

    topology_path = Path(args["topology_path"])
    repo_path = Path(args["repository_path"])
    repo = yaml.safe_load(repo_path.read_text())
    repo["product_binding"]["topology"]["digest"] = (
        "sha256:" + hashlib.sha256(topology_path.read_bytes()).hexdigest()
    )
    repo_path.write_text(yaml.safe_dump(repo, sort_keys=False))


def test_product_topology_symbolic_list_members_are_validated(tmp_path):
    args = _product_fixture(tmp_path)
    topology_path = Path(args["topology_path"])
    topology = yaml.safe_load(topology_path.read_text())
    topology["purpose"]["objectives"] = [123]
    topology_path.write_text(yaml.safe_dump(topology, sort_keys=False))
    _rebind_topology_digest(args)
    build = compile_product(**args)
    assert build.resolved is False
    assert (
        build.product_manifest["resolved_manifest_gate"][
            "product_topology_schema_valid"
        ]
        is False
    )


def test_product_topology_schema_digest_is_independently_pinned(tmp_path):
    args = _product_fixture(tmp_path)
    schema_path = tmp_path / "authority/admitted/.github/product_topology.schema.yaml"
    schema = yaml.safe_load(schema_path.read_text())
    schema["purpose"] = "tampered local schema"
    schema_path.write_text(yaml.safe_dump(schema, sort_keys=False))
    from l9_semantic_compiler.engine.loader import load_document

    lock_path = Path(args["authority_lock_path"])
    lock = yaml.safe_load(lock_path.read_text())
    lock["authority"]["current_global_sources"]["product_topology.schema.yaml"][
        "semantic_digest"
    ] = load_document(schema_path).digest
    lock_path.write_text(yaml.safe_dump(lock, sort_keys=False))
    build = compile_product(**args)
    assert build.resolved is False
    assert (
        build.product_manifest["resolved_manifest_gate"][
            "product_topology_schema_valid"
        ]
        is False
    )


def test_compile_contract_rejects_non_string_machine_contract_entries(tmp_path):
    source = yaml.safe_load(Path("contracts/compiler-core.yaml").read_text())
    contract = next(
        item
        for item in source["contracts"]
        if item["id"] == "l9.semantic-compiler.contract/compile@1"
    )
    contract["outputs"] = [123]
    contract["errors"] = [{}]
    contract["requires"] = [None]
    contract["guarantees"] = [False]
    broken = tmp_path / "contracts.yaml"
    broken.write_text(yaml.safe_dump(source, sort_keys=False))
    build = compile_product(contract_catalog_path=broken)
    assert build.resolved is False
    assert (
        build.product_manifest["resolved_manifest_gate"]["local_contract_catalog_valid"]
        is False
    )


_ADMITTED_GITHUB = Path("authority/admitted/.github")
_CANONICAL_CATALOGS = (
    "product_kinds.yaml",
    "node_archetypes.yaml",
    "dependency_archetypes.yaml",
    "authority_model.yaml",
    "product_topology.schema.yaml",
    "repository_registry.yaml",
)
_CANONICAL_AUTHORITY_REVISION = "6f4ab2cfd6956353335612ba3ede6789233ff58d"
_REPOSITORY_SELF_HOST_GATES = {
    "local_contract_catalog_valid",
    "local_composition_boundary_resolved",
    "repository_ledger_paths_resolved",
}
_SELF_HOST_GATES = _REPOSITORY_SELF_HOST_GATES | {
    "conformance_profile_coordinate_bound",
    "conformance_profile_artifact_current",
    "state_boundary_resolved",
}


def _canonical_node_obligations(archetype_ref):
    # Test material assembled from the admitted canonical catalogs; not a canonical Node definition.
    kind = yaml.safe_load((_ADMITTED_GITHUB / "product_kinds.yaml").read_text())[
        "kinds"
    ]["node"]
    archetypes = {
        a["id"]: a
        for a in yaml.safe_load(
            (_ADMITTED_GITHUB / "node_archetypes.yaml").read_text()
        )["archetypes"]
    }
    patterns, classes, pending = set(kind["required_patterns"]), set(), [archetype_ref]
    while pending:
        archetype = archetypes[pending.pop()]
        patterns.update(archetype.get("requires", {}).get("architecture_patterns", []))
        classes.update(archetype.get("requires", {}).get("conformance_classes", []))
        pending.extend(archetype.get("extends", []))
    return kind, sorted(patterns), sorted(classes)


def _node_fixture(tmp_path, archetype_ref="l9.node-archetype/worker@1"):
    import shutil

    args = _product_fixture(tmp_path)
    profile = Path(
        "authority/admitted/l9-assurance/semantic-compiler-core.profile.yaml"
    )
    (tmp_path / profile.parent).mkdir(parents=True)
    shutil.copy(profile, tmp_path / profile)
    (tmp_path / "src").mkdir()
    (tmp_path / "tests").mkdir()
    kind, patterns, classes = _canonical_node_obligations(archetype_ref)
    topology_path = Path(args["topology_path"])
    topology = yaml.safe_load(topology_path.read_text())
    topology["product"].update(
        id="l9.fixture/generic-node", kind="node", archetype_ref=archetype_ref
    )
    topology["identity"]["dimensions"] = {
        dimension.removesuffix("_identity"): {"identity_ref": f"l9.fixture/{dimension}"}
        for dimension in kind["identity_dimensions"]
    }
    topology["consumption"]["model"] = kind["consumption_model"]
    topology["consumption"]["forbidden_consumption_modes"] = [
        mode
        for mode in topology["consumption"]["forbidden_consumption_modes"]
        if mode != f"{kind['consumption_model']}_as_canonical_consumption"
    ]
    topology["deployment"].update(
        model=kind["deployment_model"],
        deployment_unit="fixture_runtime",
        runtime_boundary="fixture_node_process",
        scaling_boundary="node_owned",
        failure_boundary="node_owned",
        upgrade_boundary="fixture_release_binding",
        deployment_constraints=["fixture node owns its runtime lifecycle"],
    )
    topology["runtime"] = {
        "participation_model": "fixture_node_runtime",
        "process_model": "fixture_node_process",
        "concurrency_model": "fixture_node_owned",
        "resource_model": "fixture_node_owned",
    }
    topology["communication"]["constellation_boundary_required"] = True
    topology["architecture"]["required_pattern_refs"] = patterns
    # A generic Node declares no conformance profile: archetype-required classes are its obligation.
    topology["conformance"] = {
        "profile_refs": [],
        "required_classes": classes,
        "final_conformance_required": True,
    }
    # Fixture-owned state semantics: nothing of the compiler's own state boundary remains.
    topology["state"] = {
        "owns_authoritative_state": True,
        "state_semantic_refs": ["l9.fixture.state/revisioned@1"],
        "cache_authority": "none",
    }
    topology["ports"]["inbound"] = []
    topology_path.write_text(yaml.safe_dump(topology, sort_keys=False))
    repo_path = Path(args["repository_path"])
    repo = yaml.safe_load(repo_path.read_text())
    repo["source_surfaces"]["authoritative"].pop("compiler_domain")
    repo["repository_structure"].pop("compiler_domain_ledgers")
    repo_path.write_text(yaml.safe_dump(repo, sort_keys=False))
    lock_path = Path(args["authority_lock_path"])
    lock = yaml.safe_load(lock_path.read_text())
    # The compiler's private self-host closure is not this Node's declaration.
    lock.pop("resolved_product_closure")
    lock_path.write_text(yaml.safe_dump(lock, sort_keys=False))
    _rebind_topology_digest(args)
    return args


def _retopologize(args, mutate):
    topology_path = Path(args["topology_path"])
    topology = yaml.safe_load(topology_path.read_text())
    mutate(topology)
    topology_path.write_text(yaml.safe_dump(topology, sort_keys=False))
    _rebind_topology_digest(args)
    return compile_product(**args)


def test_admitted_catalogs_are_bound_by_exact_lock_coordinates():
    import hashlib

    from l9_semantic_compiler.engine.canonical import digest

    lock = yaml.safe_load(Path("semantics.lock.yaml").read_text())
    assert (
        lock["authority"]["baseline_revision"]
        == "31b4f4f699becb1437b4804c308650bbad60c00e"
    )
    from l9_semantic_compiler.product.compiler import _CANONICAL_CATALOG_PINS

    for name in _CANONICAL_CATALOGS:
        binding = lock["authority"]["current_global_sources"][name]
        raw = Path(binding["path"]).read_bytes()
        assert (
            hashlib.sha1(
                b"blob %d\0" % len(raw) + raw, usedforsecurity=False
            ).hexdigest()
            == binding["blob_sha"]
        )
        assert digest(yaml.safe_load(raw)) == binding["semantic_digest"]
        # Every consumed catalog is bound at the one verified canonical revision, and the lock agrees
        # with the compiler's own pin for that revision.
        assert binding["source_revision"] == _CANONICAL_AUTHORITY_REVISION
        _, pinned_blob, pinned_digest = _CANONICAL_CATALOG_PINS[name]
        assert (binding["blob_sha"], binding["semantic_digest"]) == (
            pinned_blob,
            pinned_digest,
        )


def test_dependency_self_product_resolves_through_catalog_resolver():
    gate = compile_product().product_manifest["resolved_manifest_gate"]
    assert gate["product_kind_resolved"] is True
    assert gate["product_archetype_resolved"] is True
    assert gate["architecture_obligations_resolved"] is True
    assert gate["conformance_requirements_resolved"] is True
    assert _SELF_HOST_GATES <= set(gate)


def test_node_product_kind_resolves_from_canonical_catalogs(tmp_path):
    build = compile_product(**_node_fixture(tmp_path))
    gate = build.product_manifest["resolved_manifest_gate"]
    assert build.product_manifest["product"] == {
        "id": "l9.fixture/generic-node",
        "kind": "node",
        "archetype_ref": "l9.node-archetype/worker@1",
    }
    assert gate["product_kind_resolved"] is True
    assert gate["product_archetype_resolved"] is True
    assert gate["architecture_obligations_resolved"] is True
    assert gate["dependency_identity_dimensions_resolved"] is True
    assert gate["authority_boundaries_valid"] is True
    # Without a bound contract catalog the provided capability contract cannot resolve: that gate,
    # and only that gate, keeps this synthetic Node unresolved.
    assert build.unresolved == (
        "resolved_manifest_gate:capability_closure_resolved",
        REALIZATION_GAP,  # W2-3: the fixture's declared roots are unrealized
    )
    assert not _SELF_HOST_GATES & set(gate)
    assert gate["conformance_requirements_resolved"] is True
    assert build.product_manifest["conformance"]["resolved_profile_binding"] is None
    assert (
        build.product_manifest["authority"]["authority_revision"]
        == "Quantum-L9/.github@6f4ab2cfd6956353335612ba3ede6789233ff58d"
    )
    assert (
        build.product_manifest["authority"]["declared_labels"]["effective_revision"]
        == "l9-semantic-compiler-product-closure@1"
    )


def test_node_kind_with_dependency_catalog_archetype_is_unresolved(tmp_path):
    args = _node_fixture(tmp_path)
    build = _retopologize(
        args,
        lambda t: t["product"].update(
            archetype_ref="l9.dependency-archetype/semantic-subsystem@1"
        ),
    )
    gate = build.product_manifest["resolved_manifest_gate"]
    assert gate["product_kind_resolved"] is True
    assert gate["product_archetype_resolved"] is False
    assert gate["architecture_obligations_resolved"] is False
    assert build.resolved is False


def test_unregistered_archetype_under_admitted_kind_is_unresolved(tmp_path):
    args = _node_fixture(tmp_path)
    build = _retopologize(
        args,
        lambda t: t["product"].update(archetype_ref="l9.node-archetype/unregistered@1"),
    )
    gate = build.product_manifest["resolved_manifest_gate"]
    assert gate["product_kind_resolved"] is True
    assert gate["product_archetype_resolved"] is False
    assert build.resolved is False


def test_unknown_product_kind_is_unresolved(tmp_path):
    args = _node_fixture(tmp_path)
    build = _retopologize(args, lambda t: t["product"].update(kind="service"))
    gate = build.product_manifest["resolved_manifest_gate"]
    assert gate["product_kind_resolved"] is False
    assert gate["product_archetype_resolved"] is False
    assert build.resolved is False
    assert "resolved_manifest_gate:product_kind_resolved" in build.unresolved


def test_sdk_product_kind_remains_unresolved(tmp_path):
    args = _node_fixture(tmp_path)
    build = _retopologize(args, lambda t: t["product"].update(kind="sdk"))
    gate = build.product_manifest["resolved_manifest_gate"]
    assert gate["product_kind_resolved"] is False
    assert gate["product_archetype_resolved"] is False
    assert build.resolved is False


def test_node_missing_canonical_pattern_fails_architecture_obligations(tmp_path):
    args = _node_fixture(tmp_path)
    build = _retopologize(
        args,
        lambda t: t["architecture"]["required_pattern_refs"].remove(
            "l9.pattern/runnable-node@1"
        ),
    )
    gate = build.product_manifest["resolved_manifest_gate"]
    assert gate["product_kind_resolved"] is True
    assert gate["product_archetype_resolved"] is True
    assert gate["architecture_obligations_resolved"] is False
    assert build.resolved is False


def test_node_missing_inherited_archetype_pattern_fails_architecture_obligations(
    tmp_path,
):
    args = _node_fixture(tmp_path)
    build = _retopologize(
        args,
        lambda t: t["architecture"]["required_pattern_refs"].remove(
            "l9.pattern/authority-candidate-admission@1"
        ),
    )
    gate = build.product_manifest["resolved_manifest_gate"]
    assert gate["product_archetype_resolved"] is True
    assert gate["architecture_obligations_resolved"] is False


def test_tampered_admitted_archetype_catalog_fails_closed(tmp_path):
    args = _node_fixture(tmp_path)
    catalog = tmp_path / "authority/admitted/.github/node_archetypes.yaml"
    catalog.write_bytes(catalog.read_bytes() + b"# tampered\n")
    build = compile_product(**args)
    gate = build.product_manifest["resolved_manifest_gate"]
    assert gate["product_kind_resolved"] is True
    assert gate["product_archetype_resolved"] is False
    assert build.resolved is False


def test_tampered_product_kind_catalog_cannot_admit_sdk_even_with_rebound_lock(
    tmp_path,
):
    import hashlib

    from l9_semantic_compiler.engine.canonical import digest

    args = _node_fixture(tmp_path)
    catalog_path = tmp_path / "authority/admitted/.github/product_kinds.yaml"
    catalog = yaml.safe_load(catalog_path.read_text())
    catalog["kinds"]["sdk"] = dict(catalog["kinds"]["node"])
    catalog["catalog_status"]["admitted_kinds"].append("sdk")
    catalog["catalog_status"]["unresolved_kinds"] = []
    catalog_path.write_text(yaml.safe_dump(catalog, sort_keys=False))
    build = _retopologize(args, lambda t: t["product"].update(kind="sdk"))
    assert (
        build.product_manifest["resolved_manifest_gate"]["product_kind_resolved"]
        is False
    )
    raw = catalog_path.read_bytes()
    lock_path = Path(args["authority_lock_path"])
    lock = yaml.safe_load(lock_path.read_text())
    lock["authority"]["current_global_sources"]["product_kinds.yaml"].update(
        blob_sha=hashlib.sha1(
            b"blob %d\0" % len(raw) + raw, usedforsecurity=False
        ).hexdigest(),
        semantic_digest=digest(catalog),
    )
    lock_path.write_text(yaml.safe_dump(lock, sort_keys=False))
    build = compile_product(**args)
    assert (
        build.product_manifest["resolved_manifest_gate"]["product_kind_resolved"]
        is False
    )
    assert build.resolved is False


def test_product_build_cli_accepts_external_product_paths(tmp_path, monkeypatch):
    from l9_semantic_compiler.cli import main

    (tmp_path / "product").mkdir()
    args = {
        key: str(Path(value).resolve())
        for key, value in _node_fixture(tmp_path / "product").items()
    }
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    monkeypatch.chdir(elsewhere)
    code = main(
        [
            "product-build",
            "--topology",
            args["topology_path"],
            "--repository-spec",
            args["repository_path"],
            "--workflow-spec",
            args["workflow_path"],
            "--authority-lock",
            args["authority_lock_path"],
            "--contract-catalog",
            args["contract_catalog_path"],
            "--output-dir",
            str(tmp_path / "out"),
        ]
    )
    manifest = yaml.safe_load((tmp_path / "out/product-manifest.yaml").read_text())
    assert code == 2
    assert manifest["product"]["id"] == "l9.fixture/generic-node"
    assert manifest["product"]["kind"] == "node"
    assert manifest["resolved_manifest_gate"]["product_kind_resolved"] is True


def test_self_build_gate_keeps_full_self_host_closure():
    build = compile_product()
    gate = build.product_manifest["resolved_manifest_gate"]
    assert build.unresolved == _self_gaps()
    assert _SELF_HOST_GATES <= set(gate)
    assert (
        build.product_manifest["authority"]["authority_revision"]
        == "Quantum-L9/.github@6f4ab2cfd6956353335612ba3ede6789233ff58d"
    )
    assert (
        build.product_manifest["authority"]["declared_labels"]["effective_revision"]
        == "l9-semantic-compiler-product-closure@1"
    )
    assert (
        build.product_manifest["provenance"]["authority_lock_path"]
        == "semantics.lock.yaml"
    )


def test_dropping_lock_conformance_binding_cannot_resolve_declared_profile(tmp_path):
    args = _product_fixture(tmp_path)
    lock_path = Path(args["authority_lock_path"])
    lock = yaml.safe_load(lock_path.read_text())
    lock["resolved_product_closure"].pop("conformance_profile")
    lock["resolved_product_closure"].pop("state_boundary")
    lock_path.write_text(yaml.safe_dump(lock, sort_keys=False))
    build = compile_product(**args)
    gate = build.product_manifest["resolved_manifest_gate"]
    # The topology still declares its profile, so the missing binding fails closed.
    assert gate["conformance_profile_coordinate_bound"] is False
    assert gate["conformance_profile_artifact_current"] is False
    # A state boundary is declared by the lock closure; without that declaration it is not applicable.
    assert "state_boundary_resolved" not in gate
    assert build.resolved is False


def test_unbound_additional_conformance_profile_ref_is_unresolved(tmp_path):
    args = _node_fixture(tmp_path)
    build = _retopologize(
        args,
        lambda t: t["conformance"]["profile_refs"].append("l9.conformance/unbound@1"),
    )
    assert (
        build.product_manifest["resolved_manifest_gate"][
            "conformance_profile_coordinate_bound"
        ]
        is False
    )
    assert build.resolved is False


def test_substituted_contract_catalog_cannot_stand_in_for_declared_catalog(tmp_path):
    import shutil

    args = _product_fixture(tmp_path)
    declared = Path(args["contract_catalog_path"])
    substitute = tmp_path / "substitute.yaml"
    shutil.copy(declared, substitute)
    source = yaml.safe_load(declared.read_text())
    source["contracts"] = []
    declared.write_text(yaml.safe_dump(source, sort_keys=False))
    build = compile_product(**{**args, "contract_catalog_path": substitute})
    assert (
        build.product_manifest["resolved_manifest_gate"]["local_contract_catalog_valid"]
        is False
    )


def test_missing_declared_contract_catalog_is_unresolved_not_a_crash(tmp_path):
    args = _product_fixture(tmp_path)
    Path(args["contract_catalog_path"]).unlink()
    build = compile_product(**args)
    assert (
        build.product_manifest["resolved_manifest_gate"]["local_contract_catalog_valid"]
        is False
    )
    assert build.resolved is False


def test_kind_inconsistent_with_canonical_consumption_model_is_unresolved(tmp_path):
    args = _node_fixture(tmp_path)
    build = _retopologize(
        args, lambda t: t["consumption"].update(model="local_composition")
    )
    gate = build.product_manifest["resolved_manifest_gate"]
    assert gate["product_kind_resolved"] is False
    assert build.resolved is False


def test_dependency_kind_with_node_catalog_archetype_is_unresolved(tmp_path):
    args = _product_fixture(tmp_path)
    build = _retopologize(
        args, lambda t: t["product"].update(archetype_ref="l9.node-archetype/worker@1")
    )
    gate = build.product_manifest["resolved_manifest_gate"]
    assert gate["product_kind_resolved"] is True
    assert gate["product_archetype_resolved"] is False
    assert gate["architecture_obligations_resolved"] is False


def test_extending_archetype_own_and_inherited_obligations_are_enforced(tmp_path):
    args = _node_fixture(
        tmp_path, archetype_ref="l9.node-archetype/authoritative-state@1"
    )
    gate = compile_product(**args).product_manifest["resolved_manifest_gate"]
    assert gate["architecture_obligations_resolved"] is True
    assert gate["conformance_requirements_resolved"] is True
    build = _retopologize(
        args,
        lambda t: t["architecture"]["required_pattern_refs"].remove(
            "l9.pattern/immutable-revisioned-state@1"
        ),
    )
    assert (
        build.product_manifest["resolved_manifest_gate"]["product_archetype_resolved"]
        is True
    )
    assert (
        build.product_manifest["resolved_manifest_gate"][
            "architecture_obligations_resolved"
        ]
        is False
    )
    build = _retopologize(
        args,
        lambda t: t["architecture"]["required_pattern_refs"].append(
            "l9.pattern/immutable-revisioned-state@1"
        ),
    )
    assert (
        build.product_manifest["resolved_manifest_gate"][
            "architecture_obligations_resolved"
        ]
        is True
    )
    build = _retopologize(
        args, lambda t: t["conformance"]["required_classes"].remove("adapter")
    )
    assert (
        build.product_manifest["resolved_manifest_gate"][
            "conformance_requirements_resolved"
        ]
        is False
    )


def test_worker_missing_inherited_conformance_class_is_unresolved(tmp_path):
    args = _node_fixture(tmp_path)
    build = _retopologize(
        args, lambda t: t["conformance"]["required_classes"].remove("runtime")
    )
    gate = build.product_manifest["resolved_manifest_gate"]
    assert gate["product_archetype_resolved"] is True
    assert gate["conformance_requirements_resolved"] is False


def test_lock_only_pin_drift_fails_closed_without_file_change(tmp_path):
    args = _node_fixture(tmp_path)
    lock_path = Path(args["authority_lock_path"])
    lock = yaml.safe_load(lock_path.read_text())
    lock["authority"]["current_global_sources"]["node_archetypes.yaml"]["blob_sha"] = (
        "0" * 40
    )
    lock_path.write_text(yaml.safe_dump(lock, sort_keys=False))
    gate = compile_product(**args).product_manifest["resolved_manifest_gate"]
    assert gate["product_kind_resolved"] is True
    assert gate["product_archetype_resolved"] is False


def test_archetype_extends_cycle_fails_closed(tmp_path, monkeypatch):
    import hashlib

    from l9_semantic_compiler.engine.canonical import digest
    from l9_semantic_compiler.product import compiler as product_compiler

    args = _node_fixture(tmp_path)
    catalog_path = tmp_path / "authority/admitted/.github/node_archetypes.yaml"
    catalog = yaml.safe_load(catalog_path.read_text())
    base = next(
        a
        for a in catalog["archetypes"]
        if a["id"] == "l9.node-archetype/semantic-capability@1"
    )
    base["extends"] = ["l9.node-archetype/worker@1"]
    catalog_path.write_text(yaml.safe_dump(catalog, sort_keys=False))
    raw = catalog_path.read_bytes()
    blob, semantic = (
        hashlib.sha1(b"blob %d\0" % len(raw) + raw, usedforsecurity=False).hexdigest(),
        digest(catalog),
    )
    pins = dict(product_compiler._CANONICAL_CATALOG_PINS)
    pins["node_archetypes.yaml"] = (pins["node_archetypes.yaml"][0], blob, semantic)
    monkeypatch.setattr(product_compiler, "_CANONICAL_CATALOG_PINS", pins)
    lock_path = Path(args["authority_lock_path"])
    lock = yaml.safe_load(lock_path.read_text())
    lock["authority"]["current_global_sources"]["node_archetypes.yaml"].update(
        blob_sha=blob, semantic_digest=semantic
    )
    lock_path.write_text(yaml.safe_dump(lock, sort_keys=False))
    gate = compile_product(**args).product_manifest["resolved_manifest_gate"]
    assert gate["product_kind_resolved"] is True
    assert gate["product_archetype_resolved"] is False


def test_external_manifest_is_independent_of_checkout_location(tmp_path):
    digests = []
    for name in ("a", "b"):
        (tmp_path / name).mkdir()
        args = {
            key: Path(value).resolve()
            for key, value in _node_fixture(tmp_path / name).items()
        }
        build = compile_product(**args)
        assert (
            build.product_manifest["resolved_manifest_gate"]["product_kind_resolved"]
            is True
        )
        digests.append(build.product_manifest["manifest_digest"])
    assert digests[0] == digests[1]


def test_topology_forbidding_its_own_kind_consumption_model_is_unresolved(tmp_path):
    args = _node_fixture(tmp_path)
    build = _retopologize(
        args,
        lambda t: t["consumption"]["forbidden_consumption_modes"].append(
            "remote_invocation_as_canonical_consumption"
        ),
    )
    assert (
        build.product_manifest["resolved_manifest_gate"]["product_kind_resolved"]
        is False
    )


def test_capability_contract_without_bound_catalog_is_unresolved(tmp_path):
    args = _node_fixture(tmp_path)
    build = _retopologize(
        args,
        lambda t: t["capabilities"]["provides"][0].update(
            contract_refs=["l9.fixture.contract/invented@1"]
        ),
    )
    gate = build.product_manifest["resolved_manifest_gate"]
    assert gate["capability_closure_resolved"] is False
    assert build.resolved is False


_TARGET_IDS = ("urn:l9:fixture:ThingRequest:1.0", "urn:l9:fixture:ThingResult:1.0")


def _write_target_schema(directory, name, identity, **extra):
    import json

    directory.mkdir(parents=True, exist_ok=True)
    document = {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$id": identity,
        "type": "object",
        **extra,
    }
    (directory / name).write_text(json.dumps(document, sort_keys=True))


def _target_fixture(tmp_path, ports=None, adapters=None):
    # A synthetic target whose RepositorySpec declares its own JSON Schema contract source.
    args = _node_fixture(tmp_path)
    schemas = tmp_path / "contracts/schemas"
    for identity in _TARGET_IDS:
        _write_target_schema(schemas, identity.split(":")[3] + ".schema.json", identity)
    repo_path = Path(args["repository_path"])
    repo = yaml.safe_load(repo_path.read_text())
    repo["source_surfaces"]["authoritative"]["target_domain"] = [
        {
            "path": "contracts/schemas/",
            "semantic_role": "fixture_public_contract_schemas",
        }
    ]
    repo_path.write_text(yaml.safe_dump(repo, sort_keys=False))

    def mutate(t):
        t["capabilities"]["provides"][0]["contract_refs"] = list(_TARGET_IDS)
        t["ports"] = ports if ports is not None else {"inbound": [], "outbound": []}
        t["adapters"] = (
            adapters if adapters is not None else {"inbound": [], "outbound": []}
        )
        t["providers"]["allowed"] = [
            {"provider": "fixture-provider", "semantic_authority": "none"}
        ]

    _retopologize(args, mutate)
    return args


def _fixture_port(port_ref="l9.fixture.port/thing@1", contract_refs=_TARGET_IDS):
    return {
        "port_ref": port_ref,
        "capability_ref": "l9.capability/semantic-compilation",
        "contract_refs": list(contract_refs),
    }


def _gate_of(args):
    build = compile_product(**args)
    return build, build.product_manifest["resolved_manifest_gate"]


def test_target_json_schema_id_resolves_as_target_owned_contract(tmp_path):
    build, gate = _gate_of(_target_fixture(tmp_path))
    assert gate["capability_closure_resolved"] is True
    assert build.unresolved == (REALIZATION_GAP,), build.unresolved  # W2-3


def test_capability_referencing_absent_target_contract_is_unresolved(tmp_path):
    args = _target_fixture(tmp_path)
    build = _retopologize(
        args,
        lambda t: t["capabilities"]["provides"][0]["contract_refs"].append(
            "urn:l9:fixture:Absent:1.0"
        ),
    )
    assert (
        build.product_manifest["resolved_manifest_gate"]["capability_closure_resolved"]
        is False
    )
    assert build.resolved is False


def test_incompatible_duplicate_target_identity_fails_closed(tmp_path):
    args = _target_fixture(tmp_path)
    _write_target_schema(
        tmp_path / "contracts/schemas",
        "Other.schema.json",
        _TARGET_IDS[0],
        title="different",
    )
    _, gate = _gate_of(args)
    assert gate["capability_closure_resolved"] is False


def test_identical_duplicate_target_identity_is_not_ambiguous(tmp_path):
    import shutil

    args = _target_fixture(tmp_path)
    copies = tmp_path / "contracts/copies"
    copies.mkdir()
    shutil.copy(
        tmp_path / "contracts/schemas/ThingRequest.schema.json",
        copies / "ThingRequest.schema.json",
    )
    repo_path = Path(args["repository_path"])
    repo = yaml.safe_load(repo_path.read_text())
    repo["source_surfaces"]["authoritative"]["target_domain"].append(
        {"path": "contracts/copies/", "semantic_role": "fixture_mirror"}
    )
    repo_path.write_text(yaml.safe_dump(repo, sort_keys=False))
    _, gate = _gate_of(args)
    assert gate["capability_closure_resolved"] is True


def test_malformed_schema_claiming_identity_fails_closed(tmp_path):
    # The malformed schema claims an identity nothing references, so only whole-index failure can catch it.
    args = _target_fixture(tmp_path)
    _write_target_schema(
        tmp_path / "contracts/schemas",
        "Unused.schema.json",
        "urn:l9:fixture:Unused:1.0",
        type=123,
    )
    _, gate = _gate_of(args)
    assert gate["capability_closure_resolved"] is False


def test_target_source_escaping_repository_root_fails_closed(tmp_path):
    outside = tmp_path / "outside"
    _write_target_schema(outside, "Thing.schema.json", "urn:l9:fixture:Outside:1.0")
    (tmp_path / "product").mkdir()
    args = _target_fixture(tmp_path / "product")
    repo_path = Path(args["repository_path"])
    repo = yaml.safe_load(repo_path.read_text())
    repo["source_surfaces"]["authoritative"]["target_domain"].append(
        {"path": "../outside/", "semantic_role": "fixture_escape"}
    )
    repo_path.write_text(yaml.safe_dump(repo, sort_keys=False))
    _, gate = _gate_of(args)
    assert gate["capability_closure_resolved"] is False


def test_missing_declared_target_source_fails_closed(tmp_path):
    args = _target_fixture(tmp_path)
    repo_path = Path(args["repository_path"])
    repo = yaml.safe_load(repo_path.read_text())
    repo["source_surfaces"]["authoritative"]["target_domain"].append(
        {"path": "contracts/absent.yaml", "semantic_role": "fixture_absent"}
    )
    repo_path.write_text(yaml.safe_dump(repo, sort_keys=False))
    _, gate = _gate_of(args)
    assert gate["capability_closure_resolved"] is False


def test_target_owned_port_resolves_without_global_registration(tmp_path):
    build, gate = _gate_of(
        _target_fixture(tmp_path, ports={"inbound": [_fixture_port()], "outbound": []})
    )
    assert gate["required_ports_resolved"] is True
    assert build.unresolved == (REALIZATION_GAP,), build.unresolved  # W2-3


def test_port_referencing_unknown_contract_is_unresolved(tmp_path):
    port = _fixture_port(contract_refs=[*_TARGET_IDS, "urn:l9:fixture:Unknown:1.0"])
    _, gate = _gate_of(
        _target_fixture(tmp_path, ports={"inbound": [port], "outbound": []})
    )
    assert gate["required_ports_resolved"] is False


def test_port_without_explicit_identity_or_contracts_is_unresolved(tmp_path):
    for name, port in (
        ("unknown", _fixture_port(port_ref="Unknown")),
        ("missing", {k: v for k, v in _fixture_port().items() if k != "port_ref"}),
        ("no_contracts", _fixture_port(contract_refs=())),
    ):
        (tmp_path / name).mkdir()
        _, gate = _gate_of(
            _target_fixture(tmp_path / name, ports={"inbound": [port], "outbound": []})
        )
        assert gate["required_ports_resolved"] is False, name


def test_forbidden_port_never_resolves_as_active(tmp_path):
    ports = {
        "inbound": [_fixture_port()],
        "outbound": [],
        "forbidden": ["l9.fixture.port/thing@1"],
    }
    _, gate = _gate_of(_target_fixture(tmp_path, ports=ports))
    assert gate["required_ports_resolved"] is False


def _fixture_adapter(**overrides):
    adapter = {
        "adapter_ref": "l9.fixture.adapter/thing-provider@1",
        "port_ref": "l9.fixture.port/thing@1",
        "provider_ref": "fixture-provider",
    }
    adapter.update(overrides)
    return {k: v for k, v in adapter.items() if v is not None}


def test_non_empty_adapter_with_resolvable_bindings_resolves(tmp_path):
    ports = {"inbound": [_fixture_port()], "outbound": []}
    adapters = {"inbound": [], "provider": [_fixture_adapter()]}
    build, gate = _gate_of(_target_fixture(tmp_path, ports=ports, adapters=adapters))
    assert gate["required_adapters_resolved"] is True
    assert build.unresolved == (REALIZATION_GAP,), build.unresolved  # W2-3


def test_adapter_with_unknown_or_unresolved_binding_is_unresolved(tmp_path):
    ports = {"inbound": [_fixture_port()], "outbound": []}
    cases = {
        "unknown_identity": _fixture_adapter(adapter_ref="Unknown"),
        "unknown_port": _fixture_adapter(port_ref="l9.fixture.port/undeclared@1"),
        "unresolved_contract": _fixture_adapter(
            contract_refs=["urn:l9:fixture:Absent:1.0"]
        ),
        "undeclared_capability": _fixture_adapter(
            capability_ref="l9.capability/undeclared"
        ),
    }
    for name, adapter in cases.items():
        (tmp_path / name).mkdir()
        args = _target_fixture(
            tmp_path / name, ports=ports, adapters={"provider": [adapter]}
        )
        _, gate = _gate_of(args)
        assert gate["required_adapters_resolved"] is False, name


def test_adapter_realizing_an_unresolved_port_is_unresolved(tmp_path):
    ports = {
        "inbound": [_fixture_port(contract_refs=["urn:l9:fixture:Absent:1.0"])],
        "outbound": [],
    }
    _, gate = _gate_of(
        _target_fixture(
            tmp_path, ports=ports, adapters={"provider": [_fixture_adapter()]}
        )
    )
    assert gate["required_adapters_resolved"] is False


def test_provider_identity_cannot_stand_in_for_semantic_port_or_contract(tmp_path):
    ports = {"inbound": [_fixture_port()], "outbound": []}
    cases = {
        "provider_only": _fixture_adapter(port_ref=None),
        "provider_as_port": _fixture_adapter(port_ref="fixture-provider"),
        "undeclared_provider": _fixture_adapter(provider_ref="undeclared-provider"),
        "undeclared_provider_key": _fixture_adapter(provider="undeclared-provider"),
    }
    for name, adapter in cases.items():
        (tmp_path / name).mkdir()
        args = _target_fixture(
            tmp_path / name, ports=ports, adapters={"provider": [adapter]}
        )
        _, gate = _gate_of(args)
        assert gate["required_adapters_resolved"] is False, name


def test_outbound_and_extension_ports_resolve_through_the_same_target_authority(
    tmp_path,
):
    ports = {
        "inbound": [],
        "outbound": [_fixture_port(port_ref="l9.fixture.port/out@1")],
        "extension": [
            _fixture_port(
                port_ref="l9.fixture.port/ext@1",
                contract_refs=["urn:l9:fixture:Absent:1.0"],
            )
        ],
    }
    _, gate = _gate_of(_target_fixture(tmp_path, ports=ports))
    assert gate["required_ports_resolved"] is False
    ports["extension"] = []
    (tmp_path / "ok").mkdir()
    _, gate = _gate_of(_target_fixture(tmp_path / "ok", ports=ports))
    assert gate["required_ports_resolved"] is True


def test_duplicate_port_or_adapter_identity_is_unresolved(tmp_path):
    ports = {"inbound": [_fixture_port(), _fixture_port()], "outbound": []}
    _, gate = _gate_of(_target_fixture(tmp_path, ports=ports))
    assert gate["required_ports_resolved"] is False
    (tmp_path / "adapters").mkdir()
    ports = {"inbound": [_fixture_port()], "outbound": []}
    adapters = {"provider": [_fixture_adapter(), _fixture_adapter()]}
    _, gate = _gate_of(
        _target_fixture(tmp_path / "adapters", ports=ports, adapters=adapters)
    )
    assert gate["required_adapters_resolved"] is False


def test_forbidden_adapter_never_resolves(tmp_path):
    ports = {"inbound": [_fixture_port()], "outbound": []}
    adapters = {
        "provider": [_fixture_adapter()],
        "forbidden": ["l9.fixture.adapter/thing-provider@1"],
    }
    _, gate = _gate_of(_target_fixture(tmp_path, ports=ports, adapters=adapters))
    assert gate["required_adapters_resolved"] is False


def test_adapter_needs_a_resolved_port_link_not_a_capability_alone(tmp_path):
    ports = {"inbound": [_fixture_port()], "outbound": []}
    adapter = _fixture_adapter(
        port_ref=None, capability_ref="l9.capability/semantic-compilation"
    )
    _, gate = _gate_of(
        _target_fixture(tmp_path, ports=ports, adapters={"provider": [adapter]})
    )
    assert gate["required_adapters_resolved"] is False


def test_realizes_port_link_resolves_only_by_port_identity_never_by_name(tmp_path):
    named_port = {**_fixture_port(), "name": "ThingPort"}
    ports = {"inbound": [named_port], "outbound": []}
    by_identity = _fixture_adapter(
        port_ref=None, realizes_port="l9.fixture.port/thing@1"
    )
    _, gate = _gate_of(
        _target_fixture(tmp_path, ports=ports, adapters={"provider": [by_identity]})
    )
    assert gate["required_adapters_resolved"] is True
    (tmp_path / "by_name").mkdir()
    by_name = _fixture_adapter(port_ref=None, realizes_port="ThingPort")
    _, gate = _gate_of(
        _target_fixture(
            tmp_path / "by_name", ports=ports, adapters={"provider": [by_name]}
        )
    )
    assert gate["required_adapters_resolved"] is False


def test_adapter_declaring_unresolvable_transport_stays_unresolved(tmp_path):
    ports = {"inbound": [_fixture_port()], "outbound": []}
    adapter = _fixture_adapter(transport="fixture transport via some sdk")
    _, gate = _gate_of(
        _target_fixture(tmp_path, ports=ports, adapters={"inbound": [adapter]})
    )
    assert gate["required_adapters_resolved"] is False


def test_malformed_compiler_core_catalog_in_target_sources_fails_closed(tmp_path):
    args = _target_fixture(tmp_path)
    catalog = {
        "schema": "l9.semantic-compiler-core-contracts/v2",
        # One catalog claiming an unreferenced identity twice with different content: only the
        # in-catalog ambiguity check can catch it.
        "contracts": [
            {"id": "urn:l9:fixture:Solo:1.0", "purpose": "first"},
            {"id": "urn:l9:fixture:Solo:1.0", "purpose": "second"},
        ],
    }
    (tmp_path / "contracts/core.yaml").write_text(yaml.safe_dump(catalog))
    repo_path = Path(args["repository_path"])
    repo = yaml.safe_load(repo_path.read_text())
    repo["source_surfaces"]["authoritative"]["target_domain"].append(
        {"path": "contracts/core.yaml", "semantic_role": "fixture_core_catalog"}
    )
    repo_path.write_text(yaml.safe_dump(repo, sort_keys=False))
    _, gate = _gate_of(args)
    assert gate["capability_closure_resolved"] is False


def test_non_document_files_in_declared_directory_do_not_poison_index(tmp_path):
    args = _target_fixture(tmp_path)
    (tmp_path / "contracts/schemas/README.md").write_text("# fixture schemas\n")
    (tmp_path / "contracts/schemas/.gitkeep").write_text("")
    _, gate = _gate_of(args)
    assert gate["capability_closure_resolved"] is True


def _declare_target_source(args, path, role="fixture_extra"):
    repo_path = Path(args["repository_path"])
    repo = yaml.safe_load(repo_path.read_text())
    repo["source_surfaces"]["authoritative"]["target_domain"].append(
        {"path": path, "semantic_role": role}
    )
    repo_path.write_text(yaml.safe_dump(repo, sort_keys=False))


def test_declared_file_escaping_or_absolute_path_fails_closed(tmp_path):
    outside = tmp_path / "outside"
    _write_target_schema(outside, "X.schema.json", "urn:l9:fixture:Outside:1.0")
    for name, declared in (
        ("escape", "../outside/X.schema.json"),
        ("absolute", str(outside / "X.schema.json")),
    ):
        (tmp_path / name).mkdir()
        args = _target_fixture(tmp_path / name)
        _declare_target_source(args, declared)
        _, gate = _gate_of(args)
        assert gate["capability_closure_resolved"] is False, name


def test_symlinked_file_escaping_declared_directory_fails_closed(tmp_path):
    outside = tmp_path / "outside"
    _write_target_schema(outside, "X.schema.json", "urn:l9:fixture:Outside:1.0")
    (tmp_path / "product").mkdir()
    args = _target_fixture(tmp_path / "product")
    (tmp_path / "product/contracts/schemas/Linked.schema.json").symlink_to(
        outside / "X.schema.json"
    )
    _, gate = _gate_of(args)
    assert gate["capability_closure_resolved"] is False


def test_identities_only_from_declared_files_never_ambient_or_synthesized(tmp_path):
    import json

    args = _target_fixture(tmp_path)
    nested = "urn:l9:fixture:Nested:1.0"
    undeclared = "urn:l9:fixture:Undeclared:1.0"
    synthesized = "urn:l9:fixture:Synthesized:1.0"
    _write_target_schema(
        tmp_path / "contracts/schemas/nested", "Nested.schema.json", nested
    )
    _write_target_schema(tmp_path / "undeclared", "Undeclared.schema.json", undeclared)
    (tmp_path / "contracts/schemas/Named.json").write_text(
        json.dumps({"id": synthesized, "title": synthesized})
    )
    for missing in (nested, undeclared, synthesized):
        build = _retopologize(
            args,
            lambda t, ref=missing: t["capabilities"]["provides"][0].update(
                contract_refs=[*_TARGET_IDS, ref]
            ),
        )
        assert (
            build.product_manifest["resolved_manifest_gate"][
                "capability_closure_resolved"
            ]
            is False
        ), missing


def test_unparseable_declared_source_fails_closed(tmp_path):
    args = _target_fixture(tmp_path)
    (tmp_path / "contracts/schemas/Broken.schema.json").write_text("{not json")
    _, gate = _gate_of(args)
    assert gate["capability_closure_resolved"] is False


def test_port_naming_undeclared_capability_is_unresolved(tmp_path):
    port = {**_fixture_port(), "capability_ref": "l9.capability/undeclared"}
    _, gate = _gate_of(
        _target_fixture(tmp_path, ports={"inbound": [port], "outbound": []})
    )
    assert gate["required_ports_resolved"] is False


def test_malformed_port_and_adapter_coordinates_are_unresolved_not_a_crash(tmp_path):
    good_port = _fixture_port()
    cases = {
        "port_capability_list": (
            {"inbound": [{**good_port, "capability_ref": ["x"]}], "outbound": []},
            None,
        ),
        "port_forbidden_mapping": (
            {"inbound": [good_port], "outbound": [], "forbidden": [{"x": 1}]},
            None,
        ),
        "adapter_capability_dict": (
            {"inbound": [good_port], "outbound": []},
            {"provider": [_fixture_adapter(capability_ref={"x": 1})]},
        ),
        "adapter_port_list": (
            {"inbound": [good_port], "outbound": []},
            {"provider": [_fixture_adapter(port_ref=["l9.fixture.port/thing@1"])]},
        ),
        "adapter_forbidden_mapping": (
            {"inbound": [good_port], "outbound": []},
            {"provider": [_fixture_adapter()], "forbidden": [{"x": 1}]},
        ),
    }
    refused = {
        "adapter_port_list": "adapters.provider[0].port_ref is not a text",
        "adapter_forbidden_mapping": "adapters.forbidden[0] is not a text",
    }
    for name, (ports, adapters) in cases.items():
        (tmp_path / name).mkdir()
        if name in refused:
            with pytest.raises(InvalidSpec) as error:  # the fixture compiles it
                _target_fixture(tmp_path / name, ports=ports, adapters=adapters)
            assert error.value.diagnostics["problems"] == [
                f"product-topology: {refused[name]}"
            ]
            continue
        build, gate = _gate_of(
            _target_fixture(tmp_path / name, ports=ports, adapters=adapters)
        )
        assert build.resolved is False, name
        assert (
            gate["required_ports_resolved"] is False
            or gate["required_adapters_resolved"] is False
        ), name


def test_schema_with_unrecognized_declared_dialect_fails_closed(tmp_path):
    args = _target_fixture(tmp_path)
    _write_target_schema(
        tmp_path / "contracts/schemas",
        "Unused.schema.json",
        "urn:l9:fixture:Unused:1.0",
    )
    path = tmp_path / "contracts/schemas/Unused.schema.json"
    path.write_text(
        path.read_text().replace(
            "https://json-schema.org/draft/2020-12/schema",
            "https://example.invalid/dialect",
        )
    )
    _, gate = _gate_of(args)
    assert gate["capability_closure_resolved"] is False


def test_non_list_port_or_adapter_group_is_refused_by_its_name(tmp_path):
    """It was an unresolved gate until compile_product asked the table of declared shapes."""
    cases = {
        "ports_outbound": ({"inbound": [_fixture_port()], "outbound": 1}, None),
        "ports_extension": ({"inbound": [_fixture_port()], "extension": 1}, None),
        "adapters_provider": (
            {"inbound": [_fixture_port()], "outbound": []},
            {"provider": 1},
        ),
    }
    for name, (ports, adapters) in cases.items():
        (tmp_path / name).mkdir()
        with pytest.raises(InvalidSpec) as error:  # the fixture compiles it
            _target_fixture(tmp_path / name, ports=ports, adapters=adapters)
        assert error.value.diagnostics["problems"] == [
            f"product-topology: {name.replace('_', '.')} is not a list"
        ]


def _edit_target_schema(tmp_path, name, mutate):
    import json

    path = tmp_path / "contracts/schemas" / name
    document = json.loads(path.read_text())
    mutate(document)
    path.write_text(json.dumps(document, sort_keys=True))


def test_target_contract_change_under_same_identity_changes_manifest_currentness(
    tmp_path,
):
    args = _target_fixture(tmp_path)
    before = compile_product(**args)
    assert before.unresolved == (REALIZATION_GAP,), before.unresolved  # W2-3
    _edit_target_schema(
        tmp_path,
        "ThingRequest.schema.json",
        lambda d: d.update(properties={"thing_id": {"type": "string"}}),
    )
    after = compile_product(**args)
    assert after.unresolved == (REALIZATION_GAP,), after.unresolved  # W2-3
    assert (
        before.product_manifest["provenance"]["target_contract_closure_digest"]
        != after.product_manifest["provenance"]["target_contract_closure_digest"]
    )
    assert (
        before.product_manifest["manifest_digest"]
        != after.product_manifest["manifest_digest"]
    )
    # Nothing else that provenance binds changed: only the target-owned contract bytes did.
    for key in (
        "product_topology_digest",
        "repository_spec_digest",
        "workflow_spec_digest",
        "authority_revision",
    ):
        assert (
            before.product_manifest["provenance"][key]
            == after.product_manifest["provenance"][key]
        )


def test_semantically_identical_target_contract_rewrite_keeps_manifest_current(
    tmp_path,
):
    import json

    args = _target_fixture(tmp_path)
    before = compile_product(**args)
    path = tmp_path / "contracts/schemas/ThingRequest.schema.json"
    path.write_text(json.dumps(json.loads(path.read_text()), indent=4, sort_keys=False))
    after = compile_product(**args)
    assert (
        before.product_manifest["manifest_digest"]
        == after.product_manifest["manifest_digest"]
    )


def test_unresolved_target_index_records_no_closure_digest(tmp_path):
    args = _target_fixture(tmp_path)
    (tmp_path / "contracts/schemas/Broken.schema.json").write_text("{not json")
    build = compile_product(**args)
    assert (
        build.product_manifest["provenance"]["target_contract_closure_digest"] is None
    )


def _rewrite_authoritative(args, mutate):
    repo_path = Path(args["repository_path"])
    repo = yaml.safe_load(repo_path.read_text())
    mutate(repo["source_surfaces"])
    repo_path.write_text(yaml.safe_dump(repo, sort_keys=False))


def test_malformed_authoritative_container_is_unresolved_not_a_crash(tmp_path):
    cases = {
        "string": "contracts/schemas/",
        "list": [{"path": "contracts/schemas/", "semantic_role": "fixture"}],
        "surfaces_list": None,
    }
    for name, container in cases.items():
        (tmp_path / name).mkdir()
        args = _target_fixture(tmp_path / name)
        if name == "surfaces_list":
            repo_path = Path(args["repository_path"])
            repo = yaml.safe_load(repo_path.read_text())
            repo["source_surfaces"] = ["product-topology.yaml"]
            repo_path.write_text(yaml.safe_dump(repo, sort_keys=False))
        else:
            _rewrite_authoritative(
                args, lambda s, c=container: s.update(authoritative=c)
            )
        build, gate = _gate_of(args)
        assert gate["repository_source_surfaces_resolved"] is False, name
        assert gate["capability_closure_resolved"] is False, name
        assert build.resolved is False, name


def test_non_list_authoritative_group_is_unresolved_not_skipped(tmp_path):
    args = _target_fixture(tmp_path)
    _rewrite_authoritative(
        args,
        lambda s: s["authoritative"].update(
            target_domain={
                "path": "contracts/schemas/",
                "semantic_role": "fixture_public_contract_schemas",
            }
        ),
    )
    build, gate = _gate_of(args)
    assert gate["repository_source_surfaces_resolved"] is False
    assert gate["capability_closure_resolved"] is False
    assert build.resolved is False


def test_malformed_group_cannot_hide_a_conflicting_duplicate_identity(tmp_path):
    args = _target_fixture(tmp_path)
    _write_target_schema(
        tmp_path / "contracts/copies",
        "Other.schema.json",
        _TARGET_IDS[0],
        title="different",
    )
    # The conflicting mirror is declared through a malformed (non-list) group.
    _rewrite_authoritative(
        args,
        lambda s: s["authoritative"].update(
            mirror={"path": "contracts/copies/", "semantic_role": "fixture_mirror"}
        ),
    )
    build, gate = _gate_of(args)
    assert gate["repository_source_surfaces_resolved"] is False
    assert gate["capability_closure_resolved"] is False
    assert build.resolved is False


def test_explicitly_null_authoritative_container_fails_closed(tmp_path):
    # A present-but-null container is an ambiguous declaration, not an omitted one.
    for name, mutate in (
        (
            "authoritative_null",
            lambda r: r["source_surfaces"].update(authoritative=None),
        ),
        ("source_surfaces_null", lambda r: r.update(source_surfaces=None)),
    ):
        (tmp_path / name).mkdir()
        args = _target_fixture(tmp_path / name)
        repo_path = Path(args["repository_path"])
        repo = yaml.safe_load(repo_path.read_text())
        mutate(repo)
        repo_path.write_text(yaml.safe_dump(repo, sort_keys=False))
        build, gate = _gate_of(args)
        assert gate["repository_source_surfaces_resolved"] is False, name
        assert gate["capability_closure_resolved"] is False, name
        assert (
            build.product_manifest["provenance"]["target_contract_closure_digest"]
            is None
        ), name
        assert build.resolved is False, name


def test_absent_source_surfaces_declare_nothing_without_failing_structure(tmp_path):
    args = _node_fixture(tmp_path)
    repo_path = Path(args["repository_path"])
    repo = yaml.safe_load(repo_path.read_text())
    repo.pop("source_surfaces")
    repo_path.write_text(yaml.safe_dump(repo, sort_keys=False))
    _, gate = _gate_of(args)
    assert gate["repository_source_surfaces_resolved"] is True
    assert gate["capability_closure_resolved"] is False


def test_self_admission_authority_resolves_from_admitted_authority_model():
    build = compile_product()
    gate = build.product_manifest["resolved_manifest_gate"]
    assert gate["admission_authority_resolved"] is True
    assert build.product_manifest["admission"]["subject"] == "exact_product_topology"
    assert (
        build.product_manifest["admission"]["authority_ref"]
        == "l9.authority/product-admission"
    )


def test_admission_subject_outside_declared_subjects_is_unresolved(tmp_path):
    for name, subject in (
        ("prose", "banana"),
        ("retired", "exact_product_revision"),
        ("unknown", "Unknown"),
    ):
        (tmp_path / name).mkdir()
        args = _product_fixture(tmp_path / name)
        build = _retopologize(
            args, lambda t, s=subject: t["admission"].update(subject=s)
        )
        gate = build.product_manifest["resolved_manifest_gate"]
        # The structural gate still passes: only the authority binding can reject the subject.
        assert gate["admission_requirements_resolved"] is True, name
        assert gate["admission_authority_resolved"] is False, name
        assert build.resolved is False, name


def test_admission_authority_ref_not_declared_by_authority_model_is_unresolved(
    tmp_path,
):
    for name, ref in (
        ("not_real", "l9.authority/not-real"),
        ("unknown", "Unknown"),
        ("fixture_admission", "l9.authority/fixture-admission"),
    ):
        (tmp_path / name).mkdir()
        args = _product_fixture(tmp_path / name)
        build = _retopologize(
            args, lambda t, r=ref: t["admission"].update(authority_ref=r)
        )
        assert (
            build.product_manifest["resolved_manifest_gate"][
                "admission_authority_resolved"
            ]
            is False
        ), name
        assert build.resolved is False, name


def test_tampered_or_unpinned_authority_model_cannot_resolve_admission(tmp_path):
    (tmp_path / "tampered").mkdir()
    args = _product_fixture(tmp_path / "tampered")
    model = tmp_path / "tampered/authority/admitted/.github/authority_model.yaml"
    model.write_bytes(model.read_bytes() + b"# tampered\n")
    gate = compile_product(**args).product_manifest["resolved_manifest_gate"]
    assert gate["admission_authority_resolved"] is False

    (tmp_path / "unpinned").mkdir()
    args = _product_fixture(tmp_path / "unpinned")
    lock_path = Path(args["authority_lock_path"])
    lock = yaml.safe_load(lock_path.read_text())
    lock["authority"]["current_global_sources"].pop("authority_model.yaml")
    lock_path.write_text(yaml.safe_dump(lock, sort_keys=False))
    gate = compile_product(**args).product_manifest["resolved_manifest_gate"]
    assert gate["admission_authority_resolved"] is False


def test_rebound_authority_model_declaring_a_new_subject_cannot_admit_it(tmp_path):
    import hashlib

    from l9_semantic_compiler.engine.canonical import digest

    args = _product_fixture(tmp_path)
    model_path = tmp_path / "authority/admitted/.github/authority_model.yaml"
    model = yaml.safe_load(model_path.read_text())
    model["product_admission_authority"]["subjects"].append("exact_product_revision")
    model_path.write_text(yaml.safe_dump(model, sort_keys=False))
    raw = model_path.read_bytes()
    lock_path = Path(args["authority_lock_path"])
    lock = yaml.safe_load(lock_path.read_text())
    lock["authority"]["current_global_sources"]["authority_model.yaml"].update(
        blob_sha=hashlib.sha1(
            b"blob %d\0" % len(raw) + raw, usedforsecurity=False
        ).hexdigest(),
        semantic_digest=digest(model),
    )
    lock_path.write_text(yaml.safe_dump(lock, sort_keys=False))
    build = _retopologize(
        args, lambda t: t["admission"].update(subject="exact_product_revision")
    )
    assert (
        build.product_manifest["resolved_manifest_gate"]["admission_authority_resolved"]
        is False
    )


def test_lock_closure_without_target_declaration_is_not_applicable(tmp_path):
    # The compiler's own closure bindings, supplied through a Node's lock, never become that
    # Node's obligations when the Node declares no profile, no state boundary need and no ledgers.
    args = _node_fixture(tmp_path)
    source = yaml.safe_load(Path("semantics.lock.yaml").read_text())
    lock_path = Path(args["authority_lock_path"])
    lock = yaml.safe_load(lock_path.read_text())
    lock["resolved_product_closure"] = {
        "conformance_profile": source["resolved_product_closure"][
            "conformance_profile"
        ],
        "repository_ledgers": source["resolved_product_closure"]["repository_ledgers"],
    }
    lock_path.write_text(yaml.safe_dump(lock, sort_keys=False))
    build, gate = _gate_of(args)
    assert not _SELF_HOST_GATES & set(gate)
    assert build.product_manifest["conformance"]["resolved_profile_binding"] is None
    assert build.product_manifest["provenance"]["conformance_profile_path"] is None
    assert build.unresolved == (
        "resolved_manifest_gate:capability_closure_resolved",
        REALIZATION_GAP,  # W2-3: the fixture's declared roots are unrealized
    )


def test_lock_declared_state_boundary_must_bind_a_declared_state_ref(tmp_path):
    args = _node_fixture(tmp_path)
    lock_path = Path(args["authority_lock_path"])
    lock = yaml.safe_load(lock_path.read_text())
    lock["resolved_product_closure"] = {
        "state_boundary": {
            "ref": "l9.semantic-compiler.state-boundary/consumer-local@1",
            "external_state_required": False,
        }
    }
    lock_path.write_text(yaml.safe_dump(lock, sort_keys=False))
    _, gate = _gate_of(args)
    assert gate["state_boundary_resolved"] is False
    lock["resolved_product_closure"]["state_boundary"]["ref"] = (
        "l9.fixture.state/revisioned@1"
    )
    lock_path.write_text(yaml.safe_dump(lock, sort_keys=False))
    _, gate = _gate_of(args)
    assert gate["state_boundary_resolved"] is True


def test_repository_declared_ledgers_without_lock_binding_are_unresolved(tmp_path):
    args = _node_fixture(tmp_path)
    repo_path = Path(args["repository_path"])
    repo = yaml.safe_load(repo_path.read_text())
    repo["repository_structure"]["compiler_domain_ledgers"] = {"root": ".l9/fixture/"}
    repo_path.write_text(yaml.safe_dump(repo, sort_keys=False))
    _, gate = _gate_of(args)
    assert gate["repository_ledger_paths_resolved"] is False


def test_node_declared_profile_without_binding_is_unresolved_while_classes_hold(
    tmp_path,
):
    args = _node_fixture(tmp_path)
    build = _retopologize(
        args,
        lambda t: t["conformance"].update(
            profile_refs=["l9.fixture.conformance/node@1"]
        ),
    )
    gate = build.product_manifest["resolved_manifest_gate"]
    assert gate["conformance_requirements_resolved"] is True
    assert gate["conformance_profile_coordinate_bound"] is False
    assert gate["conformance_profile_artifact_current"] is False
    assert build.resolved is False


# ─────────────────────────────────────────────────────────────────────────────
# Product-kind exceptions (product_kinds.yaml#kind_exception_model at the verified canonical revision)
# ─────────────────────────────────────────────────────────────────────────────

_EXCEPTION_GATE = "product_kind_exception_absent_or_exactly_bound_and_admitted"
_MEMORY_EXCEPTION = "l9.product-kind-exception/memory-hosted-service@1"
_MEMORY_PRODUCT = "l9-graphiti-memory:product/l9-graphite-memory"
_MEMORY_REPOSITORY = "Quantum-L9/l9-graphiti-memory"
_REGISTRY_REQUIREMENT = "subject_repository_ref_resolves_to_a_current_repository_registry_entry_with_the_same_coordinate"


def _subdir(tmp_path, name):
    path = tmp_path / name
    path.mkdir()
    return path


def _memory_exception_topology(topology):
    """The exact admitted Memory exception subject, declaring the exception's effective law."""
    topology["product"].update(id=_MEMORY_PRODUCT, kind_exception_ref=_MEMORY_EXCEPTION)
    topology["identity"]["canonical_repository"] = _MEMORY_REPOSITORY
    topology["identity"]["dimensions"]["runtime"] = {
        "identity_ref": "l9.fixture/runtime_identity"
    }
    topology["consumption"]["model"] = "remote_invocation"
    topology["consumption"]["forbidden_consumption_modes"] = [
        mode
        for mode in topology["consumption"].get("forbidden_consumption_modes") or []
        if mode != "remote_invocation_as_canonical_consumption"
    ]
    topology["deployment"]["model"] = "independent_runtime"
    topology["admission"]["kind_specific_requirements"] = ["service_admitted"]


def _memory_build(tmp_path, extra=None):
    def mutate(topology):
        _memory_exception_topology(topology)
        if extra is not None:
            extra(topology)

    return _retopologize(_product_fixture(tmp_path), mutate)


def _memory_service_fixture(tmp_path, boundary=None):
    """A complete Dependency product at the exact admitted Memory exception subject.

    Only target-owned material is synthesized: its contract schemas, the source surfaces that exist in
    the fixture, and its own contract catalog boundary, which declares the exception's effective
    consumption model and product-owned runtime. Every canonical input, the repository registry
    included, is the admitted byte-pinned copy.
    """
    import shutil

    args = _product_fixture(tmp_path)
    profile = Path(
        "authority/admitted/l9-assurance/semantic-compiler-core.profile.yaml"
    )
    (tmp_path / profile.parent).mkdir(parents=True)
    shutil.copy(profile, tmp_path / profile)
    (tmp_path / "src").mkdir()
    (tmp_path / "tests").mkdir()
    for identity in _TARGET_IDS:
        _write_target_schema(
            tmp_path / "contracts/schemas",
            identity.split(":")[3] + ".schema.json",
            identity,
        )
    repo_path = Path(args["repository_path"])
    repo = yaml.safe_load(repo_path.read_text())
    surfaces = repo["source_surfaces"]["authoritative"]
    surfaces["compiler_domain"] = [
        item
        for item in surfaces["compiler_domain"]
        if (tmp_path / item["path"]).exists()
    ]
    surfaces["target_domain"] = [
        {
            "path": "contracts/schemas/",
            "semantic_role": "fixture_public_contract_schemas",
        }
    ]
    repo_path.write_text(yaml.safe_dump(repo, sort_keys=False))
    catalog_path = Path(args["contract_catalog_path"])
    catalog = yaml.safe_load(catalog_path.read_text())
    catalog["boundary"].update(
        boundary
        if boundary is not None
        else {"consumption_model": "remote_invocation", "runtime_owner": "product"}
    )
    catalog_path.write_text(yaml.safe_dump(catalog, sort_keys=False))
    return args


def _memory_service_topology(topology):
    _memory_exception_topology(topology)
    topology["capabilities"]["provides"][0]["contract_refs"] = list(_TARGET_IDS)
    topology["ports"] = {"inbound": [], "outbound": []}
    topology["adapters"] = {"inbound": [], "outbound": []}
    topology["providers"]["allowed"] = [
        {"provider": "fixture-provider", "semantic_authority": "none"}
    ]


def _memory_service_build(tmp_path, extra=None, boundary=None):
    def mutate(topology):
        _memory_service_topology(topology)
        if extra is not None:
            extra(topology)

    return _retopologize(_memory_service_fixture(tmp_path, boundary), mutate)


def _failed_gates(build):
    gate = build.product_manifest["resolved_manifest_gate"]
    return {name for name, met in gate.items() if not met}


def _exception_failures(build):
    prefix = "product_kind_exception:"
    return {item[len(prefix) :] for item in build.unresolved if item.startswith(prefix)}


def test_absent_exception_claim_leaves_kind_law_and_manifest_unchanged(tmp_path):
    for build in (compile_product(), compile_product(**_node_fixture(tmp_path))):
        assert "kind_exception_ref" not in build.product_manifest["product"]
        assert _EXCEPTION_GATE not in build.product_manifest["resolved_manifest_gate"]
        assert _exception_failures(build) == set()
    assert compile_product().unresolved == _self_gaps()


def test_null_exception_claim_is_absent_and_preserved(tmp_path):
    baseline = compile_product(**_product_fixture(_subdir(tmp_path, "a")))
    build = _retopologize(
        _product_fixture(_subdir(tmp_path, "b")),
        lambda t: t["product"].update(kind_exception_ref=None),
    )
    assert build.product_manifest["product"]["kind_exception_ref"] is None
    gate = build.product_manifest["resolved_manifest_gate"]
    assert gate[_EXCEPTION_GATE] is True
    ordinary = {name: met for name, met in gate.items() if name != _EXCEPTION_GATE}
    assert ordinary == baseline.product_manifest["resolved_manifest_gate"]
    assert _exception_failures(build) == set()


def test_admitted_memory_exception_binds_exactly_and_resolves(tmp_path):
    """The exact Memory subject binds through the admitted, byte-pinned repository registry.

    The registry is Quantum-L9/.github semantics/repository_registry.yaml at the verified canonical
    revision; nothing is synthesized. Bound, the exception's effective law governs: the declared
    remote invocation, independent runtime and service runtime identity resolve, and so does the
    product's own contract-catalog boundary.
    """
    build = _memory_service_build(tmp_path)
    assert _exception_failures(build) == set()
    gate = build.product_manifest["resolved_manifest_gate"]
    assert gate[_EXCEPTION_GATE] is True
    assert gate["product_kind_resolved"] is True
    assert gate["dependency_identity_dimensions_resolved"] is True
    assert gate["admission_requirements_resolved"] is True
    assert gate["local_composition_boundary_resolved"] is True
    # The archetype and its catalog are never changed by an exception.
    assert gate["product_archetype_resolved"] is True
    assert build.product_manifest["product"] == {
        "id": _MEMORY_PRODUCT,
        "kind": "dependency",
        "archetype_ref": "l9.dependency-archetype/semantic-subsystem@1",
        "kind_exception_ref": _MEMORY_EXCEPTION,
    }
    assert build.unresolved == (REALIZATION_GAP,), build.unresolved  # W2-3


def test_admitted_registry_copy_is_the_canonical_registry():
    import hashlib

    from l9_semantic_compiler.engine.canonical import digest
    from l9_semantic_compiler.product.compiler import _CANONICAL_CATALOG_PINS

    raw = (_ADMITTED_GITHUB / "repository_registry.yaml").read_bytes()
    artifact_id, blob, semantic = _CANONICAL_CATALOG_PINS["repository_registry.yaml"]
    assert (
        hashlib.sha1(b"blob %d\0" % len(raw) + raw, usedforsecurity=False).hexdigest()
        == blob
    )
    document = yaml.safe_load(raw)
    assert digest(document) == semantic
    assert document["artifact_id"] == artifact_id == "l9.repository-registry/global@1"
    entry = next(
        item for item in document["repositories"] if item["id"] == "l9-graphiti-memory"
    )
    assert entry["lifecycle"] == "current"
    assert (
        f"{entry['coordinate']['organization']}/{entry['coordinate']['repository']}"
        == _MEMORY_REPOSITORY
    )


def _rebind_registry_lock(args, **binding):
    lock_path = Path(args["authority_lock_path"])
    lock = yaml.safe_load(lock_path.read_text())
    lock["authority"]["current_global_sources"]["repository_registry.yaml"].update(
        binding
    )
    lock_path.write_text(yaml.safe_dump(lock, sort_keys=False))


def _registry_refused(build):
    assert _REGISTRY_REQUIREMENT in _exception_failures(build)
    gate = build.product_manifest["resolved_manifest_gate"]
    assert gate[_EXCEPTION_GATE] is False
    # Unbound, the claim cannot relax kind law: the Dependency models are judged directly.
    assert gate["product_kind_resolved"] is False
    assert gate["dependency_identity_dimensions_resolved"] is False
    assert gate["local_composition_boundary_resolved"] is False
    assert build.resolved is False


@pytest.mark.parametrize(
    "binding",
    [
        # The pre-correction lock entry: a prior blob with no path, digest or revision.
        {"blob_sha": "793f9de34ba690f39f0ee2d63461c046c710d97a"},
        {"semantic_digest": "sha256:" + "0" * 64},
        {"source_revision": "31b4f4f699becb1437b4804c308650bbad60c00e"},
        {"path": ""},
    ],
    ids=["stale_blob", "stale_digest", "mixed_revision", "unbound_path"],
)
def test_stale_registry_binding_refuses_the_claim(tmp_path, binding):
    args = _memory_service_fixture(tmp_path)
    _rebind_registry_lock(args, **binding)
    _registry_refused(_retopologize(args, _memory_exception_topology))


def test_missing_registry_refuses_the_claim(tmp_path):
    def remove_registry(topology):
        _memory_exception_topology(topology)
        (tmp_path / "authority/admitted/.github/repository_registry.yaml").unlink()

    _registry_refused(_retopologize(_memory_service_fixture(tmp_path), remove_registry))


def test_forged_registry_bytes_refuse_the_claim(tmp_path):
    """A registry whose bytes differ from the canonical blob is not the registry, even semantically equal."""
    args = _memory_service_fixture(tmp_path)
    registry = tmp_path / "authority/admitted/.github/repository_registry.yaml"
    registry.write_text(
        yaml.safe_dump(yaml.safe_load(registry.read_text()), sort_keys=True)
    )
    _registry_refused(_retopologize(args, _memory_exception_topology))


def test_registry_cannot_be_supplied_by_an_unpinned_document(tmp_path):
    args = _product_fixture(tmp_path)
    registry = tmp_path / "authority/admitted/.github/repository_registry.yaml"
    registry.write_text(
        yaml.safe_dump(
            {
                "artifact_id": "l9.repository-registry/global@1",
                "canonical": True,
                "repositories": [
                    {
                        "id": "l9-graphiti-memory",
                        "lifecycle": "current",
                        "coordinate": {
                            "organization": "Quantum-L9",
                            "repository": "l9-graphiti-memory",
                        },
                    }
                ],
            },
            sort_keys=False,
        )
    )
    import hashlib

    from l9_semantic_compiler.engine.canonical import digest

    raw = registry.read_bytes()
    lock_path = Path(args["authority_lock_path"])
    lock = yaml.safe_load(lock_path.read_text())
    lock["authority"]["current_global_sources"]["repository_registry.yaml"] = {
        "blob_sha": hashlib.sha1(
            b"blob %d\0" % len(raw) + raw, usedforsecurity=False
        ).hexdigest(),
        "path": "authority/admitted/.github/repository_registry.yaml",
        "semantic_digest": digest(yaml.safe_load(raw)),
        "source_revision": _CANONICAL_AUTHORITY_REVISION,
    }
    lock_path.write_text(yaml.safe_dump(lock, sort_keys=False))
    build = _retopologize(args, _memory_exception_topology)
    assert _REGISTRY_REQUIREMENT in _exception_failures(build)
    assert build.product_manifest["resolved_manifest_gate"][_EXCEPTION_GATE] is False


def test_invalid_claim_fails_closed_where_kind_law_holds_directly(tmp_path):
    baseline = compile_product(**_product_fixture(_subdir(tmp_path, "a")))
    assert baseline.product_manifest["resolved_manifest_gate"]["product_kind_resolved"]
    build = _retopologize(
        _product_fixture(_subdir(tmp_path, "b")),
        lambda t: t["product"].update(kind_exception_ref=_MEMORY_EXCEPTION),
    )
    gate = build.product_manifest["resolved_manifest_gate"]
    assert gate["product_kind_resolved"] is True
    assert gate[_EXCEPTION_GATE] is False
    assert build.resolved is False
    assert {
        "subject_product_ref_equals_declared_product_id",
        "subject_canonical_repository_equals_declared_identity_canonical_repository",
    } <= _exception_failures(build)


@pytest.mark.parametrize(
    ("mutate", "expected"),
    [
        (
            lambda t: t["product"].update(
                kind_exception_ref="l9.product-kind-exception/unknown@1"
            ),
            {"topology_declares_kind_exception_ref_equal_to_the_exception_id"},
        ),
        (
            lambda t: t["product"].update(id="l9.fixture/another-product"),
            {"subject_product_ref_equals_declared_product_id"},
        ),
        (
            lambda t: t["identity"].update(canonical_repository="Quantum-L9/l9-other"),
            {
                "subject_canonical_repository_equals_declared_identity_canonical_repository"
            },
        ),
        (
            lambda t: t["product"].update(
                archetype_ref="l9.dependency-archetype/infrastructure@1"
            ),
            {"subject_archetype_ref_equals_declared_product_archetype_ref"},
        ),
    ],
    ids=["unknown_ref", "wrong_product", "wrong_repository", "wrong_archetype"],
)
def test_exception_claim_without_exact_subject_binding_fails_closed(
    tmp_path, mutate, expected
):
    build = _memory_build(tmp_path, mutate)
    failures = _exception_failures(build)
    assert expected <= failures
    if "topology_declares_kind_exception_ref_equal_to_the_exception_id" in expected:
        assert failures == expected
    assert build.product_manifest["resolved_manifest_gate"][_EXCEPTION_GATE] is False
    assert build.resolved is False


@pytest.mark.parametrize(
    "claim", ["", "Unknown", ["l9.product-kind-exception/memory-hosted-service@1"]]
)
def test_malformed_exception_claim_fails_closed(tmp_path, claim):
    build = _memory_build(
        tmp_path, lambda t: t["product"].update(kind_exception_ref=claim)
    )
    assert _exception_failures(build) == {
        "malformed_unadmitted_or_unbound_exception_claim_is_invalid_not_ignored",
        "topology_declares_kind_exception_ref_equal_to_the_exception_id",
    }
    assert build.product_manifest["product"]["kind_exception_ref"] == claim
    assert build.product_manifest["resolved_manifest_gate"][_EXCEPTION_GATE] is False
    assert build.resolved is False


def test_exception_claimed_under_the_wrong_kind_fails_closed(tmp_path):
    build = _retopologize(
        _node_fixture(tmp_path),
        lambda t: t["product"].update(kind_exception_ref=_MEMORY_EXCEPTION),
    )
    assert {
        "exception_kind_equals_declared_product_kind",
        "subject_archetype_ref_equals_declared_product_archetype_ref",
    } <= _exception_failures(build)
    gate = build.product_manifest["resolved_manifest_gate"]
    # The Node is otherwise coherent with its own kind; the claim alone fails it closed.
    assert gate["product_kind_resolved"] is True
    assert gate[_EXCEPTION_GATE] is False
    assert build.resolved is False


@pytest.mark.parametrize(
    ("mutate", "gate_names", "obligations"),
    [
        (
            lambda t: t["architecture"]["required_pattern_refs"].remove(
                "l9.pattern/dependency-package@1"
            ),
            {"architecture_obligations_resolved"},
            set(),
        ),
        (
            lambda t: t["communication"].update(constellation_boundary_required=True),
            {"authority_boundaries_valid"},
            set(),
        ),
        (
            lambda t: t["identity"]["dimensions"].update(
                constellation={"identity_ref": "l9.fixture/constellation_identity"}
            ),
            {"dependency_identity_dimensions_resolved"},
            {"effective_obligation:dependency_identity_dimensions_resolved"},
        ),
        (
            lambda t: t["admission"].update(kind_specific_requirements=[]),
            {"admission_requirements_resolved"},
            {"effective_obligation:admission_requirements_resolved"},
        ),
        (
            lambda t: t["deployment"].update(model="consumer_bound_artifact"),
            {"product_kind_resolved", "local_composition_boundary_resolved"},
            {"effective_obligation:product_kind_resolved"},
        ),
    ],
    ids=[
        "drop_retained_pattern",
        "claim_constellation_boundary",
        "claim_constellation_identity",
        "omit_service_admission",
        "omit_replacement_deployment",
    ],
)
def test_bound_exception_cannot_bypass_an_undisplaced_obligation(
    tmp_path, mutate, gate_names, obligations
):
    """The claim stays exactly bound; the undisplaced obligation alone fails the product closed."""
    build = _memory_service_build(tmp_path, mutate)
    gate = build.product_manifest["resolved_manifest_gate"]
    assert gate[_EXCEPTION_GATE] is True
    assert _failed_gates(build) == gate_names | {REALIZATION_GATE}  # W2-3
    assert _exception_failures(build) == obligations
    assert build.resolved is False


@pytest.mark.parametrize(
    "boundary",
    [
        {"consumption_model": "local_composition", "runtime_owner": "consumer"},
        {"consumption_model": "local_composition", "runtime_owner": "product"},
    ],
    ids=["kind_law_boundary", "kind_law_consumption_model"],
)
def test_bound_exception_contract_boundary_must_declare_the_effective_law(
    tmp_path, boundary
):
    build = _memory_service_build(tmp_path, boundary=boundary)
    assert build.product_manifest["resolved_manifest_gate"][_EXCEPTION_GATE] is True
    assert _failed_gates(build) == {
        "local_composition_boundary_resolved",
        REALIZATION_GATE,  # W2-3: the fixture's declared roots are unrealized
    }
    assert build.resolved is False


def test_unbound_claim_keeps_the_consumer_runtime_coupling(tmp_path):
    """Only an exactly bound exception displaces consumer_owned_process_lifecycle."""
    build = _memory_service_build(
        tmp_path, lambda t: t["product"].update(id="l9.fixture/another-product")
    )
    gate = build.product_manifest["resolved_manifest_gate"]
    assert gate[_EXCEPTION_GATE] is False
    assert gate["local_composition_boundary_resolved"] is False
    assert build.resolved is False


@pytest.mark.parametrize(
    ("repository_ref", "expected"),
    [
        ("l9-harness", {_REGISTRY_REQUIREMENT}),
        ("l9-not-registered", {_REGISTRY_REQUIREMENT}),
    ],
    ids=["other_current_entry", "unregistered"],
)
def test_registry_binding_through_compile_requires_the_subject_coordinate(
    tmp_path, monkeypatch, repository_ref, expected
):
    """The subject's repository_ref resolves against the real pinned registry, never a synthesized one.

    l9-harness is a current registry entry whose coordinate is not the subject's repository.
    """
    build = _patched_kind_catalog(
        tmp_path,
        monkeypatch,
        lambda c, e: e["subject"].update(repository_ref=repository_ref),
        service=True,
    )
    assert _exception_failures(build) == expected
    assert build.product_manifest["resolved_manifest_gate"][_EXCEPTION_GATE] is False
    assert build.resolved is False


def _patched_kind_catalog(tmp_path, monkeypatch, mutate, service=False):
    """Failure-path material only: a mutated ProductKind catalog admitted under a monkeypatched pin.

    Every caller asserts the claim fails: it proves that an exception the catalog itself declares
    improperly is rejected for its own defect. The repository registry stays the real admitted copy.
    """
    import hashlib

    from l9_semantic_compiler.engine.canonical import digest
    from l9_semantic_compiler.product import compiler as product_compiler

    args = _memory_service_fixture(tmp_path) if service else _product_fixture(tmp_path)
    catalog_path = tmp_path / "authority/admitted/.github/product_kinds.yaml"
    catalog = yaml.safe_load(catalog_path.read_text())
    entry = next(
        item for item in catalog["kind_exceptions"] if item["id"] == _MEMORY_EXCEPTION
    )
    mutate(catalog, entry)
    catalog_path.write_text(yaml.safe_dump(catalog, sort_keys=False))
    raw = catalog_path.read_bytes()
    blob = hashlib.sha1(
        b"blob %d\0" % len(raw) + raw, usedforsecurity=False
    ).hexdigest()
    semantic = digest(catalog)
    pins = dict(product_compiler._CANONICAL_CATALOG_PINS)
    pins["product_kinds.yaml"] = (pins["product_kinds.yaml"][0], blob, semantic)
    monkeypatch.setattr(product_compiler, "_CANONICAL_CATALOG_PINS", pins)
    lock_path = Path(args["authority_lock_path"])
    lock = yaml.safe_load(lock_path.read_text())
    lock["authority"]["current_global_sources"]["product_kinds.yaml"].update(
        blob_sha=blob, semantic_digest=semantic
    )
    lock_path.write_text(yaml.safe_dump(lock, sort_keys=False))
    return _retopologize(
        args, _memory_service_topology if service else _memory_exception_topology
    )


def _drop_departure(entry, displaces):
    entry["departures"] = [
        d for d in entry["departures"] if d["displaces"] != displaces
    ]


@pytest.mark.parametrize(
    ("mutate", "expected"),
    [
        (
            lambda c, e: e.update(status="candidate"),
            {
                "exception_status_is_admitted",
                "exception_catalog_is_exactly_the_admitted_set",
            },
        ),
        (
            lambda c, e: e["authority"].update(owner="Quantum-L9/l9-graphiti-memory"),
            {"exception_authority_owner_is_the_product_kind_owner"},
        ),
        (
            lambda c, e: _drop_departure(
                e, "product_kinds.yaml#kinds.dependency.deployment_model"
            ),
            {"exception_displaces_only_its_enumerated_obligations"},
        ),
        (
            lambda c, e: e["departures"].append(
                {
                    "displaces": "product_kinds.yaml#kinds.dependency.requires.installable_artifact",
                    "replacement": "fixture_replacement",
                }
            ),
            {
                "exception_never_relaxes_security_attribution_isolation_authorization_provenance_or_admission"
            },
        ),
        (
            lambda c, e: e["retained_requirements"].remove(
                "public_programmatic_contract"
            ),
            {
                "undisplaced_kind_archetype_and_global_obligations_remain_in_force",
                "exception_never_relaxes_security_attribution_isolation_authorization_provenance_or_admission",
            },
        ),
        (
            lambda c, e: c["kind_exception_model"]["binding_requires"].append(
                "fixture_requirement_this_compiler_does_not_implement"
            ),
            {"fixture_requirement_this_compiler_does_not_implement"},
        ),
    ],
    ids=[
        "unadmitted",
        "foreign_owner",
        "unenumerated_departure",
        "displaced_protected_requirement",
        "unretained_obligation",
        "unimplemented_binding_requirement",
    ],
)
def test_improperly_declared_exception_fails_closed(
    tmp_path, monkeypatch, mutate, expected
):
    build = _patched_kind_catalog(tmp_path, monkeypatch, mutate)
    failures = _exception_failures(build)
    # The registry binds the exact subject, so each defect is the claim's only binding failure.
    assert failures == expected
    assert build.product_manifest["resolved_manifest_gate"][_EXCEPTION_GATE] is False
    assert build.resolved is False


@pytest.mark.parametrize(
    ("catalog", "stale", "gate_name"),
    [
        (
            "product_kinds.yaml",
            {
                "blob_sha": "8e5aa829df8e00f89286d99ec8d9529e5da63805",
                "semantic_digest": "sha256:036cf17260fd7afe89d3a5ea77dbc97c2cf8b9e9307f0a638052031122bdf0ef",
            },
            "product_kind_resolved",
        ),
        (
            "product_kinds.yaml",
            {"semantic_digest": "sha256:" + "0" * 64},
            "product_kind_resolved",
        ),
        (
            "product_topology.schema.yaml",
            {"blob_sha": "4fd2856bdf84c10a55a4be7e8519848c22c2bdbf"},
            "product_topology_schema_valid",
        ),
        (
            "authority_model.yaml",
            {"blob_sha": "34b6767e5145203b67eefb92c869ad6a06021471"},
            "admission_authority_resolved",
        ),
        (
            "node_archetypes.yaml",
            {"semantic_digest": "sha256:" + "0" * 64},
            "product_archetype_resolved",
        ),
    ],
    ids=[
        "kinds_prior_pin",
        "kinds_digest",
        "schema_prior_blob",
        "authority_prior_blob",
        "archetypes_digest",
    ],
)
def test_stale_catalog_coordinate_fails_closed(tmp_path, catalog, stale, gate_name):
    args = _node_fixture(tmp_path)
    lock_path = Path(args["authority_lock_path"])
    lock = yaml.safe_load(lock_path.read_text())
    lock["authority"]["current_global_sources"][catalog].update(stale)
    lock_path.write_text(yaml.safe_dump(lock, sort_keys=False))
    build = compile_product(**args)
    assert build.product_manifest["resolved_manifest_gate"][gate_name] is False
    assert build.resolved is False


def test_admitted_copy_bytes_must_match_the_canonical_blob(tmp_path):
    args = _node_fixture(tmp_path)
    schema = tmp_path / "authority/admitted/.github/product_topology.schema.yaml"
    # Same semantics, different bytes: a representation that is not the canonical file is rejected.
    schema.write_text(
        yaml.safe_dump(yaml.safe_load(schema.read_text()), sort_keys=True)
    )
    build = compile_product(**args)
    gate = build.product_manifest["resolved_manifest_gate"]
    assert gate["product_topology_schema_valid"] is False
    assert build.resolved is False


@pytest.mark.parametrize(
    ("catalog", "revision", "gate_name"),
    [
        (
            "dependency_archetypes.yaml",
            "31b4f4f699becb1437b4804c308650bbad60c00e",
            "product_archetype_resolved",
        ),
        ("node_archetypes.yaml", None, "product_archetype_resolved"),
        (
            "product_kinds.yaml",
            "b0424175374a99f53a41716f7e079d6426967886",
            "product_kind_resolved",
        ),
    ],
    ids=["dependency_archetypes_prior", "node_archetypes_undeclared", "kinds_prior"],
)
def test_mixed_canonical_revisions_fail_closed(tmp_path, catalog, revision, gate_name):
    fixture = (
        _product_fixture if catalog == "dependency_archetypes.yaml" else _node_fixture
    )
    args = fixture(tmp_path)
    lock_path = Path(args["authority_lock_path"])
    lock = yaml.safe_load(lock_path.read_text())
    source = lock["authority"]["current_global_sources"][catalog]
    if revision is None:
        source.pop("source_revision")
    else:
        source["source_revision"] = revision
    lock_path.write_text(yaml.safe_dump(lock, sort_keys=False))
    build = compile_product(**args)
    assert build.product_manifest["resolved_manifest_gate"][gate_name] is False
    assert build.resolved is False


def test_exception_resolution_is_deterministic(tmp_path):
    first = _memory_build(_subdir(tmp_path, "a"))
    second = _memory_build(_subdir(tmp_path, "b"))
    assert first.product_manifest == second.product_manifest
    assert (
        first.product_manifest["manifest_digest"]
        == second.product_manifest["manifest_digest"]
    )
    bound = _memory_service_build(_subdir(tmp_path, "c"))
    rebound = _memory_service_build(_subdir(tmp_path, "d"))
    assert bound.unresolved == rebound.unresolved == (REALIZATION_GAP,)  # W2-3
    assert bound.product_manifest == rebound.product_manifest
    assert compile_product().product_manifest == compile_product().product_manifest


def test_registry_binding_logic_requires_one_current_entry_with_the_subject_coordinate():
    """Comparator logic only, on literal mappings: this grants no authority and binds no claim."""
    from l9_semantic_compiler.product.compiler import _registry_binds_subject

    def registry(**overrides):
        entry = {
            "id": "l9-graphiti-memory",
            "lifecycle": "current",
            "coordinate": {
                "organization": "Quantum-L9",
                "repository": "l9-graphiti-memory",
            },
        }
        entry.update(overrides)
        return {"repositories": [entry]}

    assert _registry_binds_subject(registry(), "l9-graphiti-memory", _MEMORY_REPOSITORY)
    assert not _registry_binds_subject(None, "l9-graphiti-memory", _MEMORY_REPOSITORY)
    assert not _registry_binds_subject(
        registry(lifecycle="retired"), "l9-graphiti-memory", _MEMORY_REPOSITORY
    )
    assert not _registry_binds_subject(
        registry(), "l9-graphiti-memory", "Quantum-L9/l9-other"
    )
    assert not _registry_binds_subject(registry(), "l9-other", _MEMORY_REPOSITORY)
    duplicated = registry()
    duplicated["repositories"] *= 2
    assert not _registry_binds_subject(
        duplicated, "l9-graphiti-memory", _MEMORY_REPOSITORY
    )


# ─────────────────────────────────────────────────────────────────────────────
# Derived target-product authority locks (R3)
# ─────────────────────────────────────────────────────────────────────────────

# The exact Quantum-L9/.github objects that name revision 6f4ab2cf (#492, the merge carrying the owner's
# v3.66.0 AdmissionDecisionPacket): the commit, its root tree (b6c23908) and its semantics/ tree
# (60721523, the signed tree), as zlib-compressed git loose objects. A git object's id is the SHA-1 of its
# own bytes and _GitObjectStore verifies every object against that id, so these cannot stand in for any
# other revision. The catalog blobs come from the byte-exact admitted copies in this repository.
_CANONICAL_GIT_OBJECTS = {
    "6f4ab2cfd6956353335612ba3ede6789233ff58d": (
        "eNp9k0mPq1YQhbPmV1wpiyRC3cwXiF6ih23M0DbG2HhgB5cLBjNeJsOvT/dLsotyFlWlUp0j1eJDdVlmPeB4ifupJxiDCCJeUFmFw5wEpRjFYhwJiEMCl8"
        "QRlhVWEthEUBKqCQmueiAiKRZhFLFJFEVJyLJQjrAqchDGIYtEHKIEQSzw/94nKESiGkJOlhQR4USMeAmySQxZNYIqFDgesVICZSoc+kdNgJV+lhWei6wC"
        "3wROFkVZlWhE5qavX3Gdfh86TLr3qia4Keb3NOsfQ/SO6vJPwMmqIsmiAEVAs5+i0I9ne0yAkfXmEIFv/9i+/68tbdIuS8Hbl1a6YTnANVxwsgxHO/ue/m"
        "NPAQpM3RatNG211rTj6mgTZ6WjtbfmwqM8DJL/KDRNi5F+1CwSTwrssloc8Ks4WHdek3zjQIFsxp1g8C/J/bA9S3fCJPwweCNz9FzBpW0y83n32J7l07IE"
        "tSR4TLorTPscjrGSO07hUYAW2QOzlZTRHP3R3/RVdHLTym07ddPs75Zxh4467m2a1lZPuPjlONlPGY/aSOqOvW4fFIgIpN00CYzjIh3uY4hof7SV105inm"
        "SV3hRSDW6WJ6vYYaO96T9XXX2m5dNe8DRZY/ItBRz6YjbHw2xobkBfipDeEWucaqFcs8OhM2/WyWLucYsvo7TzURxZCpvkyUH17paY0KpKAf6arvyr5Rb4"
        "dpb8l9Sqz0ofc6G/0Sd9eXjbvOQsnxuumxwqs9sFR9uyt+X4qBpRT7wrBfz5rihaUKmMfzkMlyClZbc0O8WUyYfqO00UbIQVYwb31TnZOY3iL9fjxr3UQ1"
        "fdVZZrKXBF5XDTme2tQFYhBMzGq8sk9IosHwLekq0psnHRbzf5k7Wjxvswbppwyy+nVm+ratxXFKikDD4PVZnDPG+blmdg77yUy4GkS+Bw53bjd8y6lseX"
        "Ho5We90LrEO/jPTlrDufW5BBAfuh8YpQnYblnGJOqXt5WbD+8dTdJ5FoLW/mbD3p6ZMbtkuA2ma/Pj1JnB7Fljs1s/+igHdu5PWuaMdtUJo7ntjTrIezN+"
        "Jgstfabl/1xnx4eNJ9aV9Tabnn3k4kut9qcDJvFTYpIJjuJbl73YRK4/Vci4dpQyjwRwhvF+pvJnRn899EUHtMUgyaoSgAwe2Aux78LKo8SEhdguMQVv1Q"
        "vu1UBhXhEGOmISHqMxQWb03YfbUFJnFcU1Rco+7XDpefhgy9JfVQxWGf1dVvv3/moprEoH9gUE8VJr90YBTeIXxnQRiXWfdJWQVijLKvgfoLwtWSrQ=="
    ),
    "b6c239081e1565dcd4db3c1c31fdbe780530f38f": (
        "eNorKUpNVTA0tDRgMDEAAgW95JzE0pRUBg/VZV8WVtq9n9O59wa78Rd2WZsFqoYGBmYmJkAl+SmpRYlJSZklepWJuTkMuqbNu7LyObaYP7sazxVa+fxG5Z"
        "LbUNPSM0sySpMYhFXe8my/U3Bru5y/uIXA2Q4F3zctMNOASjLT8/KLUhlemUSGTWRkzTVfnVy0yMadg+Np4guoOTmWDMrJ8z99Sjo0551LZeE6rayNf89c"
        "ugOVLSsGOYlBL+920MyWJ19XpD7pe5t06OtnjzdPYLaAHJqTmQd0MdDBB69d8DEJZD24QbwhIP183ORnwe47oAod3V39QoL1clMY5rMtUpcTdT/065HTMs"
        "UtQg23H/srQxU5+7u4xvu7xTv7+7mEOoeAVDvofG0M3zO3+M/lvTmiv8z5BFvN8+Gq/UKCPJ1CQzz93EFKp96QfHLjxJkmVwvZdSazCuLWe7M9h3jExzI+"
        "OCw+GBgciTnxYalFxZn5eakp8cGlycmpxcX5RfEBRflpmTmpxfFlJvFGBkZmuoaGuoYGDIIRW7s26oVOfJcvUb7cwE546gG/u1DLfTydXf2CXRmSnGYU+3"
        "5nsJ1j46Xx8N/jl1M+TReBKvFNzE4FmcrwYdKuF53pVqxnvy1MLGjSStW+M+ETVE2Qq6OLryvI9VvueIWxW/L/WuV1PNdq822mt1VNDTBFqQX5ernZDAsf"
        "c54U+HdqzvG3SXeX3l95NlBr+xSokmBX59Agz5BIkElLGd86+c/tKttautCxV8qYaZnZ+RMwZaEBAf5B4IANEYxjanXJ/72a9Z2+mXnurz38e5ZCVYX4u/"
        "iDlJTJrl13u/lR5AodpRzfZS/yPuyb2A8J0JT85GKGlLtrLflmH3GSWXZv7r7/jZ+P32//CzUhJydXr6SihGG5iVLcsQTxXa/3X+Re4vBn10WH7mqICfkF"
        "xQwlvZP/ThK75dh3audfQXHj9vcbb2RBZAvyczKTM1OLGXIf6Gpv1tDcP3tXecGEYiv2B+8/b4coKQIGSlFJMUNbEfuXC8YTP/xa09mzY0vr0RCu7kVQVx"
        "SVpqXpleQDE+b9bu0QsdXe4i2Bnmvagh8W8meyRkGNKQVGeyrQnAqWx0wHlrPvlO8Xe37xnF54fXWSH0RJcXJRZgFQBWvzlIypixg+Bk78uCGvjsk3OeQu"
        "E1RFam5iXkkmMEwSikSVbbilr6/Yxrex66ux3s23f0RgakpKMvPSixmCvoa/vfr3/03tFZ/lGdOcpzyWn+UIVVJSlFiSml7JkNZ25bDHIUbWuICI0Dv2m7"
        "kOurZxQ5SUpOYW5AAVFTOwPEvanuU2/c+G91Y3H0umbDcNWJQE9Xd5flF2Wk5+uS4wX6YWpSUmp+oWpaZnAo2vBGfTVc+0X3u6VJgH7RE9N//HPO45mxmn"
        "AADMnd2o"
    ),
    "607215233c0b1bd7a8b60eb18af5332ed9edfc14": (
        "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"
    ),
}
_CANONICAL_ROOT_TREE = "b6c239081e1565dcd4db3c1c31fdbe780530f38f"
_DERIVED_LOCK = ".l9/authority-lock/semantics.lock.yaml"
_SPECIMEN_STATE = Path("tests/specimens/l9-state")
_STATE_CATALOGS = (
    "authority_model.yaml",
    "binding_catalog.yaml",
    "implementation_ir.schema.yaml",
    "node_archetypes.yaml",
    "product_kinds.yaml",
    "product_topology.schema.yaml",
    "technology_capabilities.yaml",
)


def _canonical_authority_store(tmp_path, omit=(), forge=None, corrupt=()):
    """A git object store holding the real objects of Quantum-L9/.github@_CANONICAL_AUTHORITY_REVISION.

    *omit* leaves catalog blobs out; *forge* maps a catalog name to bytes written under that
    catalog's real blob id, which the object store must then refuse.
    """
    import base64
    import hashlib
    import zlib

    root = tmp_path / "github-authority"
    objects = root / "objects"

    def put(sha, compressed):
        path = objects / sha[:2] / sha[2:]
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(compressed)

    for sha, chunks in _CANONICAL_GIT_OBJECTS.items():
        put(sha, base64.b64decode("".join(chunks)))
    for name in (
        "product_kinds.yaml",
        "node_archetypes.yaml",
        "dependency_archetypes.yaml",
        "authority_model.yaml",
        "product_topology.schema.yaml",
        "repository_registry.yaml",
        "binding_catalog.yaml",
        "implementation_ir.schema.yaml",
        "implementation_ir_v2.schema.yaml",
        "technology_capabilities.yaml",
        "compilation_profiles.yaml",
        "solver_catalog.yaml",
        "law_ir.schema.yaml",
        "port_obligation_ir.schema.yaml",
        "architecture_patterns.yaml",
        "derivation_profiles.yaml",
        "behavior_contract.schema.yaml",
        "implementation_ir_v3.schema.yaml",
        "structural_requirements_ir.schema.yaml",
        "service_archetypes.yaml",
        "implementation_ir_v4.schema.yaml",
        "website_archetypes.yaml",
    ):
        if name in omit:
            continue
        raw = (_ADMITTED_GITHUB / name).read_bytes()
        blob = hashlib.sha1(
            b"blob %d\0" % len(raw) + raw, usedforsecurity=False
        ).hexdigest()
        if forge and name in forge:
            raw = forge[name]
        if name in corrupt:
            # Bytes that are not a zlib stream: a corrupt loose object, not a forged one.
            put(blob, b"not a zlib stream")
            continue
        put(blob, zlib.compress(b"blob %d\0" % len(raw) + raw))
    (root / "HEAD").write_text(_CANONICAL_AUTHORITY_REVISION + "\n")
    return root


def _derived_state(tmp_path, *, generate=True, **store):
    """A copy of the l9-state specimen with a derived lock generated from real canonical objects."""
    import shutil

    from l9_semantic_compiler.product.compiler import generate_product_lock

    root = tmp_path / "l9-state"
    shutil.copytree(_SPECIMEN_STATE, root)
    args = {
        "topology_path": root / "product-topology.yaml",
        "repository_path": root / "repository-spec.yaml",
        "workflow_path": root / "workflow-spec.yaml",
        "authority_lock_path": root / _DERIVED_LOCK,
        "contract_catalog_path": root / "contracts/compiler-core.yaml",
        "authority_root": _canonical_authority_store(tmp_path, **store),
    }
    if generate:
        generate_product_lock(
            topology_path=args["topology_path"],
            repository_path=args["repository_path"],
            workflow_path=args["workflow_path"],
            authority_root=args["authority_root"],
            authority_revision=_CANONICAL_AUTHORITY_REVISION,
            lock_path=args["authority_lock_path"],
        )
    return args


def _lock_failures(args):
    from l9_semantic_compiler.product.compiler import verify_product_lock

    return verify_product_lock(
        lock_path=args["authority_lock_path"],
        topology_path=args["topology_path"],
        repository_path=args["repository_path"],
        authority_root=args["authority_root"],
    )


def _edit_derived_lock(args, mutate):
    path = Path(args["authority_lock_path"])
    lock = yaml.safe_load(path.read_text())
    mutate(lock)
    path.write_text(yaml.safe_dump(lock, sort_keys=True))


def _assert_rejected(args, *expected):
    failures = _lock_failures(args)
    for item in expected:
        assert item in failures, failures
    build = compile_product(**args)
    assert build.resolved is False
    assert (
        build.product_manifest["resolved_manifest_gate"][
            "derived_authority_lock_verified"
        ]
        is False
    )
    assert {f"authority_lock:{item}" for item in expected} <= set(build.unresolved)
    return failures


def test_canonical_authority_store_is_the_real_revision(tmp_path):
    from l9_semantic_compiler.engine.registry import _GitObjectStore
    from l9_semantic_compiler.product.compiler import _CANONICAL_CATALOG_PINS

    store = _GitObjectStore(_canonical_authority_store(tmp_path))
    assert store.commit_tree(_CANONICAL_AUTHORITY_REVISION) == _CANONICAL_ROOT_TREE
    for name, (_, blob, _digest) in _CANONICAL_CATALOG_PINS.items():
        import hashlib

        raw = store.blob_at(_CANONICAL_ROOT_TREE, f"semantics/{name}")
        assert raw is not None
        assert (
            hashlib.sha1(
                b"blob %d\0" % len(raw) + raw, usedforsecurity=False
            ).hexdigest()
            == blob
        )


def test_derived_lock_binds_only_the_target_applicable_authority(tmp_path):
    args = _derived_state(tmp_path)
    lock = yaml.safe_load(Path(args["authority_lock_path"]).read_text())
    assert set(lock) == {"schema", "authority"}
    assert lock["schema"] == "l9.semantic-compiler-authority-lock/v3"
    authority = lock["authority"]
    assert authority["repository"] == "Quantum-L9/.github"
    assert authority["baseline_revision"] == _CANONICAL_AUTHORITY_REVISION
    assert authority["effective_revision"] == (
        f"Quantum-L9/.github@{_CANONICAL_AUTHORITY_REVISION}"
    )
    # A Node without an exception claim: no dependency archetypes, no registry, and nothing of the
    # compiler's self-host lock (assumed-admitted bundle, conformance profile, state boundary,
    # repository ledgers, informational blob-only entries).
    # docs/adr/0015 and 0017: beside the applicable catalogs, the lock carries the whole stage-profile
    # group and the whole pattern-derivation group.
    assert set(authority["current_global_sources"]) == {
        *_STATE_CATALOGS,
        "compilation_profiles.yaml",
        "solver_catalog.yaml",
        "architecture_patterns.yaml",
        "derivation_profiles.yaml",
        "port_obligation_ir.schema.yaml",
    }
    for name, source in authority["current_global_sources"].items():
        assert source["path"] == f"authority/{name}"
        assert source["source_revision"] == _CANONICAL_AUTHORITY_REVISION
    assert _lock_failures(args) == []


def test_derived_lock_resolves_the_state_manifest(tmp_path):
    build = compile_product(**_derived_state(tmp_path))
    assert build.unresolved == (REALIZATION_GAP,), build.unresolved  # W2-3
    gate = build.product_manifest["resolved_manifest_gate"]
    assert gate["derived_authority_lock_verified"] is True
    assert {k for k, v in gate.items() if not v} == {REALIZATION_GATE}  # W2-3
    assert build.product_manifest["provenance"]["authority_lock_path"] == _DERIVED_LOCK


def test_derived_lock_and_manifest_replay_deterministically(tmp_path):
    first = _derived_state(_subdir(tmp_path, "a"))
    second = _derived_state(_subdir(tmp_path / "a", "nested"))
    assert (
        Path(first["authority_lock_path"]).read_bytes()
        == Path(second["authority_lock_path"]).read_bytes()
    )
    a, b = compile_product(**first), compile_product(**second)
    assert a.unresolved == b.unresolved == (REALIZATION_GAP,)  # W2-3
    assert a.product_manifest == b.product_manifest
    assert (
        a.product_manifest["manifest_digest"] == b.product_manifest["manifest_digest"]
    )


def test_missing_canonical_authority_source_is_refused(tmp_path):
    from l9_semantic_compiler.engine.errors import UnresolvedReference

    with pytest.raises(UnresolvedReference):
        _derived_state(tmp_path, omit=("node_archetypes.yaml",))
    args = _derived_state(_subdir(tmp_path, "b"))
    _edit_derived_lock(
        args,
        lambda lock: lock["authority"]["current_global_sources"].pop(
            "node_archetypes.yaml"
        ),
    )
    _assert_rejected(args, "applicable_source_missing:node_archetypes.yaml")


def test_wrong_canonical_blob_sha_is_refused(tmp_path):
    args = _derived_state(tmp_path)
    _edit_derived_lock(
        args,
        lambda lock: lock["authority"]["current_global_sources"][
            "product_kinds.yaml"
        ].update(blob_sha="8e5aa829df8e00f89286d99ec8d9529e5da63805"),
    )
    _assert_rejected(args, "source_coordinates:product_kinds.yaml")


def test_wrong_semantic_digest_is_refused(tmp_path):
    args = _derived_state(tmp_path)
    _edit_derived_lock(
        args,
        lambda lock: lock["authority"]["current_global_sources"][
            "authority_model.yaml"
        ].update(semantic_digest="sha256:" + "0" * 64),
    )
    _assert_rejected(args, "source_coordinates:authority_model.yaml")


def test_mixed_authority_revisions_are_refused(tmp_path):
    args = _derived_state(tmp_path)
    _edit_derived_lock(
        args,
        lambda lock: lock["authority"]["current_global_sources"][
            "node_archetypes.yaml"
        ].update(source_revision="31b4f4f699becb1437b4804c308650bbad60c00e"),
    )
    _assert_rejected(args, "source_revision:node_archetypes.yaml")
    other = _derived_state(_subdir(tmp_path, "b"))
    _edit_derived_lock(
        other,
        lambda lock: lock["authority"].update(
            baseline_revision="31b4f4f699becb1437b4804c308650bbad60c00e"
        ),
    )
    _assert_rejected(other, "authority_revision_not_verified", "effective_revision")


def test_forged_or_substituted_source_is_refused(tmp_path):
    from l9_semantic_compiler.engine.errors import RevisionMismatch

    # A materialized catalog replaced after generation.
    args = _derived_state(tmp_path)
    path = Path(args["authority_lock_path"]).parent / "authority/product_kinds.yaml"
    forged = yaml.safe_load(path.read_text())
    forged["catalog_status"]["admitted_kinds"].append("sdk")
    path.write_text(yaml.safe_dump(forged, sort_keys=False))
    _assert_rejected(args, "source_not_admitted_canonical:product_kinds.yaml")
    # A forged object stored under the real catalog blob id in the authority object store.
    with pytest.raises(RevisionMismatch):
        _derived_state(
            _subdir(tmp_path, "b"),
            forge={"product_kinds.yaml": path.read_bytes()},
        )


def test_missing_target_declared_authoritative_input_is_refused(tmp_path):
    from l9_semantic_compiler.engine.errors import UnresolvedReference

    args = _derived_state(tmp_path, generate=False)
    (Path(args["repository_path"]).parent / "invariants.yaml").unlink()
    with pytest.raises(UnresolvedReference):
        from l9_semantic_compiler.product.compiler import generate_product_lock

        generate_product_lock(
            topology_path=args["topology_path"],
            repository_path=args["repository_path"],
            workflow_path=args["workflow_path"],
            authority_root=args["authority_root"],
            authority_revision=_CANONICAL_AUTHORITY_REVISION,
            lock_path=args["authority_lock_path"],
        )
    assert not Path(args["authority_lock_path"]).exists()


@pytest.mark.parametrize(
    ("content", "expected"),
    [
        ("- not\n- a mapping\n", "lock_shape_not_derived_v3"),
        (
            "schema: l9.semantic-compiler-authority-lock/v3\n",
            "lock_shape_not_derived_v3",
        ),
        ("authority: {}\nschema: l9.other-lock/v1\n", "lock_schema"),
        (": : :\n", "lock_unreadable"),
        (
            "authority: malformed\nschema: l9.semantic-compiler-authority-lock/v3\n",
            "lock_authority_shape_not_derived_v3",
        ),
        (
            "authority:\n  baseline_revision: x\n  current_global_sources: []\n"
            "  effective_revision: y\n  repository: z\n"
            "schema: l9.semantic-compiler-authority-lock/v3\n",
            "current_global_sources",
        ),
    ],
    ids=[
        "not_mapping",
        "authority_missing",
        "wrong_schema",
        "unparseable",
        "authority_not_mapping",
        "sources_not_mapping",
    ],
)
def test_malformed_lock_is_refused(tmp_path, content, expected):
    args = _derived_state(tmp_path)
    Path(args["authority_lock_path"]).write_text(content)
    _assert_rejected(args, expected)


def test_self_host_or_historical_authority_is_refused_for_a_target(tmp_path):
    import shutil

    from l9_semantic_compiler.engine.errors import RevisionMismatch
    from l9_semantic_compiler.product.compiler import generate_product_lock

    # The compiler's own self-host lock presented as the target's authority.
    args = _derived_state(tmp_path)
    shutil.copy("semantics.lock.yaml", args["authority_lock_path"])
    _assert_rejected(args, "lock_shape_not_derived_v3")
    # A historical canonical revision the target's own provenance names is not current authority.
    other = _derived_state(_subdir(tmp_path, "b"), generate=False)
    with pytest.raises(RevisionMismatch):
        generate_product_lock(
            topology_path=other["topology_path"],
            repository_path=other["repository_path"],
            workflow_path=other["workflow_path"],
            authority_root=other["authority_root"],
            authority_revision="976eedb58358355919a7eb39b4c78bd52a54a102",
            lock_path=other["authority_lock_path"],
        )


def test_the_replaced_authority_revision_is_no_longer_admitted(tmp_path):
    """b085dba0 was the pin before dcd9d009; replacing it admits one revision, never two."""
    from l9_semantic_compiler.engine.errors import RevisionMismatch
    from l9_semantic_compiler.product.compiler import generate_product_lock

    args = _derived_state(tmp_path, generate=False)
    with pytest.raises(RevisionMismatch) as refused:
        generate_product_lock(
            topology_path=args["topology_path"],
            repository_path=args["repository_path"],
            workflow_path=args["workflow_path"],
            authority_root=args["authority_root"],
            authority_revision="b085dba0533b22be24eebef80c99d8b520268afa",
            lock_path=args["authority_lock_path"],
        )
    assert refused.value.diagnostics == {
        "requested_revision": "b085dba0533b22be24eebef80c99d8b520268afa",
        "verified_revision": _CANONICAL_AUTHORITY_REVISION,
    }
    assert not Path(args["authority_lock_path"]).exists()


@pytest.mark.parametrize(
    "escape",
    ["../../outside.yaml", "/etc/hostname"],
    ids=["relative_traversal", "absolute_path"],
)
def test_source_path_escape_is_refused(tmp_path, escape):
    args = _derived_state(tmp_path)
    _edit_derived_lock(
        args,
        lambda lock: lock["authority"]["current_global_sources"][
            "authority_model.yaml"
        ].update(path=escape),
    )
    _assert_rejected(args, "source_path_escapes:authority_model.yaml")


def test_lock_outside_the_target_root_is_refused(tmp_path):
    from l9_semantic_compiler.engine.errors import InvalidRequest
    from l9_semantic_compiler.product.compiler import generate_product_lock

    args = _derived_state(tmp_path, generate=False)
    with pytest.raises(InvalidRequest):
        generate_product_lock(
            topology_path=args["topology_path"],
            repository_path=args["repository_path"],
            workflow_path=args["workflow_path"],
            authority_root=args["authority_root"],
            authority_revision=_CANONICAL_AUTHORITY_REVISION,
            lock_path=tmp_path / "outside" / "semantics.lock.yaml",
        )


def test_authority_changed_between_resolution_and_consumption_is_refused(tmp_path):
    # The target gains an exception claim after the lock was derived: the registry it now needs
    # was never resolved, so the lock no longer covers the target.
    args = _derived_state(tmp_path)
    _retopologize(
        {key: args[key] for key in args if key != "authority_root"},
        lambda t: t["product"].update(
            kind_exception_ref="l9.product-kind-exception/memory-hosted-service@1"
        ),
    )
    _assert_rejected(args, "applicable_source_missing:repository_registry.yaml")
    # The verifying object store no longer holds the authority the lock names.
    other = _derived_state(_subdir(tmp_path, "b"))
    other["authority_root"] = _subdir(tmp_path, "empty")
    _assert_rejected(other, "authority_revision_unavailable")


def test_product_lock_cli_generates_and_refuses(tmp_path, capsys):
    from l9_semantic_compiler.cli import main

    args = _derived_state(tmp_path, generate=False)
    common = [
        "product-lock",
        "--topology",
        str(args["topology_path"]),
        "--repository-spec",
        str(args["repository_path"]),
        "--workflow-spec",
        str(args["workflow_path"]),
        "--authority-root",
        str(args["authority_root"]),
        "--output",
        str(args["authority_lock_path"]),
    ]
    assert main([*common, "--authority-revision", "0" * 40]) == 2
    refused = yaml.safe_load(capsys.readouterr().out)
    assert refused["status"] == "refused"
    assert refused["typed_failure"] == "l9.semantic-compiler.error/REVISION_MISMATCH"
    assert main([*common, "--authority-revision", _CANONICAL_AUTHORITY_REVISION]) == 0
    assert yaml.safe_load(capsys.readouterr().out)["status"] == "generated"
    assert _lock_failures(args) == []


def test_catalog_output_escaping_through_a_symlink_is_refused(tmp_path):
    from l9_semantic_compiler.engine.errors import InvalidRequest
    from l9_semantic_compiler.product.compiler import generate_product_lock

    args = _derived_state(tmp_path, generate=False)
    outside = _subdir(tmp_path, "outside")
    lock_dir = Path(args["authority_lock_path"]).parent
    lock_dir.mkdir(parents=True)
    (lock_dir / "authority").symlink_to(outside, target_is_directory=True)
    with pytest.raises(InvalidRequest):
        generate_product_lock(
            topology_path=args["topology_path"],
            repository_path=args["repository_path"],
            workflow_path=args["workflow_path"],
            authority_root=args["authority_root"],
            authority_revision=_CANONICAL_AUTHORITY_REVISION,
            lock_path=args["authority_lock_path"],
        )
    assert list(outside.iterdir()) == []
    assert not Path(args["authority_lock_path"]).exists()


def test_canonical_blob_missing_from_the_verifying_store_is_a_failure(tmp_path):
    args = _derived_state(tmp_path)
    args["authority_root"] = _canonical_authority_store(
        _subdir(tmp_path, "partial"), omit=("node_archetypes.yaml",)
    )
    _assert_rejected(args, "source_not_canonical_at_revision:node_archetypes.yaml")


def test_non_string_source_names_are_a_failure_not_an_abort(tmp_path):
    args = _derived_state(tmp_path)

    def mix(lock):
        sources = lock["authority"]["current_global_sources"]
        sources[1] = sources["node_archetypes.yaml"]

    _edit_derived_lock(args, mix)
    _assert_rejected(args, "source_name_not_string")


def test_corrupt_canonical_objects_are_a_failure_not_an_abort(tmp_path):
    from l9_semantic_compiler.engine.errors import UnresolvedReference

    # A corrupt catalog object in the verifying store.
    args = _derived_state(tmp_path)
    args["authority_root"] = _canonical_authority_store(
        _subdir(tmp_path, "corrupt-blob"), corrupt=("node_archetypes.yaml",)
    )
    _assert_rejected(args, "source_not_canonical_at_revision:node_archetypes.yaml")
    # A corrupt commit object in the verifying store.
    other = _derived_state(_subdir(tmp_path, "b"))
    store = _canonical_authority_store(_subdir(tmp_path, "corrupt-commit"))
    commit = (
        store
        / "objects"
        / _CANONICAL_AUTHORITY_REVISION[:2]
        / (_CANONICAL_AUTHORITY_REVISION[2:])
    )
    commit.write_bytes(b"not a zlib stream")
    other["authority_root"] = store
    _assert_rejected(other, "authority_revision_unavailable")
    # Generation refuses with a typed error rather than a raw decoder exception.
    with pytest.raises(UnresolvedReference):
        _derived_state(_subdir(tmp_path, "c"), corrupt=("product_kinds.yaml",))

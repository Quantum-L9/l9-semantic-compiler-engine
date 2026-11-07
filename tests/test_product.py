from pathlib import Path

import pytest
import yaml

from l9_semantic_compiler.product.compiler import compile_product, write_product_build


def test_product_build_consumes_all_three_contracts(tmp_path):
    b = compile_product()
    paths = write_product_build(b, tmp_path)
    assert len(paths) == 4
    assert b.product_manifest["provenance"]["product_topology_digest"]
    assert b.product_manifest["provenance"]["repository_spec_digest"]
    assert b.product_manifest["provenance"]["workflow_spec_digest"]


def test_product_manifest_gate_is_fully_resolved():
    b = compile_product()
    assert b.resolved is True
    assert b.unresolved == ()
    assert all(b.product_manifest["resolved_manifest_gate"].values())
    assert b.product_manifest["unresolved"] == []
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
    assert gate["repository_structure_realized"] is True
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
    topology["purpose"]["capability_refs"] = "NOT_A_LIST"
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
_CANONICAL_AUTHORITY_REVISION = "020a94bea86e7c5c5e4107da7014ec259508f397"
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
    assert build.unresolved == ("resolved_manifest_gate:capability_closure_resolved",)
    assert not _SELF_HOST_GATES & set(gate)
    assert gate["conformance_requirements_resolved"] is True
    assert build.product_manifest["conformance"]["resolved_profile_binding"] is None
    assert (
        build.product_manifest["authority"]["authority_revision"]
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
    assert build.resolved is True
    assert _SELF_HOST_GATES <= set(gate)
    assert (
        build.product_manifest["authority"]["authority_revision"]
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
    assert build.resolved is True, build.unresolved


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
    assert build.resolved is True, build.unresolved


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
    assert build.resolved is True, build.unresolved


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
    for name, (ports, adapters) in cases.items():
        (tmp_path / name).mkdir()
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


def test_non_list_port_or_adapter_group_is_unresolved_not_a_crash(tmp_path):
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
        build, gate = _gate_of(
            _target_fixture(tmp_path / name, ports=ports, adapters=adapters)
        )
        assert build.resolved is False, name
        assert (
            gate["required_ports_resolved"] is False
            or gate["required_adapters_resolved"] is False
        ), name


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
    assert before.resolved is True, before.unresolved
    _edit_target_schema(
        tmp_path,
        "ThingRequest.schema.json",
        lambda d: d.update(properties={"thing_id": {"type": "string"}}),
    )
    after = compile_product(**args)
    assert after.resolved is True, after.unresolved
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
    assert build.unresolved == ("resolved_manifest_gate:capability_closure_resolved",)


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


def _exception_failures(build):
    prefix = "product_kind_exception:"
    return {item[len(prefix) :] for item in build.unresolved if item.startswith(prefix)}


def test_absent_exception_claim_leaves_kind_law_and_manifest_unchanged(tmp_path):
    for build in (compile_product(), compile_product(**_node_fixture(tmp_path))):
        assert "kind_exception_ref" not in build.product_manifest["product"]
        assert _EXCEPTION_GATE not in build.product_manifest["resolved_manifest_gate"]
        assert _exception_failures(build) == set()
    assert compile_product().resolved is True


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


_MEMORY_FIXTURE_CONTRACT = "urn:l9:fixture:memory:MemoryWriteRequest:1.0"


def _memory_fixture(tmp_path):
    """A standalone product that is exactly the admitted Memory exception subject.

    Test material only, assembled like _node_fixture: the topology, repository spec and the one
    product-owned contract schema are fixture inputs. Every authority input (ProductKind and
    archetype catalogs, AuthorityModel, ProductTopology schema, repository registry and the lock's
    coordinates for them) is the real admitted canonical copy pinned at .github@020a94be; nothing
    is synthesized, re-pinned or monkeypatched.
    """
    import json

    args = _product_fixture(tmp_path)
    (tmp_path / "src").mkdir()
    (tmp_path / "tests").mkdir()
    contracts = tmp_path / "contracts/memory"
    contracts.mkdir(parents=True)
    (contracts / "MemoryWriteRequest.schema.json").write_text(
        json.dumps(
            {
                "$schema": "https://json-schema.org/draft/2020-12/schema",
                "$id": _MEMORY_FIXTURE_CONTRACT,
                "type": "object",
            }
        )
    )
    topology_path = Path(args["topology_path"])
    topology = yaml.safe_load(topology_path.read_text())
    _memory_exception_topology(topology)
    for capability in topology["capabilities"]["provides"]:
        capability["contract_refs"] = [_MEMORY_FIXTURE_CONTRACT]
    for port in topology["ports"]["inbound"]:
        port["contract_refs"] = [_MEMORY_FIXTURE_CONTRACT]
    # The compiler's own conformance profile and state boundary are not this product's declaration.
    topology["conformance"]["profile_refs"] = []
    topology["state"] = {
        "owns_authoritative_state": True,
        "state_semantic_refs": ["l9.fixture.state/memory@1"],
        "cache_authority": "none",
    }
    topology_path.write_text(yaml.safe_dump(topology, sort_keys=False))
    repo_path = Path(args["repository_path"])
    repo = yaml.safe_load(repo_path.read_text())
    repo["source_surfaces"]["authoritative"].pop("compiler_domain")
    repo["source_surfaces"]["authoritative"]["memory_domain"] = [
        {"path": "contracts/memory/", "semantic_role": "memory_contract_schemas"}
    ]
    repo["repository_structure"].pop("compiler_domain_ledgers")
    repo_path.write_text(yaml.safe_dump(repo, sort_keys=False))
    lock_path = Path(args["authority_lock_path"])
    lock = yaml.safe_load(lock_path.read_text())
    lock.pop("resolved_product_closure")
    lock_path.write_text(yaml.safe_dump(lock, sort_keys=False))
    _rebind_topology_digest(args)
    return args


def _edit_lock_source(args, mutate):
    lock_path = Path(args["authority_lock_path"])
    lock = yaml.safe_load(lock_path.read_text())
    mutate(lock["authority"]["current_global_sources"])
    lock_path.write_text(yaml.safe_dump(lock, sort_keys=False))


def test_admitted_memory_exception_resolves_end_to_end(tmp_path):
    """The exact admitted Memory subject resolves through the pinned canonical registry."""
    build = compile_product(**_memory_fixture(tmp_path))
    assert build.resolved is True, build.unresolved
    assert build.unresolved == ()
    assert _exception_failures(build) == set()
    gate = build.product_manifest["resolved_manifest_gate"]
    assert all(gate.values())
    assert gate[_EXCEPTION_GATE] is True
    # Bound, the exception's enumerated replacements govern: remote invocation, an independent
    # runtime, and product/release/runtime identity, under the unchanged Dependency archetype.
    assert gate["product_kind_resolved"] is True
    assert gate["dependency_identity_dimensions_resolved"] is True
    assert gate["product_archetype_resolved"] is True
    assert build.product_manifest["product"] == {
        "id": _MEMORY_PRODUCT,
        "kind": "dependency",
        "archetype_ref": "l9.dependency-archetype/semantic-subsystem@1",
        "kind_exception_ref": _MEMORY_EXCEPTION,
    }


def test_admitted_registry_resolution_is_deterministic(tmp_path):
    first = compile_product(**_memory_fixture(_subdir(tmp_path, "a")))
    second = compile_product(**_memory_fixture(_subdir(tmp_path, "b")))
    assert first.resolved is second.resolved is True
    assert first.product_manifest == second.product_manifest


def test_missing_admitted_registry_copy_fails_closed(tmp_path):
    args = _memory_fixture(tmp_path)
    (tmp_path / "authority/admitted/.github/repository_registry.yaml").unlink()
    build = compile_product(**args)
    assert _exception_failures(build) == {_REGISTRY_REQUIREMENT}
    assert build.product_manifest["resolved_manifest_gate"][_EXCEPTION_GATE] is False
    assert build.resolved is False


@pytest.mark.parametrize(
    ("mutate", "case"),
    [
        (lambda sources: sources.pop("repository_registry.yaml"), "lock_entry_missing"),
        (
            lambda sources: sources["repository_registry.yaml"].pop("path"),
            "lock_path_missing",
        ),
        (
            lambda sources: sources["repository_registry.yaml"].update(
                blob_sha="793f9de34ba690f39f0ee2d63461c046c710d97a"
            ),
            "prior_baseline_blob",
        ),
        (
            lambda sources: sources["repository_registry.yaml"].update(
                semantic_digest="sha256:" + "0" * 64
            ),
            "stale_semantic_digest",
        ),
        (
            lambda sources: sources["repository_registry.yaml"].update(
                source_revision="31b4f4f699becb1437b4804c308650bbad60c00e"
            ),
            "mixed_revision",
        ),
        (
            lambda sources: sources["repository_registry.yaml"].pop("source_revision"),
            "revision_undeclared",
        ),
    ],
    ids=lambda value: value if isinstance(value, str) else "",
)
def test_missing_or_stale_registry_coordinate_fails_closed(tmp_path, mutate, case):
    args = _memory_fixture(tmp_path)
    _edit_lock_source(args, mutate)
    build = compile_product(**args)
    assert _exception_failures(build) == {_REGISTRY_REQUIREMENT}, case
    assert build.product_manifest["resolved_manifest_gate"][_EXCEPTION_GATE] is False
    assert build.resolved is False


def test_forged_registry_bytes_under_canonical_coordinates_fail_closed(tmp_path):
    # The lock keeps the canonical blob and digest, but the file at the pinned path is a forged
    # registry that still lists the subject: its own bytes no longer match the pin.
    args = _memory_fixture(tmp_path)
    path = tmp_path / "authority/admitted/.github/repository_registry.yaml"
    registry = yaml.safe_load(path.read_text())
    registry["repositories"] = [
        entry
        for entry in registry["repositories"]
        if entry["id"] == "l9-graphiti-memory"
    ]
    path.write_text(yaml.safe_dump(registry, sort_keys=False))
    build = compile_product(**args)
    assert _exception_failures(build) == {_REGISTRY_REQUIREMENT}
    assert build.resolved is False


def _patched_registry(tmp_path, monkeypatch, mutate):
    """Failure-path material only: a mutated registry admitted under a monkeypatched pin.

    It proves that a registry entry which does not bind the subject is rejected for that reason
    alone, even once its bytes are pinned. It never makes a claim bind.
    """
    import hashlib

    from l9_semantic_compiler.engine.canonical import digest
    from l9_semantic_compiler.product import compiler as product_compiler

    args = _memory_fixture(tmp_path)
    path = tmp_path / "authority/admitted/.github/repository_registry.yaml"
    registry = yaml.safe_load(path.read_text())
    mutate(registry)
    path.write_text(yaml.safe_dump(registry, sort_keys=False))
    raw = path.read_bytes()
    blob = hashlib.sha1(
        b"blob %d\0" % len(raw) + raw, usedforsecurity=False
    ).hexdigest()
    semantic = digest(registry)
    pins = dict(product_compiler._CANONICAL_CATALOG_PINS)
    pins["repository_registry.yaml"] = (
        pins["repository_registry.yaml"][0],
        blob,
        semantic,
    )
    monkeypatch.setattr(product_compiler, "_CANONICAL_CATALOG_PINS", pins)
    _edit_lock_source(
        args,
        lambda sources: sources["repository_registry.yaml"].update(
            blob_sha=blob, semantic_digest=semantic
        ),
    )
    return compile_product(**args)


def _memory_entry(registry):
    return next(
        entry
        for entry in registry["repositories"]
        if entry["id"] == "l9-graphiti-memory"
    )


@pytest.mark.parametrize(
    "mutate",
    [
        lambda r: _memory_entry(r).update(lifecycle="retired"),
        lambda r: _memory_entry(r)["coordinate"].update(repository="l9-other"),
        lambda r: _memory_entry(r)["coordinate"].update(organization="Another-Org"),
        lambda r: r.update(
            repositories=[
                e for e in r["repositories"] if e["id"] != "l9-graphiti-memory"
            ]
        ),
        lambda r: r["repositories"].append(dict(_memory_entry(r))),
    ],
    ids=[
        "entry_not_current",
        "coordinate_repository_mismatch",
        "coordinate_organization_mismatch",
        "entry_absent",
        "entry_duplicated",
    ],
)
def test_mismatched_registry_entry_fails_closed(tmp_path, monkeypatch, mutate):
    build = _patched_registry(tmp_path, monkeypatch, mutate)
    assert _exception_failures(build) == {_REGISTRY_REQUIREMENT}
    assert build.product_manifest["resolved_manifest_gate"][_EXCEPTION_GATE] is False
    assert build.resolved is False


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


_EFFECTIVE_OBLIGATION_GATES = {
    "product_kind_resolved",
    "dependency_identity_dimensions_resolved",
    "admission_requirements_resolved",
}


@pytest.mark.parametrize(
    ("mutate", "gate_name"),
    [
        (
            lambda t: t["architecture"]["required_pattern_refs"].remove(
                "l9.pattern/dependency-package@1"
            ),
            "architecture_obligations_resolved",
        ),
        (
            lambda t: t["communication"].update(constellation_boundary_required=True),
            "authority_boundaries_valid",
        ),
        (
            lambda t: t["identity"]["dimensions"].update(
                constellation={"identity_ref": "l9.fixture/constellation_identity"}
            ),
            "dependency_identity_dimensions_resolved",
        ),
        (
            lambda t: t["admission"].update(kind_specific_requirements=[]),
            "admission_requirements_resolved",
        ),
        (
            lambda t: t["deployment"].update(model="consumer_bound_artifact"),
            "product_kind_resolved",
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
def test_exception_cannot_bypass_an_undisplaced_obligation(tmp_path, mutate, gate_name):
    # The exception is exactly bound and admitted here, so the only failing gate is the
    # obligation the topology tried to escape: a bound exception waives nothing it does not enumerate.
    build = _retopologize(_memory_fixture(tmp_path), mutate)
    gate = build.product_manifest["resolved_manifest_gate"]
    assert gate[_EXCEPTION_GATE] is True
    assert {name for name, met in gate.items() if not met} == {gate_name}
    failures = _exception_failures(build)
    # No binding requirement fails. Where the escaped obligation is one the exception's own law
    # governs, the manifest also names it as an effective-obligation diagnostic.
    assert {f for f in failures if not f.startswith("effective_obligation:")} == set()
    assert failures <= {f"effective_obligation:{gate_name}"}
    if gate_name in _EFFECTIVE_OBLIGATION_GATES:
        assert failures == {f"effective_obligation:{gate_name}"}
    assert build.resolved is False


def test_unbound_claim_still_names_the_unmet_effective_obligation(tmp_path):
    # When the claim does not bind, kind law is judged directly, and every obligation the claimed
    # exception's own law would leave unmet is still named, so an unbound claim hides no defect.
    args = _memory_fixture(tmp_path)
    (tmp_path / "authority/admitted/.github/repository_registry.yaml").unlink()
    build = _retopologize(
        args, lambda t: t["admission"].update(kind_specific_requirements=[])
    )
    assert _exception_failures(build) == {
        _REGISTRY_REQUIREMENT,
        "effective_obligation:admission_requirements_resolved",
    }
    assert build.resolved is False


def _patched_kind_catalog(tmp_path, monkeypatch, mutate):
    """Failure-path material only: a mutated ProductKind catalog admitted under a monkeypatched pin.

    It never makes a claim bind (the registry requirement stays unmet); it proves that an exception
    the catalog itself declares improperly is rejected for its own defect.
    """
    import hashlib

    from l9_semantic_compiler.engine.canonical import digest
    from l9_semantic_compiler.product import compiler as product_compiler

    args = _product_fixture(tmp_path)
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
    return _retopologize(args, _memory_exception_topology)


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

from l9_semantic_compiler.engine.loader import load_document
from l9_semantic_compiler.passes.validate import validate_seed


def test_three_seed_contracts_validate():
    for n in ("product-topology.yaml", "repository-spec.yaml", "workflow-spec.yaml"):
        validate_seed(load_document(n).document)


def test_workflow_has_p0_p16():
    d = load_document("workflow-spec.yaml").document
    ids = [p["id"] for p in d["passes"]]
    assert ids[0] == "P0" and ids[-1] == "P16"


def test_assumed_admitted_semantic_compiler_foundation_is_bound():
    from pathlib import Path

    import yaml

    root = Path("authority/admitted/semantic-compiler-foundation")
    required = {
        "semantics/semantic_compiler.yaml": "l9.semantic-compiler-domain/global@1",
        "semantics/compiler_stage_receipt.schema.yaml": "l9.schema/compiler-stage-receipt@1",
        "semantics/target_observation.schema.yaml": "l9.schema/target-observation@1",
        "semantics/compiler_projection_metadata.schema.yaml": "l9.schema/compiler-projection-metadata@1",
        "semantics/workflow_calculus.yaml": "l9.workflow-calculus/global@1",
        "semantics/workflow_spec.schema.yaml": "l9.schema/workflow-spec@1",
    }
    for rel, artifact_id in required.items():
        doc = yaml.safe_load((root / rel).read_text())
        assert doc["canonical"] is True
        assert doc["artifact_id"] == artifact_id
    lock = yaml.safe_load(Path("semantics.lock.yaml").read_text())
    assert lock["authority"]["mode"] == "assumed_admitted_bundle"
    assert (
        lock["resolved_semantic_compiler_coordinates"]["stage_receipt_family"]
        == "l9.receipt/compiler-stage@1"
    )


def test_v0_6_product_closure_retires_all_material_unknowns():
    workflow = load_document("workflow-spec.yaml").document
    repo = load_document("repository-spec.yaml").document
    topo = load_document("product-topology.yaml").document
    assert workflow["workflow"]["calculus_ref"] == "l9.workflow-calculus/global@1"
    assert workflow["unknowns"]["material"] == []
    assert repo["unknowns"]["material"] == []
    assert topo["unknowns"]["material"] == []
    assert (
        repo["repository_structure"]["compiler_domain_ledgers"]["root"]
        == ".l9/compiler/"
    )
    assert (
        "l9.semantic-compiler.state-boundary/consumer-local@1"
        in topo["state"]["state_semantic_refs"]
    )


def test_l9_assurance_profile_binding_is_pinned():
    from pathlib import Path

    import yaml

    lock = yaml.safe_load(Path("semantics.lock.yaml").read_text())
    binding = lock["resolved_product_closure"]["conformance_profile"]
    assert binding["semantic_ref"] == "l9.semantic-compiler.conformance/compiler-core@1"
    assert binding["owner_repository"] == "Quantum-L9/l9-assurance"
    assert binding["owner_revision"] == "56b72844151a1c75cb01fc5cfd85c85690e57ae6"
    assert Path(binding["path"]).is_file()


def test_core_product_is_dependency_not_node():
    topo = load_document("product-topology.yaml").document
    assert topo["product"]["kind"] == "dependency"
    assert (
        topo["product"]["archetype_ref"]
        == "l9.dependency-archetype/semantic-subsystem@1"
    )
    assert topo["consumption"]["model"] == "local_composition"
    assert topo["deployment"]["model"] == "consumer_bound_artifact"
    assert topo["communication"]["constellation_boundary_required"] is False
    assert topo["adapters"]["inbound"] == []


def test_current_global_authority_is_pinned():
    from pathlib import Path

    import yaml

    lock = yaml.safe_load(Path("semantics.lock.yaml").read_text())
    assert (
        lock["authority"]["baseline_revision"]
        == "31b4f4f699becb1437b4804c308650bbad60c00e"
    )
    assert "repository_registry.yaml" in lock["authority"]["current_global_sources"]
    # Every catalog the compiler consumes is bound at one verified canonical revision.
    consumed = (
        "product_kinds.yaml",
        "node_archetypes.yaml",
        "dependency_archetypes.yaml",
        "authority_model.yaml",
        "product_topology.schema.yaml",
        "repository_registry.yaml",
        "binding_catalog.yaml",
        "implementation_ir.schema.yaml",
        "technology_capabilities.yaml",
    )
    sources = lock["authority"]["current_global_sources"]
    assert set(consumed) <= set(sources)
    # No source is a bare blob id: canonical_sources, generic_compiler_manifest, projection_profiles
    # and repository_classes were, at a revision older than the first pin, and nothing resolved them
    # (docs/adr/0015). Every remaining source is bound at the one verified revision.
    assert {source["source_revision"] for source in sources.values()} == {
        "1a98aa83a5c71492ea8a5746ebea63de0495783b"
    }

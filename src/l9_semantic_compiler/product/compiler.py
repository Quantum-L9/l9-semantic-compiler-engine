from __future__ import annotations
from dataclasses import dataclass
from pathlib import Path
from typing import Any
import yaml
from ..engine.loader import load_document
from ..engine.compiler import SemanticCompiler
from ..engine.canonical import digest, atomic_write_if_changed_text
from ..passes.validate import validate_seed



_PRODUCT_TOPOLOGY_SCHEMA_REF = "l9.schema/product-topology@1"
_PRODUCT_TOPOLOGY_SCHEMA_BLOB = "4fd2856bdf84c10a55a4be7e8519848c22c2bdbf"
_PRODUCT_TOPOLOGY_SCHEMA_SEMANTIC_DIGEST = "sha256:9ff0dd1d47cddfe850286fbd69fddbfc0e0377d51a01cb16e5efdd378fddb14e"


def _symbolic_type_valid(value: Any, type_name: str) -> bool:
    scalar_strings = {
        "string", "semantic_ref", "semantic_ref_or_explicit_unknown",
        "semantic_ref_or_string", "semantic_ref_or_unknown",
        "product_kind_or_explicit_unknown", "identity_unknown_policy",
        "consumption_model", "deployment_model",
    }
    string_lists = {
        "semantic_ref_list", "string_list", "semantic_or_string_list",
        "semantic_ref_or_string_list",
    }
    mapping_lists = {
        "identity_binding_list", "capability_binding_list",
        "capability_requirement_list", "interface_entry_list",
        "port_binding_list", "adapter_requirement_list",
        "product_relationship_list", "binding_requirement_list",
        "provider_requirement_list", "receipt_requirement_list",
    }
    mixed_lists = {
        "semantic_ref_or_inline_constraint_list",
        "semantic_ref_or_inline_objective_list",
    }
    if type_name in scalar_strings:
        return isinstance(value, str) and bool(value.strip())
    if type_name == "boolean":
        return isinstance(value, bool)
    if type_name == "object" or type_name == "identity_dimension_declaration":
        return isinstance(value, dict)
    if type_name in {"semantic_ref_or_null", "authority_class_or_none"}:
        return value is None or (isinstance(value, str) and bool(value.strip()))
    if type_name in string_lists:
        return isinstance(value, list) and all(isinstance(item, str) and bool(item.strip()) for item in value)
    if type_name in mapping_lists:
        return isinstance(value, list) and all(isinstance(item, dict) for item in value)
    if type_name in mixed_lists:
        return isinstance(value, list) and all(
            (isinstance(item, str) and bool(item.strip())) or isinstance(item, dict)
            for item in value
        )
    if type_name == "unknown_list":
        return isinstance(value, list) and all(
            (isinstance(item, str) and bool(item.strip())) or isinstance(item, dict)
            for item in value
        )
    return False


def _validate_schema_node(value: Any, descriptor: Any) -> bool:
    if isinstance(descriptor, str):
        return _symbolic_type_valid(value, descriptor)
    if not isinstance(descriptor, dict):
        return False
    if "const" in descriptor and value != descriptor["const"]:
        return False
    declared_type = descriptor.get("type")
    if declared_type and not _symbolic_type_valid(value, str(declared_type)):
        return False
    if declared_type == "object":
        if not isinstance(value, dict):
            return False
        for required in descriptor.get("required", []) or []:
            if required not in value:
                return False
        fields = descriptor.get("fields")
        if fields is None:
            fields = descriptor.get("properties", {})
        fields = fields or {}
        if not isinstance(fields, dict):
            return False
        required_fields = set(descriptor.get("required", []) or [])
        for key, child in fields.items():
            if key in value:
                if value[key] is None and key not in required_fields:
                    continue
                if not _validate_schema_node(value[key], child):
                    return False
    return True


def _product_topology_schema_valid(topology: dict, lock: dict, lock_root: Path) -> bool:
    source = (lock.get("authority", {}).get("current_global_sources", {}) or {}).get("product_topology.schema.yaml", {})
    if source.get("blob_sha") != _PRODUCT_TOPOLOGY_SCHEMA_BLOB:
        return False
    schema_path = source.get("path")
    expected_semantic_digest = source.get("semantic_digest")
    if (
        not schema_path
        or expected_semantic_digest != _PRODUCT_TOPOLOGY_SCHEMA_SEMANTIC_DIGEST
    ):
        return False
    resolved_schema_path = Path(schema_path)
    if not resolved_schema_path.is_absolute():
        resolved_schema_path = lock_root / resolved_schema_path
    try:
        loaded = load_document(resolved_schema_path)
    except Exception:
        return False
    if digest(loaded.document) != _PRODUCT_TOPOLOGY_SCHEMA_SEMANTIC_DIGEST:
        return False
    schema = loaded.document
    if not isinstance(schema, dict) or schema.get("artifact_id") != _PRODUCT_TOPOLOGY_SCHEMA_REF:
        return False
    return _validate_schema_node(topology, schema)


def _exact_product_binding_valid(topology: dict, repository: dict, topology_digest: str) -> bool:
    binding = repository.get("product_binding", {}).get("topology", {}) or {}
    revision = topology.get("provenance", {}).get("current_revision")
    return (
        isinstance(revision, str) and bool(revision.strip())
        and repository.get("product_binding", {}).get("exact_binding_required") is True
        and repository.get("product_binding", {}).get("stale_topology_binding_policy") == "fail_closed"
        and binding.get("schema_ref") == topology.get("schema")
        and binding.get("source_path") == "product-topology.yaml"
        and binding.get("revision_ref") == revision
        and binding.get("digest") == topology_digest
    )


def _current_root_revisions_valid(topology: dict, repository: dict, workflow: dict) -> bool:
    for document in (topology, repository, workflow):
        revision = document.get("provenance", {}).get("current_revision")
        if not isinstance(revision, str) or not revision.strip():
            return False
    return True


@dataclass(frozen=True)
class ProductBuild:
    product_topology_ir: dict
    repository_ir: dict
    workflow_ir: dict
    product_manifest: dict
    resolved: bool
    unresolved: tuple[Any, ...]


def _normalized(path):
    loaded = load_document(path)
    validate_seed(loaded.document)
    return loaded, loaded.document


def _material_unknowns(source: str, document: dict) -> list[str]:
    return [f"{source}: {item}" for item in (document.get("unknowns", {}).get("material", []) or [])]


def _load_yaml_mapping(path: str | Path, label: str) -> dict:
    document = yaml.safe_load(Path(path).read_text())
    if not isinstance(document, dict):
        raise ValueError(f"invalid {label}: {path}")
    return document


def _local_contract_ids(path: str | Path) -> tuple[set[str], str, bool]:
    loaded = load_document(path)
    doc = loaded.document
    if not isinstance(doc, dict) or doc.get("schema") != "l9.semantic-compiler-core-contracts/v2":
        return set(), loaded.digest, False
    items = doc.get("contracts")
    if not isinstance(items, list):
        return set(), loaded.digest, False
    ids: list[str] = []
    complete = True
    for item in items:
        if not isinstance(item, dict) or not item.get("id"):
            return set(), loaded.digest, False
        ids.append(str(item["id"]))
        complete = complete and isinstance(item.get("purpose"), str) and bool(item.get("purpose", "").strip())
        for field in ("inputs", "requires", "guarantees"):
            values = item.get(field)
            complete = complete and isinstance(values, list) and bool(values) and all(
                isinstance(value, str) and bool(value.strip()) for value in values
            )
        if item.get("id") == "l9.semantic-compiler.contract/compile@1":
            for field in ("outputs", "errors"):
                values = item.get(field)
                complete = complete and isinstance(values, list) and bool(values) and all(
                    isinstance(value, str) and bool(value.strip()) for value in values
                )
    if len(ids) != len(set(ids)):
        return set(), loaded.digest, False
    algebra = doc.get("semantic_algebra") or {}
    calculi = doc.get("domain_calculi") or []
    primitives = algebra.get("primitive_operators") if isinstance(algebra, dict) else None
    complete = complete and all(
        isinstance(algebra.get(key), str) and bool(algebra.get(key, "").strip())
        for key in ("id", "revision", "semantic_owner")
    )
    complete = complete and isinstance(primitives, list) and bool(primitives)
    if isinstance(primitives, list):
        for primitive in primitives:
            complete = complete and isinstance(primitive, dict)
            if not isinstance(primitive, dict):
                continue
            complete = complete and all(
                isinstance(primitive.get(key), str) and bool(primitive.get(key, "").strip())
                for key in ("id", "implementation_ref", "effect_class")
            )
            complete = complete and isinstance(primitive.get("deterministic"), bool)
            for field in ("requires", "guarantees"):
                values = primitive.get(field)
                complete = complete and isinstance(values, list) and bool(values) and all(
                    isinstance(value, str) and bool(value.strip()) for value in values
                )
    complete = complete and isinstance(calculi, list) and bool(calculi)
    if isinstance(calculi, list):
        for calculus in calculi:
            complete = complete and isinstance(calculus, dict)
            if not isinstance(calculus, dict):
                continue
            complete = complete and all(
                isinstance(calculus.get(key), str) and bool(calculus.get(key, "").strip())
                for key in ("id", "revision", "semantic_owner")
            )
            for field in ("admitted_operators", "rules"):
                values = calculus.get(field)
                complete = complete and isinstance(values, list) and bool(values) and all(
                    isinstance(value, str) and bool(value.strip()) for value in values
                )
    return set(ids), loaded.digest, complete


def _declared_local_contract_refs(topology: dict) -> set[str]:
    refs: set[str] = set()
    contracts = topology.get("contracts", {}) or {}
    for key in ("public", "produced"):
        refs.update(str(v) for v in contracts.get(key, []) or [] if str(v).startswith("l9.semantic-compiler.contract/"))
    for cap in topology.get("capabilities", {}).get("provides", []) or []:
        refs.update(str(v) for v in cap.get("contract_refs", []) or [] if str(v).startswith("l9.semantic-compiler.contract/"))
    for action in topology.get("interfaces", {}).get("actions", []) or []:
        ref = action.get("contract_ref")
        if ref and str(ref).startswith("l9.semantic-compiler.contract/"):
            refs.add(str(ref))
    for port in topology.get("ports", {}).get("inbound", []) or []:
        refs.update(str(v) for v in port.get("contract_refs", []) or [] if str(v).startswith("l9.semantic-compiler.contract/"))
    return refs


def _declared_roots_exist(repository: dict, repo_root: Path) -> bool:
    structure = repository.get("repository_structure", {}) or {}
    groups = ("semantic_roots", "implementation_roots", "validation_roots")
    for group in groups:
        for rel in structure.get(group, []) or []:
            if not (repo_root / str(rel)).exists():
                return False
    return True


def compile_product(
    *,
    topology_path="product-topology.yaml",
    repository_path="repository-spec.yaml",
    workflow_path="workflow-spec.yaml",
    authority_lock_path="semantics.lock.yaml",
    contract_catalog_path="contracts/compiler-core.yaml",
    authority_revision="l9-semantic-compiler-product-closure@1",
) -> ProductBuild:
    tload, t = _normalized(topology_path)
    rload, r = _normalized(repository_path)
    wload, w = _normalized(workflow_path)
    lock = _load_yaml_mapping(authority_lock_path, "semantics lock")
    local_contracts, contract_catalog_digest, contract_catalog_complete = _local_contract_ids(contract_catalog_path)

    product_id = t["product"]["id"]
    kind = t["product"]["kind"]
    archetype = t["product"]["archetype_ref"]
    unresolved = tuple(
        _material_unknowns("product-topology", t)
        + _material_unknowns("repository-spec", r)
        + _material_unknowns("workflow-spec", w)
    )

    closure = lock.get("resolved_product_closure", {})
    conformance_binding = closure.get("conformance_profile", {})
    state_binding = closure.get("state_boundary", {})
    ledger_binding = closure.get("repository_ledgers", {})

    conformance_profile_path = Path(conformance_binding.get("path", ""))
    conformance_profile_digest = None
    conformance_profile_exists = bool(str(conformance_profile_path)) and conformance_profile_path.is_file()
    if conformance_profile_exists:
        conformance_profile_digest = load_document(conformance_profile_path).digest

    topology_profiles = t.get("conformance", {}).get("profile_refs", []) or []
    state_refs = t.get("state", {}).get("state_semantic_refs", []) or []
    repo_ledgers = r.get("repository_structure", {}).get("compiler_domain_ledgers", {}) or {}
    declared_local_contracts = _declared_local_contract_refs(t)

    identity_dimensions = set((t.get("identity", {}).get("dimensions") or {}).keys())
    required_patterns = set(t.get("architecture", {}).get("required_pattern_refs", []) or [])
    inbound_adapters = t.get("adapters", {}).get("inbound", []) or []
    communication = t.get("communication", {}) or {}
    consumption = t.get("consumption", {}) or {}
    deployment = t.get("deployment", {}) or {}
    admission_requirements = set(t.get("admission", {}).get("requirements", []) or [])

    repo_root = Path(repository_path).resolve().parent
    topology_schema_valid = _product_topology_schema_valid(t, lock, Path(authority_lock_path).resolve().parent)
    topology_binding_valid = _exact_product_binding_valid(t, r, tload.digest)
    required_checks = {
        "source_product_topology_valid": topology_schema_valid and topology_binding_valid,
        "product_topology_schema_valid": topology_schema_valid,
        "product_topology_exact_binding_current": topology_binding_valid,
        "self_host_current_root_revisions_resolved": _current_root_revisions_valid(t, r, w),
        "product_kind_resolved": kind == "dependency",
        "product_archetype_resolved": archetype == "l9.dependency-archetype/semantic-subsystem@1",
        "dependency_identity_dimensions_resolved": identity_dimensions == {"product", "release"},
        "governance_profile_separate_from_identity": "governance" not in identity_dimensions,
        "identity_resolution_contract_resolved": bool(t.get("identity", {}).get("resolution", {}).get("contract_ref")),
        "identity_topology_resolved": bool(identity_dimensions),
        "hard_requirements_resolved": bool(t.get("requirements", {}).get("hard_constraints")),
        "capability_closure_resolved": t.get("capabilities", {}).get("provides") == [
            {"capability_ref": "l9.capability/semantic-compilation", "contract_refs": ["l9.semantic-compiler.contract/compile@1"]}
        ],
        "architecture_obligations_resolved": "l9.pattern/dependency-package@1" in required_patterns
        and "l9.pattern/runnable-node@1" not in required_patterns
        and "l9.pattern/semantic-core-gate-adapter@1" not in required_patterns,
        "required_ports_resolved": all(
            set(port.get("contract_refs", []) or []).issubset(local_contracts)
            for port in (t.get("ports", {}).get("inbound", []) or [])
        ),
        "required_adapters_resolved": not inbound_adapters,
        "product_relationships_resolved": isinstance(t.get("relationships", {}).get("products"), list),
        "provider_bindings_admissible": t.get("providers", {}).get("provider_independence_required") is True,
        "admission_requirements_resolved": "valid Dependency ProductKind" in admission_requirements
        and "valid semantic-subsystem archetype" in admission_requirements,
        "conformance_requirements_resolved": "l9.semantic-compiler.conformance/compiler-core@1" in topology_profiles
        and "l9.conformance/node" not in topology_profiles,
        "authority_boundaries_valid": bool(t.get("boundary", {}).get("does_not_own"))
        and communication.get("constellation_boundary_required") is False,
        "local_contract_catalog_valid": bool(local_contracts) and contract_catalog_complete and declared_local_contracts.issubset(local_contracts),
        "local_composition_boundary_resolved": consumption.get("model") == "local_composition"
        and deployment.get("model") == "consumer_bound_artifact"
        and deployment.get("runtime_boundary") == "consumer_process",
        "repository_structure_realized": _declared_roots_exist(r, repo_root),
        "conformance_profile_coordinate_bound": bool(conformance_binding.get("semantic_ref"))
        and conformance_binding.get("semantic_ref") in topology_profiles,
        "conformance_profile_artifact_current": conformance_profile_exists
        and conformance_profile_digest == conformance_binding.get("digest"),
        "state_boundary_resolved": bool(state_binding.get("ref"))
        and state_binding.get("ref") in state_refs
        and state_binding.get("external_state_required") is False,
        "repository_ledger_paths_resolved": bool(ledger_binding) and ledger_binding == repo_ledgers,
        "unresolved_hard_semantic_gaps_empty": len(unresolved) == 0,
    }
    failed_checks = tuple(sorted(k for k, passed in required_checks.items() if not passed))
    resolved = not failed_checks
    manifest_unresolved = list(unresolved) + [f"resolved_manifest_gate:{name}" for name in failed_checks]

    manifest = {
        "schema": "l9.product-manifest/v1",
        "product": {"id": product_id, "kind": kind, "archetype_ref": archetype},
        "source_topology": {"ref": "product-topology.yaml", "digest": tload.digest},
        "authority": {
            "semantic_owner": t["identity"]["semantic_owner"],
            "authority_revision": authority_revision,
            "authority_lock_schema": lock.get("schema"),
            "global_baseline_revision": lock.get("authority", {}).get("baseline_revision"),
        },
        "identity": t.get("identity", {}),
        "requirements": t.get("requirements", {}),
        "capabilities": t.get("capabilities", {}),
        "architecture": t.get("architecture", {}),
        "ports": t.get("ports", {}),
        "adapters": t.get("adapters", {}),
        "relationships": t.get("relationships", {}),
        "technology": t.get("technology", {}),
        "bindings": t.get("bindings", {}),
        "providers": t.get("providers", {}),
        "state": t.get("state", {}),
        "admission": t.get("admission", {}),
        "lifecycle": t.get("lifecycle", {}),
        "conformance": {
            **t.get("conformance", {}),
            "resolved_profile_binding": {
                "semantic_ref": conformance_binding.get("semantic_ref"),
                "owner_repository": conformance_binding.get("owner_repository"),
                "owner_revision": conformance_binding.get("owner_revision"),
                "profile_id": conformance_binding.get("profile_id"),
                "profile_version": conformance_binding.get("profile_version"),
                "profile_digest": conformance_profile_digest,
            },
        },
        "repository_runtime": {"compiler_domain_ledgers": repo_ledgers},
        "compiler_contracts": {
            "catalog_ref": str(contract_catalog_path),
            "catalog_digest": contract_catalog_digest,
            "declared_refs": sorted(declared_local_contracts),
            "resolved_refs": sorted(declared_local_contracts & local_contracts),
        },
        "compiler": {
            "profile_ref": t.get("build", {}).get("compilation_profile_ref", "l9.compilation/product-build@1"),
            "profile_digest": digest({
                "ref": t.get("build", {}).get("compilation_profile_ref", "l9.compilation/product-build@1"),
                "authority_revision": authority_revision,
            }),
            "compiler_version": SemanticCompiler.version,
        },
        "provenance": {
            "product_topology_digest": tload.digest,
            "repository_spec_digest": rload.digest,
            "workflow_spec_digest": wload.digest,
            "authority_revision": authority_revision,
            "authority_lock_path": str(authority_lock_path),
            "conformance_profile_path": str(conformance_profile_path),
            "contract_catalog_path": str(contract_catalog_path),
            "contract_catalog_digest": contract_catalog_digest,
        },
        "resolved_manifest_gate": required_checks,
        "unresolved": manifest_unresolved,
    }
    manifest["manifest_digest"] = digest(manifest)
    return ProductBuild(
        {"schema": "l9.product-topology-ir/v1", "source_digest": tload.digest, "payload": t},
        {"schema": "l9.repository-ir/v1", "source_digest": rload.digest, "payload": r},
        {"schema": "l9.workflow-ir/v1", "source_digest": wload.digest, "payload": w},
        manifest,
        resolved,
        tuple(manifest_unresolved),
    )


def write_product_build(build: ProductBuild, output_dir="build/product"):
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    files = {
        "product-topology.ir.yaml": build.product_topology_ir,
        "repository-spec.ir.yaml": build.repository_ir,
        "workflow-spec.ir.yaml": build.workflow_ir,
        "product-manifest.yaml": build.product_manifest,
    }
    paths = []
    for name, doc in files.items():
        p = out / name
        atomic_write_if_changed_text(p, yaml.safe_dump(doc, sort_keys=True, allow_unicode=True))
        paths.append(p)
    return tuple(paths)

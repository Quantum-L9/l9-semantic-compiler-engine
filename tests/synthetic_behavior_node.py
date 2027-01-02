"""Builds two synthetic ``node`` products whose Gate actions carry behavior contracts.

``example.slots`` (slot.revise, slot.reconcile) and ``example.orders`` (order.prepare, order.perform,
order.settle) are generic witnesses of ``l9.behavior-contract/v1``. Their contracts are the specimens
of the Foundation candidate, carried byte for byte in ``tests/fixtures/synthetic_behavior_node``; their
port interfaces and in-memory adapters are the fixture's own source. Everything else a node declares is
written here. Nothing names a real product, and nothing here is a test.
"""

from __future__ import annotations

import copy
import hashlib
import json
import os
import shutil
import subprocess
from collections.abc import Callable, Sequence
from functools import cache
from pathlib import Path
from typing import Any

import yaml

from l9_semantic_compiler.passes.behavior_contract import (
    BEHAVIOR_CONTRACT_PENDING_ADMISSION_GATE,
)
from l9_semantic_compiler.passes.structural_requirements import (
    IR_TRANSITION,
    STRUCTURAL_REQUIREMENTS_SCHEMA,
    structural_requirements_digest,
)
from l9_semantic_compiler.product.behavior_candidate import (
    BehaviorCandidate,
    candidate_behavior_authority,
)
from l9_semantic_compiler.product.compiler import (
    ImplementationBuild,
    ProductBuild,
    compile_implementation,
    compile_product,
)

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "tests/fixtures/synthetic_behavior_node"
CANDIDATE = FIXTURE / "candidate/semantics"
SPECIMENS = FIXTURE / "candidate/specimens"
ADMITTED = ROOT / "authority/admitted/.github"
BINDING = "l9.binding/python-gate-node@2"
ADMITTED_BINDING = "l9.binding/python-gate-node@1"
GATE = BEHAVIOR_CONTRACT_PENDING_ADMISSION_GATE
Edit = Callable[[dict[str, Any]], None]

# port_ref -> (interface class, adapter class) in the product's own source.
PRODUCTS: dict[str, dict[str, Any]] = {
    "slots": {
        "id": "example.slots",
        "owner": "example/slot-owner",
        "package": "example_slots",
        "actions": ("slot.revise", "slot.reconcile"),
        "ports": {
            "example.port/slot-store": ("SlotStore", "MemorySlotStore"),
            "example.port/clock": ("Clock", "FixedClock"),
        },
    },
    "orders": {
        "id": "example.orders",
        "owner": "example/order-owner",
        "package": "example_orders",
        "actions": ("order.prepare", "order.perform", "order.settle"),
        "ports": {
            "example.port/order-store": ("OrderStore", "MemoryOrderStore"),
            "example.port/order-authority": ("OrderAuthority", "StaticAuthority"),
            "example.port/caller-verifier": ("CallerVerifier", "SharedProofVerifier"),
            "example.port/fulfiller": ("Fulfiller", "MemoryFulfiller"),
        },
    },
}
_ID = {"type": "string", "min_length": 1, "max_length": 64}
_COUNT = {"type": "integer", "minimum": 0}


def _record(required: dict[str, Any], **optional: Any) -> dict[str, Any]:
    return {
        "type": "object",
        "properties": {**required, **optional},
        "required": list(required),
        "additional_properties": False,
    }


# action -> the structure of its request contract. Every member its behavior reads is stated.
REQUESTS: dict[str, dict[str, Any]] = {
    "slot.revise": _record(
        {
            "operation_id": _ID,
            "slot_id": _ID,
            "expected_revision": _COUNT,
            "content": {"type": "any"},
        },
        claim=_record({"id": _ID, "number": _COUNT}),
        note={"any_of": [{"type": "string", "max_length": 500}, {"type": "null"}]},
    ),
    "slot.reconcile": _record({"operation_id": _ID}),
    "order.prepare": _record(
        {
            "order_id": _ID,
            "account_id": _ID,
            "units": {"type": "integer"},
            "session": _record({"generation": _COUNT}),
        }
    ),
    "order.perform": _record({"order_id": _ID}),
    "order.settle": _record({"order_id": _ID, "event_id": _ID, "proof": _ID}),
}
INBOUND = "example.port/gate-actions"
INBOUND_ADAPTER = "example.adapter/gate"


def sha256(raw: bytes) -> str:
    return "sha256:" + hashlib.sha256(raw).hexdigest()


def contract_file(action: str) -> str:
    return f"contracts/behavior/{action}.yaml"


def structure_file(action: str) -> str:
    return f"contracts/structure/{action}.yaml"


def structure(
    contract_ref: str, root: dict[str, Any], owner: str = "example/owner"
) -> dict[str, Any]:
    """A complete ``l9.structural-requirements-ir/v1`` document of one contract."""
    found = {
        "schema": STRUCTURAL_REQUIREMENTS_SCHEMA,
        "contract": {
            "ref": contract_ref,
            "owner": owner,
            "source": {
                "artifact": "example/contracts",
                "locator": "$",
                "revision": "0" * 40,
                "digest": sha256(contract_ref.encode()),
            },
        },
        "root": copy.deepcopy(root),
        "definitions": {},
        "unresolved": [],
        "provenance": {
            "ir_transition": dict(IR_TRANSITION),
            "operations": ["derivation"],
            "authoring": "candidate_formalization",
        },
    }
    return restated(found)


def restated(found: dict[str, Any]) -> dict[str, Any]:
    """*found* with the digest of what it states now."""
    found.pop("structural_requirements_digest", None)
    found["structural_requirements_digest"] = structural_requirements_digest(found)
    return found


def adapter_ref(port_ref: str) -> str:
    return port_ref.replace(".port/", ".adapter/")


@cache
def _loaded(path: Path) -> Any:
    return yaml.safe_load(path.read_text())


def document(action: str) -> dict[str, Any]:
    """A fresh copy of one specimen."""
    return copy.deepcopy(_loaded(SPECIMENS / f"{action}.yaml"))


def _topology(product: dict[str, Any], documents: dict[str, dict]) -> dict[str, Any]:
    package = product["package"]
    capability = f"{product['id']}.capability/behavior"
    operations = {a: d["operation"] for a, d in documents.items()}
    contracts = sorted(
        {
            ref
            for operation in operations.values()
            for key, ref in operation.items()
            if key.endswith("_contract_ref")
        }
    )
    effects = [a for a, d in documents.items() if d["effects"]]
    return {
        "schema": "l9.product-topology/v1",
        "product": {
            "id": product["id"],
            "kind": "node",
            "archetype_ref": "l9.node-archetype/semantic-capability@1",
            "name": product["id"],
            "versioning_family": "semantic_version",
            "status": "candidate",
        },
        "identity": {
            "semantic_owner": product["owner"],
            "semantic_scope": "synthetic_behavior_witness",
            "canonical_repository": f"example/{package}",
            "dimensions": {
                "product": {
                    "identity_ref": product["id"],
                    "authority_source": "product_semantic_owner",
                    "dynamic": False,
                },
                "release": {
                    "identity_ref": "Unknown",
                    "authority_source": "release_provenance_and_admission",
                    "dynamic": False,
                    "rule": "assigned at release admission",
                },
                "runtime": {
                    "identity_ref": "Unknown",
                    "authority_source": "runtime_identity_contract",
                    "dynamic": True,
                    "rule": "resolved for each running realization",
                },
                "constellation": {
                    "identity_ref": "Unknown",
                    "authority_source": "constellation_admission_authority",
                    "dynamic": True,
                    "rule": "established by Gate runtime admission",
                },
            },
            "bindings": [],
            "resolution": {
                "contract_ref": "l9.contract/identity-resolution@1",
                "assertion_schema_ref": "l9.schema/identity-assertion@1",
                "unknown_policy": "fail_closed",
                "evidence_source_refs": [],
            },
            "identity_contract_refs": [
                "l9.contract/identity-topology@1",
                "l9.contract/identity-resolution@1",
            ],
        },
        "purpose": {
            "statement": "Witness generated behavior behind a Gate-routed node boundary.",
            "primary_responsibility": "Own the behavior its contracts state.",
            "capability_refs": [capability],
            "objectives": ["one contract determines one action"],
            "non_goals": ["transport routing"],
        },
        "boundary": {
            "owns": ["behavior of its actions"],
            "does_not_own": ["transport routing"],
            "authority_boundary_refs": [
                "l9.contract/authority-boundary@1",
                "l9.contract/semantic-ownership@1",
            ],
        },
        "requirements": {
            "invariant_refs": [],
            "contract_refs": [
                "l9.contract/product-topology@1",
                "l9.contract/product-kind@1",
            ],
            "hard_constraints": ["all inter-product traffic is Gate-mediated"],
            "operational_requirements": [],
        },
        "capabilities": {
            "provides": [{"capability_ref": capability, "contract_refs": contracts}],
            "requires": [],
            "forbidden": [],
        },
        "consumption": {
            "model": "remote_invocation",
            "public_entry_modes": ["gate_action"],
            "invocation_contract_refs": [
                o["request_contract_ref"] for o in operations.values()
            ],
            "consumer_requirements": ["invoke only through Gate"],
            "forbidden_consumption_modes": ["direct_peer_routing"],
        },
        "deployment": {
            "model": "independent_runtime",
            "deployment_unit": "gate_node_service",
            "runtime_boundary": "independent_node_process",
            "scaling_boundary": "node_owned",
            "failure_boundary": "node_owned",
            "upgrade_boundary": "product_release",
            "artifact_forms": ["python_package"],
            "deployment_constraints": [],
        },
        "architecture": {
            "required_pattern_refs": [
                "l9.pattern/runnable-node@1",
                "l9.pattern/semantic-core-gate-adapter@1",
                "l9.pattern/authority-candidate-admission@1",
            ],
            "structural_constraints": [],
        },
        "contracts": {
            "public": contracts,
            "consumed": ["l9.contract/product-topology@1"],
            "behavior": [
                {"ref": d["contract"]["ref"], "digest": "sha256:" + "0" * 64}
                for d in documents.values()
            ],
        },
        "interfaces": {
            "actions": [
                {
                    "id": action,
                    "capability_ref": capability,
                    "contract_ref": operation["request_contract_ref"],
                    "result_contract_ref": operation["result_contract_ref"],
                    "effect_class": "state_mutation"
                    if action in effects
                    else "read_observation",
                    "behavior_contract_ref": documents[action]["contract"]["ref"],
                }
                for action, operation in operations.items()
            ],
            "forbidden_actions": [f"{product['actions'][0].split('.')[0]}.erase"],
        },
        "ports": {
            "inbound": [
                {
                    "port_ref": INBOUND,
                    "name": "Gate action surface",
                    "capability_ref": capability,
                    "contract_refs": [
                        o["request_contract_ref"] for o in operations.values()
                    ],
                }
            ],
            "outbound": [
                {
                    "port_ref": ref,
                    "name": interface,
                    "role": "behavior_port",
                    "contract_refs": [f"{ref}@1"],
                    "implementation_ref": f"src/{package}/ports.py::{interface}",
                }
                for ref, (interface, _) in product["ports"].items()
            ],
        },
        "adapters": {
            "inbound": [
                {
                    "adapter_ref": INBOUND_ADAPTER,
                    "name": "Gate SDK binding",
                    "realizes_port": INBOUND,
                }
            ],
            "outbound": [],
            "provider": [],
            "integration": [
                {
                    "adapter_ref": adapter_ref(ref),
                    "name": adapter,
                    "realizes_port": ref,
                    "implementation_ref": f"src/{package}/adapters.py::{adapter}",
                }
                for ref, (_, adapter) in product["ports"].items()
            ],
            "forbidden": [],
        },
        "relationships": {"products": [], "relationship_constraints": []},
        "providers": {
            "allowed": [],
            "prohibited": ["provider_becomes_semantic_owner"],
            "provider_independence_required": True,
        },
        "technology": {
            "hard_constraints": ["Python >=3.12"],
            "runtime_requirements": ["constellation-node-sdk"],
        },
        "state": {
            "owns_authoritative_state": False,
            "state_semantic_refs": [],
            "persistence_ports": [],
            "consistency_requirement_refs": [],
            "retention_contract_refs": [],
            "cache_authority": "none",
        },
        "runtime": {
            "participation_model": "gate_routed_constellation_node",
            "process_model": "independent_node_process",
            "health_contract_refs": [],
            "readiness_contract_refs": [],
        },
        "communication": {
            "constellation_boundary_required": True,
            "transport_contract_refs": [],
            "forbidden_paths": ["direct_peer_routing"],
        },
        "effects": {
            "effect_classes": ["state_mutation", "read_observation"],
            "consequential_operations": effects,
        },
        "receipts": {"emits": []},
        "failure": {
            "fail_closed_conditions": ["ambiguous commit"],
            "unknown_outcome_rules": ["an unknown outcome never becomes a success"],
        },
        "admission": {
            "subject": "exact_product_topology",
            "authority_ref": "l9.authority/product-admission",
            "requirements": ["valid ProductTopology"],
            "decision_ref": None,
        },
        "lifecycle": {
            "family_ref": "product_topology",
            "applicable_state_refs": ["candidate", "admitted"],
        },
        "conformance": {
            "profile_refs": [],
            "required_classes": ["core", "capability", "runtime"],
            "final_conformance_required": False,
        },
        "distribution": {"artifact_forms": ["python_package"]},
        "provenance": {
            "authority_ref": product["owner"],
            "source_repository": f"example/{package}",
            "source_revision": "0" * 40,
            "current_revision": f"{product['id']}.root/product-topology@0.1.0",
        },
        "unknowns": {
            "material": [],
            "non_material": [],
            "policy": {
                "material_unknowns_block_admission": True,
                "unknowns_must_not_be_inferred": True,
            },
        },
    }


def _repository(product: dict[str, Any], documents: dict[str, dict]) -> dict[str, Any]:
    package = product["package"]
    repository = f"example/{package}"
    return {
        "schema": "l9.repository-semantics/v1",
        "repository": {
            "id": repository,
            "name": package,
            "canonical_repository": repository,
            "status": "candidate",
        },
        "identity": {
            "repo": repository,
            "class": "product-source-repository",
            "semantic_owner": product["owner"],
        },
        "product_binding": {
            "product_ref": product["id"],
            "topology": {
                "schema_ref": "l9.product-topology/v1",
                "source_path": "product-topology.yaml",
                "revision_ref": f"{product['id']}.root/product-topology@0.1.0",
                "digest": "sha256:" + "0" * 64,
            },
            "exact_binding_required": True,
            "stale_topology_binding_policy": "fail_closed",
            "inherit": ["product_identity", "product_kind", "capabilities"],
            "rules": ["product_topology_remains_authoritative_for_product_meaning"],
        },
        "mission": {
            "summary": "Source of a synthetic behavior witness.",
            "repository_responsibility": "Hold the product's source and contracts.",
        },
        "ownership": {
            "owns": ["source", "contracts"],
            "does_not_own": ["global_l9_semantics"],
        },
        "authority_order": [
            "global_admitted_l9_semantics",
            "exact_bound_product_topology",
        ],
        "authority_rules": {
            "scoped_authority_required": True,
            "product_semantics_resolve_from": "product_binding.topology",
            "repository_semantics_resolve_from": "this_repository_spec",
            "conflicts": {"unresolved_cross_scope_conflict": "fail_closed"},
        },
        "source_surfaces": {
            "authoritative": {
                "product": [
                    {
                        "path": "product-topology.yaml",
                        "semantic_role": "product_contract",
                        "authority_source": "product_semantic_owner",
                    }
                ],
                "domain": [
                    {
                        "path": "workflow-spec.yaml",
                        "semantic_role": "invocation_workflow_contract",
                    },
                    {"path": "contracts/schemas/", "semantic_role": "contract_schemas"},
                    *(
                        {
                            "path": contract_file(action),
                            "semantic_role": "behavior_contract",
                            "coordinate": d["contract"]["ref"],
                        }
                        for action, d in documents.items()
                    ),
                    *(
                        {
                            "path": structure_file(action),
                            "semantic_role": "contract_structure",
                        }
                        for action in documents
                    ),
                ],
                "repository": [
                    {
                        "path": "repository-spec.yaml",
                        "semantic_role": "repository_contract",
                        "authority_source": "repository_owner",
                    }
                ],
            },
            "rules": ["implementation_must_not_become_semantic_authority"],
        },
        "repository_structure": {
            "semantic_roots": ["contracts/"],
            "implementation_roots": ["src/"],
        },
        "capabilities": {
            "source": "product_topology",
            "independently_declared_here": False,
            "expected_product_capability_refs": [
                f"{product['id']}.capability/behavior"
            ],
        },
        "commands": {"validate": "python -m pytest"},
        "projection_compilation": {"status": "not_declared_in_this_slice"},
        "packaging": {
            "status": "declared",
            "distribution_name": package.replace("_", "-"),
            "import_package": package,
            "version": "0.1.0",
            "requires_python": ">=3.12",
            "build_system": {
                "backend": "setuptools.build_meta",
                "requires": ["setuptools>=75.0.0", "wheel"],
                "package_dir": {"": "src"},
            },
            "runtime_dependencies": [
                "constellation-node-sdk==1.3.4",
                "fastapi>=0.115.0",
            ],
            "optional_dependencies": {},
            "node_distribution": {
                "name": f"{package.replace('_', '-')}-node",
                "status": "owner_confirmed",
                "version_source": {
                    "ref": "packaging.version",
                    "status": "owner_proposed",
                },
                "extras": [],
            },
        },
        "node_runtime": {
            "schema": "l9.node-runtime/v1",
            "inbound": {},
            "objects": [
                {
                    "id": adapter.lower(),
                    "adapter_ref": adapter_ref(ref),
                    "call": f"src/{package}/adapters.py::{adapter}",
                }
                for ref, (_, adapter) in product["ports"].items()
            ],
        },
        "provenance": {
            "semantic_owner": product["owner"],
            "repository": repository,
            "current_revision": f"{product['id']}.root/repository-spec@0.1.0",
        },
        "unknowns": {
            "material": [],
            "non_material": [],
            "policy": {
                "material_unknowns_block_admission": True,
                "unknowns_must_not_be_inferred": True,
            },
        },
    }


def _workflow(product: dict[str, Any]) -> dict[str, Any]:
    source = _loaded(ROOT / "tests/specimens/l9-state/workflow-spec.yaml")
    text = json.dumps(source).replace("l9.state", product["id"])
    workflow = json.loads(
        text.replace("Quantum-L9/l9-state", f"example/{product['package']}")
    )
    workflow["workflow"]["semantic_owner"] = product["owner"]
    return workflow


def write_product(
    root: Path,
    name: str,
    *,
    topology: Edit | None = None,
    repository: Edit | None = None,
    contracts: dict[str, Edit] | None = None,
    structures: dict[str, Edit] | None = None,
    authority: bool = True,
) -> dict[str, Path]:
    """Write one product under *root*; the edits apply before any digest is taken.

    Without *authority* the product has no lock and no vendored catalogs, so only its own files can be
    resolved. *structures* edits the structure of an action's request contract.
    """
    product = PRODUCTS[name]
    documents = {action: document(action) for action in product["actions"]}
    shutil.copytree(FIXTURE / name / "src", root / "src")
    raw: dict[str, bytes] = {}
    for action, content in documents.items():
        source = (SPECIMENS / f"{action}.yaml").read_bytes()
        if contracts and action in contracts:
            contracts[action](content)
            source = yaml.safe_dump(content, sort_keys=False).encode()
        raw[content["contract"]["ref"]] = source
        path = root / contract_file(action)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw[content["contract"]["ref"]])
        stated = structure(
            content["operation"]["request_contract_ref"], REQUESTS[action]
        )
        if structures and action in structures:
            structures[action](stated)
        path = root / structure_file(action)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(yaml.safe_dump(stated, sort_keys=False))
    t = _topology(product, documents)
    for entry in t["contracts"]["behavior"]:
        entry["digest"] = sha256(raw[entry["ref"]])
    identities = {
        *t["contracts"]["public"],
        *(ref for p in t["ports"]["outbound"] for ref in p["contract_refs"]),
    }
    schemas = root / "contracts/schemas"
    schemas.mkdir(parents=True)
    for identity in sorted(identities):
        stem = identity.split("/")[1].replace("@", "-")
        schema = {
            "$schema": "https://json-schema.org/draft/2020-12/schema",
            "$id": identity,
            "type": "object",
        }
        (schemas / f"{stem}.schema.json").write_text(json.dumps(schema, indent=1))
    if topology is not None:
        topology(t)
    topology_raw = yaml.safe_dump(t, sort_keys=False).encode()
    (root / "product-topology.yaml").write_bytes(topology_raw)
    r = _repository(product, documents)
    r["product_binding"]["topology"]["digest"] = sha256(topology_raw)
    if repository is not None:
        repository(r)
    (root / "repository-spec.yaml").write_text(yaml.safe_dump(r, sort_keys=False))
    if authority:
        _write_authority(root, product)
    return {
        "topology_path": root / "product-topology.yaml",
        "repository_path": root / "repository-spec.yaml",
        "workflow_path": root / "workflow-spec.yaml",
        "authority_lock_path": root / "semantics.lock.yaml",
        "contract_catalog_path": root / "contracts/compiler-core.yaml",
    }


def _write_authority(root: Path, product: dict[str, Any]) -> None:
    """The WorkflowSpec, the vendored admitted catalogs and a lock that pins only them."""
    shutil.copytree(ADMITTED, root / "authority/admitted/.github")
    (root / "workflow-spec.yaml").write_text(
        yaml.safe_dump(_workflow(product), sort_keys=False)
    )
    lock = _loaded(ROOT / "semantics.lock.yaml")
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


def rewrite_topology(args: dict[str, Path], edit: Edit) -> None:
    """Edit a written topology and keep its exact RepositorySpec binding current."""
    topology = yaml.safe_load(args["topology_path"].read_text())
    edit(topology)
    raw = yaml.safe_dump(topology, sort_keys=False).encode()
    args["topology_path"].write_bytes(raw)
    repository = yaml.safe_load(args["repository_path"].read_text())
    repository["product_binding"]["topology"]["digest"] = sha256(raw)
    args["repository_path"].write_text(yaml.safe_dump(repository, sort_keys=False))


_GIT_ENV = {
    "GIT_AUTHOR_NAME": "candidate",
    "GIT_AUTHOR_EMAIL": "candidate@invalid",
    "GIT_COMMITTER_NAME": "candidate",
    "GIT_COMMITTER_EMAIL": "candidate@invalid",
    "GIT_AUTHOR_DATE": "2026-01-01T00:00:00Z",
    "GIT_COMMITTER_DATE": "2026-01-01T00:00:00Z",
    "GIT_CONFIG_GLOBAL": "/dev/null",
    "GIT_CONFIG_NOSYSTEM": "1",
}
UNCHANGED = ("implementation_ir.schema.yaml", "technology_capabilities.yaml")


def candidate_store(
    root: Path,
    edits: dict[str, Callable[[bytes], bytes]] | None = None,
    also: Sequence[str] = (),
    without: Sequence[str] = (),
) -> tuple[Path, str]:
    """A git object store whose one commit holds the candidate's exact catalog bytes.

    *also* names further admitted catalogs the commit holds unchanged, *without* carried files it lacks.
    """
    semantics = root / "semantics"
    shutil.copytree(CANDIDATE, semantics)
    for name in (*UNCHANGED, *also):
        shutil.copy(ADMITTED / name, semantics / name)
    for name in without:
        (semantics / name).unlink()
    for name, edit in (edits or {}).items():
        path = semantics / name
        path.write_bytes(edit(path.read_bytes()))

    def git(*argv: str) -> str:
        return subprocess.run(
            ["git", "-c", "commit.gpgsign=false", *argv],
            cwd=root,
            env={**os.environ, **_GIT_ENV},
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()

    git("init", "-q")
    git("add", "semantics")
    git("commit", "-q", "-m", "candidate")
    return root / ".git", git("rev-parse", "HEAD")


_candidates: dict[tuple[str, ...], BehaviorCandidate] = {}


def candidate(args: dict[str, Path], store: tuple[Path, str]) -> BehaviorCandidate:
    """The candidate authority: read once for one content of everything it is read from.

    Nearly every test asks for the same one, and reading it took more than a third of the time of
    ``tests/test_generated_behavior_node.py``. The key is the bytes of the lock and of the vendored
    catalogs, and the commit of the store. So a test that changes one of them has it read, and a
    refusal is never kept. Every caller gets a copy of its own.
    """
    lock = args["authority_lock_path"]
    held = hashlib.sha256()
    for path in [lock, *sorted(lock.parent.glob("authority/**/*"))]:
        if path.is_file():
            content = path.read_bytes()
            held.update(f"{path.relative_to(lock.parent)}\0{len(content)}\0".encode())
            held.update(content)
    key = (held.hexdigest(), str(store[0]), store[1])
    if key not in _candidates:
        _candidates[key] = candidate_behavior_authority(
            lock, gate=GATE, authority_root=store[0], candidate_revision=store[1]
        )
    return copy.deepcopy(_candidates[key])


def stages(
    args: dict[str, Path], behavior: BehaviorCandidate | None, binding: str = BINDING
) -> tuple[ProductBuild, ImplementationBuild]:
    product = compile_product(**args)
    return product, compile_implementation(
        product,
        authority_lock_path=args["authority_lock_path"],
        repository_path=args["repository_path"],
        target_binding=binding,
        candidate=behavior,
    )

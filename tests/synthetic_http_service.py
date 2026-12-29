"""Builds a synthetic ``service`` with one routed operation (docs/adr/0030).

Its one behavior contract is the base document of the Foundation's own authentication-boundary suite: it asks
an access port who the caller is, and then a pricing port for a price. Nothing here names a real product, and
nothing here is a test.

:func:`write_provider` writes the ``dependency`` that can answer the pricing port instead of product code: its
behavior contract is the one the Foundation's composition suite calls (docs/adr/0031).
"""

from __future__ import annotations

import copy
import hashlib
import shutil
from collections.abc import Callable
from pathlib import Path
from typing import Any

import yaml
from test_product import _CANONICAL_AUTHORITY_REVISION

from l9_semantic_compiler.cli import main
from l9_semantic_compiler.engine.loader import load_document

ROOT = Path(__file__).resolve().parents[1]
SUITE = Path(__file__).parent / "fixtures/http-service/authentication-boundary.yaml"
BINDING = "l9.binding/python-http-service@1"
ORDER = "example.contract/order@1"
ACCESS = "example.contract/access@1"
PRICING = "example.contract/pricing@1"
ACCESS_PORT, PRICING_PORT = "example.port/access", "example.port/pricing"
CAPABILITY = "example.capability/ordering"
PRODUCT = "example.order-service"
RUNTIME = "example.order-service.runtime"
PACKAGE = "example_order"
ADAPTERS = f"src/{PACKAGE}/adapters.py"
Edit = Callable[[dict[str, Any]], None]

SOURCE = '''\
"""The product's own adapters. Synthetic."""

from typing import Any

EVENTS: list[str] = []


class Access:
    def __init__(self, secret: str) -> None:
        self.secret = secret

    async def who(self, *, session: str) -> Any:
        return "known", {"active": session == self.secret}


class Pricing:
    async def price_of(self, *, region: str, units: int) -> Any:
        if units == 13:
            raise RuntimeError("private detail")
        return "judged", {"accepted": units > 0, "minor": units * 100, "reason": "none"}


class Pool:
    async def startup(self) -> None:
        EVENTS.append("up")

    async def shutdown(self) -> None:
        EVENTS.append("down")
'''


def behavior() -> dict[str, Any]:
    return copy.deepcopy(yaml.safe_load(SUITE.read_text())["base"]["documents"][0])


def topology(behavior_ref: str, behavior_digest: str) -> dict[str, Any]:
    def port(ref: str, contract: str, name: str) -> dict[str, Any]:
        return {
            "port_ref": ref,
            "contract_refs": [contract],
            "implementation_ref": f"{ADAPTERS}::{name}",
        }

    return {
        "schema": "l9.product-topology/v1",
        "product": {
            "id": PRODUCT,
            "kind": "service",
            "archetype_ref": "l9.service-archetype/standalone-service@1",
            "name": "example-order-service",
            "status": "candidate",
        },
        "identity": {
            "semantic_owner": "example/owner",
            "semantic_scope": "ordering",
            "dimensions": {
                name: {"identity_ref": ref, "authority_source": "example/owner"}
                for name, ref in (
                    ("product", PRODUCT),
                    ("release", f"{PRODUCT}.release"),
                    ("runtime", RUNTIME),
                )
            },
            "resolution": {
                "contract_ref": "l9.contract/identity-resolution@1",
                "unknown_policy": "fail_closed",
            },
            "identity_contract_refs": ["l9.contract/identity-topology@1"],
        },
        "purpose": {"statement": "Synthetic.", "capability_refs": [CAPABILITY]},
        "boundary": {
            "owns": ["ordering"],
            "does_not_own": ["pricing"],
            "authority_boundary_refs": ["l9.contract/authority-boundary@1"],
        },
        "requirements": {
            "invariant_refs": ["L9-UNKNOWN-001"],
            "contract_refs": ["l9.contract/product-topology@1"],
            "hard_constraints": ["Synthetic."],
        },
        "capabilities": {
            "provides": [{"capability_ref": CAPABILITY, "contract_refs": [ORDER]}],
            "requires": [],
        },
        "architecture": {"required_pattern_refs": []},
        "consumption": {
            "model": "direct_service_invocation",
            "public_entry_modes": ["authenticated_https"],
            "invocation_contract_refs": [ORDER],
        },
        "deployment": {
            "model": "independent_runtime",
            "deployment_unit": "one_container",
            "failure_boundary": "one_process",
        },
        "contracts": {
            "public": [ORDER, ACCESS, PRICING],
            "consumed": ["l9.contract/authority-boundary@1"],
            "behavior": [{"ref": behavior_ref, "digest": behavior_digest}],
        },
        "interfaces": {
            "actions": [],
            "public_programmatic_surfaces": [
                {
                    "id": "order",
                    "capability_ref": CAPABILITY,
                    "contract_ref": ORDER,
                    "behavior_contract_ref": behavior_ref,
                }
            ],
        },
        "ports": {
            "inbound": [
                {
                    "port_ref": "example.port/operations",
                    "capability_ref": CAPABILITY,
                    "contract_refs": [ORDER],
                }
            ],
            "outbound": [
                port(ACCESS_PORT, ACCESS, "Access"),
                port(PRICING_PORT, PRICING, "Pricing"),
            ],
        },
        "adapters": {
            "inbound": [],
            "outbound": [
                {
                    "adapter_ref": f"example.adapter/{name.lower()}",
                    "realizes_port": ref,
                    "contract_refs": [contract],
                    "implementation_ref": f"{ADAPTERS}::{name}",
                }
                for name, ref, contract in (
                    ("Access", ACCESS_PORT, ACCESS),
                    ("Pricing", PRICING_PORT, PRICING),
                )
            ],
        },
        "relationships": {"products": []},
        "providers": {"allowed": [], "provider_independence_required": True},
        "communication": {"constellation_boundary_required": False},
        "state": {"owns_authoritative_state": False},
        "runtime": {"health_contract_refs": [ORDER]},
        "security": {"authentication_contract_refs": [ACCESS]},
        "effects": {"effect_classes": ["read"], "consequential_operations": ["order"]},
        "admission": {
            "subject": "exact_product_topology",
            "authority_ref": "l9.authority/product-admission",
            "requirements": ["valid_ProductTopology"],
        },
        "lifecycle": {
            "family_ref": "product_topology",
            "applicable_state_refs": ["candidate"],
        },
        "conformance": {
            "profile_refs": [],
            "required_classes": ["core", "runtime"],
            "final_conformance_required": True,
        },
        "provenance": {
            "authority_ref": "example/owner",
            "source_revision": f"{PRODUCT}/source@1",
            "current_revision": f"{PRODUCT}/product-topology@1",
        },
        "unknowns": {"material": [], "non_material": []},
        "technology": {"language_constraints": ["python"]},
        "build": {"target_binding_refs": [BINDING]},
    }


def repository(behavior_ref: str, contracts: dict[str, str]) -> dict[str, Any]:
    return {
        "schema": "l9.repository-semantics/v1",
        "repository": {"id": "example/order-service", "status": "candidate"},
        "product_binding": {
            "product_ref": PRODUCT,
            "topology": {
                "schema_ref": "l9.product-topology/v1",
                "source_path": "product-topology.yaml",
                "revision_ref": f"{PRODUCT}/product-topology@1",
                "digest": None,
            },
            "exact_binding_required": True,
            "stale_topology_binding_policy": "fail_closed",
        },
        "ownership": {
            "owns": ["service_repository_semantics"],
            "does_not_own": ["product_semantics"],
        },
        "authority_order": [
            "global_admitted_l9_semantics",
            "exact_bound_product_topology",
            "repository_spec",
        ],
        "source_surfaces": {
            "authoritative": {
                "product": [
                    {
                        "path": "product-topology.yaml",
                        "semantic_role": "product_contract",
                    }
                ],
                "domain": [
                    {
                        "path": "workflow-spec.yaml",
                        "semantic_role": "governed_workflow",
                    },
                    {
                        "path": "behavior/order.yaml",
                        "semantic_role": "behavior_contract",
                        "coordinate": behavior_ref,
                    },
                    *(
                        {
                            "path": path,
                            "semantic_role": "operation_contract",
                            "coordinate": ref,
                        }
                        for ref, path in contracts.items()
                    ),
                ],
            }
        },
        "repository_structure": {
            "semantic_roots": ["contracts/", "behavior/"],
            "implementation_roots": ["src/"],
        },
        "packaging": {
            "distribution_name": "example-order-service",
            "import_package": PACKAGE,
            "version": "0.3.0",
            "requires_python": ">=3.11",
            "runtime_dependencies": ["uvicorn>=0.30"],
            "build_system": {
                "backend": "setuptools.build_meta",
                "requires": ["setuptools>=75"],
                "package_dir": {"": "src"},
                "packages": [PACKAGE],
            },
        },
        "node_runtime": {
            "schema": "l9.node-runtime/v1",
            "objects": [
                {
                    "id": "access",
                    "call": f"{ADAPTERS}::Access",
                    "adapter_ref": "example.adapter/access",
                    "args": [{"env": "EXAMPLE_SESSION", "secret": True}],
                },
                {
                    "id": "pricing",
                    "call": f"{ADAPTERS}::Pricing",
                    "adapter_ref": "example.adapter/pricing",
                },
                {"id": "pool", "call": f"{ADAPTERS}::Pool"},
            ],
            "inbound": {},
            "lifecycle": {"ref": "pool"},
        },
        "projection_compilation": {"status": "declared"},
        "provenance": {"current_revision": f"{PRODUCT}/repository-spec@1"},
        "unknowns": {"material": [], "non_material": []},
    }


def _dump(path: Path, document: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(document, sort_keys=False), "utf-8")


def write_service(
    root: Path,
    authority: Path,
    *,
    document: dict[str, Any] | None = None,
    edit_behavior: Edit | None = None,
    edit_topology: Edit | None = None,
    edit_repository: Edit | None = None,
    source: str = SOURCE,
) -> Path:
    """Write and lock the service at *root*; every edit runs before any digest is taken."""
    document = document or behavior()
    if edit_behavior is not None:
        edit_behavior(document)
    _dump(root / "behavior/order.yaml", document)
    ref = document["contract"]["ref"]
    raw = (root / "behavior/order.yaml").read_bytes()
    contracts = {
        contract: f"contracts/{contract.split('/')[1].split('@')[0]}.yaml"
        for contract in (ORDER, ACCESS, PRICING)
    }
    for contract, path in contracts.items():
        _dump(root / path, {"id": contract, "statement": "Synthetic."})
    (root / f"src/{PACKAGE}").mkdir(parents=True)
    (root / ADAPTERS).write_text(source)
    declared = topology(ref, "sha256:" + hashlib.sha256(raw).hexdigest())
    if edit_topology is not None:
        edit_topology(declared)
    _dump(root / "product-topology.yaml", declared)
    spec = repository(ref, contracts)
    spec["product_binding"]["topology"]["digest"] = load_document(
        root / "product-topology.yaml"
    ).digest
    if edit_repository is not None:
        edit_repository(spec)
    _dump(root / "repository-spec.yaml", spec)
    # The compiler's own governed workflow, as the synthetic dependencies use it.
    shutil.copy(ROOT / "workflow-spec.yaml", root / "workflow-spec.yaml")
    arguments = ["product-lock"]
    for name in ("topology", "repository-spec", "workflow-spec"):
        file = "product-topology" if name == "topology" else name
        arguments += [f"--{name}", str(root / f"{file}.yaml")]
    arguments += ["--authority-root", str(authority), "--authority-revision"]
    arguments += [_CANONICAL_AUTHORITY_REVISION, "--output"]
    assert main([*arguments, str(root / "semantics.lock.yaml")]) == 0
    return root


# ── the consumed product ─────────────────────────────────────────────────────

COMPOSITION_SUITE = SUITE.with_name("adapter-composition.yaml")
PROVIDER = "example/pricing"
PROVIDED = "example.capability/pricing"
QUOTE = "example.contract/quote@1"
PIN = "example-pricing==1.2.0"


def _composition_base() -> dict[str, Any]:
    return copy.deepcopy(yaml.safe_load(COMPOSITION_SUITE.read_text())["base"])


def composition() -> dict[str, Any]:
    return _composition_base()["adapter"]["composition"]


def _provides(t: dict[str, Any]) -> None:
    surface = t["interfaces"]["public_programmatic_surfaces"][0]
    surface.update(id="quote", capability_ref=PROVIDED, contract_ref=QUOTE)
    t["product"].update(
        id=PROVIDER,
        kind="dependency",
        archetype_ref="l9.dependency-archetype/semantic-subsystem@1",
    )
    dimensions = t["identity"]["dimensions"]
    del dimensions["runtime"]
    dimensions["product"]["identity_ref"] = PROVIDER
    dimensions["release"]["identity_ref"] = f"{PROVIDER}.release"
    t["purpose"]["capability_refs"] = [PROVIDED]
    t["capabilities"]["provides"] = [
        {"capability_ref": PROVIDED, "contract_refs": [QUOTE]}
    ]
    t["architecture"]["required_pattern_refs"] = [
        "l9.pattern/dependency-package@1",
        "l9.pattern/reference-model-conformance@1",
    ]
    t["consumption"] = {
        "model": "local_composition",
        "public_entry_modes": ["python_api"],
        "invocation_contract_refs": [QUOTE],
    }
    t["deployment"] = {
        "model": "consumer_bound_artifact",
        "deployment_unit": "python_package",
        "failure_boundary": "consumer_owned",
    }
    t["contracts"]["public"] = [QUOTE]
    t["ports"] = {
        "inbound": [
            {
                "port_ref": "example.port/quotes",
                "capability_ref": PROVIDED,
                "contract_refs": [QUOTE],
            }
        ],
        "outbound": [],
    }
    t["adapters"]["outbound"] = []
    t["effects"]["consequential_operations"] = []
    del t["security"], t["runtime"]
    t["build"]["target_binding_refs"] = ["l9.binding/python-dependency-package@2"]


def _provider_repository(r: dict[str, Any]) -> None:
    r["product_binding"]["product_ref"] = PROVIDER
    r["repository"]["id"] = "example/pricing"
    domain = r["source_surfaces"]["authoritative"]["domain"]
    domain[2].update(coordinate=QUOTE)
    r["packaging"].update(
        distribution_name="example-pricing",
        import_package="example_pricing",
        version="1.2.0",
        runtime_dependencies=[],
    )
    r["packaging"]["build_system"]["packages"] = ["example_pricing"]
    del r["node_runtime"]


def write_provider(root: Path, authority: Path) -> Path:
    (package,) = _composition_base()["packages"]
    (document,) = package["documents"].values()
    return write_service(
        root,
        authority,
        document=document,
        edit_topology=_provides,
        edit_repository=_provider_repository,
    )


def composes(t: dict[str, Any]) -> None:
    """The service with a composition in place of its own pricing adapter."""
    t["capabilities"]["requires"] = [
        {"capability_ref": PROVIDED, "contract_refs": [QUOTE]}
    ]
    t["relationships"]["products"] = [{"product_ref": PROVIDER, "relation": "compose"}]
    adapter = t["adapters"]["outbound"][1]
    del adapter["implementation_ref"]
    adapter["composition"] = composition()
    del t["ports"]["outbound"][1]["implementation_ref"]


def pins(r: dict[str, Any]) -> None:
    r["packaging"]["runtime_dependencies"] += [PIN]
    del r["node_runtime"]["objects"][1]

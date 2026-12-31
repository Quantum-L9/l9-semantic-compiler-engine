"""Synthetic dependencies in layers: each decides with what the layer below it decided (docs/adr/0023, 0025).

A layer is one ``dependency`` product. Its only surface is generated from a behavior contract that this module
writes: refuse more units than the layer takes, ask every upstream layer through a port, and answer the sum of
what they said plus the layer's own amount. So an answer names every layer that took part in it, and a stand-in
for one of them changes the number.

A generated surface gets its ports from whoever calls it. Therefore a layer that uses another one also has to
supply the ports of that one, and needs its packages: ``adapters.py`` of a layer holds one class for every
layer below it, and each class calls only what the package of that layer exports. Nothing here names a real
product, and nothing here is a test.
"""

from __future__ import annotations

import hashlib
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import synthetic_dependency_product as sdp
import synthetic_http_service as shs
import yaml

from l9_semantic_compiler.cli import main

BINDING = "l9.binding/python-dependency-package@2"
VERSION = "0.1.0"
Edit = Callable[[dict[str, Any]], None]
_REQUIRED = {"optional": False, "nullable": False}


@dataclass(frozen=True)
class Layer:
    """*own* is what the layer adds, *limit* the most units it takes, *upstream* the layers it asks."""

    name: str
    own: int
    limit: int
    upstream: tuple[Layer, ...] = ()
    version: str = VERSION
    # What else it consumes: nothing it calls, but something a package it consumes was compiled against.
    carried: tuple[Layer, ...] = field(default=(), compare=False)
    # The layer whose capability and contract it offers in place of its own, and the import name it ships under.
    offers: str = ""
    module: str = ""

    @property
    def product(self) -> str:
        return f"example/{self.name}"

    @property
    def package(self) -> str:
        return self.module or f"layer_{self.name}"

    @property
    def capability(self) -> str:
        return f"example.capability/{self.offers or self.name}"

    @property
    def contract(self) -> str:
        return f"example.contract/{self.offers or self.name}@1"

    @property
    def port(self) -> str:
        return f"example.port/{self.name}"

    @property
    def consumed(self) -> tuple[Layer, ...]:
        return (*self.upstream, *self.carried)

    @property
    def below(self) -> tuple[Layer, ...]:
        """Every layer under this one, each once, the lowest first."""
        found: dict[str, Layer] = {}
        for layer in self.upstream:
            found.update({b.name: b for b in layer.below})
            found[layer.name] = layer
        return tuple(found.values())


# ── what one layer declares ──────────────────────────────────────────────────


def behavior(layer: Layer) -> dict[str, Any]:
    def problem(name: str, kind: str, code: str) -> dict[str, Any]:
        said = {"record": {"by": {"const": layer.name}, "code": {"const": code}}}
        return {
            "id": name,
            "class": kind,
            "contract": "result",
            "reason_code": code,
            "result": said,
        }

    amount = {"name": "amount", "sort": "int", **_REQUIRED}
    said = [{"var": f"{u.name}.amount"} for u in layer.upstream] or [
        {"var": "input.units"}
    ]
    outcomes = [
        {
            "id": "answered",
            "class": "success",
            "contract": "result",
            "result": {
                "record": {
                    "by": {"const": layer.name},
                    "amount": {"op": "add", "args": [*said, {"const": layer.own}]},
                }
            },
        },
        problem("too_many", "refusal", f"{layer.name.upper()}_TAKES_LESS"),
        problem("malformed", "refusal", "MALFORMED"),
    ]
    if layer.upstream:
        outcomes += [
            problem("declined", "refusal", "UPSTREAM_DECLINED"),
            problem("no_answer", "unavailable", "UPSTREAM_SILENT"),
        ]
    return {
        "schema": "l9.behavior-contract/v1",
        "contract": {
            "ref": f"example.behavior/{layer.name}@1",
            "owner": "example/owner",
            "status": "authoritative",
            "statement": "Synthetic.",
            "source": {
                "artifact": "example/layers.md",
                "locator": layer.name,
                "revision": "example-revision-1",
            },
        },
        "operation": {
            "kind": "public_programmatic_surface",
            "ref": layer.name,
            "request_contract_ref": layer.contract,
            "result_contract_ref": layer.contract,
        },
        "enums": [],
        "inputs": [
            {
                "name": "units",
                "from": "request",
                "path": ["units"],
                "sort": "int",
                **_REQUIRED,
            }
        ],
        "ports": [
            {
                "port_ref": u.port,
                "operations": [
                    {
                        "operation": "answer",
                        "class": "read",
                        "parameters": [
                            {
                                "name": "units",
                                "role": "value",
                                "sort": "int",
                                **_REQUIRED,
                            }
                        ],
                        "outcomes": [
                            {
                                "outcome": "answered",
                                "class": "returned",
                                "fields": [amount],
                            },
                            {"outcome": "declined", "class": "returned", "fields": []},
                            {
                                "outcome": "no_answer",
                                "class": "unavailable",
                                "fields": [],
                            },
                        ],
                    }
                ],
            }
            for u in layer.upstream
        ],
        "invalid_input": "malformed",
        "steps": [
            {
                "guard": {
                    "require": {
                        "op": "le",
                        "args": [{"var": "input.units"}, {"const": layer.limit}],
                    },
                    "otherwise": {"outcome": "too_many"},
                }
            },
            *(
                {
                    "read": {
                        "name": u.name,
                        "port_ref": u.port,
                        "operation": "answer",
                        "arguments": {"units": {"var": "input.units"}},
                        "outcome_map": {
                            "answered": "continue",
                            "declined": {"outcome": "declined"},
                            "no_answer": {"outcome": "no_answer"},
                        },
                    }
                }
                for u in layer.upstream
            ),
        ],
        "finish": {"outcome": "answered"},
        "effects": [],
        "outcomes": outcomes,
        "idempotency": {"mode": "none"},
        "unresolved": [],
    }


_ADAPTER = '''

class {cls}:
    """Answers {port} with the compiled package {package}, and gives it the ports it asks for."""

    async def answer(self, *, units: int) -> Any:
        said = {package}.{name}(request={{"units": units}}{ports})
        if inspect.isawaitable(said):
            said = await said
        if said.outcome == "answered":
            return "answered", {{"amount": said.value["amount"]}}
        return ("no_answer" if said.outcome == "no_answer" else "declined"), {{}}
'''


def _class(layer: Layer) -> str:
    return f"{layer.name.title()}Port"


def _ports(layer: Layer) -> str:
    return ", ".join(f'"{u.port}": {_class(u)}()' for u in layer.upstream)


def adapters(layer: Layer) -> str:
    """The product's own source: one class for each layer below, over what its package exports."""
    imports = "".join(f"import {u.package}\n" for u in layer.below)
    classes = "".join(
        _ADAPTER.format(
            cls=_class(u),
            port=u.port,
            package=u.package,
            name=u.name,
            ports=f", ports={{{_ports(u)}}}" if u.upstream else "",
        )
        for u in layer.below
    )
    return (
        '"""The product\'s own adapters. Synthetic."""\n\n'
        f"import inspect\nfrom typing import Any\n\n{imports}{classes}"
    )


def calls(layer: Layer) -> str:
    """The layer's surface with its own adapters: what its conformance cases call."""
    names = ", ".join(_class(u) for u in layer.upstream)
    imports = f"from .adapters import {names}\n" if names else ""
    ports = f", ports={{{_ports(layer)}}}" if names else ""
    call = f"behavior_{layer.name}(request=request{ports})"
    return (
        '"""The operation of this product with its own adapters. Synthetic."""\n\n'
        f"{'import asyncio' if names else ''}\nfrom typing import Any\n\n{imports}"
        f"from .behavior_{layer.name} import behavior_{layer.name}\n\n\n"
        f"def {layer.name}(request: Any) -> dict[str, Any]:\n"
        f"    said = {f'asyncio.run({call})' if names else call}\n"
        '    return {"outcome": said.outcome, "value": said.value}\n'
    )


def _cases(layer: Layer, root: Path) -> None:
    law, catalog = f"{layer.name.upper()}-ANSWER-001", f"example.laws/{layer.name}@1"
    statement = "A layer answers with every layer below it."
    revision = f"example.{layer.name}/laws@v1"
    shs._dump(
        root / "conformance/invariants.yaml",
        {
            "revision": revision,
            "invariants": [
                {
                    "id": law,
                    "statement": statement,
                    "verification_class": "fixture_replay",
                }
            ],
        },
    )
    raw = (root / "conformance/invariants.yaml").read_bytes()
    case = shs._conformance_case(
        f"{layer.name}.answers", law, "", {"outcome": "answered"}
    )
    case["when"]["steps"][0].update(operation=layer.name, request={"units": 1})
    shs._dump(
        root / "conformance/cases.yaml",
        {
            "schema": "l9.fixture-ir/v1",
            "local_call_surfaces": {layer.name: f"{layer.package}.calls:{layer.name}"},
            "law_index": [
                {
                    "law_ref": law,
                    "law_kind": "product_invariant",
                    "statement": statement,
                    "verification_class": "fixture_replay",
                    "source": {
                        "artifact": catalog,
                        "revision": revision,
                        "digest": _sha(raw),
                    },
                }
            ],
            "fixture_cases": [case],
            "unresolved": [],
        },
    )


def _sha(raw: bytes) -> str:
    return "sha256:" + hashlib.sha256(raw).hexdigest()


def write(
    layer: Layer,
    root: Path,
    authority: Path,
    *,
    topology: Edit | None = None,
    repository: Edit | None = None,
) -> sdp.Product:
    """Write, lock and commit *layer* as a product; the edits run before any digest is taken."""
    source = f"src/{layer.package}/adapters.py"

    def files(at: Path) -> None:
        (at / "src" / shs.PACKAGE).rename(at / "src" / layer.package)
        (at / f"src/{layer.package}/calls.py").write_text(calls(layer))
        for name in (layer, *layer.upstream):
            shs._dump(
                at / f"contracts/{name.name}.yaml",
                {"id": name.contract, "statement": "Synthetic."},
            )
        _cases(layer, at)

    def declares(t: dict[str, Any]) -> None:
        shs._provides(t)
        t["product"].update(id=layer.product, name=layer.name)
        dimensions = t["identity"]["dimensions"]
        dimensions["product"]["identity_ref"] = layer.product
        dimensions["release"]["identity_ref"] = f"{layer.product}.release"
        t["purpose"]["capability_refs"] = [layer.capability]
        surface = t["interfaces"]["public_programmatic_surfaces"][0]
        surface.update(
            id=layer.name, capability_ref=layer.capability, contract_ref=layer.contract
        )
        t["consumption"]["invocation_contract_refs"] = [layer.contract]
        t["contracts"]["public"] = [n.contract for n in (layer, *layer.upstream)]
        t["capabilities"] = {
            "provides": [
                {"capability_ref": layer.capability, "contract_refs": [layer.contract]}
            ],
            "requires": [
                {"capability_ref": u.capability, "contract_refs": [u.contract]}
                for u in layer.consumed
            ],
        }
        t["relationships"]["products"] = [
            {"product_ref": u.product, "relation": "compose"} for u in layer.consumed
        ]
        t["ports"] = {
            "inbound": [
                {
                    "port_ref": f"{layer.port}-surface",
                    "capability_ref": layer.capability,
                    "contract_refs": [layer.contract],
                }
            ],
            "outbound": [
                {
                    "port_ref": u.port,
                    "contract_refs": [u.contract],
                    "implementation_ref": f"{source}::{_class(u)}",
                }
                for u in layer.upstream
            ],
        }
        t["adapters"]["outbound"] = [
            {
                "adapter_ref": f"example.adapter/{u.name}",
                "realizes_port": u.port,
                "contract_refs": [u.contract],
                "implementation_ref": f"{source}::{_class(u)}",
            }
            for u in layer.upstream
        ]
        t["build"]["target_binding_refs"] = [BINDING]
        cases = (root / "conformance/cases.yaml").read_bytes()
        t["conformance"]["fixture_case_refs"] = [
            {"ref": f"example.cases/{layer.name}@1", "digest": _sha(cases)}
        ]
        if topology is not None:
            topology(t)

    def locates(r: dict[str, Any]) -> None:
        r["product_binding"]["product_ref"] = layer.product
        r["repository"]["id"] = layer.product
        surfaces = r["source_surfaces"]["authoritative"]
        surfaces["domain"][2:] = [
            {
                "path": f"contracts/{name.name}.yaml",
                "semantic_role": "operation_contract",
                "coordinate": name.contract,
            }
            for name in (layer, *layer.upstream)
        ]
        surfaces["conformance"] = [
            {
                "path": "conformance/invariants.yaml",
                "semantic_role": "invariant_catalog",
                "coordinate": f"example.laws/{layer.name}@1",
            },
            {
                "path": "conformance/cases.yaml",
                "semantic_role": "conformance_fixture_cases",
                "coordinate": f"example.cases/{layer.name}@1",
            },
        ]
        r["packaging"].update(
            distribution_name=distribution(layer),
            import_package=layer.package,
            version=layer.version,
            runtime_dependencies=[pin(u) for u in layer.consumed],
        )
        r["packaging"]["build_system"]["packages"] = [layer.package]
        r["projection_compilation"] = {"status": "not_declared"}
        del r["node_runtime"]
        if repository is not None:
            repository(r)

    shs.write_service(
        root,
        authority,
        document=behavior(layer),
        edit_topology=declares,
        edit_repository=locates,
        source=adapters(layer),
        more_source=files,
    )
    return sdp.Product(root, sdp.commit(root), layer.product, None)


def distribution(layer: Layer) -> str:
    return f"layer-{layer.name}"


def pin(layer: Layer) -> str:
    return f"{distribution(layer)}=={layer.version}"


# ── compiling and running ────────────────────────────────────────────────────


def arguments(
    command: str,
    product: sdp.Product,
    authority: Path,
    out: Path,
    consumed: Iterable[Path] = (),
) -> list[str]:
    argv = [command, "--source-root", str(product.root), "--output-dir", str(out)]
    argv += ["--authority-root", str(authority)]
    if command == "birth-closure":
        argv += ["--source-revision", f"{product.repository_id}@{product.commit}"]
    for package in consumed:
        argv += ["--consumed-package", str(package)]
    return argv


def compile_package(
    product: sdp.Product, authority: Path, out: Path, consumed: Iterable[Path] = ()
) -> Path:
    assert main(arguments("package-build", product, authority, out, consumed)) == 0
    return out / "package"


def manifest(package: Path) -> dict[str, Any]:
    return yaml.safe_load((package / "evidence/artifact-manifest.yaml").read_text())

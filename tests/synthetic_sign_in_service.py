"""Builds the smallest synthetic service whose sign-in the compiler writes (docs/adr/0047).

It is the order service of ``synthetic_http_service`` with its handwritten sign-in replaced by a store of one
record: a caller, and whether the caller is active. Who calls comes from an access token. Every store has a scope,
so a caller names a tenant. Pricing stays the product's own. It has two conformance cases and a real lock.

Written as a script it puts the product at a path, for another program that compiles it:
``python tests/synthetic_sign_in_service.py <authority store> <new directory>``.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import synthetic_http_service as shs
import yaml

from l9_semantic_compiler.cli import main

SOURCE = f"src/{shs.PACKAGE}"
LOCK = shs.SUITE.with_name("sign-in.uv.lock")
STORE_DOCUMENT = "stores/access.yaml"
STORE: dict[str, Any] = {
    "schema": "l9.record-store/v1",
    "port_ref": shs.ACCESS_PORT,
    "implementation_ref": f"{SOURCE}/access_store.py::AccessStore",
    "provider_binding_ref": "l9.binding/provider/postgresql@1",
    "database_schema": "example_access",
    "scope": "tenant_ref",
    "records": {
        "caller": {
            "key": ["subject"],
            "columns": {"subject": {"sort": "string"}, "active": {"sort": "bool"}},
        }
    },
    "operations": {
        "who": {
            "credential": {"parameter": "session", "refused": "unknown"},
            "rows": {"caller": {"by": {"subject": {"claim": "sub"}}}},
            "found": "known",
            "missing": "unknown",
            "fields": {"active": {"record": ["caller", "active"]}},
        }
    },
}
PRICING = '''\
"""The product's own adapter. Synthetic."""

from typing import Any


class Pricing:
    async def price_of(self, *, region: str, units: int) -> Any:
        return "judged", {"accepted": units > 0, "minor": units * 100, "reason": "none"}
'''
CALLS = '''\
"""The service's operation, called in-process with a reference access port. Synthetic."""

import asyncio
from typing import Any

from .adapters import Pricing
from .behavior_order import behavior_order


class ReferenceAccess:
    async def who(self, *, tenant_ref: str, session: str) -> Any:
        return "known", {"active": (tenant_ref, session) == ("one", "open sesame")}


def order(request: Any) -> dict[str, Any]:
    ports = {"example.port/access": ReferenceAccess(), "example.port/pricing": Pricing()}
    answer = asyncio.run(behavior_order(request=request, ports=ports))
    return {"outcome": answer.outcome, "value": answer.value}
'''


def asks_by_tenant(document: dict[str, Any]) -> None:
    """The behavior of the order service, with a tenant and an answer for a caller nobody knows."""
    document["inputs"].insert(
        0, {**document["inputs"][0], "name": "tenant_ref", "path": ["tenant_ref"]}
    )
    (who,) = document["ports"][0]["operations"]
    who["parameters"].insert(0, {**who["parameters"][0], "name": "tenant_ref"})
    who["outcomes"].append({"outcome": "unknown", "class": "returned", "fields": []})
    read = document["steps"][0]["read"]
    read["arguments"]["tenant_ref"] = {"var": "input.tenant_ref"}
    read["outcome_map"]["unknown"] = {"outcome": "closed"}


def _topology(t: dict[str, Any]) -> None:
    for entry in (t["ports"]["outbound"][0], t["adapters"]["outbound"][0]):
        entry["implementation_ref"] = STORE["implementation_ref"]


def _repository(r: dict[str, Any]) -> None:
    r["port_realizations"] = {
        "schema": "l9.port-realizations/v1",
        "documents": [STORE_DOCUMENT],
    }
    r["packaging"]["runtime_dependencies"] += [
        "psycopg[binary,pool]>=3.2",
        "PyJWT>=2.12",
        "cryptography>=50.0",
    ]
    (_, pricing, _) = r["node_runtime"]["objects"]
    r["node_runtime"]["objects"] = [
        {
            "id": "database",
            "call": f"{SOURCE}/record_store_runtime.py::Database",
            "args": [{"env": "DATABASE_URL", "secret": True}],
        },
        {
            "id": "tokens",
            "call": f"{SOURCE}/access_token_runtime.py::AccessTokens",
            "args": [{"env": "TOKEN_ISSUER"}, {"env": "TOKEN_AUDIENCE"}],
        },
        {
            "id": "access",
            "call": STORE["implementation_ref"],
            "adapter_ref": "example.adapter/access",
            "args": [{"ref": "database"}],
            "kwargs": {"credentials": {"ref": "tokens"}},
        },
        pricing,
    ]
    r["node_runtime"]["lifecycle"] = {"ref": "database"}


def _cases(root: Path) -> None:
    path = root / "conformance/cases.yaml"
    document = yaml.safe_load(path.read_text())
    for case in document["fixture_cases"]:
        case["when"]["steps"][0]["request"]["tenant_ref"] = "one"
    priced = document["fixture_cases"][1]["expect"]["assertions"][1]
    priced["operand"] = 200
    path.write_text(yaml.safe_dump(document, sort_keys=False))


def write_sign_in(
    root: Path,
    authority: Path,
    *,
    edit_behavior: shs.Edit | None = None,
    edit_topology: shs.Edit | None = None,
    edit_repository: shs.Edit | None = None,
) -> Path:
    """The service at *root*, its sign-in generated, with its locks. An edit runs after the service is said."""

    def behavior(document: dict[str, Any]) -> None:
        asks_by_tenant(document)
        if edit_behavior is not None:
            edit_behavior(document)

    def topology(t: dict[str, Any]) -> None:
        _topology(t)
        shs.has_cases(root, t)
        if edit_topology is not None:
            edit_topology(t)

    def repository(r: dict[str, Any]) -> None:
        _repository(r)
        shs.locates_cases(r)
        if edit_repository is not None:
            edit_repository(r)

    def sources(at: Path) -> None:
        shs.write_conformance(at)
        _cases(at)
        (at / f"{SOURCE}/calls.py").write_text(CALLS)
        (at / STORE_DOCUMENT).parent.mkdir()
        (at / STORE_DOCUMENT).write_text(yaml.safe_dump(STORE, sort_keys=False))

    shs.write_service(
        root,
        authority,
        edit_behavior=behavior,
        edit_topology=topology,
        edit_repository=repository,
        source=PRICING,
        more_source=sources,
    )
    (root / "uv.lock").write_bytes(LOCK.read_bytes())
    assert main(["port-realize", "--source-root", str(root)]) == 0
    return root


if __name__ == "__main__":
    write_sign_in(Path(sys.argv[2]), Path(sys.argv[1]))

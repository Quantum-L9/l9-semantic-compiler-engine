"""The synthetic node ``example.slots`` with a declared store behind its port (docs/adr/0048).

Its two behavior contracts are specimens of the Foundation, unchanged. They ask of a store what one commit
with one reason for refusing cannot give: an identity that two operations share, that is refused when it comes
with another request, and a refusal that is told apart from a commit that did not go through.
"""

from __future__ import annotations

import copy
from pathlib import Path
from typing import Any

import synthetic_behavior_node as sbn
import yaml

from l9_semantic_compiler.passes.port_realization import (
    compile_port_realizations,
    write_port_realizations,
)

SOURCE = "src/example_slots"
STORE_FILE = f"{SOURCE}/slot_store.py"
PORT = "example.port/slot-store"
TENANT = {"parameter": "tenant"}
OPERATION = {"parameter": "operation_id"}
SAID = {
    "identity_space": "operations",
    "identity_says": {
        "values": {"request_digest": {"parameter": "request_digest"}},
        "otherwise": "identity_conflict",
    },
    "answer": {"receipt": {"written": ["receipt", "body"]}},
    "not_committed": "aborted",
    "interrupted": "aborted",
}
STORE: dict[str, Any] = {
    "schema": "l9.record-store/v1",
    "port_ref": PORT,
    "implementation_ref": f"{STORE_FILE}::SlotStore",
    "provider_binding_ref": "l9.binding/provider/postgresql@1",
    "database_schema": "example_slots",
    "scope": "tenant",
    "records": {
        "slot": {
            "key": ["slot_id"],
            "columns": {
                "state": {"sort": "string"},
                "note": {"sort": "string", "null_is_absent": True},
            },
        },
        "event": {"key": ["operation_id"]},
    },
    "operations": {
        "read_receipt": {
            "rows": {
                "prior": {
                    "receipt_of": "operations",
                    "identity": [OPERATION],
                    "optional": True,
                }
            },
            "found": "looked_up",
            "fields": {
                "request_digest": {"record": ["prior", "request_digest"]},
                "receipt": {"record": ["prior", "receipt"]},
            },
        },
        "read_slot": {
            "rows": {"slot": {"optional": True}},
            "found": "looked_up",
            "fields": {
                "revision": {"record": ["slot", "revision"]},
                "state": {"record": ["slot", "state"]},
            },
        },
        "commit_revision": {
            **SAID,
            "refused": [
                {"condition": "expected_revision", "outcome": "revision_moved"}
            ],
        },
        "commit_refusal": SAID,
    },
}

# The same store for contracts that also say how long a call may take, and that a revision which moved
# between the read and the commit is decided for good.
KEPT: dict[str, Any] = copy.deepcopy(STORE)
KEPT["operations"]["commit_revision"] |= {
    "deadline": {"parameter": "budget_ms", "reserve_ms": 600},
    "refused": [
        {
            "condition": "expected_revision",
            "outcome": "revision_moved",
            "kept": True,
            "fields": {
                "current_revision": {"record": ["slot", "revision"]},
                "decided_at": {"clock": "now"},
            },
        }
    ],
}
KEPT["operations"]["read_slot"]["deadline"] = {
    "parameter": "budget_ms",
    "reserve_ms": 100,
    "late": "too_late",
}


# The same store with a key that belongs to one tenant, and a value that is there once for each of them.
CLAIMED: dict[str, Any] = copy.deepcopy(STORE)
CLAIMED["records"]["taken"] = {"key": ["slot_id"], "once": True, "exclusive": True}
CLAIMED["records"]["event"] |= {
    "columns": {"about": {"sort": "string"}},
    "unique": [["about"]],
}
CLAIMED["operations"]["commit_revision"]["set"] = {
    "taken": {},
    # For a third revision nothing says what it is about, and an event always does.
    "event": {
        "about": {
            "parameter": "slot_id",
            "when": {
                "op": "lt",
                "args": [{"parameter": "expected_revision"}, {"const": 3}],
            },
        }
    },
}
VARIANTS = {"plain": STORE, "kept": KEPT, "claimed": CLAIMED}


def _optional(name: str, sort: str) -> dict[str, Any]:
    return {"name": name, "sort": sort, "optional": True, "nullable": False}


def _with_budget(document: dict[str, Any]) -> None:
    """slot.revise, whose calls end in time and whose moved revision is kept."""
    budget = {"name": "budget_ms", "sort": "int", "optional": False, "nullable": False}
    document["inputs"].append({**budget, "from": "context", "path": ["budget_ms"]})
    (port,) = (p for p in document["ports"] if p["port_ref"] == PORT)
    operations = {o["operation"]: o for o in port["operations"]}
    for name in ("read_slot", "commit_revision"):
        operations[name]["parameters"].append({**budget, "role": "value"})
    operations["read_slot"]["outcomes"].append(
        {"outcome": "too_late", "class": "unavailable", "fields": []}
    )
    said = [_optional("current_revision", "int"), _optional("decided_at", "int")]
    moved = {"outcome": "revision_moved", "class": "not_committed", "fields": said}
    for name in ("commit_revision", "commit_refusal"):
        others = [
            o for o in operations[name]["outcomes"] if o["outcome"] != "revision_moved"
        ]
        operations[name]["outcomes"] = [*others, moved]
    given = {"var": "input.budget_ms"}
    for step in document["steps"]:
        if "read" in step and step["read"]["operation"] == "read_slot":
            step["read"]["arguments"]["budget_ms"] = given
            step["read"]["outcome_map"]["too_late"] = {"outcome": "store_unavailable"}
    for effect in document["effects"]:
        effect["outcome_map"]["revision_moved"] = "precondition_failed"
        if effect["operation"] == "commit_revision":
            effect["arguments"]["budget_ms"] = given
    (failed,) = (o for o in document["outcomes"] if o["id"] == "precondition_failed")
    for field in said:
        failed["result"]["record"][field["name"]] = {"var": f"effect.{field['name']}"}


def _bind(topology: dict[str, Any]) -> None:
    for adapter in topology["adapters"]["integration"]:
        if adapter["realizes_port"] == PORT:
            adapter["implementation_ref"] = STORE["implementation_ref"]


# Provider binding -> the runtime module of its stores, and the distributions a node with one declares.
PROVIDERS = {
    "postgresql": (
        "record_store_runtime",
        ["psycopg[binary,pool]>=3.2", "psycopg-pool>=3.2"],
    ),
    "mongodb": ("document_store_runtime", ["pymongo>=4.18.3"]),
}


def _declare(repository: dict[str, Any], provider: str) -> None:
    runtime_module, distributions = PROVIDERS[provider]
    repository["port_realizations"] = {
        "schema": "l9.port-realizations/v1",
        "documents": ["stores/slots.yaml"],
    }
    repository["packaging"]["runtime_dependencies"] += distributions
    runtime = repository["node_runtime"]
    for item in runtime["objects"]:
        if item["adapter_ref"] == sbn.adapter_ref(PORT):
            item |= {"call": STORE["implementation_ref"], "args": [{"ref": "database"}]}
    runtime["objects"].insert(
        0,
        {
            "id": "database",
            "call": f"{SOURCE}/{runtime_module}.py::Database",
            "args": [{"env": "DATABASE_URL", "secret": True}],
        },
    )
    runtime["lifecycle"] = {"ref": "database"}


def write_slots(
    root: Path, *, variant: str = "plain", provider: str = "postgresql"
) -> dict[str, Path]:
    """The product at *root*, its store generated. Only the name of the provider differs between two of them."""
    store = {
        **VARIANTS[variant],
        "provider_binding_ref": f"l9.binding/provider/{provider}@1",
    }
    args = sbn.write_product(
        root,
        "slots",
        topology=_bind,
        repository=lambda repository: _declare(repository, provider),
        contracts={"slot.revise": _with_budget} if variant == "kept" else None,
    )
    (root / "stores").mkdir()
    (root / "stores/slots.yaml").write_text(yaml.safe_dump(store, sort_keys=False))
    declarations = [
        yaml.safe_load(args[name].read_text())
        for name in ("topology_path", "repository_path")
    ]
    write_port_realizations(compile_port_realizations(*declarations, root), root)
    return args

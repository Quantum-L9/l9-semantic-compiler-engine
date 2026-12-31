"""Builds a small synthetic service whose adapters are all declared (docs/adr/0036).

Tenants keep entries under a name. A caller signs in with an access token, the role is a record, and an entry
is replaced only at the revision the caller saw. A name can be reserved by one tenant for all. A third port has
no provider. It names no real product and shares nothing with Advertising-Bot but the compiler.
"""

from __future__ import annotations

import copy
import hashlib
from pathlib import Path
from typing import Any

import synthetic_http_service as shs
import yaml

from l9_semantic_compiler.cli import main

PRODUCT = shs.PRODUCT
PACKAGE = shs.PACKAGE
SOURCE = f"src/{PACKAGE}"
ACCESS, REGISTER, AUDIENCE = (
    f"example.port/{n}" for n in ("access", "register", "audience")
)
SURFACES = ("keep", "look", "count")


def _p(
    name: str, role: str = "value", sort: str = "string", **more: Any
) -> dict[str, Any]:
    return {
        "name": name,
        "role": role,
        "sort": sort,
        "optional": False,
        "nullable": False,
        **more,
    }


def _f(name: str, sort: str = "string", optional: bool = False) -> dict[str, Any]:
    return {"name": name, "sort": sort, "optional": optional, "nullable": False}


def _o(outcome: str, kind: str, *fields: dict[str, Any]) -> dict[str, Any]:
    return {"outcome": outcome, "class": kind, "fields": list(fields)}


ROLE = {
    "operation": "role_of",
    "class": "read",
    "parameters": [_p("tenant_ref"), _p("session"), _p("role", sort="role")],
    "outcomes": [
        _o(
            "held",
            "returned",
            _f("subject"),
            _f("active", "bool"),
            _f("proof", "opaque"),
        ),
        _o("not_held", "returned"),
        _o("no_answer", "unavailable"),
    ],
}
READ = {
    "operation": "read_entry",
    "class": "read",
    "parameters": [_p("tenant_ref"), _p("name")],
    "outcomes": [
        _o(
            "found",
            "returned",
            _f("text"),
            _f("detail", "opaque", True),
            _f("revision", "int"),
            _f("now", "int"),
            _f("fresh", "bool"),
            _f("open_to_all", "bool"),
            _f("label"),
            _f("entries", "int"),
        ),
        _o("missing", "returned"),
        _o("no_answer", "unavailable"),
    ],
}
COMMIT = {
    "operation": "commit_entry",
    "class": "commit",
    "parameters": [
        _p("tenant_ref"),
        _p("name"),
        _p("request_id", "identity"),
        _p("expected", "condition", "int", compares="entry.revision", optional=True),
    ],
    "writes": [
        {"record": "entry", "fields": [_f("text"), _f("detail", "opaque", True)]},
        {"record": "receipt", "fields": [_f("answer", "opaque")]},
    ],
    "outcomes": [
        _o("committed", "committed"),
        _o("known", "already_applied", _f("answer", "opaque")),
        _o("moved", "not_committed"),
        _o("undecided", "unknown"),
    ],
}
REACH = {
    "operation": "reach",
    "class": "read",
    "parameters": [_p("tenant_ref")],
    "outcomes": [
        _o("counted", "returned", _f("people", "int")),
        _o("no_answer", "unavailable"),
    ],
}

GENERAL = {"of": "entry", "shared": True, "optional": True}
# What a caller has seen: the row of its tenant and the one every tenant reads.
SEEN = {
    "op": "add",
    "args": [
        {"record": ["entry", "revision"]},
        {"record": ["general", "revision"], "otherwise": {"const": 0}},
    ],
}
# How often a name was kept in the window that is open. The window goes on while it lasts, and otherwise
# begins again. Each column is written twice: as it is said, and inside another expression.
OPEN = {
    "op": "lt",
    "args": [
        {"clock": "now"},
        {
            "op": "add",
            "args": [
                {"record": ["entry", "began"]},
                {"setting": "fresh_seconds"},
            ],
        },
    ],
}
BEGAN = {"record": ["entry", "began"], "when": OPEN, "otherwise": {"clock": "now"}}
USED = {"record": ["entry", "used"], "when": OPEN, "otherwise": {"const": 0}}
STORE: dict[str, Any] = {
    "schema": "l9.record-store/v1",
    "port_ref": REGISTER,
    "implementation_ref": f"{SOURCE}/register_store.py::RegisterStore",
    "provider_binding_ref": "l9.binding/provider/postgresql@1",
    "database_schema": "example_register",
    "scope": "tenant_ref",
    "shared_scope": "everyone",
    "settings": {
        "fresh_seconds": {"least": 0},
        "limits": {"each": "int"},
        "mode": {"one_of": ["open", "closed"]},
    },
    "functions": {"totals": f"{SOURCE}/register_queries.py::totals"},
    "records": {
        "entry": {
            "key": ["name"],
            "counter": "revision",
            "columns": {
                "kept_at": {"sort": "int"},
                "kept_by": {"sort": "string"},
                "began": {"sort": "int"},
                "began_nested": {"sort": "int"},
                "used": {"sort": "int"},
            },
        },
        "taken": {"key": ["name"], "once": True, "exclusive": True},
        "ledger": {"counter": "revision", "absent": {"revision": 0}},
    },
    "operations": {
        "read_entry": {
            "rows": {
                "entry": {},
                "general": GENERAL,
                "ledger": {"optional": True},
            },
            "found": "found",
            "missing": "missing",
            "fields": {
                "text": {"record": ["entry", "text"]},
                "detail": {"record": ["entry", "detail"]},
                "revision": SEEN,
                "now": {"clock": "now"},
                "fresh": {
                    "op": "lt",
                    "args": [
                        {"clock": "now"},
                        {
                            "op": "add",
                            "args": [
                                {"record": ["entry", "kept_at"]},
                                {"setting": "fresh_seconds"},
                            ],
                        },
                    ],
                },
                "open_to_all": {"exists": "general"},
                "label": {
                    "join": [
                        {"parameter": "tenant_ref"},
                        {"record": ["entry", "name"]},
                        {"record": ["ledger", "revision"]},
                    ],
                    "with": "/",
                },
                "entries": {"query": ["totals", "entries"]},
            },
        },
        "commit_entry": {
            "in_shared_scope": True,
            "rows": {"general": GENERAL},
            "conditions": {"expected": SEEN},
            "set": {
                "entry": {
                    "kept_at": {"clock": "now"},
                    "kept_by": {"parameter": "request_id"},
                    "began": BEGAN,
                    "began_nested": {"op": "add", "args": [BEGAN, {"const": 0}]},
                    "used": {"op": "add", "args": [USED, {"const": 1}]},
                },
                "taken": {},
            },
            "raises_when_changed": {"counters": ["ledger"], "columns": ["entry.text"]},
        },
    },
}
IDENTITY: dict[str, Any] = {
    "schema": "l9.record-store/v1",
    "port_ref": ACCESS,
    "implementation_ref": f"{SOURCE}/access_store.py::AccessStore",
    "provider_binding_ref": "l9.binding/provider/postgresql@1",
    "database_schema": "example_access",
    "scope": "tenant_ref",
    "records": {
        "role_grant": {
            "key": ["subject", "role"],
            "columns": {
                "subject": {"sort": "string"},
                "role": {"sort": "string"},
                "active": {"sort": "bool"},
            },
        }
    },
    "operations": {
        "role_of": {
            "credential": {"parameter": "session", "refused": "not_held"},
            "rows": {
                "role_grant": {
                    "by": {"subject": {"claim": "sub"}, "role": {"parameter": "role"}}
                }
            },
            "found": "held",
            "missing": "not_held",
            "fields": {
                "subject": {"claim": "sub"},
                "active": {"record": ["role_grant", "active"]},
                "proof": {
                    "make": {"subject": {"claim": "sub"}, "role": {"parameter": "role"}}
                },
            },
        }
    },
}
UNBOUND: dict[str, Any] = {
    "schema": "l9.unbound-port/v1",
    "port_ref": AUDIENCE,
    "implementation_ref": f"{SOURCE}/audience_port.py::Audience",
    "reason": "nobody counts people yet",
}
QUERIES = '''\
"""What the register adds up. The product's own."""

from collections.abc import Mapping
from typing import Any

from .record_store_runtime import Reader


async def totals(
    tx: Reader, parameters: Mapping[str, Any], rows: Any, writes: Any, settings: Any
) -> dict[str, int]:
    found = await tx.fetch_one('SELECT count(*) AS entries FROM example_register.entry WHERE scope = %s', [parameters["tenant_ref"]])
    return {"entries": found["entries"] if found else 0}
'''


def _behavior(
    surface: str, inputs: list[dict[str, Any]], port: str, operation: dict[str, Any]
) -> dict[str, Any]:
    """One operation: who is it, may they, and then the one step that is its own."""
    operation = copy.deepcopy(operation)
    document = shs.behavior()
    contract = shs.ORDER
    document["contract"]["ref"] = f"example.behavior/{surface}@1"
    document["operation"].update(
        ref=surface, request_contract_ref=contract, result_contract_ref=contract
    )
    document["enums"] = [{"id": "role", "values": ["writer", "reader"]}]
    document["inputs"] = [
        {
            "name": i["name"],
            "from": "request",
            "path": [i["name"]],
            "sort": i["sort"],
            "optional": i["optional"],
            "nullable": False,
        }
        for i in [_p("tenant_ref"), _p("session"), *inputs]
    ]
    document["ports"] = [
        {"port_ref": ACCESS, "operations": [copy.deepcopy(ROLE)]},
        {"port_ref": port, "operations": [operation]},
    ]
    role = "writer" if operation["class"] == "commit" else "reader"
    document["steps"] = [
        {
            "read": {
                "name": "who",
                "port_ref": ACCESS,
                "operation": "role_of",
                "arguments": {
                    "tenant_ref": {"var": "input.tenant_ref"},
                    "session": {"var": "input.session"},
                    "role": {"sym": role, "sort": "role"},
                },
                "outcome_map": {
                    "held": "continue",
                    "not_held": {"outcome": "closed"},
                    "no_answer": {"outcome": "no_answer"},
                },
            }
        },
        {
            "guard": {
                "require": {"var": "who.active"},
                "otherwise": {"outcome": "closed"},
            }
        },
    ]

    def outcome(
        name: str, kind: str, result: Any, code: str | None = None
    ) -> dict[str, Any]:
        return {
            "id": name,
            "class": kind,
            "contract": "result",
            **({"reason_code": code} if code else {}),
            "result": result,
        }

    def said(name: str) -> dict[str, Any]:
        return {"record": {"outcome": {"const": name}}}

    document["outcomes"] = [
        outcome("malformed", "refusal", said("malformed"), "MALFORMED"),
        outcome("closed", "refusal", said("closed"), "CLOSED"),
        outcome("no_answer", "unavailable", said("no_answer"), "NO_ANSWER"),
    ]
    if operation["class"] == "commit":
        document["finish"] = {"effect": "kept"}
        document["effects"] = [
            {
                "id": "kept",
                "boundary": "atomic",
                "port_ref": port,
                "operation": "commit_entry",
                "arguments": {
                    p["name"]: {"var": f"input.{p['name']}"}
                    for p in operation["parameters"]
                },
                "writes": [
                    {
                        "record": "entry",
                        "fields": {
                            "text": {"var": "input.text"},
                            "detail": {"var": "input.detail"},
                        },
                    },
                    {"record": "receipt", "fields": {"answer": said("kept")}},
                ],
                "outcome_map": {
                    "committed": "done",
                    "known": "before",
                    "moved": "moved",
                    "undecided": "undecided",
                },
                "reconciled_by": surface,
            }
        ]
        document["outcomes"] += [
            outcome("done", "success", said("kept")),
            outcome("before", "replay", {"var": "effect.answer"}),
            outcome("moved", "refusal", said("moved"), "MOVED"),
            outcome("undecided", "unknown", said("undecided"), "UNDECIDED"),
        ]
        document["idempotency"] = {"mode": "operation_identity"}
        return document
    (answer, *others) = operation["outcomes"]
    document["steps"].append(
        {
            "read": {
                "name": "found",
                "port_ref": port,
                "operation": operation["operation"],
                "arguments": {
                    p["name"]: {"var": f"input.{p['name']}"}
                    for p in operation["parameters"]
                },
                "outcome_map": {
                    answer["outcome"]: "continue",
                    **{o["outcome"]: {"outcome": o["outcome"]} for o in others},
                },
            }
        }
    )
    document["finish"] = {"outcome": "done"}
    document["effects"] = []
    fields = {f["name"]: {"var": f"found.{f['name']}"} for f in answer["fields"]}
    document["outcomes"].append(outcome("done", "success", {"record": fields}))
    if any(o["outcome"] == "missing" for o in others):
        document["outcomes"].append(
            outcome("missing", "refusal", said("missing"), "MISSING")
        )
    document["idempotency"] = {"mode": "none"}
    return document


def behaviors() -> dict[str, dict[str, Any]]:
    named = [_p("name")]
    write = [
        *named,
        _p("request_id"),
        _p("expected", sort="int", optional=True),
        _p("text"),
        _p("detail", sort="opaque", optional=True),
    ]
    return {
        "keep": _behavior("keep", write, REGISTER, COMMIT),
        "look": _behavior("look", named, REGISTER, READ),
        "count": _behavior("count", [], AUDIENCE, REACH),
    }


PORTS = (
    (ACCESS, "Access", IDENTITY),
    (REGISTER, "Register", STORE),
    (AUDIENCE, "Audience", UNBOUND),
)


def _topology(digests: dict[str, str]) -> Any:
    def edit(t: dict[str, Any]) -> None:
        t["contracts"]["behavior"] = [
            {"ref": f"example.behavior/{name}@1", "digest": d}
            for name, d in digests.items()
        ]
        t["interfaces"]["public_programmatic_surfaces"] = [
            {
                "id": name,
                "capability_ref": shs.CAPABILITY,
                "contract_ref": shs.ORDER,
                "behavior_contract_ref": f"example.behavior/{name}@1",
            }
            for name in digests
        ]
        bound = {ref: document["implementation_ref"] for ref, _, document in PORTS}
        t["ports"]["outbound"] = [
            {
                "port_ref": ref,
                "contract_refs": [shs.ACCESS if ref == ACCESS else shs.PRICING],
                "implementation_ref": bound[ref],
            }
            for ref, _, _ in PORTS
        ]
        t["adapters"]["outbound"] = [
            {
                "adapter_ref": f"example.adapter/{name.lower()}",
                "realizes_port": ref,
                "contract_refs": [shs.ACCESS if ref == ACCESS else shs.PRICING],
                "implementation_ref": bound[ref],
            }
            for ref, name, _ in PORTS
        ]
        t["effects"]["consequential_operations"] = list(digests)

    return edit


def _repository(r: dict[str, Any]) -> None:
    domain = r["source_surfaces"]["authoritative"]["domain"]
    domain[1:2] = [
        {
            "path": f"behavior/{name}.yaml",
            "semantic_role": "behavior_contract",
            "coordinate": f"example.behavior/{name}@1",
        }
        for name in SURFACES
    ]
    r["port_realizations"] = {
        "schema": "l9.port-realizations/v1",
        "documents": [f"stores/{name.lower()}.yaml" for _, name, _ in PORTS],
    }
    r["packaging"]["runtime_dependencies"] += [
        "psycopg[binary,pool]>=3.2",
        "PyJWT>=2.13",
        "uvicorn>=0.30",
        "cryptography>=50.0",
    ]
    runtime = f"{SOURCE}/record_store_runtime.py::Database"
    tokens = f"{SOURCE}/access_token_runtime.py::AccessTokens"
    database = {"ref": "database"}
    r["node_runtime"]["objects"] = [
        {
            "id": "database",
            "call": runtime,
            "args": [{"env": "DATABASE_URL", "secret": True}],
        },
        {
            "id": "tokens",
            "call": tokens,
            "args": [{"env": "TOKEN_ISSUER"}, {"env": "TOKEN_AUDIENCE"}],
        },
        {
            "id": "access",
            "call": IDENTITY["implementation_ref"],
            "adapter_ref": "example.adapter/access",
            "args": [database],
            "kwargs": {"credentials": {"ref": "tokens"}},
        },
        {
            "id": "register",
            "call": STORE["implementation_ref"],
            "adapter_ref": "example.adapter/register",
            "args": [database],
            "kwargs": {"settings": {"env": "REGISTER_SETTINGS"}},
        },
        {
            "id": "audience",
            "call": UNBOUND["implementation_ref"],
            "adapter_ref": "example.adapter/audience",
        },
    ]
    r["node_runtime"]["lifecycle"] = {"ref": "database"}


def write_register(root: Path, authority: Path) -> Path:
    """The service at *root*, its adapters generated, locked."""
    documents = behaviors()
    digests = {}
    for name, document in documents.items():
        path = root / f"behavior/{name}.yaml"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(yaml.safe_dump(document, sort_keys=False))
        digests[name] = "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()

    def sources(at: Path) -> None:
        (at / "behavior/order.yaml").unlink()
        (at / shs.ADAPTERS).unlink()
        (at / SOURCE / "register_queries.py").write_text(QUERIES)
        (at / "stores").mkdir()
        for _, name, document in PORTS:
            (at / f"stores/{name.lower()}.yaml").write_text(
                yaml.safe_dump(document, sort_keys=False)
            )

    root = shs.write_service(
        root,
        authority,
        edit_topology=_topology(digests),
        edit_repository=_repository,
        more_source=sources,
    )
    assert main(["port-realize", "--source-root", str(root)]) == 0
    return root

"""The behavior contracts of ``example.objects``: what each action of the ten rules asks of its store.

Every one has the same frame: a repeat of an operation id gets its receipt, a commit that did not go through is told apart
from one nobody knows the end of, and each refusal has a name. So the frame is written once, and an action states what is its
own. ``documents()`` gives the contracts as ``l9.behavior-contract/v1`` has them, and ``witness.py`` has them judged by the
admitted schema before anything is generated.
"""

from __future__ import annotations

from typing import Any

STORE = "example.port/object-store"
DECISIONS = "example.port/decisions"
TENANT = {"var": "input.tenant"}
Document = dict[str, Any]


def _slot(name: str, sort: str, *, optional: bool = False, **more: Any) -> Document:
    return {"name": name, "sort": sort, "optional": optional, "nullable": False, **more}


def _var(*names: str) -> Document:
    return {name: {"var": f"input.{name}"} for name in names}


def _outcome(name: str, kind: str) -> Document:
    return {
        "id": name,
        "class": kind,
        "contract": "problem",
        "reason_code": name.upper(),
        "result": {"record": {"code": {"const": name.upper()}}},
    }


PLACE = ("space", "object_id")
LOOK = {
    "operation": "look",
    "class": "read",
    "parameters": [_slot(name, "string", role="value") for name in ("tenant", *PLACE)],
    "outcomes": [
        {
            "outcome": "looked_up",
            "class": "returned",
            "fields": [
                _slot("revision", "int", optional=True),
                _slot("lifecycle", "string", optional=True),
                _slot("payload", "opaque", optional=True),
                _slot("holder", "string", optional=True),
                _slot("fence", "int", optional=True),
            ],
        },
        {"outcome": "unavailable", "class": "unavailable", "fields": []},
    ],
}
LOOKED = {
    "read": {
        "name": "held",
        "port_ref": STORE,
        "operation": "look",
        "arguments": {"tenant": TENANT, **_var(*PLACE)},
        "outcome_map": {
            "looked_up": "continue",
            "unavailable": {"outcome": "store_unavailable"},
        },
    }
}


def _decision(operation: str, answers: Document, arguments: Document) -> Document:
    """A question to whoever decides it. The store is not asked, and no answer is taken for a yes."""
    return {
        "operation": {
            "operation": operation,
            "class": "read",
            "parameters": [_slot(name, "string", role="value") for name in arguments],
            "outcomes": [
                {"outcome": "decided", "class": "returned", "fields": [answers]},
                {"outcome": "unavailable", "class": "unavailable", "fields": []},
            ],
        },
        "step": {
            "read": {
                "name": "decision",
                "port_ref": DECISIONS,
                "operation": operation,
                "arguments": arguments,
                "outcome_map": {
                    "decided": "continue",
                    "unavailable": {"outcome": "store_unavailable"},
                },
            }
        },
    }


def _guard(require: Document, otherwise: str) -> Document:
    return {"guard": {"require": require, "otherwise": {"outcome": otherwise}}}


def _present(name: str) -> Document:
    return {"op": "is_present", "var": name}


def _eq(one: str, other: str) -> Document:
    return {"op": "eq", "args": [{"var": one}, {"var": other}]}


# A claim is its holder's. A fence is given out once, so what was read of it stays true of it.
OWN_CLAIM = _guard(
    {
        "op": "or",
        "args": [
            {"op": "not", "args": [_present("input.claim_id")]},
            {
                "op": "and",
                "args": [
                    _present("held.holder"),
                    _eq("held.holder", "input.principal"),
                ],
            },
        ],
    },
    "claim_refused",
)
MAY = _decision(
    "may",
    _slot("allowed", "bool"),
    {"tenant": TENANT, **_var("principal", *PLACE)},
)
ERASURE = _decision(
    "erasure",
    _slot("policy", "string", optional=True),
    {"tenant": TENANT, **_var(*PLACE)},
)


def _action(
    name: str,
    statement: str,
    *,
    inputs: tuple[Document, ...] = (),
    asks: tuple[Document, ...] = (),
    steps: tuple[Document, ...] = (),
    conditions: dict[str, tuple[str, str, Document]] | None = None,
    values: tuple[Document, ...] = (),
    writes: tuple[tuple[str, list[Document], Document], ...],
    refuses: tuple[str, ...],
    made: tuple[Document, ...] = (),
) -> Document:
    """One action: what it is given, what it asks before, what its commit compares and writes, what it refuses.

    *conditions* has for each parameter what it compares, its sort and its value. *made* are values only the commit knows. It
    answers with them, and answers a repeat with the same.
    """
    compared = conditions or {}
    operation = name.partition(".")[2]
    receipt = {"record": _var("operation_id", "object_id")}
    answer = {
        "record": {
            **receipt["record"],
            **{m["name"]: {"var": f"effect.{m['name']}"} for m in made},
        }
    }
    given = [
        _slot("tenant", "string", **{"from": "context", "path": ["tenant_ref"]}),
        _slot("principal", "string", **{"from": "context", "path": ["principal_ref"]}),
        *(
            _slot(n, "string", **{"from": "request", "path": [n]})
            for n in ("operation_id", *PLACE)
        ),
        *({"from": "request", "path": [i["name"]], **i} for i in inputs),
    ]
    optional = {i["name"] for i in inputs if i["optional"]}
    commit = {
        "operation": operation,
        "class": "commit",
        "parameters": [
            _slot("tenant", "string", role="value"),
            _slot("operation_id", "string", role="identity"),
            *(_slot(n, "string", role="value") for n in PLACE),
            *({**v, "role": "value"} for v in values),
            *(
                _slot(n, sort, optional=n in optional, role="condition", compares=of)
                for n, (of, sort, _) in compared.items()
            ),
        ],
        "writes": [
            *({"record": r, "fields": fields} for r, fields, _ in writes),
            {"record": "receipt", "fields": [_slot("body", "opaque")]},
        ],
        "outcomes": [
            {"outcome": "committed", "class": "committed", "fields": [*made]},
            {
                "outcome": "known",
                "class": "already_applied",
                "fields": [*made] or [_slot("body", "opaque")],
            },
            *(
                {"outcome": r, "class": "not_committed", "fields": []}
                for r in (*refuses, "aborted")
            ),
            {"outcome": "undecided", "class": "unknown", "fields": []},
        ],
    }
    looks = LOOKED in steps
    guarded = {s["guard"]["otherwise"]["outcome"] for s in steps if "guard" in s} - set(
        refuses
    )
    ports = [
        {"port_ref": STORE, "operations": [*([LOOK] if looks else []), commit]},
        *(
            [{"port_ref": DECISIONS, "operations": [a["operation"] for a in asks]}]
            if asks
            else []
        ),
    ]
    return {
        "schema": "l9.behavior-contract/v1",
        "contract": {
            "ref": f"example.behavior/object-{operation}@1",
            "owner": "example/object-owner",
            "status": "candidate",
            "statement": statement,
            "source": {
                "artifact": "example/contracts/object.md",
                "locator": operation,
                "revision": "example-revision-1",
            },
        },
        "operation": {
            "kind": "interface_action",
            "ref": name,
            "request_contract_ref": f"example.contract/object-{operation}-request@1",
            "result_contract_ref": "example.contract/object-receipt@1",
            "problem_contract_ref": "example.contract/object-problem@1",
        },
        "enums": [],
        # An input nothing reads is refused, and not every action asks who is calling.
        "inputs": [
            i
            for i in given
            if i["name"] != "principal" or "input.principal" in str([steps, writes])
        ],
        "ports": ports,
        "invalid_input": "invalid_request",
        "steps": [*steps],
        "finish": {"effect": "commit"},
        "effects": [
            {
                "id": "commit",
                "boundary": "atomic",
                "port_ref": STORE,
                "operation": operation,
                "arguments": {
                    "tenant": TENANT,
                    **_var("operation_id", *PLACE, *(v["name"] for v in values)),
                    **{n: value for n, (_, _, value) in compared.items()},
                },
                "writes": [
                    *({"record": r, "fields": of} for r, _, of in writes),
                    {"record": "receipt", "fields": {"body": receipt}},
                ],
                "outcome_map": {
                    "committed": "committed",
                    "known": "committed" if made else "replayed",
                    **{r: r for r in (*refuses, "aborted", "undecided")},
                },
                "reconciled_by": "object.look",
            }
        ],
        "outcomes": [
            _outcome("invalid_request", "refusal"),
            {
                "id": "committed",
                "class": "success",
                "contract": "result",
                "result": answer,
            },
            *(
                []
                if made
                else [
                    {
                        "id": "replayed",
                        "class": "replay",
                        "contract": "result",
                        "result": {"var": "effect.body"},
                    }
                ]
            ),
            *(_outcome(r, "refusal") for r in (*refuses, *sorted(guarded))),
            *([_outcome("store_unavailable", "unavailable")] if looks or asks else []),
            _outcome("aborted", "unavailable"),
            _outcome("undecided", "unknown"),
        ],
        "idempotency": {"mode": "operation_identity"},
        "unresolved": [],
    }


CLAIM = (
    _slot("claim_id", "string", optional=True),
    _slot("fence", "int", optional=True),
)
CLAIMED = {
    "claim_id": ("claim.claim_id", "string", {"var": "input.claim_id"}),
    "fence": ("claim.fence", "int", {"var": "input.fence"}),
}
REVISION = _slot("expected_revision", "int")
AT_REVISION = {
    "expected_revision": ("object.revision", "int", {"var": "input.expected_revision"})
}
GUARDED = ("not_found", "wrong_lifecycle", "revision_moved", "claim_refused")


def _in(lifecycle: str) -> dict[str, tuple[str, str, Document]]:
    return {"lifecycle": ("object.lifecycle", "string", {"const": lifecycle})}


def _event(kind: str) -> tuple[str, list[Document], Document]:
    return "event", [_slot("kind", "string")], {"kind": {"const": kind}}


def documents() -> dict[str, Document]:
    """Action -> its contract."""
    lifecycle, payload = _slot("lifecycle", "string"), _slot("payload", "opaque")
    found = [
        _action(
            "object.create",
            "Keep a new object at revision 0, bound to a retention policy. An id that was ever used is refused.",
            inputs=(payload, _slot("policy", "string")),
            conditions={"known_before": ("object.object_id", "bool", {"const": False})},
            writes=(
                (
                    "object",
                    [lifecycle, payload, _slot("policy", "string")],
                    {"lifecycle": {"const": "active"}, **_var("payload", "policy")},
                ),
                _event("created"),
            ),
            refuses=("id_used",),
        ),
        _action(
            "object.change",
            "Replace the payload of an active object, for a caller who may, at its revision and under the claim there is.",
            inputs=(payload, REVISION, *CLAIM),
            asks=(MAY,),
            steps=(
                MAY["step"],
                _guard({"var": "decision.allowed"}, "forbidden"),
                LOOKED,
                OWN_CLAIM,
            ),
            conditions={**_in("active"), **AT_REVISION, **CLAIMED},
            writes=(("object", [payload], _var("payload")), _event("changed")),
            refuses=GUARDED,
        ),
        _action(
            "object.tombstone",
            "End an active object. The payload of its last active revision is retained.",
            inputs=(REVISION, *CLAIM),
            steps=(LOOKED, OWN_CLAIM),
            conditions={**_in("active"), **AT_REVISION, **CLAIMED},
            writes=(
                ("object", [lifecycle], {"lifecycle": {"const": "tombstoned"}}),
                _event("tombstoned"),
            ),
            refuses=GUARDED,
        ),
        _action(
            "object.restore",
            "Make a tombstoned object active again, as a new revision with the payload of the retained one it names.",
            inputs=(REVISION, _slot("source_revision", "int"), *CLAIM),
            steps=(LOOKED, OWN_CLAIM),
            conditions={
                **_in("tombstoned"),
                **AT_REVISION,
                **CLAIMED,
                "source_revision": (
                    "object.retained",
                    "int",
                    {"var": "input.source_revision"},
                ),
            },
            writes=(
                ("object", [lifecycle], {"lifecycle": {"const": "active"}}),
                _event("restored"),
            ),
            refuses=(*GUARDED, "source_unavailable"),
        ),
        _action(
            "object.erase",
            "Remove every retained payload of an object, when a retention decision from outside names the policy it is bound to.",
            inputs=(REVISION, *CLAIM),
            asks=(ERASURE,),
            steps=(
                ERASURE["step"],
                _guard(_present("decision.policy"), "not_decided"),
                LOOKED,
                OWN_CLAIM,
            ),
            conditions={
                "erased": ("object.lifecycle", "bool", {"const": False}),
                **AT_REVISION,
                **CLAIMED,
                "policy": ("object.policy", "string", {"var": "decision.policy"}),
            },
            writes=(
                (
                    "object",
                    [
                        lifecycle,
                        _slot("payload", "opaque", optional=True),
                        _slot("retained", "int", optional=True),
                    ],
                    {"lifecycle": {"const": "erased"}},  # what is left out is absent
                ),
                _event("erased"),
            ),
            refuses=(*GUARDED, "policy_differs"),
        ),
        _action(
            "object.claim",
            "Give the caller the next fence of an object nobody else holds. It is no permission to change the object.",
            inputs=(_slot("claim_id", "string"), _slot("ttl_seconds", "int")),
            values=(_slot("ttl_seconds", "int"),),
            conditions={
                "erased": ("object.lifecycle", "bool", {"const": False}),
                "claimed": ("claim.active", "bool", {"const": False}),
            },
            writes=(
                (
                    "claim",
                    [_slot("claim_id", "string"), _slot("holder", "string")],
                    {**_var("claim_id"), "holder": {"var": "input.principal"}},
                ),
            ),
            refuses=("not_found", "wrong_lifecycle", "claim_refused"),
            made=(_slot("fence", "int"),),
        ),
        *(
            _action(
                f"object.{name}",
                statement,
                inputs=(*CLAIM, *more),
                steps=(LOOKED, OWN_CLAIM),
                values=more,
                conditions=CLAIMED,
                writes=(
                    (
                        "claim",
                        [_slot("holder", "string")],
                        {"holder": {"var": "input.principal"}},
                    ),
                ),
                refuses=("not_found", "claim_refused"),
            )
            for name, statement, more in (
                (
                    "renew",
                    "Move the end of the caller's own claim. Its fence stays.",
                    (_slot("ttl_seconds", "int"),),
                ),
                (
                    "release",
                    "End the caller's own claim. Its fence is not given out again.",
                    (),
                ),
            )
        ),
        _next_event(),
    ]
    return {d["operation"]["ref"]: d for d in found}


def _next_event() -> Document:
    """The journal as a consumer reads it: one event after the other, by its number in its space."""
    fields = [
        _slot("object_id", "string", optional=True),
        _slot("revision", "int", optional=True),
        _slot("kind", "string", optional=True),
    ]
    document = _action(
        "object.next_event",
        "The event with this number in its space.",
        writes=(),
        refuses=(),
    )
    names = ("tenant", "space", "seq")
    sorts = dict(zip(names, ("string", "string", "int"), strict=True))
    sources = {
        "tenant": ("context", "tenant_ref"),
        "space": ("request", "space"),
        "seq": ("request", "seq"),
    }
    return {
        **document,
        "inputs": [
            _slot(n, sorts[n], **{"from": of, "path": [path]})
            for n, (of, path) in sources.items()
        ],
        "ports": [
            {
                "port_ref": STORE,
                "operations": [
                    {
                        "operation": "read_event",
                        "class": "read",
                        "parameters": [_slot(n, sorts[n], role="value") for n in names],
                        "outcomes": [
                            {
                                "outcome": "looked_up",
                                "class": "returned",
                                "fields": fields,
                            },
                            LOOK["outcomes"][1],
                        ],
                    }
                ],
            }
        ],
        "steps": [
            {
                "read": {
                    "name": "event",
                    "port_ref": STORE,
                    "operation": "read_event",
                    "arguments": _var(*names),
                    "outcome_map": LOOKED["read"]["outcome_map"],
                }
            },
            _guard(
                {
                    "op": "and",
                    "args": [_present(f"event.{f['name']}") for f in fields],
                },
                "none_yet",
            ),
        ],
        "finish": {"outcome": "read"},
        "effects": [],
        "outcomes": [
            _outcome("invalid_request", "refusal"),
            _outcome("store_unavailable", "unavailable"),
            _outcome("none_yet", "refusal"),
            {
                "id": "read",
                "class": "success",
                "contract": "result",
                "result": {
                    "record": {f["name"]: {"var": f"event.{f['name']}"} for f in fields}
                },
            },
        ],
        "idempotency": {"mode": "none"},
    }

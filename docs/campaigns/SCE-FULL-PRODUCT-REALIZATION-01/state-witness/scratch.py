"""Turns a copy of l9-state into the witness: all 13 actions generated, from the contracts in this folder.

usage: python scratch.py <copy of l9-state@d8b5c31d> <checkout of Quantum-L9/.github> [<name of a broken rule>]

with the compiler on the path, and then, in the copy (a git repository, its changes committed after the lock):

    l9-semantic-compiler product-lock --topology product-topology.yaml --repository-spec repository-spec.yaml
        --workflow-spec workflow-spec.yaml --authority-root <.github> --authority-revision <AUTHORITY>
        --conformance-root <l9-conformance> --conformance-revision d3d06f32e986619b676430e5dc1924a47dffb8d1
        --output semantics.lock.yaml
    l9-semantic-compiler node-build --source-root . --authority-root <.github>
        --target-binding l9.binding/python-gate-node@2 --output-dir <node>

What it changes in the copy, and nothing else is changed by hand:

1. The contracts say ``authoritative``, because the compiler generates from nothing else. Only the owner of l9-state can
   say that in earnest. Here they stay candidates.
2. Each action gets the structure of its request, derived from the JSON Schema that l9-state publishes.
3. Five ports with their adapters stand in the topology and in the objects of the node.
4. The Gate module registers no action, and the service object that it served is no longer built.
5. ``authority/`` is that of the Foundation the lock names.
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

import yaml

from l9_semantic_compiler.passes.structural_requirements import (
    IR_TRANSITION,
    structural_requirements_digest,
)

AUTHORITY = "d00784301547a2e3fd97ff2fbb36b22093d7deff"
STATE = "d8b5c31d260876be270ced6d538fa31055c16d47"
HERE = Path(__file__).parent
CREATE, GET, MOVE = "state.create", "state.get", "state.transition"
REQUESTS = {
    **{
        f"state.{verb}": f"State{verb.capitalize()}Request"
        for verb in ("create", "transition", "tombstone", "restore", "claim", "renew")
    },
    "state.get": "StateReadRequest",
    "state.release": "StateReleaseRequest",
    "state.ack": "StateAckRequest",
    "state.list": "StateListRequest",
    "state.events": "StateEventReadRequest",
    "state.history": "StateHistoryRequest",
    "state.operation.inspect": "StateOperationInspectRequest",
}
# Port -> the class of its adapter in behavior_ports.py, and what of l9-state it is built with.
PORTS = {
    "Records": ("StateRecords", "store"),
    "ScopeDecisions": ("ScopeDecisions", "scope_policy"),
    "ContractAdmission": ("ContractAdmission", "catalog"),
    "Issuance": ("Issuance", "store"),
    "Cursors": ("Cursors", "cursor_codec"),
}
# A keyword of JSON Schema -> its name in the structure of a contract.
SAME = {
    "minLength": "min_length",
    "maxLength": "max_length",
    "pattern": "pattern",
    "minimum": "minimum",
    "maximum": "maximum",
    "maxProperties": "max_properties",
    "minItems": "min_items",
    "maxItems": "max_items",
}


def structure(schema: dict[str, Any]) -> dict[str, Any]:
    """One published schema in the grammar of a structure document. An unknown keyword is an error."""
    known = {
        *SAME,
        *("type", "properties", "required", "additionalProperties", "items"),
        *("const", "enum", "dependentRequired"),
        *("$schema", "$id", "title", "description"),
    }
    assert set(schema) <= known, schema
    if "const" in schema:
        return {"const": schema["const"]}
    if "enum" in schema:
        return {"enum": list(schema["enum"])}
    out = {
        "type": schema["type"],
        **{n: schema[k] for k, n in SAME.items() if k in schema},
    }
    if schema["type"] == "array":
        out["items"] = structure(schema["items"])
    if schema["type"] == "object":
        out |= {
            "properties": {
                k: structure(v) for k, v in schema.get("properties", {}).items()
            },
            "required": list(schema.get("required", [])),
            "additional_properties": schema.get("additionalProperties", True),
        }

    def has(name: str) -> dict[str, Any]:
        return {
            "type": "object",
            "properties": {name: {"type": "any"}},
            "required": [name],
            "additional_properties": True,
        }

    pairs = [
        {"when": has(name), "then": has(other)}
        for name, others in schema.get("dependentRequired", {}).items()
        for other in others
    ]
    return {"all_of": [out, *pairs]} if pairs else out


# ── one rule broken ──────────────────────────────────────────────────────────

Actions = dict[str, dict[str, Any]]


def _const(value: Any) -> dict[str, Any]:
    return {"const": value}


def _var(name: str) -> dict[str, Any]:
    return {"var": name}


def _op(name: str, *args: Any) -> dict[str, Any]:
    return {"op": name, "args": list(args)}


ALWAYS, NEVER = (_op(o, _const(1), _const(1)) for o in ("eq", "ne"))


def _step(
    actions: Actions, action: str, kind: str, found: Callable[[Any], bool]
) -> Any:
    return next(
        s[kind] for s in actions[action]["steps"] if kind in s and found(s[kind])
    )


def _derive(actions: Actions, action: str, name: str) -> Any:
    return _step(actions, action, "derive", lambda s: s["name"] == name)


def _guards(actions: Actions, action: str, **otherwise: str) -> list[Any]:
    found = [
        s["guard"]
        for s in actions[action]["steps"]
        if "guard" in s and s["guard"]["otherwise"] == otherwise
    ]
    assert found, (action, otherwise)
    return found


def _open(guard: Any) -> None:
    guard["require"] = _op("or", ALWAYS, guard["require"])


def _effect(actions: Actions, action: str, name: str | None = None) -> Any:
    effects = actions[action]["effects"]
    return effects[0] if name is None else next(e for e in effects if e["id"] == name)


def _answer(actions: Actions, action: str, name: str) -> Any:
    outcomes = actions[action]["outcomes"]
    return next(o for o in outcomes if o["id"] == name)["result"]["record"]


def _dated(actions: Actions, action: str, instant: str) -> None:
    """Every receipt of *action* is dated by another clock."""
    for outcome in actions[action]["outcomes"]:
        said = outcome["result"].get("record", {})
        if "issued_at" in said:
            said["issued_at"] = _var(instant)


def _unfenced(actions: Actions, action: str) -> None:
    for name in ("claim_id", "fencing_token"):
        del _effect(actions, action)["arguments"][name]


def _any_source(actions: Actions) -> None:
    for step in actions["state.restore"]["steps"]:
        if "guard" in step and "input.source_revision" in str(step):
            _open(step["guard"])


def _any_cursor(code: str, *wanted: str) -> Callable[[Actions], None]:
    def change(actions: Actions) -> None:
        for action in wanted:
            for guard in _guards(actions, action, outcome=code):
                if "opened.of_" in str(guard):
                    _open(guard)

    return change


BROKEN: dict[str, Callable[[Actions], Any]] = {
    # the first four actions
    "key": lambda a: _open(_guards(a, CREATE, outcome="key_mismatch")[0]),
    "scope": lambda a: [
        _open(_guards(a, x, outcome="scope_forbidden")[0]) for x in (CREATE, GET)
    ],
    "collision": lambda a: _guards(a, CREATE, outcome="collision")[0].update(
        otherwise={"outcome": "replayed"}
    ),
    "refusal": lambda a: _effect(a, CREATE, "refuse_schema_not_admitted")["writes"][0][
        "fields"
    ]["body"]["record"].update(reason_codes={"list": [_const("INVALID_REQUEST")]}),
    "digest": lambda a: _derive(a, CREATE, "state_digest")["value"]["of"][
        "record"
    ].update(lifecycle=_const("open")),
    "tombstone": lambda a: _open(_guards(a, GET, outcome="not_found")[1]),
    "erased": lambda a: _answer(a, GET, "read_erased").update(
        payload_status=_const("present")
    ),
    "revision": lambda a: _effect(a, CREATE)["writes"][0]["fields"]["state_ref"][
        "record"
    ].update(revision=_const(1)),
    "unknown": lambda a: _answer(a, CREATE, "undecided").update(
        retry_class=_const("same_operation")
    ),
    "fence": lambda a: _unfenced(a, MOVE),
    "held": lambda a: _effect(a, MOVE)["arguments"].update(
        expected_state_digest=_var("state_digest")
    ),
    "step": lambda a: _derive(a, MOVE, "next_revision").update(
        value=_op("add", _var("input.expected_revision"), _const(2))
    ),
    "missing": lambda a: _answer(a, "state.operation.inspect", "nothing_found").update(
        status=_const("found")
    ),
    "exists": lambda a: _answer(a, CREATE, "already_exists").update(
        status=_const("refused")
    ),
    # the other nine
    "tombstone_digest": lambda a: _derive(a, "state.tombstone", "state_digest")[
        "value"
    ]["of"]["record"].update(lifecycle=_const("active")),
    "tombstone_event": lambda a: _effect(a, "state.tombstone")["writes"][1]["fields"][
        "body"
    ]["record"].update(event_kind=_const("transitioned")),
    "restore_source": _any_source,
    "restore_payload": lambda a: _derive(a, "state.restore", "state_digest")["value"][
        "of"
    ]["record"].update(payload=_var("source.schema_ref")),
    "restore_fence": lambda a: _unfenced(a, "state.restore"),
    "restore_reason": lambda a: _guards(
        a, "state.restore", effect="refuse_object_already_exists"
    )[0].update(otherwise={"effect": "refuse_revision_conflict"}),
    "claim_fence": lambda a: _derive(a, "state.claim", "next_fence").update(
        value=_op("add", _var("current.highest_fence"), _const(2))
    ),
    "claim_end": lambda a: _answer(a, "state.claim", "done").update(
        expires_at=_var("new.claim_instant")
    ),
    "claim_clock": lambda a: _dated(a, "state.claim", "new.instant"),
    "renew_end": lambda a: _effect(a, "state.renew")["writes"][-1]["fields"]["body"][
        "record"
    ].update(expires_at=_var("new.claim_instant")),
    "renew_fence": lambda a: _effect(a, "state.renew")["arguments"].update(
        fencing_token=_const(1)
    ),
    "release_status": lambda a: _answer(
        a, "state.release", "ended_claim_holder_mismatch"
    ).update(status=_const("conflict")),
    "release_clock": lambda a: _dated(a, "state.release", "new.claim_instant"),
    "ack_ahead": lambda a: _guards(a, "state.ack", outcome="cursor_ahead")[0][
        "require"
    ]["args"].__setitem__(1, ALWAYS),
    "ack_retry": lambda a: _answer(a, "state.ack", "ack_regression").update(
        retry_class=_const("later")
    ),
    "list_resume": lambda a: _derive(a, "state.list", "resume_seq").update(
        value=_op(
            "ite",
            {"op": "is_present", "var": "opened.resume_seq"},
            _var("journal.high_water_seq"),
            _var("journal.high_water_seq"),
        )
    ),
    "list_after": lambda a: _step(
        a, "state.list", "read", lambda s: s["name"] == "found"
    )["arguments"].pop("after_object_id"),
    "events_new": lambda a: _guards(a, "state.events", outcome="resync")[0]["require"][
        "args"
    ].__setitem__(1, NEVER),
    "events_next": lambda a: _derive(a, "state.events", "position").update(
        value=_op(
            "ite",
            {"op": "is_present", "var": "found.last_seq"},
            _var("start"),
            _var("start"),
        )
    ),
    "history_gap": lambda a: _open(_guards(a, "state.history", outcome="gone")[0]),
    "history_end": lambda a: _guards(a, "state.history", outcome="whole")[0].update(
        require=_op("le", _var("position"), _var("found.latest_revision"))
    ),
    "cursor_scope": _any_cursor(
        "cursor_scope_mismatch",
        *("state.list", "state.events", "state.history", "state.ack"),
    ),
    "cursor_consumer": _any_cursor(
        "cursor_consumer_mismatch", "state.list", "state.events", "state.ack"
    ),
    "cursor_filter": _any_cursor("cursor_invalid", "state.list"),
    "cursor_object": _any_cursor("cursor_invalid", "state.history"),
    "own_consumer": lambda a: [
        _open(_guards(a, x, outcome="scope_forbidden")[1])
        for x in ("state.list", "state.events", "state.ack")
    ],
}


# ── the copy ─────────────────────────────────────────────────────────────────


def _sha(raw: bytes) -> str:
    return "sha256:" + hashlib.sha256(raw).hexdigest()


def _dump(value: Any) -> bytes:
    return yaml.safe_dump(value, sort_keys=False, width=200).encode()


def _without_handlers(text: str) -> str:
    """The Gate module, registering no action."""
    for action in REQUESTS:
        handler = rf'    @register_handler\("{re.escape(action)}"\)\n.*?(?=    @register_handler|\ndef )'
        text, count = re.subn(handler, "", text, flags=re.S)
        assert count == 1, action
    text, count = re.subn(
        r"\) -> None:\n\ndef ", ") -> None:\n    return None\n\n\ndef ", text
    )
    assert count == 1, "bind_handlers has nothing left to do"
    return re.sub(rf"    (?:{'|'.join(REQUESTS.values())}),\n", "", text)


def write(root: Path, github: Path, broken: str | None) -> None:
    for path in sorted((root / "authority").iterdir()):
        shown = ["git", "-C", str(github), "show", f"{AUTHORITY}:semantics/{path.name}"]
        path.write_bytes(subprocess.run(shown, capture_output=True, check=True).stdout)
    actions = {a: yaml.safe_load((HERE / f"{a}.yaml").read_text()) for a in REQUESTS}
    for document in actions.values():
        document["contract"]["status"] = "authoritative"
    if broken is not None:
        BROKEN[broken](actions)
    topology = yaml.safe_load((root / "product-topology.yaml").read_text())
    repository = yaml.safe_load((root / "repository-spec.yaml").read_text())
    surfaces = repository["source_surfaces"]["authoritative"]["state_domain"]
    runtime = repository["node_runtime"]
    topology["contracts"]["behavior"] = []
    declared = {a["id"]: a for a in topology["interfaces"]["actions"]}
    assert set(declared) == set(actions)
    for folder in ("behavior", "structure"):
        (root / "contracts" / folder).mkdir()
    for action, document in actions.items():
        raw, ref = _dump(document), document["contract"]["ref"]
        behavior = f"contracts/behavior/{action}.yaml"
        (root / behavior).write_bytes(raw)
        topology["contracts"]["behavior"].append({"ref": ref, "digest": _sha(raw)})
        declared[action]["behavior_contract_ref"] = ref
        artifact = f"contracts/schemas/{REQUESTS[action]}.schema.json"
        source = (root / artifact).read_bytes()
        shape = {
            "schema": "l9.structural-requirements-ir/v1",
            "contract": {
                "ref": declared[action]["contract_ref"],
                "owner": "l9-state",
                "source": {
                    "artifact": artifact,
                    "locator": "$",
                    "revision": STATE,
                    "digest": _sha(source),
                },
            },
            "root": structure(json.loads(source)),
            "definitions": {},
            "unresolved": [],
            "provenance": {
                "ir_transition": dict(IR_TRANSITION),
                "operations": ["derivation"],
                "authoring": "candidate_formalization",
            },
        }
        shape["structural_requirements_digest"] = structural_requirements_digest(shape)
        structured = f"contracts/structure/{action}.yaml"
        (root / structured).write_bytes(_dump(shape))
        surfaces += [
            {
                "path": behavior,
                "semantic_role": "behavior_contract",
                "coordinate": ref,
            },
            {"path": structured, "semantic_role": "contract_structure"},
        ]
    for name, (adapter, given) in PORTS.items():
        port, realized = (f"urn:l9:state:{k}:{name}:1.0" for k in ("port", "adapter"))
        contract = f"urn:l9:state:contract:{name}Port:1.0"
        schema = {
            "$schema": "https://json-schema.org/draft/2020-12/schema",
            "$id": contract,
            "title": f"{name}Port",
            "type": "object",
        }
        (root / f"contracts/schemas/{name}Port.schema.json").write_text(
            json.dumps(schema, indent=2) + "\n"
        )
        source = "src/l9_state/behavior_ports.py"
        topology["ports"]["outbound"].append(
            {
                "port_ref": port,
                "name": adapter,
                "role": "behavior_port",
                "contract_refs": [contract],
                "implementation_ref": f"{source}::{adapter}",
            }
        )
        topology["adapters"]["integration"].append(
            {
                "adapter_ref": realized,
                "name": f"{adapter}Adapter",
                "realizes_port": port,
                "implementation_ref": f"{source}::{adapter}Adapter",
            }
        )
        runtime["objects"].append(
            {
                "id": f"behavior_{adapter.lower()}",
                "adapter_ref": realized,
                "call": f"{source}::{adapter}Adapter",
                "args": [{"ref": given}],
            }
        )
    # Every action has generated behavior, so no module of the product serves the Gate port any more.
    inbound = "urn:l9:state:port:GateActions:1.0"
    for port in topology["ports"]["inbound"]:
        if port["port_ref"] == inbound:
            del port["implementation_ref"]
    for adapters in topology["adapters"].values():
        for entry in adapters:
            if isinstance(entry, dict) and entry.get("realizes_port") == inbound:
                del entry["implementation_ref"]
    del runtime["inbound"][inbound]
    runtime["objects"] = [o for o in runtime["objects"] if o["id"] != "service"]
    for module in ("behavior_ports.py", "receipt_commits.py"):
        shutil.copy(HERE / module, root / "src/l9_state" / module)
    gate = root / "src/l9_state/bindings/gate.py"
    gate.write_text(_without_handlers(gate.read_text()))
    raw = _dump(topology)
    (root / "product-topology.yaml").write_bytes(raw)
    repository["product_binding"]["topology"]["digest"] = _sha(raw)
    (root / "repository-spec.yaml").write_bytes(_dump(repository))


if __name__ == "__main__":
    write(Path(sys.argv[1]), Path(sys.argv[2]), *(sys.argv[3:] or [None]))

"""python-gate-node@1 ``action_request_contract``: generated request validation.

The admitted binding maps every action's request contract to
``handler_request_validation_against_the_declared_contract``. That is the one place where the
binding itself determines generated behavior beyond the composition root, and before this the
renderer emitted nothing for it. Validation is determined only where the declared request
contract is a target-owned JSON Schema verified by the target-contract closure; a contract in any
other form is refused by name, never built without the validation the binding requires.

Three things are proven: the lowering decision on its own; the real Content-to-Record specimen,
whose custom-format contracts name no executable validation semantics; and the generated code
itself, executed exactly as rendered (lifted from the module's AST) against State's request.
"""

from __future__ import annotations

import ast
import asyncio
import inspect
import json
import types
from pathlib import Path

import pytest
import yaml
from test_birth_ready import STATE_RUNTIME, _declared
from test_birth_ready import _compile as _compile_state

from l9_semantic_compiler.engine.errors import LoweringUnavailable
from l9_semantic_compiler.passes.python_node import (
    REQUEST_CONTRACT_MAP,
    lower_request_contracts,
)
from l9_semantic_compiler.product.compiler import target_json_schema_documents

MAPS = {
    REQUEST_CONTRACT_MAP: "handler_request_validation_against_the_declared_contract"
}
REF = "urn:demo:Request:1.0"
PART = "urn:demo:Part:1.0"
REQUEST = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "$id": REF,
    "type": "object",
    "required": ["id"],
    "properties": {"id": {"type": "string"}, "part": {"$ref": PART}},
    "additionalProperties": False,
}
PART_SCHEMA = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "$id": PART,
    "type": "object",
    "required": ["n"],
    "properties": {"n": {"type": "integer"}},
}


def _action(contract=REF, ref="demo.create"):
    return {"action_ref": ref, "request_contract_ref": contract}


# ─────────────────────────────────────────────────────────────────────────────
# The lowering decision
# ─────────────────────────────────────────────────────────────────────────────


def test_a_binding_without_the_map_requires_no_validation():
    assert lower_request_contracts([_action()], {}, {}) == ([], [], False)


def test_a_json_schema_contract_and_its_ref_closure_are_carried():
    pairs, closure, registry = lower_request_contracts(
        [_action()], MAPS, {REF: REQUEST, PART: PART_SCHEMA}
    )
    assert pairs == [["demo.create", REF]]
    assert [s["$id"] for s in closure] == sorted([REF, PART])
    assert registry is True


def test_a_same_document_ref_needs_no_registry():
    local = dict(
        REQUEST, properties={"id": {"$ref": "#/$defs/id"}}, **{"$defs": {"id": {}}}
    )
    _, closure, registry = lower_request_contracts([_action()], MAPS, {REF: local})
    assert [s["$id"] for s in closure] == [REF]
    assert registry is False


def test_a_contract_that_is_not_a_json_schema_refuses_by_name():
    with pytest.raises(LoweringUnavailable) as caught:
        lower_request_contracts([_action()], MAPS, {})
    diagnostics = caught.value.diagnostics
    assert diagnostics["binding_map"] == REQUEST_CONTRACT_MAP
    assert diagnostics["actions"] == [
        {
            "action_ref": "demo.create",
            "request_contract_ref": REF,
            "missing": "a target-owned JSON Schema document whose $id is this contract",
        }
    ]
    assert "Quantum-L9/.github" in diagnostics["owner"]


def test_a_ref_outside_the_verified_contracts_refuses():
    with pytest.raises(LoweringUnavailable) as caught:
        lower_request_contracts([_action()], MAPS, {REF: REQUEST})
    (entry,) = caught.value.diagnostics["actions"]
    assert entry["missing"] == f"$ref {PART!r} resolves to no verified target contract"


def test_content_to_record_request_contracts_name_no_executable_validation():
    """The real specimen: its five contracts are digest-bound files of a custom format."""
    root = Path(__file__).parent / "specimens" / "content-to-record"
    spec = yaml.safe_load((root / "repository-spec.yaml").read_text())
    schemas = target_json_schema_documents(spec, root)
    assert schemas == {}
    topology = yaml.safe_load((root / "product-topology.yaml").read_text())
    actions = [
        {"action_ref": a["id"], "request_contract_ref": a["contract_ref"]}
        for a in topology["interfaces"]["actions"]
    ]
    with pytest.raises(LoweringUnavailable) as caught:
        lower_request_contracts(actions, MAPS, schemas)
    assert [e["request_contract_ref"] for e in caught.value.diagnostics["actions"]] == [
        "urn:l9:content-to-record:CreateRequest:1.0"
    ]


# ─────────────────────────────────────────────────────────────────────────────
# The generated code, executed as rendered
# ─────────────────────────────────────────────────────────────────────────────

_GENERATED = {
    "REQUEST_CONTRACTS",
    "CONTRACT_SCHEMAS",
    "_SCHEMAS",
    "_REGISTRY",
    "RequestContractViolation",
    "_request_validator",
    "_validated",
}


@pytest.fixture(scope="module")
def generated(tmp_path_factory):
    """The validation definitions of the rendered State composition module, executed alone."""
    node = _compile_state(
        _declared(tmp_path_factory.mktemp("rv"), runtime=STATE_RUNTIME)
    )
    (source,) = [
        a.content
        for a in node.plan.artifacts
        if a.relative_path.endswith("/composition.py")
    ]
    tree = ast.parse(source)
    kept = [
        n
        for n in tree.body
        if (isinstance(n, (ast.FunctionDef, ast.ClassDef)) and n.name in _GENERATED)
        or (
            isinstance(n, (ast.Assign, ast.AnnAssign))
            and getattr(
                n.targets[0] if isinstance(n, ast.Assign) else n.target, "id", None
            )
            in _GENERATED
        )
        or (isinstance(n, (ast.Import, ast.ImportFrom)) and _stdlib_or_validator(n))
    ]
    namespace: dict = {}
    exec(
        compile(ast.Module(body=kept, type_ignores=[]), "composition", "exec"),
        namespace,
    )
    assert _GENERATED <= set(namespace)
    return namespace


def _stdlib_or_validator(node):
    names = (
        [node.module]
        if isinstance(node, ast.ImportFrom)
        else [a.name for a in node.names]
    )
    return all(
        str(n).split(".")[0]
        in {"__future__", "functools", "inspect", "collections", "typing", "jsonschema"}
        for n in names
    )


def _create_request():
    return {
        "contract_version": "1.0",
        "object_id": "obj-1",
    }


def test_every_state_action_is_wrapped_with_its_exact_contract(generated):
    contracts = dict(generated["REQUEST_CONTRACTS"])
    assert contracts["state.create"] == "urn:l9:state:StateCreateRequest:1.0"
    assert set(contracts.values()) == set(generated["_SCHEMAS"])


def test_the_wrapper_keeps_the_handler_signature_the_sdk_dispatches_on(generated):
    def handler(org, payload):
        return {"status": "completed"}

    wrapped = generated["_validated"](
        "state.get", "urn:l9:state:StateReadRequest:1.0", handler
    )
    assert list(inspect.signature(wrapped).parameters) == ["org", "payload"]


def test_an_invalid_request_is_refused_before_the_handler_runs(generated):
    calls = []

    def handler(org, payload):
        calls.append(payload)
        return {"status": "completed"}

    wrapped = generated["_validated"](
        "state.create", "urn:l9:state:StateCreateRequest:1.0", handler
    )
    with pytest.raises(generated["RequestContractViolation"]) as caught:
        wrapped("org-1", {"object_id": 7, "unexpected": True})
    # Typed, and a ValueError: never an opaque internal error in the SDK's runtime classifier.
    assert isinstance(caught.value, ValueError)
    assert caught.value.contract_ref == "urn:l9:state:StateCreateRequest:1.0"
    assert any(e.startswith("object_id: ") for e in caught.value.errors)
    assert calls == []


def test_a_valid_request_reaches_the_handler_and_async_is_preserved(generated):
    schema = generated["_SCHEMAS"]["urn:l9:state:StateCreateRequest:1.0"]
    validator = generated["_request_validator"]("urn:l9:state:StateCreateRequest:1.0")
    payload = _example(schema)
    assert list(validator.iter_errors(payload)) == []

    async def handler(packet):
        return {"status": "completed", "seen": packet.payload}

    wrapped = generated["_validated"](
        "state.create", "urn:l9:state:StateCreateRequest:1.0", handler
    )
    packet = types.SimpleNamespace(payload=payload)
    result = asyncio.run(wrapped(packet))
    assert result == {"status": "completed", "seen": payload}


def test_a_handler_that_takes_no_request_cannot_be_wrapped(generated):
    with pytest.raises(TypeError, match="accepts no request"):
        generated["_validated"](
            "state.create", "urn:l9:state:StateCreateRequest:1.0", lambda: {}
        )


def _example(schema):
    """A minimal instance built only from the schema's own required fields and constraints."""
    out = {}
    for name in schema.get("required", []):
        prop = schema["properties"][name]
        if "const" in prop:
            out[name] = prop["const"]
        elif "enum" in prop:
            out[name] = prop["enum"][0]
        elif prop.get("type") == "string" and prop.get("pattern") == "^[a-f0-9]{64}$":
            out[name] = "0" * 64
        elif prop.get("type") == "string":
            out[name] = "a" * max(1, prop.get("minLength", 1))
        elif prop.get("type") == "integer":
            out[name] = max(0, prop.get("minimum", 0))
        elif prop.get("type") == "object":
            out[name] = {}
        else:
            pytest.skip(f"no minimal example for {name}: {json.dumps(prop)}")
    return out

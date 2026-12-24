"""``l9.binding/python-behavior@1``: one behavior contract lowered to one Python module (docs/adr/0019).

Every expected value is written by hand: the six specimens' examples were written with the contracts by
their author, and each test of a binding map states what the map says. Nothing here computes an
expectation with the generator or with a second interpreter.
"""

from __future__ import annotations

import ast
import asyncio
import copy
import hashlib
import inspect
import json
import struct
import sys
import types
from collections.abc import Iterator, Mapping
from pathlib import Path
from typing import Any, NamedTuple

import pytest
import yaml
from behavior_lowering import BINDING, SCHEMA, lower
from synthetic_behavior_node import SPECIMENS, document
from test_python_node_lint import _assert_core_preset_accepts, _lay_out

from l9_semantic_compiler.engine.errors import (
    LoweringUnavailable,
    RenderFailed,
    SemanticCompilerError,
)
from l9_semantic_compiler.passes import behavior_contract as bc
from l9_semantic_compiler.passes import behavior_runtime as runtime
from l9_semantic_compiler.passes import python_behavior as pb

ROOT = Path(__file__).resolve().parents[1]
SPECIMEN_NAMES = [
    entry["document"].removesuffix(".yaml")
    for entry in yaml.safe_load((SPECIMENS / "index.yaml").read_text())["specimens"]
]


def _payload(found: dict[str, Any], function: str = "behavior") -> dict[str, Any]:
    return pb.lower_python_behavior(
        found,
        function=function,
        product_ref="example.product",
        contract_ref=found["contract"]["ref"],
        contract_digest="sha256:" + "0" * 64,
    )


def _module(found: dict[str, Any]) -> dict[str, Any]:
    """The rendered module, executed; its names."""
    source, function = lower(found)
    assert function == "behavior"
    names: dict[str, Any] = {"__name__": "generated_behavior"}
    exec(compile(source, "<b>", "exec"), names)
    return names


# ── the specimens, executed against their hand-written examples ──────────────


class _ScriptedPort:
    """Answers the calls of one example in order and compares each with what the example states."""

    def __init__(self, port_ref: str, operations: set[str], script: list[dict]) -> None:
        for name in operations:
            setattr(self, name, self._answer(port_ref, name, script))

    @staticmethod
    def _answer(port_ref: str, name: str, script: list[dict]):
        async def method(**arguments: Any) -> Any:
            call = script.pop(0)
            assert (call["port_ref"], call["operation"]) == (port_ref, name)
            expected = dict(call["arguments"])
            if "writes" in call:
                expected["writes"] = tuple(
                    (w["record"], w["fields"]) for w in call["writes"]
                )
            assert _same(arguments, expected)
            # Parameters and write fields come in their declared order.
            assert list(arguments) == list(expected)
            for (_, found), (_, fields) in zip(
                arguments.get("writes", ()), expected.get("writes", ()), strict=True
            ):
                assert list(found) == list(fields)
            if "raises" in call:
                raise RuntimeError(call["raises"])
            answer = call["answer"]
            return answer["outcome"], answer["fields"]

        return method


def _same(found: Any, expected: Any) -> bool:
    """Equal in value and type: True is not 1 and 1.0 is not 1."""
    if type(found) is not type(expected):
        return False
    if isinstance(found, dict):
        return found.keys() == expected.keys() and all(
            _same(found[k], expected[k]) for k in found
        )
    if isinstance(found, (list, tuple)):
        return len(found) == len(expected) and all(
            _same(a, b) for a, b in zip(found, expected, strict=True)
        )
    return found == expected


def _examples() -> list[Any]:
    out = []
    for name in SPECIMEN_NAMES:
        pack = yaml.safe_load((SPECIMENS / f"{name}.examples.yaml").read_text())
        out += [
            pytest.param(name, example, id=f"{name}-{example['id']}")
            for example in pack["examples"]
        ]
    return out


@pytest.fixture(scope="module")
def specimen_modules() -> dict[str, dict[str, Any]]:
    return {name: _module(document(name)) for name in SPECIMEN_NAMES}


@pytest.mark.parametrize(("name", "example"), _examples())
def test_each_example_of_each_specimen_runs_as_written(specimen_modules, name, example):
    found = document(name)
    example = copy.deepcopy(example)
    script = list(example.get("calls") or [])
    ports = {
        p["port_ref"]: _ScriptedPort(
            p["port_ref"], {o["operation"] for o in p["operations"]}, script
        )
        for p in found["ports"]
    }
    accepted = {
        "request": example.get("request"),
        "context": example.get("context"),
        "ports": ports,
    }
    wanted = pb.callable_parameters(found)
    before = copy.deepcopy((accepted["request"], accepted["context"]))
    result = specimen_modules[name]["behavior"](**{k: accepted[k] for k in wanted})
    if found["ports"]:
        result = asyncio.run(result)
    assert script == []
    assert result._asdict() == example["expect"]
    assert _same(result.value, example["expect"]["value"])
    if "value_json" in example:
        text = json.dumps(result.value, separators=(",", ":"), ensure_ascii=False)
        assert text == example["value_json"]
    # The module mutates nothing it received.
    assert (accepted["request"], accepted["context"]) == before


# ── one map at a time ────────────────────────────────────────────────────────

_SORTED = {"optional": False, "nullable": False}


def _input(name: str, sort: str, **more: Any) -> dict[str, Any]:
    return {
        "name": name,
        "from": "request",
        "path": [name],
        "sort": sort,
        **_SORTED,
        **more,
    }


def _guard(require: Any, otherwise: str) -> dict[str, Any]:
    return {"guard": {"require": require, "otherwise": {"outcome": otherwise}}}


def _var(name: str) -> dict[str, str]:
    return {"var": name}


def _op(operator: str, *args: Any) -> dict[str, Any]:
    return {"op": operator, "args": list(args)}


def _present(name: str) -> dict[str, str]:
    return {"op": "is_present", "var": name}


def _null(name: str) -> dict[str, str]:
    return {"op": "is_null", "var": name}


def _pure(inputs: list[dict], result: Any, steps: list[dict] = (), **more: Any) -> dict:
    """A public surface without ports: ``done`` returns {"v": result}; ``no`` is a guard's refusal."""
    outcomes = [
        {
            "id": "done",
            "class": "success",
            "contract": "result",
            "result": {"record": {"v": result}},
        },
        {
            "id": "invalid",
            "class": "refusal",
            "contract": "problem",
            "reason_code": "INVALID",
            "result": {"record": {"code": {"const": "INVALID"}}},
        },
    ]
    if any("guard" in s or "undigestible" in s.get("derive", {}) for s in steps):
        outcomes.append(
            {
                "id": "no",
                "class": "refusal",
                "contract": "problem",
                "reason_code": "NO",
                "result": {"record": {"code": {"const": "NO"}}},
            }
        )
    return {
        "schema": "l9.behavior-contract/v1",
        "contract": {
            "ref": "example.behavior/pure@1",
            "owner": "example/owner",
            "status": "authoritative",
            "statement": "A witness of one map.",
            "source": {"artifact": "a", "locator": "l", "revision": "r"},
        },
        "operation": {
            "kind": "public_programmatic_surface",
            "ref": "pure",
            "request_contract_ref": "example.contract/pure@1",
            "result_contract_ref": "example.contract/pure@1",
            "problem_contract_ref": "example.contract/problem@1",
        },
        "enums": [{"id": "color", "values": ["red", "blue"]}],
        "inputs": inputs,
        "ports": [],
        "invalid_input": "invalid",
        "steps": list(steps),
        "finish": {"outcome": "done"},
        "effects": [],
        "outcomes": outcomes,
        "idempotency": {"mode": "none"},
        "unresolved": [],
        **more,
    }


def _run(found: dict[str, Any], request: Any) -> Any:
    return _module(found)["behavior"](request=request)


def _judge(require: Any, inputs: list[dict], *requests: Any) -> list[str]:
    """The outcome a guard on *require* selects for each request."""
    found = _pure(inputs, {"const": 1}, [_guard(require, "no")])
    module = _module(found)
    return [module["behavior"](request=r).outcome for r in requests]


X, Y = _input("x", "int"), _input("y", "int")
IX, IY = _var("input.x"), _var("input.y")


def test_the_callable_has_the_mapped_form(specimen_modules):
    for name, module in specimen_modules.items():
        found = document(name)
        signature = inspect.signature(module["behavior"])
        assert all(p.kind is p.KEYWORD_ONLY for p in signature.parameters.values())
        assert list(signature.parameters) == pb.callable_parameters(found)
        assert inspect.iscoroutinefunction(module["behavior"]) is bool(found["ports"])
        assert module["Outcome"]._fields == (
            "outcome",
            "outcome_class",
            "reason_code",
            "contract",
            "value",
        )
    assert pb.callable_parameters(document("order.perform")) == [
        "request",
        "context",
        "ports",
    ]
    assert pb.callable_parameters(document("coverage.judge")) == ["request"]


class _Unreadable:
    @property
    def read_receipt(self) -> Any:
        raise RuntimeError("no attribute")


@pytest.mark.parametrize(
    "ports",
    [
        {},
        {"example.port/slot-store": None},
        {"example.port/slot-store": object()},
        {"example.port/slot-store": types.SimpleNamespace(read_receipt=1)},
        {"example.port/slot-store": _Unreadable()},
    ],
    ids=["no-port", "null-port", "no-method", "not-callable", "raises-when-read"],
)
def test_a_missing_port_or_method_raises_before_the_inputs_are_bound(
    specimen_modules, ports
):
    called = []

    class Store:
        async def read_receipt(self, **_: Any) -> Any:
            called.append(1)

    behavior = specimen_modules["slot.reconcile"]["behavior"]
    with pytest.raises(TypeError):
        asyncio.run(behavior(request={"operation_id": 1}, context={}, ports=ports))
    # With the method in place the same request is refused, still without a call.
    ports = {"example.port/slot-store": Store()}
    found = asyncio.run(behavior(request={"operation_id": 1}, context={}, ports=ports))
    assert found.outcome == "invalid_request" and called == []


_SORT_CASES = {
    "bool": ([True, False], [0, 1, "true", 1.0]),
    "int": (
        [0, -3, 2**64 - 1, 1 - 2**64],
        [True, 1.0, "1", 2**64, -(2**64), 10**5000],
    ),
    "string": (["", "é", "\U0001f600"], [1, "\ud800", b"a", ["a"]]),
    "color": (["red", "blue"], ["green", "Red", 1]),
    "digest": (["a" * 64, "sha256:" + "0" * 64], ["A" * 64, "a" * 63, "a" * 64 + "\n"]),
    "opaque": (
        [True, 1, 1.5, "a", [1, {"a": None}], {}, {"a": [2**64 - 1]}],
        [
            float("nan"),
            float("inf"),
            (1,),
            {1: 2},
            {"a": {1}},
            ["\udc00"],
            {"\udc00": 1},
            object(),
            {"a": [2**64]},
            types.MappingProxyType({}),
        ],
    ),
}


@pytest.mark.parametrize("sort", _SORT_CASES)
def test_each_sort_check_accepts_and_refuses_as_mapped(sort):
    accepted, refused = _SORT_CASES[sort]
    behavior = _module(_pure([_input("x", sort)], IX))["behavior"]
    for value in accepted:
        assert _same(behavior(request={"x": value}).value, {"v": value})
    for value in refused:
        assert behavior(request={"x": value}).outcome == "invalid"
    assert behavior(request={"x": None}).outcome == "invalid"
    assert behavior(request={}).outcome == "invalid"


def _deep(levels: int, value: Any = None) -> Any:
    """*levels* containers inside each other, lists and dicts by turns."""
    for level in range(levels):
        value = [value] if level % 2 else {"a": value}
    return value


def test_an_opaque_value_is_bounded_in_depth_and_size():
    behavior = _module(_pure([_input("x", "opaque")], IX))["behavior"]

    def outcome(value: Any) -> str:
        return behavior(request={"x": value}).outcome

    assert (outcome(_deep(128)), outcome(_deep(129))) == ("done", "invalid")
    assert (outcome(_deep(127, [])), outcome(_deep(128, []))) == ("done", "invalid")
    assert outcome(_deep(100_000)) == "invalid"
    cyclic: list[Any] = []
    cyclic.append(cyclic)
    assert outcome(cyclic) == "invalid"
    # The value itself counts, and a value used twice counts twice.
    assert (outcome([0] * 999_999), outcome([0] * 1_000_000)) == ("done", "invalid")
    shared = [0] * 499_998
    assert outcome([shared, shared]) == "done"
    assert outcome([shared, [*shared, 0]]) == "done"
    assert outcome([shared, [*shared, 0, 0]]) == "invalid"
    # Exponential reuse stops at the limit instead of walking 2^100 values.
    doubled: list[Any] = []
    for _ in range(100):
        doubled = [doubled, doubled]
    assert outcome(doubled) == "invalid"


def test_a_port_answer_has_wider_limits_than_an_input(specimen_modules):
    """What a document stored, an input inside a larger record, can always be read again."""
    assert runtime._INPUT_LIMITS == (128, 1_000_000)
    assert runtime._ANSWER_LIMITS == (1_024, 16_000_000)

    def outcome(receipt: Any) -> str:
        port = _Store(("looked_up", {"receipt": receipt}))
        return _reconcile(specimen_modules["slot.reconcile"], port).outcome

    assert outcome(_deep(1_024)) == outcome([0] * 1_000_000) == "decided"
    assert outcome(_deep(1_025)) == outcome([0] * 16_000_000) == "store_unavailable"


def test_the_size_counts_the_value_and_each_member_and_no_key():
    value = {"a": [1, 2], "b": {"c": None}}
    assert runtime._is_json(value, (2, 6))
    assert not runtime._is_json(value, (2, 5))
    assert not runtime._is_json(value, (1, 6))
    assert runtime._is_json(0, (0, 1)) and not runtime._is_json([], (0, 1))


def test_an_input_path_is_absent_behind_a_missing_or_null_member():
    entry = _input("x", "int", path=["a", "b"], optional=True)
    behavior = _module(_pure([entry], IX))["behavior"]
    assert behavior(request={"a": {"b": 1}}).value == {"v": 1}
    for request in ({}, {"a": None}, {"a": {}}, None):
        assert behavior(request=request).value == {}
    proxy = types.MappingProxyType({"a": {"b": 1}})
    for request in ({"a": 1}, {"a": []}, {"a": {"b": None}}, [], "a", proxy):
        assert behavior(request=request).outcome == "invalid"


class _Context(Mapping):
    """A context that is no dict and refuses every key but the ones it is told to give."""

    def __init__(self, **given: Any) -> None:
        self.given = given

    def __getitem__(self, name: str) -> Any:
        if name == "budget_ms":
            raise AssertionError("no input names this field")
        return self.given[name]

    def __iter__(self) -> Iterator[str]:
        raise AssertionError("the context is not iterated")

    def __len__(self) -> int:
        raise AssertionError("the context is not measured")


def test_the_context_is_any_mapping_and_only_named_fields_are_read(specimen_modules):
    behavior = specimen_modules["slot.reconcile"]["behavior"]

    def outcome(context: Any) -> str:
        port = _Store(("looked_up", {}))
        ports = {"example.port/slot-store": port}
        request = {"operation_id": "op"}
        return asyncio.run(
            behavior(request=request, context=context, ports=ports)
        ).outcome

    for context in (
        _Context(tenant_ref="t"),
        types.MappingProxyType({"tenant_ref": "t"}),
        {"tenant_ref": "t", "budget_ms": object()},
    ):
        assert outcome(context) == "still_undecided"
    for context in (_Context(), {}, None, [("tenant_ref", "t")]):
        assert outcome(context) == "invalid_request"


def test_absent_and_null_stay_distinct_through_a_record():
    entry = _input("x", "string", optional=True, nullable=True)
    behavior = _module(_pure([entry], IX))["behavior"]
    assert behavior(request={}).value == {}
    assert behavior(request={"x": None}).value == {"v": None}
    states = _judge(_present("input.x"), [entry], {}, {"x": None}, {"x": "a"})
    assert states == ["no", "done", "done"]
    states = _judge(_null("input.x"), [entry], {}, {"x": None}, {"x": "a"})
    assert states == ["no", "done", "no"]
    states = _judge(_op("not", _null("input.x")), [entry], {}, {"x": None}, {"x": "a"})
    assert states == ["done", "no", "done"]


@pytest.mark.parametrize(
    ("operator", "expected"),
    [
        ("lt", ["done", "no", "no"]),
        ("le", ["done", "done", "no"]),
        ("gt", ["no", "no", "done"]),
        ("ge", ["no", "done", "done"]),
        ("eq", ["no", "done", "no"]),
        ("ne", ["done", "no", "done"]),
    ],
)
def test_each_comparison(operator, expected):
    requests = [{"x": 1, "y": 2}, {"x": 2, "y": 2}, {"x": 3, "y": 2}]
    assert _judge(_op(operator, IX, IY), [X, Y], *requests) == expected


def test_and_or_not_follow_their_truth_tables():
    p, q = _input("x", "bool"), _input("y", "bool")
    table = [{"x": a, "y": b} for a in (False, True) for b in (False, True)]
    assert _judge(_op("and", IX, IY), [p, q], *table) == ["no", "no", "no", "done"]
    assert _judge(_op("or", IX, IY), [p, q], *table) == ["no", "done", "done", "done"]
    assert _judge(_op("not", IX), [p], {"x": False}, {"x": True}) == ["done", "no"]
    assert _judge(_op("not", _op("not", IX)), [p], {"x": True}) == ["done"]


def test_and_or_and_ite_stop_before_an_operand_that_is_not_defined():
    """Each second operand would raise on an absent integer if it were evaluated."""
    maybe = _input("x", "int", optional=True)
    positive = _op("gt", IX, {"const": 0})
    requests = ({}, {"x": 1}, {"x": -1})
    found = _judge(_op("and", _present("input.x"), positive), [maybe], *requests)
    assert found == ["no", "done", "no"]
    absent = _op("not", _present("input.x"))
    assert _judge(_op("or", absent, positive), [maybe], *requests) == [
        "done",
        "done",
        "no",
    ]
    chosen = _op("ite", _present("input.x"), IX, {"const": -7})
    module = _module(_pure([maybe], chosen))
    assert [module["behavior"](request=r).value["v"] for r in requests] == [-7, 1, -1]


def test_sums_are_exact_and_unbounded():
    total = _op("add", IX, IY, {"const": 1})
    # The bound is for integers that are read.
    largest = 2**64 - 1
    found = _run(_pure([X, Y], total), {"x": largest, "y": largest})
    assert found.value["v"] == 2**65 - 1
    left = _op("sub", _op("sub", IX, IY), {"const": 1})
    assert _run(_pure([X, Y], left), {"x": 10, "y": 3}).value["v"] == 6
    right = _op("sub", IX, _op("sub", IY, {"const": 1}))
    assert _run(_pure([X, Y], right), {"x": 10, "y": 3}).value["v"] == 8


def test_a_boolean_is_compared_with_a_boolean_constant():
    flag = _input("x", "bool")
    for operator, constant, expected in (
        ("eq", True, ["no", "done"]),
        ("ne", True, ["done", "no"]),
        ("eq", False, ["done", "no"]),
    ):
        for args in ((IX, {"const": constant}), ({"const": constant}, IX)):
            requests = ({"x": False}, {"x": True})
            assert _judge(_op(operator, *args), [flag], *requests) == expected
            negated = _op("not", _op(operator, *args))
            assert _judge(negated, [flag], *requests) == expected[::-1]


def test_strings_and_enums_compare_by_code_point_without_normalization():
    text = _input("x", "string")
    composed = _op("eq", IX, {"const": "\u00e9"})
    assert _judge(composed, [text], {"x": "\u00e9"}, {"x": "e\u0301"}) == ["done", "no"]
    red = _op("eq", IX, {"sym": "red", "sort": "color"})
    colored = _input("x", "color")
    assert _judge(red, [colored], {"x": "red"}, {"x": "blue"}) == ["done", "no"]


def test_values_are_new_and_carried_values_are_the_received_objects():
    carried = {"deep": [1.0]}
    result = {
        "list": [_var("input.x"), {"const": None}, {"record": {"n": {"const": -1}}}]
    }
    found = _run(_pure([_input("x", "opaque")], result), {"x": carried})
    assert found.value == {"v": [carried, None, {"n": -1}]}
    assert found.value["v"][0] is carried


def test_the_members_of_a_record_are_in_code_point_order():
    """Whatever order the document writes; a received object keeps its own."""
    written = {
        "\U0001f600": {"const": 1},
        "b": _var("input.x"),
        "\ue000": {"const": 2},
        "B": {"record": {"z": {"const": 3}, "a": _op("add", {"const": 1}, IY)}},
    }
    received = {"z": 1, "a": 2}
    inputs = [_input("x", "opaque"), Y]
    found = _run(_pure(inputs, {"record": written}), {"x": received, "y": 1})
    value = found.value["v"]
    assert list(value) == ["B", "b", "\ue000", "\U0001f600"]
    assert list(value["B"]) == ["a", "z"] and value["B"] == {"a": 2, "z": 3}
    assert value["b"] is received and list(received) == ["z", "a"]


def test_guard_order_is_meaning():
    steps = [
        _guard(_op("gt", IX, {"const": 0}), "no"),
        _guard(_op("gt", IY, {"const": 0}), "late"),
    ]
    found = _pure([X, Y], {"const": 1}, steps)
    found["outcomes"].append(
        {
            "id": "late",
            "class": "refusal",
            "contract": "problem",
            "reason_code": "LATE",
            "result": {"record": {"code": {"const": "LATE"}}},
        }
    )
    module = _module(found)
    assert module["behavior"](request={"x": 0, "y": 0}).reason_code == "NO"
    assert module["behavior"](request={"x": 1, "y": 0}).reason_code == "LATE"


# ── digests ──────────────────────────────────────────────────────────────────


def _digest(
    canonicalization: str, encoding: str, value: Any, *, refusable: bool
) -> dict:
    derive = {
        "name": "identity",
        "sort": "digest",
        "value": {
            "op": "digest",
            "canonicalization": canonicalization,
            "encoding": encoding,
            "of": value,
        },
    }
    if refusable:
        derive["undigestible"] = {"outcome": "no"}
    return _pure([_input("x", "opaque")], _var("identity"), [{"derive": derive}])


# value -> (RFC 8785 text, canonical_json text); None where RFC 8785 refuses the value.
_DISCRIMINATING = [
    (1.0, "1", "1.0"),
    (1e-7, "1e-7", "1e-07"),
    (1e21, "1e+21", "1e+21"),
    (1e16, "10000000000000000", "1e+16"),
    (-0.0, "0", "-0.0"),
    ({"\ue000": 1, "\U0001f600": 2}, '{"\U0001f600":2,"\ue000":1}', '{"\ue000":1,"\U0001f600":2}'),
    (2**53 - 1, "9007199254740991", "9007199254740991"),
    (2**53, None, "9007199254740992"),
    ([{"a": -(2**53)}], None, '[{"a":-9007199254740992}]'),
    ("\u2028\x7f\x1f\"\\/é", '"\u2028\x7f\\u001f\\"\\\\/é"', '"\u2028\x7f\\u001f\\"\\\\/é"'),
    ([True, None, {}], "[true,null,{}]", "[true,null,{}]"),
]  # fmt: skip


@pytest.mark.parametrize(("value", "exact", "canonical"), _DISCRIMINATING)
def test_each_canonicalization_is_the_one_the_document_names(value, exact, canonical):
    def hexdigest(text: str) -> str:
        return hashlib.sha256(text.encode()).hexdigest()

    bare = _run(_digest("rfc8785", "bare", IX, refusable=True), {"x": value})
    if exact is None:
        assert bare.outcome == "no"
    else:
        assert bare.value == {"v": hexdigest(exact)}
    plain = _digest("projection_engine_canonical_json", "prefixed", IX, refusable=False)
    assert _run(plain, {"x": value}).value == {"v": "sha256:" + hexdigest(canonical)}


def _receipt_digest(canonicalization: str, levels: int) -> dict[str, Any]:
    """slot.reconcile returning the digest of its stored receipt inside *levels* records."""
    found = document("slot.reconcile")
    value: Any = _var("prior.receipt")
    for _ in range(levels):
        value = {"record": {"r": value}}
    derive = _digest(canonicalization, "bare", value, refusable=False)["steps"][0]
    if canonicalization == "rfc8785":
        derive["derive"]["undigestible"] = {"outcome": "still_undecided"}
    found["steps"].append(derive)
    (decided,) = [o for o in found["outcomes"] if o["id"] == "decided"]
    decided["result"]["record"]["receipt"] = _var("identity")
    return found


@pytest.mark.parametrize("canonicalization", bc.CANONICALIZATIONS)
def test_the_deepest_admitted_value_is_digested_at_the_default_recursion_limit(
    monkeypatch, canonicalization
):
    """1024 containers of a stored value inside the deepest record a document can build."""
    levels = (bc.MAX_DEPTH - 8) // 2
    module = _module(_receipt_digest(canonicalization, levels))
    stored: Any = 0
    for _ in range(512):
        stored = {"a": [stored]}
    expected = '{"r":' * levels + '{"a":[' * 512 + "0" + "]}" * 512 + "}" * levels
    assert sys.getrecursionlimit() == 1000
    # Without the C encoder json.dumps recurses in Python; no result may depend on which one runs.
    monkeypatch.setattr(json.encoder, "c_make_encoder", None)
    found = _reconcile(module, _Store(("looked_up", {"receipt": stored})))
    identity = hashlib.sha256(expected.encode()).hexdigest()
    assert (found.outcome, found.value["receipt"]) == ("decided", identity)


def test_canonical_json_is_the_bytes_of_json_dumps():
    """The binding names json.dumps; the carried form differs from it only in needing no recursion."""
    values = [value for value, _, _ in _DISCRIMINATING] + [
        {"b": [1, {"z": None, "a": True}], "a": {}, "": []},
        [[], [[]], {}, "", False, -1, 2**70, 0.1, 5e-324, 1.7976931348623157e308],
        {chr(point): point for point in (0, 9, 10, 31, 34, 47, 92, 127, 233, 0x1F600)},
    ]
    for value in values:
        text = json.dumps(
            value, sort_keys=True, separators=(",", ":"), ensure_ascii=False
        )
        assert runtime._canonical_json(value) == text.encode()


def test_an_absent_member_is_left_out_of_a_digested_record():
    found = _digest(
        "rfc8785",
        "bare",
        {"record": {"b": {"const": "x"}, "a": _var("input.n")}},
        refusable=False,
    )
    found["inputs"] = [_input("n", "string", optional=True, nullable=True)]
    for request, text in (
        ({}, '{"b":"x"}'),
        ({"n": None}, '{"a":null,"b":"x"}'),
        ({"n": "y"}, '{"a":"y","b":"x"}'),
    ):
        expected = hashlib.sha256(text.encode()).hexdigest()
        assert _run(copy.deepcopy(found), request).value == {"v": expected}


# RFC 8785 appendix B: IEEE 754 bits -> ECMAScript form.
_APPENDIX_B = {
    "0000000000000000": "0",
    "8000000000000000": "0",
    "0000000000000001": "5e-324",
    "8000000000000001": "-5e-324",
    "7fefffffffffffff": "1.7976931348623157e+308",
    "ffefffffffffffff": "-1.7976931348623157e+308",
    "4340000000000000": "9007199254740992",
    "c340000000000000": "-9007199254740992",
    "4430000000000000": "295147905179352830000",
    "44b52d02c7e14af5": "9.999999999999997e+22",
    "44b52d02c7e14af6": "1e+23",
    "44b52d02c7e14af7": "1.0000000000000001e+23",
    "444b1ae4d6e2ef4e": "999999999999999700000",
    "444b1ae4d6e2ef4f": "999999999999999900000",
    "444b1ae4d6e2ef50": "1e+21",
    "3eb0c6f7a0b5ed8c": "9.999999999999997e-7",
    "3eb0c6f7a0b5ed8d": "0.000001",
    "41b3de4355555553": "333333333.3333332",
    "41b3de4355555554": "333333333.33333325",
    "41b3de4355555555": "333333333.3333333",
    "41b3de4355555556": "333333333.3333334",
    "41b3de4355555557": "333333333.33333343",
    "becbf647612f3696": "-0.0000033333333333333333",
    "43143ff3c1cb0959": "1424953923781206.2",
}


def test_numbers_have_the_form_of_rfc_8785_appendix_b():
    for bits, text in _APPENDIX_B.items():
        (value,) = struct.unpack(">d", bytes.fromhex(bits))
        assert runtime._rfc8785(value).decode() == text


def test_the_rfc_8785_object_example():
    """RFC 8785 section 3.2.2 to 3.2.4, input and canonical bytes."""
    value = json.loads(
        '{"numbers":[333333333.33333329,1E30,4.50,2e-3,0.000000000000000000000000001],'
        '"string":"\\u20ac$\\u000F\\u000aA\'\\u0042\\u0022\\u005c\\\\\\"\\/",'
        '"literals":[null,true,false]}'
    )
    assert runtime._rfc8785(value).decode() == (
        '{"literals":[null,true,false],'
        '"numbers":[333333333.3333333,1e+30,4.5,0.002,1e-27],'
        '"string":"€$\\u000f\\nA\'B\\"\\\\\\\\\\"/"}'
    )
    keys = {
        "\u20ac": 1,
        "\r": 2,
        "\ufb33": 3,
        "1": 4,
        "\U0001f600": 5,
        "\x80": 6,
        "\u00f6": 7,
    }
    # The key order of section 3.2.3.
    assert list(json.loads(runtime._rfc8785(keys)).values()) == [2, 4, 6, 7, 1, 5, 3]


def test_the_carried_digest_vectors_are_reproduced():
    vectors = json.loads(
        (
            ROOT / "tests/specimens/l9-state-711da68/fixtures/DIGEST_VECTORS.json"
        ).read_text()
    )["vectors"]
    assert len(vectors) == 12
    for vector in vectors:
        value = vector.get("input") or {
            "action": vector["action"],
            "domain_request": vector["domain_request_without_operation_id"],
        }
        assert runtime._rfc8785(value).decode() == vector["canonical_utf8"]
        assert runtime._sha256(runtime._rfc8785(value)) == vector["sha256"]


def test_a_module_carries_the_serializer_only_when_its_document_needs_it(
    specimen_modules,
):
    assert "_rfc8785" in specimen_modules["slot.revise"]
    assert "_canonical_json" in specimen_modules["coverage.judge"]
    for name in ("order.prepare", "coverage.judge", "slot.reconcile"):
        assert "_rfc8785" not in specimen_modules[name]
    assert "hashlib" not in specimen_modules["order.prepare"]


# ── the port call ────────────────────────────────────────────────────────────


class _Store:
    """Answers ``read_receipt`` with one value, or raises it."""

    def __init__(self, answer: Any) -> None:
        self.answer, self.calls = answer, 0

    async def read_receipt(self, *, tenant: str, operation_id: str) -> Any:
        self.calls += 1
        if isinstance(self.answer, BaseException):
            raise self.answer
        return self.answer


def _reconcile(module: dict[str, Any], port: Any) -> Any:
    return asyncio.run(
        module["behavior"](
            request={"operation_id": "op"},
            context={"tenant_ref": "t"},
            ports={"example.port/slot-store": port},
        )
    )


_UNANSWERED = [
    None,
    "looked_up",
    ["looked_up", {}],
    ("looked_up",),
    ("looked_up", {}, 1),
    ("other", {}),
    (1, {}),
    (["looked_up"], {}),
    ("looked_up", []),
    ("looked_up", types.MappingProxyType({})),
    ("looked_up", {"receipt": {"n": 2**64}}),
    ("looked_up", {"receipt": None}),
    ("looked_up", {"receipt": (1,)}),
    ("looked_up", {"receipt": float("nan")}),
    ValueError("lost"),
    ExceptionGroup("several", [ValueError("lost")]),
]


@pytest.mark.parametrize("answer", _UNANSWERED, ids=repr)
def test_an_unanswered_read_is_its_first_unavailable_outcome(specimen_modules, answer):
    port = _Store(answer)
    found = _reconcile(specimen_modules["slot.reconcile"], port)
    assert found.outcome == "store_unavailable" and port.calls == 1


def test_a_returned_field_the_operation_does_not_declare_is_not_read(specimen_modules):
    port = _Store(("looked_up", {"receipt": {"a": 1}, "extra": float("nan")}))
    found = _reconcile(specimen_modules["slot.reconcile"], port)
    assert found.value == {
        "operation_id": "op",
        "decided": True,
        "receipt": {"a": 1},
    }


def test_a_cancellation_passes_through(specimen_modules):
    with pytest.raises(asyncio.CancelledError):
        _reconcile(specimen_modules["slot.reconcile"], _Store(asyncio.CancelledError()))


class _Answer(NamedTuple):
    outcome: str
    fields: dict[str, Any]


class _Awaitable:
    def __await__(self) -> Iterator[Any]:
        yield from asyncio.sleep(0).__await__()
        return "looked_up", {"receipt": 7}


@types.coroutine
def _generated() -> Any:
    yield from asyncio.sleep(0).__await__()
    return "looked_up", {"receipt": 7}


@pytest.mark.parametrize(
    "answer",
    [
        lambda: ("looked_up", {"receipt": 7}),
        lambda: _Answer("looked_up", {"receipt": 7}),
        _Awaitable,
        _generated,
    ],
    ids=["at-once", "named-tuple", "awaitable-object", "generator-coroutine"],
)
def test_what_a_method_may_return(specimen_modules, answer):
    """Awaited exactly when ``inspect.isawaitable`` holds; the answer is any tuple of two items."""

    class Store:
        def read_receipt(self, **_: Any) -> Any:
            return answer()

    assert _reconcile(specimen_modules["slot.reconcile"], Store()).value["receipt"] == 7


def test_the_absent_sentinel_never_reaches_a_port_or_a_result(specimen_modules):
    """The optional budget is left out of the call and not passed as anything."""
    received: list[dict[str, Any]] = []

    class Port:
        async def read_intent(self, **_: Any) -> Any:
            fields = {"state": "prepared", "units": 1, "call_identity": "c"}
            return "found", fields

        async def is_current(self, **_: Any) -> Any:
            return "decided", {"current": True}

        async def perform(self, **arguments: Any) -> Any:
            received.append(arguments)
            return "rejected", {}

    port = Port()
    refs = [p["port_ref"] for p in document("order.perform")["ports"]]
    found = asyncio.run(
        specimen_modules["order.perform"]["behavior"](
            request={"order_id": "o"},
            context={"tenant_ref": "t", "principal_ref": "p"},
            ports={ref: port for ref in refs},
        )
    )
    assert received == [{"call_identity": "c", "units": 1}]
    assert found.value == {"code": "FULFILLER_REJECTED", "order_id": "o"}


# ── the module as an artifact ────────────────────────────────────────────────


def test_every_generated_module_passes_the_core_ruff_preset(tmp_path):
    artifacts = {
        f"src/generated/{name.replace('.', '_')}.py": pb.render_python_behavior(
            _payload(document(name), name.replace(".", "_"))
        )
        for name in SPECIMEN_NAMES
    }
    long = "a_name_that_is_long_enough_to_make_the_formatter_split_a_line"
    wide = _pure(
        [_input(long, "int", optional=True), _input("t", "string")],
        {"list": [{"const": "漢字" * 30}, _op("add", {"const": 1}, {"const": 2})]},
        [
            _guard(
                _op(
                    "or",
                    _op("not", _present(f"input.{long}")),
                    _op(
                        "and",
                        _op("gt", _var(f"input.{long}"), {"const": 0}),
                        _op("ne", _var("input.t"), {"const": "漢字" * 12}),
                    ),
                ),
                "no",
            )
        ],
    )
    artifacts["src/generated/wide.py"] = pb.render_python_behavior(_payload(wide))
    for kind in _DEEPEST:
        name = kind.replace("-", "_")
        artifacts[f"src/generated/{name}.py"] = lower(_deepest(kind))[0].encode()
    artifacts["src/generated/__init__.py"] = b""
    _assert_core_preset_accepts(_lay_out(tmp_path, artifacts), "generated")


def test_every_carried_helper_passes_the_core_ruff_preset(tmp_path):
    """The whole of behavior_runtime.py, printed by the emitter, not only what a specimen uses."""
    tree = ast.parse(Path(runtime.__file__).read_text())
    text = pb._emit_module(tree, frozenset())
    artifacts = {
        "src/generated/helpers.py": text.encode(),
        "src/generated/__init__.py": b"",
    }
    _assert_core_preset_accepts(_lay_out(tmp_path, artifacts), "generated")
    # The same statements; only the imports are ordered.
    assert sorted(map(ast.dump, ast.parse(text).body)) == sorted(
        map(ast.dump, tree.body)
    )


@pytest.mark.parametrize("name", SPECIMEN_NAMES)
def test_the_emitted_source_is_the_built_ast_and_byte_stable(name):
    payload = _payload(document(name))
    built = ast.fix_missing_locations(pb.behavior_module(payload))
    emitted = ast.parse(pb.render_python_behavior(payload))
    # ast.unparse is the independent reference: re-parsing it fills what a built ast leaves unset.
    reference = ast.parse(ast.unparse(built))
    assert sorted(map(ast.dump, emitted.body)) == sorted(map(ast.dump, reference.body))
    assert pb.render_python_behavior(payload) == pb.render_python_behavior(
        _payload(document(name))
    )


def test_a_module_imports_only_the_standard_library_and_nothing_that_reads_the_world():
    allowed = {
        "__future__",
        "collections.abc",
        "hashlib",
        "inspect",
        "json",
        "math",
        "re",
        "typing",
    }
    for name in SPECIMEN_NAMES:
        tree = ast.parse(pb.render_python_behavior(_payload(document(name))))
        imported = {
            alias.name if isinstance(node, ast.Import) else node.module
            for node in ast.walk(tree)
            if isinstance(node, (ast.Import, ast.ImportFrom))
            for alias in node.names
        }
        assert imported <= allowed
        called = {
            node.func.id
            for node in ast.walk(tree)
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
        }
        assert not called & {"open", "exec", "eval", "print", "__import__", "globals"}
        assert not any(
            isinstance(n, (ast.Global, ast.Nonlocal)) for n in ast.walk(tree)
        )


def test_product_text_only_ever_becomes_a_constant():
    hostile = '"""); import os; os.system("x") #\n{}\\'
    found = _pure([_input("x", "string", path=[hostile])], {"const": hostile})
    # A coordinate holds no control character; everything else of the text is as hostile there.
    found["operation"]["ref"] = found["contract"]["ref"] = hostile.replace("\n", " ")
    result = _run(found, {hostile: "a"})
    assert result.value == {"v": hostile}
    tree = ast.parse(pb.render_python_behavior(_payload(found)))
    assert not any("os" in ast.dump(n) for n in tree.body if isinstance(n, ast.Import))


def test_local_names_never_collide():
    """Inputs, a derived name, a builtin, a keyword and a name the module itself uses."""
    inputs = [_input(n, "int") for n in ("class", "dict", "json", "l", "answer", "x_y")]
    names = [i["name"] for i in inputs]
    steps = [
        {
            "derive": {
                "name": n,
                "sort": "int",
                "value": _op("add", _var(f"input.{n}"), {"const": 1}),
            }
        }
        for n in [*names, "input_class"]
        if n != "input_class"
    ]
    steps.append(
        {"derive": {"name": "input_class", "sort": "int", "value": _var("input.class")}}
    )
    found = _pure(inputs, {"list": [_var(n) for n in [*names, "input_class"]]}, steps)
    request = {n: i for i, n in enumerate(names)}
    assert _run(found, request).value == {"v": [1, 2, 3, 4, 5, 6, 0]}


_DEEPEST = ("record", "list", "ite", "add", "not", "and-or")


def _deepest(kind: str) -> dict[str, Any]:
    """A document that fills the depth limit with one construct."""
    levels = (bc.MAX_DEPTH - 6) // 2
    value: Any = {"const": 1}
    if kind in ("record", "list"):
        for _ in range(levels):
            value = {kind: {"r": value} if kind == "record" else [value]}
        return _pure([], value)
    if kind == "ite":
        for _ in range(levels):
            value = _op("ite", {"const": True}, value, {"const": 0})
        return _pure([], value)
    if kind == "add":
        for _ in range(levels):
            value = _op("add", {"const": 1}, value)
        return _pure([], value)
    require: Any = _op("eq", {"const": 1}, {"const": 1})
    for level in range(levels - 1):
        if kind == "not":
            require = _op("not", require)
        else:
            require = _op("or" if level % 2 else "and", {"const": True}, require)
    return _pure([], {"const": 1}, [_guard(require, "no")])


@pytest.mark.parametrize("kind", _DEEPEST)
def test_the_deepest_document_is_lowered_at_the_default_recursion_limit(kind):
    found = _deepest(kind)
    assert sys.getrecursionlimit() == 1000
    result = _module(found)["behavior"]()
    assert result.outcome in ("done", "no")
    if kind == "add":
        assert result.value == {"v": (bc.MAX_DEPTH - 6) // 2 + 1}


# ── what fails closed ────────────────────────────────────────────────────────


def test_the_black_box_entry_refuses_what_a_build_refuses():
    source, function = lower(document("slot.revise"))
    assert f"async def {function}(" in source
    broken = document("slot.revise")
    broken["finish"] = {"outcome": "nowhere"}
    candidate = document("slot.revise")
    candidate["contract"]["status"] = "candidate"
    incomplete = document("slot.revise")
    incomplete["unresolved"].append({"obligation": "o", "reason": "r", "owner": "w/o"})
    deep = document("slot.revise")
    deep["contract"]["statement"] = _deep(100_000)
    for found in (broken, candidate, incomplete, deep, {}):
        with pytest.raises(SemanticCompilerError):
            lower(found)


def test_only_the_binding_text_this_lowering_implements_is_accepted():
    pb.require_behavior_binding(BINDING)
    for edit in (
        lambda b: b["maps"]["port_call"].update(await_="twice"),
        lambda b: b["maps"]["operators"].update(add="The sum, wrapped at 2^64."),
        lambda b: b["rules"].pop(),
        lambda b: b.update(id="l9.binding/python-behavior@2"),
        lambda b: b.update(source_ir="implementation_ir"),
    ):
        amended = copy.deepcopy(BINDING)
        edit(amended)
        with pytest.raises(LoweringUnavailable):
            pb.require_behavior_binding(amended)
    with pytest.raises(LoweringUnavailable):
        pb.require_behavior_binding(None)


@pytest.mark.parametrize("place", ["operation", "parameter"])
def test_a_port_name_that_is_a_python_keyword_is_refused(place):
    found = document("slot.reconcile")
    (operation,) = found["ports"][0]["operations"]
    read = found["steps"][0]["read"]
    if place == "operation":
        operation["operation"] = read["operation"] = "yield"
    else:
        operation["parameters"][0]["name"] = "from"
        read["arguments"] = {
            "from": read["arguments"].pop("tenant"),
            **read["arguments"],
        }
    assert bc.behavior_contract_violations(found, SCHEMA) == []
    with pytest.raises(LoweringUnavailable) as refused:
        _payload(found)
    assert refused.value.diagnostics["rule"] == pb.KEYWORD_RULE


def test_another_kind_and_an_illegal_callable_name_are_refused():
    with pytest.raises(LoweringUnavailable):
        _payload({**document("slot.reconcile"), "schema": "l9.behavior-contract/v2"})
    with pytest.raises(RenderFailed):
        _payload(document("slot.reconcile"), "not a name")


_OPERATION = {
    "operation": "put",
    "class": "commit",
    "parameters": [
        {"name": "key", "optional": False},
        {"name": "note", "optional": True},
    ],
}


@pytest.mark.parametrize(
    ("source", "problem"),
    [
        ("async def put(self, *, key, writes, note=None): ...", None),
        ("def put(self, key, writes, note=None): ...", None),
        ("def put(self, /, key, *, writes, note=None): ...", None),
        ("def get(self): ...", "defines 0 methods put"),
        ("def put(self, *, key, note=None): ...", "takes ['key', 'note']"),
        ("def put(self, *, key, writes, note=None, more=1): ...", "'more'"),
        ("def put(self, *, key, writes, note): ...", "no default for optional"),
        ("def put(self, key, writes, note): ...", "no default for optional"),
        ("def put(self, **kwargs): ...", "variable parameters"),
        ("def put(self, *args, key, writes, note=None): ...", "variable parameters"),
        ("def put(self, key, /, writes, note=None): ...", "positional-only"),
        ("def put(*, key, writes, note=None): ...", "no receiver"),
        ("@wrapped\n    def put(self, *, key, writes, note=None): ...", "is decorated"),
        ("put = other", "defines 0 methods put"),
    ],
)
def test_an_adapter_class_must_fit_the_generated_call(tmp_path, source, problem):
    (tmp_path / "a.py").write_text(f"class Adapter:\n    {source}\n")
    found = pb.adapter_problem(tmp_path, "a.py::Adapter", [_OPERATION])
    assert found is None if problem is None else problem in found
    assert "no top-level class" in pb.adapter_problem(tmp_path, "a.py::Other", [])
    assert "no top-level class" in pb.adapter_problem(tmp_path, "a.py", [])


def test_a_result_that_is_neither_a_record_nor_a_replay_is_seen():
    assert all(pb.returns_only_records(document(n)) for n in SPECIMEN_NAMES)
    found = _pure([X], {"const": 1})
    found["outcomes"][0]["result"] = {"list": []}
    assert not pb.returns_only_records(found)

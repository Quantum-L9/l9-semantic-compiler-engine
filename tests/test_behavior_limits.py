"""Every construct of a behavior contract at the largest document its text allows (docs/adr/0019).

A valid document is lowered whatever the number of its operands, steps, members or sites, and however deep
the caller's own stack is. What an interpreter cannot hold is a typed refusal that names the place, never a
raw ``RecursionError``. The sizes are the text's: ``max_nodes`` and ``max_depth`` of the schema, reached by the
largest document of each shape that the check still accepts.
"""

from __future__ import annotations

import asyncio
import copy
import sys
from collections.abc import Callable, Iterator
from typing import Any

import pytest
from behavior_lowering import SCHEMA, lower
from synthetic_behavior_node import document
from test_python_behavior import _guard, _input, _op, _payload, _pure
from test_python_node_lint import _assert_core_preset_accepts, _lay_out

from l9_semantic_compiler.engine.canonical import digest
from l9_semantic_compiler.engine.errors import (
    LoweringUnavailable,
    RenderFailed,
    SemanticCompilerError,
)
from l9_semantic_compiler.engine.own_stack import deepest_path
from l9_semantic_compiler.passes import behavior_contract as bc
from l9_semantic_compiler.passes import python_behavior as pb

Make = Callable[[int], dict[str, Any]]
X, B = _input("x", "int"), _input("b", "bool")
MAYBE = _input("o", "int", optional=True)
IX, IB, IO = {"var": "input.x"}, {"var": "input.b"}, {"var": "input.o"}
ONE, TRUE = {"const": 1}, {"const": True}
WIDE = [ONE] * 17


def _size(value: Any) -> int:
    count, pending = 0, [value]
    while pending:
        node = pending.pop()
        count += 1
        if isinstance(node, dict):
            pending.extend(node.values())
        elif isinstance(node, list):
            pending.extend(node)
    return count


def _widest(make: Make) -> tuple[int, dict[str, Any]]:
    low, high = 1, bc.MAX_NODES
    while low < high:
        middle = (low + high + 1) // 2
        if _size(make(middle)) <= bc.MAX_NODES:
            low = middle
        else:
            high = middle - 1
    assert _size(make(low + 1)) > bc.MAX_NODES
    return low, make(low)


def _deepest(make: Make) -> tuple[int, dict[str, Any]]:
    levels = 1
    while bc._within_limits(make(levels + 1)):
        levels += 1
    return levels, make(levels)


def _nested(step: Callable[[Any], Any], value: Any) -> Callable[[int], Any]:
    def build(levels: int) -> Any:
        found = value
        for _ in range(levels):
            found = step(found)
        return found

    return build


def _returning(inputs: list[dict], step: Callable[[Any], Any], value: Any) -> Make:
    return lambda n: _pure(inputs, _nested(step, value)(n))


def _requiring(inputs: list[dict], step: Callable[[Any], Any], value: Any) -> Make:
    return lambda n: _pure(inputs, ONE, [_guard(_nested(step, value)(n), "no")])


def _derived(name: str, value: Any) -> dict[str, Any]:
    return {"derive": {"name": name, "sort": "int", "value": value}}


def _repeated_outcome(n: int) -> dict[str, Any]:
    """One outcome with a large value, selected at 2000 sites."""
    found = _pure([X], ONE, [_guard(_op("ge", IX, ONE), "no")] * 2000)
    found["outcomes"][-1]["result"] = {"list": [IX] * n}
    return found


def _repeated_effect(n: int) -> dict[str, Any]:
    found = document("order.prepare")
    require = _op("ge", {"var": "new_used"}, ONE)
    guard = {"guard": {"require": require, "otherwise": {"effect": "reserve"}}}
    found["steps"] += [guard] * n
    return found


def _reconcile() -> tuple[dict[str, Any], dict[str, Any]]:
    found = document("slot.reconcile")
    return found, found["ports"][0]["operations"][0]


def _fields(n: int) -> dict[str, Any]:
    found, operation = _reconcile()
    operation["outcomes"][0]["fields"] += [
        {"name": f"f{i}", "sort": "int", "optional": True, "nullable": True}
        for i in range(n)
    ]
    return found


def _operations(n: int) -> dict[str, Any]:
    found, operation = _reconcile()
    first = found["steps"][0]
    for i in range(n):
        declared, step = copy.deepcopy(operation), copy.deepcopy(first)
        declared["operation"] = step["read"]["operation"] = f"read_{i}"
        step["read"]["name"] = f"r{i}"
        found["ports"][0]["operations"].append(declared)
        found["steps"].append(step)
    return found


def _parameters(n: int) -> dict[str, Any]:
    found, operation = _reconcile()
    more = {"role": "value", "sort": "string", "optional": False, "nullable": False}
    operation["parameters"] += [{"name": f"p{i}", **more} for i in range(n)]
    arguments = found["steps"][0]["read"]["arguments"]
    arguments.update({f"p{i}": {"const": "a"} for i in range(n)})
    return found


def _writes(n: int) -> dict[str, Any]:
    found = document("order.prepare")
    (commit,) = [o for o in found["ports"][0]["operations"] if o["class"] == "commit"]
    field = {"name": "v", "sort": "int", "optional": False, "nullable": False}
    commit["writes"] += [{"record": f"w{i}", "fields": [field]} for i in range(n)]
    found["effects"][0]["writes"] += [
        {"record": f"w{i}", "fields": {"v": {"var": "new_used"}}} for i in range(n)
    ]
    return found


def _outcomes(n: int) -> dict[str, Any]:
    guards = [_guard(_op("ge", IX, ONE), f"o{i}") for i in range(n)]
    found = _pure([X], ONE, guards)
    (template,) = [o for o in found["outcomes"] if o["id"] == "no"]
    found["outcomes"].remove(template)
    found["outcomes"] += [{**template, "id": f"o{i}"} for i in range(n)]
    return found


def _enum(n: int) -> dict[str, Any]:
    found = _pure([_input("x", "color")], IX)
    found["enums"] = [{"id": "color", "values": [f"v{i}" for i in range(n)]}]
    return found


# Constructs that grow in number, up to max_nodes.
WIDEST: dict[str, Make] = {
    "add": lambda n: _pure([X], _op("add", IX, *[ONE] * n)),
    "add-in-a-guard": lambda n: _pure(
        [X], ONE, [_guard(_op("gt", _op("add", IX, *[ONE] * n), ONE), "no")]
    ),
    "and": lambda n: _pure([B], ONE, [_guard(_op("and", IB, *[TRUE] * n), "no")]),
    "or": lambda n: _pure([B], ONE, [_guard(_op("or", IB, *[TRUE] * n), "no")]),
    "list": lambda n: _pure([], {"list": [ONE] * n}),
    "record": lambda n: _pure([], {"record": {f"m{i}": ONE for i in range(n)}}),
    "computed-elements": lambda n: _pure([X], {"list": [_op("add", IX, ONE)] * n}),
    "guards": lambda n: _pure([X], ONE, [_guard(_op("ge", IX, ONE), "no")] * n),
    "derives": lambda n: _pure(
        [X],
        {"var": f"d{n - 1}"},
        [
            _derived(f"d{i}", _op("add", {"var": f"d{i - 1}"} if i else IX, ONE))
            for i in range(n)
        ],
    ),
    "inputs": lambda n: _pure([_input(f"i{i}", "int") for i in range(n)], {"var": "input.i0"}),
    "path": lambda n: _pure([_input("x", "int", path=["p"] * n)], IX),
    "enum-values": _enum,
    "repeated-outcome": _repeated_outcome,
    "repeated-effect": _repeated_effect,
    "outcomes": _outcomes,
    "answer-fields": _fields,
    "operations": _operations,
    "parameters": _parameters,
    "writes": _writes,
}  # fmt: skip

# Constructs that nest, up to max_depth.
DEEPEST: dict[str, Make] = {
    "record": _returning([], lambda v: {"record": {"r": v}}, ONE),
    "list": _returning([], lambda v: {"list": [v]}, ONE),
    "record-with-an-absent-member": _returning(
        [MAYBE], lambda v: {"record": {"a": IO, "z": v}}, ONE
    ),
    "add-right": _returning([X], lambda v: _op("add", ONE, v), IX),
    "add-left": _returning([X], lambda v: _op("add", v, ONE), IX),
    "wide-add-right": _returning([X], lambda v: _op("add", *WIDE, v), IX),
    "wide-add-left": _returning([X], lambda v: _op("add", v, *WIDE), IX),
    "sub-right": _returning([X], lambda v: _op("sub", ONE, v), IX),
    "sub-left": _returning([X], lambda v: _op("sub", v, ONE), IX),
    "wide-add-in-sub": _returning(
        [X], lambda v: _op("add", *WIDE, _op("sub", ONE, v)), IX
    ),
    "ite-value": _returning([X], lambda v: _op("ite", TRUE, v, ONE), IX),
    "ite-condition": _returning(
        [X], lambda v: _op("ite", _op("gt", v, ONE), ONE, IX), IX
    ),
    "wide-add-in-ite": _returning(
        [X], lambda v: _op("add", *WIDE, _op("ite", TRUE, v, ONE)), IX
    ),
    "wide-add-compared": _returning(
        [X],
        lambda v: _op("ite", _op("gt", _op("add", *WIDE, v), ONE), ONE, IX),
        IX,
    ),
    "not": _requiring([B], lambda v: _op("not", v), IB),
    "or-and": _requiring([B], lambda v: _op("or", _op("and", TRUE, v), IB), IB),
    "not-and-eq": _requiring(
        [B], lambda v: _op("not", _op("and", TRUE, _op("eq", v, IB))), IB
    ),
}


def _largest() -> Iterator[Any]:
    for name, make in WIDEST.items():
        yield pytest.param(_widest, make, id=f"widest-{name}")
    for name, make in DEEPEST.items():
        yield pytest.param(_deepest, make, id=f"deepest-{name}")


def _from_a_deep_stack(function: Callable[[], Any], left: int = 40) -> Any:
    """Call *function* with only *left* frames before the recursion limit."""

    def depth() -> int:
        frame, count = sys._getframe(), 0
        while frame is not None:
            frame, count = frame.f_back, count + 1
        return count

    def descend(levels: int) -> Any:
        return descend(levels - 1) if levels else function()

    return descend(sys.getrecursionlimit() - depth() - left)


@pytest.mark.parametrize(("largest", "make"), list(_largest()))
def test_the_largest_document_of_each_construct_is_lowered_from_a_deep_stack(
    largest, make
):
    _, found = largest(make)
    assert sys.getrecursionlimit() == 1000
    source, function = _from_a_deep_stack(lambda: lower(found))
    assert _from_a_deep_stack(lambda: bc.behavior_contract_digest(found)) == digest(
        found
    )
    names: dict[str, Any] = {"__name__": "generated"}
    exec(compile(source, "<b>", "exec"), names)
    assert callable(names[function])


def _run(found: dict[str, Any], request: Any) -> Any:
    source, function = lower(found)
    names: dict[str, Any] = {"__name__": "generated"}
    exec(compile(source, "<b>", "exec"), names)
    return names[function](request=request)


def test_the_largest_sums_are_exact():
    n, found = _widest(WIDEST["add"])
    assert n > 24_000
    assert _run(found, {"x": 2**64 - 1}).value == {"v": 2**64 - 1 + n}
    for name, value in (
        ("add-right", lambda n: 5 + n),
        ("add-left", lambda n: 5 + n),
        ("wide-add-right", lambda n: 5 + 17 * n),
        ("wide-add-left", lambda n: 5 + 17 * n),
        ("sub-left", lambda n: 5 - n),
        ("sub-right", lambda n: 5 if n % 2 == 0 else 1 - 5),
        # Each level is 17 + (1 - v).
        ("wide-add-in-sub", lambda n: 5 if n % 2 == 0 else 18 - 5),
        ("wide-add-in-ite", lambda n: 5 + 17 * n),
    ):
        levels, found = _deepest(DEEPEST[name])
        assert _run(found, {"x": 5}).value == {"v": value(levels)}, name


def test_a_sum_is_written_flat_only_when_its_chain_is_long():
    """A sum of 16 operands keeps its chain, and one of 17 does not; both give the same value."""
    for operands, flat in ((2, False), (16, False), (17, True)):
        found = _pure([X], _op("add", IX, *[ONE] * (operands - 1)))
        assert ("sum(" in lower(found)[0]) is flat
        assert _run(found, {"x": 1}).value == {"v": operands}
    # A flat sum reads no operand a condition keeps it from reading.
    guarded = _op("ite", {"op": "is_present", "var": "input.o"}, IO, ONE)
    found = _pure([MAYBE], _op("add", *WIDE, guarded))
    assert _run(found, {}).value == {"v": 18}
    assert _run(found, {"o": 3}).value == {"v": 20}


def test_an_outcome_many_sites_select_is_written_once():
    n, found = _widest(WIDEST["repeated-outcome"])
    source, _ = lower(found)
    assert source.count("return outcome_no()") == 2000
    assert source.count('outcome="no"') == 1
    assert _run(found, {"x": 0}).value == [0] * n
    assert _run(found, {"x": 1}).outcome == "done"


class _Account:
    """The order store of order.prepare: one account and one answer to its commit."""

    def __init__(self, answer: tuple[str, dict[str, Any]]) -> None:
        self.answer = answer
        self.commits: list[dict[str, Any]] = []

    async def read_account(self, *, tenant: str, account_id: str) -> Any:
        return "found", {"used": 1, "limit": 10, "generation": 1}

    async def commit_intent(self, **arguments: Any) -> Any:
        self.commits.append(arguments)
        return self.answer


def _prepare(found: dict[str, Any], answer: tuple[str, dict[str, Any]]) -> Any:
    source, function = lower(found)
    names: dict[str, Any] = {"__name__": "generated"}
    exec(compile(source, "<b>", "exec"), names)
    store = _Account(answer)
    result = asyncio.run(
        names[function](
            request={
                "order_id": "o",
                "account_id": "a",
                "units": 2,
                "session": {"generation": 1},
            },
            context={"tenant_ref": "t"},
            ports={"example.port/order-store": store},
        )
    )
    return result, store.commits


@pytest.mark.parametrize(
    ("answer", "outcome", "value"),
    [
        (("committed", {}), "prepared", {"state": "prepared", "units": 2}),
        (
            ("order_known", {"state": "performed", "units": 7}),
            "already_prepared",
            {"state": "performed", "units": 7},
        ),
    ],
)
def test_an_effect_many_sites_select_is_written_once_and_calls_once(
    answer, outcome, value
):
    """The shared form decides exactly what the inline form decides."""
    _, found = _widest(WIDEST["repeated-effect"])
    source, _ = lower(found)
    assert source.count("return await effect_reserve()") > 4000
    assert source.count("_ANSWERS_COMMIT_INTENT,") == 1
    states = document("order.prepare")["enums"][0]["values"]
    answer = (answer[0], {**answer[1]})
    if "state" in answer[1] and answer[1]["state"] not in states:
        answer[1]["state"] = value["state"] = states[-1]
    for found_ in (found, document("order.prepare")):
        result, commits = _prepare(found_, answer)
        assert result.outcome == outcome
        assert result.value == {"order_id": "o", **value}
        assert len(commits) == 1


def test_an_optional_effect_field_is_left_out_of_a_shared_outcome():
    """A shared outcome is given the fields of the call that selected it."""
    found = document("order.prepare")
    (commit,) = [o for o in found["ports"][0]["operations"] if o["class"] == "commit"]
    (known,) = [o for o in commit["outcomes"] if o["outcome"] == "order_known"]
    known["fields"].append(
        {"name": "note", "sort": "string", "optional": True, "nullable": False}
    )
    (already,) = [o for o in found["outcomes"] if o["id"] == "already_prepared"]
    already["result"]["record"]["note"] = {"var": "effect.note"}
    already["result"]["record"]["padding"] = {"list": [ONE] * 600}
    require = _op("ge", {"var": "new_used"}, ONE)
    guard = {"guard": {"require": require, "otherwise": {"effect": "reserve"}}}
    found["steps"] += [guard]
    lowering = pb._Callable(found, "behavior")
    assert ("effect", "reserve") in lowering.shared
    states = found["enums"][0]["values"]
    fields = {"state": states[0], "units": 2}
    result, _ = _prepare(found, ("order_known", fields))
    assert "note" not in result.value
    result, _ = _prepare(found, ("order_known", {**fields, "note": "n"}))
    assert result.value["note"] == "n"


def test_the_shared_and_flat_forms_pass_the_core_ruff_preset(tmp_path):
    some = {
        "flat_sum": _pure([X], _op("add", IX, *[ONE] * 40)),
        "short_flat_sum": _pure([X], _op("add", *WIDE)),
        "shared_outcome": _repeated_outcome(3),
        "shared_effect": _repeated_effect(60),
        "deep_record": _deepest(DEEPEST["record-with-an-absent-member"])[1],
        "sub_in_sum": _deepest(DEEPEST["wide-add-in-sub"])[1],
    }
    some["shared_outcome"]["steps"] = some["shared_outcome"]["steps"][:300]
    artifacts = {
        f"src/generated/{name}.py": lower(found)[0].encode()
        for name, found in some.items()
    }
    artifacts["src/generated/__init__.py"] = b""
    _assert_core_preset_accepts(_lay_out(tmp_path, artifacts), "generated")


def test_what_an_interpreter_cannot_hold_is_a_typed_refusal_that_names_the_place():
    """A lower limit stands for a construct this interpreter cannot hold; it is never raised."""
    _, found = _deepest(DEEPEST["add-right"])
    place = deepest_path(found)
    assert place.startswith("$.outcomes[0].result.record.v.args[1].args[1]")
    limit = sys.getrecursionlimit()
    payload = _payload(found)
    sys.setrecursionlimit(300)
    try:
        with pytest.raises(RenderFailed) as refused:
            pb.render_python_behavior(payload)
        with pytest.raises(LoweringUnavailable) as checked:
            bc.behavior_contract_violations(found, SCHEMA)
        with pytest.raises(SemanticCompilerError):
            lower(found)
    finally:
        sys.setrecursionlimit(limit)
    assert refused.value.diagnostics["construct"] == place
    assert refused.value.diagnostics["error"] == "RecursionError"
    assert checked.value.diagnostics["stage"] == "behavior_contract_violations"


def test_every_document_the_check_accepts_has_a_digest_and_is_lowered_or_refused():
    """One text at a time replaced by text that is hard to carry, in every place of a document."""
    hard = ("", "\0", "\ud800", "\udc00x", "é\u2028\U0001f600", "\n", "a" * 5000)

    def places(node: Any, path: tuple = ()) -> Iterator[tuple]:
        if isinstance(node, dict):
            for key, child in node.items():
                yield (*path, key)
                yield from places(child, (*path, key))
        elif isinstance(node, list):
            for index, child in enumerate(node):
                yield from places(child, (*path, index))

    accepted = 0
    for name in ("slot.reconcile", "coverage.judge"):
        for path in places(document(name)):
            for text in hard:
                for as_key in (False, True):
                    found = document(name)
                    parent = found
                    for step in path[:-1]:
                        parent = parent[step]
                    if as_key:
                        parent[text] = parent.pop(path[-1])
                    elif isinstance(parent[path[-1]], str):
                        parent[path[-1]] = text
                    else:
                        continue
                    if bc.behavior_contract_violations(found, SCHEMA):
                        continue
                    accepted += 1
                    assert digest(found).startswith("sha256:")
                    try:
                        source, _ = lower(found)
                    except SemanticCompilerError:
                        continue
                    compile(source, "<b>", "exec")
    assert accepted > 50

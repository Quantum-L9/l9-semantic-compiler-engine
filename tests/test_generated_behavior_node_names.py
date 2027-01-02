"""Names and fields a Gate Node with generated behavior cannot carry (docs/adr/0019).

A part of ``tests/test_generated_behavior_node.py``, in a module of its own: a file is never split between
workers (``--dist=loadfile``), and that one alone took as long as the whole pull-request selection.
"""

from __future__ import annotations

import copy
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
import synthetic_behavior_node as sbn
from test_generated_behavior_node import _build_node, composed, store
from test_python_node_lint import _assert_core_preset_accepts, _lay_out

from l9_semantic_compiler.engine.errors import (
    SemanticCompilerError,
    UnresolvedReference,
)
from l9_semantic_compiler.passes.python_behavior import lower_node_behaviors
from l9_semantic_compiler.product.compiler import write_node_build

__all__ = ["composed", "store"]


# ── names that Python reads as another ───────────────────────────────────────


def _swap_ids(objects: list[dict[str, Any]]) -> None:
    """Two ids that Python binds to one name: the later object would serve both ports."""
    objects[0]["id"], objects[1]["id"] = "\ufb01rst", "first"


@pytest.mark.parametrize(
    ("edit", "named", "read_as"),
    [
        (_swap_ids, "\ufb01rst", "first"),
        (lambda o: o[0].update(id="\uff43lock"), "\uff43lock", "clock"),
        (
            lambda o: o[1].update(kwargs={"\ufb01le": {"value": "T"}}),
            "\ufb01le",
            "file",
        ),
    ],
    ids=["two-ids-one-name", "one-id", "keyword-argument"],
)
def test_a_declared_name_python_would_read_as_another_is_refused(
    tmp_path, store, edit, named, read_as
):
    """Python normalizes identifiers to NFKC, so the emitted name would not be the declared one."""
    args = sbn.write_product(
        tmp_path / "p",
        "slots",
        repository=lambda r: edit(r["node_runtime"]["objects"]),
    )
    with pytest.raises(UnresolvedReference) as refused:
        _build_node(args, store)
    assert refused.value.diagnostics["read_as"] == {named: read_as}


@pytest.mark.parametrize("name", ["class", "async", "None", "a-b", "1st", ""])
def test_a_declared_name_that_is_no_name_in_python_is_refused(tmp_path, store, name):
    """Keywords and constants of the language too: ``str.isidentifier`` accepts them."""
    edits = (
        lambda o: o[0].update(id=name),
        lambda o: o[1].update(kwargs={name: {"value": "T"}}),
    )
    for number, edit in enumerate(edits):
        args = sbn.write_product(
            tmp_path / str(number),
            "slots",
            repository=lambda r, edit=edit: edit(r["node_runtime"]["objects"]),
        )
        with pytest.raises(UnresolvedReference) as refused:
            _build_node(args, store)
        assert "identifier" in str(refused.value)


def test_an_object_of_another_package_is_annotated_as_the_formatter_lays_it_out(
    tmp_path, store
):
    """The type of an external call is not known here, so its local is declared ``Any``."""

    def repository(r: dict[str, Any]) -> None:
        objects = r["node_runtime"]["objects"]
        (clock,) = [o for o in objects if o["call"].endswith("::FixedClock")]
        clock["kwargs"] = {"instant": {"ref": "options_of_the_clock"}}
        objects.insert(
            0,
            {
                "id": "options_of_the_clock",
                "call": "collections:OrderedDict",
                "kwargs": {f"a_long_option_{i}": {"value": "x" * 20} for i in range(4)},
            },
        )

    args = sbn.write_product(tmp_path / "p", "slots", repository=repository)
    node = _build_node(args, store)
    write_node_build(node, tmp_path / "node")
    package = node.manifest["package"]
    source = (tmp_path / f"node/src/{package}/asgi.py").read_text()
    declared = "obj_options_of_the_clock: Any = _Construct_options_of_the_clock("
    assert f"    {declared}\n" in source
    artifacts = {
        p.relative_to(tmp_path / "node").as_posix(): p.read_bytes()
        for p in (tmp_path / "node/src").rglob("*.py")
    }
    _assert_core_preset_accepts(_lay_out(tmp_path, artifacts), package)


def _two_clocks(root: Path, first: str, second: str) -> dict[str, Path]:
    """The slots product with a second port whose adapter has exactly the methods of the first.

    No method check can tell the two adapters apart, so only their construction says which is which.
    """
    clock, other = "example.port/clock", "example.port/second-clock"

    def contract(d: dict[str, Any]) -> None:
        (declared,) = [p for p in d["ports"] if p["port_ref"] == clock]
        d["ports"].append({**copy.deepcopy(declared), "port_ref": other})
        (at, read) = next(
            (i, s["read"])
            for i, s in enumerate(d["steps"])
            if s.get("read", {}).get("port_ref") == clock
        )
        again = {**copy.deepcopy(read), "port_ref": other, "name": "second_time"}
        d["steps"].insert(at, {"read": again})

    def topology(t: dict[str, Any]) -> None:
        for group in t["ports"].values():
            group += [{**e, "port_ref": other} for e in group if e["port_ref"] == clock]
        more = {"realizes_port": other, "adapter_ref": "example.adapter/second-clock"}
        for group in t["adapters"].values():
            group += [{**e, **more} for e in group if e.get("realizes_port") == clock]

    def repository(r: dict[str, Any]) -> None:
        objects = r["node_runtime"]["objects"]
        (one,) = [o for o in objects if o["call"].endswith("::FixedClock")]
        one.update(id=first, kwargs={"instant": {"value": "one"}})
        objects.append(
            {
                **one,
                "id": second,
                "adapter_ref": "example.adapter/second-clock",
                "kwargs": {"instant": {"value": "two"}},
            }
        )

    return sbn.write_product(
        root,
        "slots",
        contracts={"slot.revise": contract},
        topology=topology,
        repository=repository,
    )


def test_two_adapters_with_the_same_methods_never_share_a_name(
    tmp_path, store, composed
):
    """The silent case: the entrypoint starts, and one adapter answers for both ports."""
    args = _two_clocks(tmp_path / "folded", "\ufb01ller", "filler")
    with pytest.raises(UnresolvedReference) as refused:
        _build_node(args, store)
    assert refused.value.diagnostics["read_as"] == {"\ufb01ller": "filler"}

    node = _build_node(_two_clocks(tmp_path / "plain", "filler", "other"), store)
    root = tmp_path / "node"
    write_node_build(node, root)
    module, _ = composed(SimpleNamespace(root=root, node=node))
    given: dict[str, Any] = {}
    asgi = module("asgi")
    asgi.create_app = lambda **arguments: given.update(arguments["ports"])
    asgi.build_app()
    assert given["example.port/clock"].instant == "one"
    assert given["example.port/second-clock"].instant == "two"


def test_a_bound_source_file_python_would_not_import_is_refused(tmp_path, store):
    """``import ﬁles`` looks for ``files``, so the file is no importable module."""

    def moved(t: dict[str, Any]) -> None:
        adapters = [
            a
            for group in t["adapters"].values()
            for a in group
            if "implementation_ref" in a
        ]
        assert len(adapters) == 2
        for adapter in adapters:
            adapter["implementation_ref"] = adapter["implementation_ref"].replace(
                "adapters.py", "\ufb01les.py"
            )

    def repository(r: dict[str, Any]) -> None:
        for declared in r["node_runtime"]["objects"]:
            declared["call"] = declared["call"].replace("adapters.py", "\ufb01les.py")

    args = sbn.write_product(
        tmp_path / "p", "slots", topology=moved, repository=repository
    )
    package = tmp_path / "p/src/example_slots"
    (package / "adapters.py").rename(package / "\ufb01les.py")
    with pytest.raises(UnresolvedReference) as refused:
        _build_node(args, store)
    assert "\ufb01les.py" in str(refused.value.diagnostics["path"])


def test_a_generated_module_name_is_lower_case_ascii_whatever_the_id():
    """No two generated files differ only in case or in a form Python or a file system folds."""
    ids = ["find", "Find", "FIND", "\ufb01nd", "find_2", "f\u00efnd", "\u00e9", "\u4e16", "a.b", "a-b"]  # fmt: skip
    document = sbn.document("slot.reconcile")
    generable = {"disposition": "generable", "behavior_contract_ref": "ref"}
    ir = {
        "subject": {"product_ref": "example.slots"},
        "provenance": {"behavior_contracts": []},
        "interfaces": {
            "actions": [{"action_ref": i, "behavior": generable} for i in ids]
        },
    }
    described, modules = lower_node_behaviors(ir, {"ref": document})
    assert list(described) == ids and len(modules) == len(ids)
    for name in modules:
        assert name.isascii() and name == name.lower()


@pytest.mark.parametrize("value", [[], {}, [[]], {"a": 1}, 7], ids=repr)
@pytest.mark.parametrize(
    ("document", "field"),
    [
        ("topology", ("interfaces", "actions", 0, "id")),
        ("topology", ("interfaces", "actions", 0, "behavior_contract_ref")),
        ("topology", ("ports", "outbound", 0, "port_ref")),
        ("topology", ("contracts", "behavior")),
        ("topology", ("contracts", "behavior", 0, "ref")),
        ("topology", ("effects", "consequential_operations")),
        ("topology", ("effects", "consequential_operations", 0)),
        ("topology", ("interfaces", "forbidden_actions", 0)),
        ("repository", ("node_runtime", "objects", 0, "adapter_ref")),
        ("repository", ("node_runtime", "objects", 0, "id")),
        ("repository", ("node_runtime", "objects", 0, "kwargs")),
    ],
    ids=lambda v: ".".join(map(str, v)) if isinstance(v, tuple) else v,
)
def test_a_malformed_field_never_ends_in_an_untyped_error(
    tmp_path, store, document, field, value
):
    """A list or mapping where a text belongs is refused, or leaves its operation unresolved."""

    def edit(d: dict[str, Any]) -> None:
        for step in field[:-1]:
            d = d[step]
        d[field[-1]] = value

    args = sbn.write_product(tmp_path / "p", "slots", **{document: edit})
    try:
        _build_node(args, store)
    except SemanticCompilerError:
        return
    assert field[-1] == "kwargs" and not value  # no keyword arguments, either way

"""A port is an interface, not a dependency: interchangeable adapters plug into it.

A node that is software-agnostic declares a port once and lets a deployment choose the adapter
that realizes it. The compiler admits that shape - adapter identity is a declaration, and only the
constructed object is bound - but nothing asserted it, so a future tightening of the "exactly one
adapter per required port" rule could silently remove the capability and still leave every
existing test green.

The law these tests lock:

* a required port MAY declare more than one bound adapter; declaring alternatives is not ambiguity,
* the construction graph binds exactly one of them, and the callable it constructs IS that
  adapter's declared implementation - symbol included, not merely a callable in the same file,
* substituting the constructed adapter changes the implementation coordinate and nothing else,
* an adapter that is declared but not constructed never becomes a runtime seed, so the generated
  entrypoint never imports it,
* constructing two adapters for one port is still ambiguous, and is refused as such.

The exact-identity rule is what makes substitution a real capability rather than a metadata
claim: a graph that declares ``Second`` and constructs ``First`` would otherwise report a
substitution that never happened. The refusal is asserted here, against the same three-module
repository, so the negative case cannot regress into a silent acceptance.
"""
from __future__ import annotations

from pathlib import Path

import pytest

from l9_semantic_compiler.engine.errors import AmbiguousSemantics, UnresolvedReference
from l9_semantic_compiler.passes.node_birth import (
    NODE_RUNTIME_SCHEMA,
    resolve_node_runtime,
    runtime_seeds,
)

PORT = "urn:demo:port:Out:1.0"
FIRST = "urn:demo:adapter:First:1.0"
SECOND = "urn:demo:adapter:Second:1.0"
ROOTS = ["src"]
SYMBOL = {FIRST: "First", SECOND: "Second"}
COORDINATE = {FIRST: "src/demo/adapters.py::First", SECOND: "src/demo/adapters.py::Second"}


def _repository(tmp_path: Path) -> Path:
    """Three modules: two interchangeable adapters, one service, one entrypoint."""
    package = tmp_path / "src" / "demo"
    package.mkdir(parents=True, exist_ok=True)
    (package / "__init__.py").write_text("")
    (package / "adapters.py").write_text(
        "class First:\n"
        "    def __init__(self, setting):\n"
        "        self.setting = setting\n"
        "\n"
        "\n"
        "class Second:\n"
        "    def __init__(self, setting):\n"
        "        self.setting = setting\n"
    )
    (package / "core.py").write_text(
        "class Service:\n"
        "    def __init__(self, port):\n"
        "        self.port = port\n"
    )
    (package / "entry.py").write_text(
        "def bind(service):\n"
        "    return service\n"
    )
    return tmp_path


def _ir() -> dict:
    """One required outbound port, two bound adapters that both realize it."""
    return {
        "ports": [
            {
                "port_ref": PORT,
                "direction": "outbound",
                "disposition": "bound",
                "required": True,
            }
        ],
        "adapters": [
            {
                "adapter_ref": FIRST,
                "realizes_port_ref": PORT,
                "disposition": "bound",
                "implementation_ref": COORDINATE[FIRST],
            },
            {
                "adapter_ref": SECOND,
                "realizes_port_ref": PORT,
                "disposition": "bound",
                "implementation_ref": COORDINATE[SECOND],
            },
        ],
    }


def _graph(adapter_ref: str, *, also: str | None = None, call: str | None = None) -> dict:
    """Construct the adapter named by *adapter_ref*, unless *call* overrides the coordinate."""
    objects: list[dict] = [
        {
            "id": "out",
            "call": call or COORDINATE[adapter_ref],
            "adapter_ref": adapter_ref,
            "args": [{"value": "setting"}],
        }
    ]
    bind_args: list[dict] = []
    if also is not None:
        objects.append(
            {
                "id": "out_alt",
                "call": COORDINATE[also],
                "adapter_ref": also,
                "args": [{"value": "setting"}],
            }
        )
        bind_args.append({"ref": "out_alt"})
    objects.append(
        {"id": "service", "call": "src/demo/core.py::Service", "args": [{"ref": "out"}]}
    )
    objects.append(
        {
            "id": "bind",
            "call": "src/demo/entry.py::bind",
            "args": [{"ref": "service"}, *bind_args],
        }
    )
    return {
        "node_runtime": {
            "schema": NODE_RUNTIME_SCHEMA,
            "objects": objects,
            "inbound": {},
            "lifecycle": {"ref": "bind"},
        }
    }


def _resolve(tmp_path: Path, graph: dict) -> dict:
    return resolve_node_runtime(
        graph,
        _ir(),
        [],
        repo_root=_repository(tmp_path),
        implementation_roots=ROOTS,
    )


def _realized(runtime: dict) -> list[dict]:
    return [o for o in runtime["objects"] if o["realizes_port_ref"] == PORT]


def test_declaring_interchangeable_adapters_is_not_ambiguity(tmp_path):
    """Two bound adapters for one port resolve, because only one of them is constructed."""
    realized = _realized(_resolve(tmp_path, _graph(FIRST)))
    assert [o["id"] for o in realized] == ["out"]
    assert realized[0]["adapter_ref"] == FIRST


def test_the_constructed_callable_is_the_declared_implementation(tmp_path):
    """Substitution is proven by the target changing, not by the metadata changing."""
    first = _realized(_resolve(tmp_path, _graph(FIRST)))[0]
    second = _realized(_resolve(tmp_path, _graph(SECOND)))[0]
    assert first["coordinate"] == "src/demo/adapters.py::First"
    assert second["coordinate"] == "src/demo/adapters.py::Second"
    assert first["symbol"] == "First"
    assert second["symbol"] == "Second"
    # The same port is satisfied in both builds: only the implementation moved.
    assert first["realizes_port_ref"] == second["realizes_port_ref"] == PORT


def test_substitution_leaves_the_port_and_the_core_untouched(tmp_path):
    """Swapping an adapter changes one declaration, never the interface or the consumer."""
    first = _resolve(tmp_path, _graph(FIRST))
    second = _resolve(tmp_path, _graph(SECOND))
    assert [o["id"] for o in first["objects"]] == [o["id"] for o in second["objects"]]
    service = {o["id"]: o for o in first["objects"]}["service"]
    assert service["coordinate"] == "src/demo/core.py::Service"
    assert service["args"] == [{"ref": "out"}]


def test_an_unconstructed_adapter_is_never_a_runtime_seed(tmp_path):
    """The generated entrypoint imports what it constructs, so an unused adapter stays out."""
    seeds = runtime_seeds(_resolve(tmp_path, _graph(FIRST)))
    assert COORDINATE[FIRST] in seeds
    assert COORDINATE[SECOND] not in seeds


def test_an_adapter_bound_to_another_symbol_in_its_file_is_refused(tmp_path):
    """Exact implementation binding: the symbol must match, not just the source path."""
    with pytest.raises(UnresolvedReference) as raised:
        _resolve(tmp_path, _graph(SECOND, call=COORDINATE[FIRST]))
    diagnostics = raised.value.diagnostics
    assert diagnostics["field"] == "node_runtime.objects[0].call"
    assert diagnostics["adapter_ref"] == SECOND
    assert diagnostics["call"] == COORDINATE[FIRST]


def test_constructing_two_adapters_for_one_port_is_still_ambiguous(tmp_path):
    """Interchangeability is a choice, not an option to hold two adapters at once."""
    with pytest.raises(AmbiguousSemantics) as raised:
        _resolve(tmp_path, _graph(FIRST, also=SECOND))
    assert raised.value.diagnostics["port_ref"] == PORT
    assert raised.value.diagnostics["objects"] == ["out", "out_alt"]

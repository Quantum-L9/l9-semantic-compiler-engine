"""Port interfaces generated from port-interface declaration contracts (ADR-0012, candidate).

Ground truth is State at 711da68: its port contracts are a normalized declaration of its own
``ports.py`` Protocols, and the frozen source of that revision is in the specimen. The generated
Protocols must equal the authored ones signature for signature -- names, kinds, annotations,
defaults, keyword-only markers and returns -- with the authored file read independently through
``ast``. Every validation rule is then broken once, and Content-to-Record is shown for what it is:
none of its four ports has a declaration contract, so none is generated.
"""

from __future__ import annotations

import ast
import copy
import tarfile
from pathlib import Path

import pytest
import yaml

from l9_semantic_compiler.cli import main
from l9_semantic_compiler.engine.errors import InvalidSpec
from l9_semantic_compiler.passes.port_interfaces import (
    AUTHORITY_STATUS,
    declared_port_interfaces,
    render_port_interfaces,
)
from l9_semantic_compiler.product.compiler import (
    compile_port_interfaces,
    target_json_schema_documents,
)

SPECIMENS = Path(__file__).parent / "specimens"
STATE = SPECIMENS / "l9-state-711da68"
CTR = SPECIMENS / "content-to-record"


def _state():
    return compile_port_interfaces(
        topology_path=STATE / "product-topology.yaml",
        repository_path=STATE / "repository-spec.yaml",
    )


def _protocol_signatures(source: str) -> dict:
    def text(node):
        return ast.unparse(node) if node is not None else None

    out = {}
    for cls in ast.parse(source).body:
        if not (
            isinstance(cls, ast.ClassDef)
            and any(getattr(b, "id", None) == "Protocol" for b in cls.bases)
        ):
            continue
        for fn in cls.body:
            if isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
                a = fn.args
                out[(cls.name, fn.name)] = (
                    type(fn).__name__,
                    # Kept apart: positional-only status is part of the signature.
                    [(x.arg, text(x.annotation)) for x in a.posonlyargs],
                    [(x.arg, text(x.annotation)) for x in a.args],
                    [text(d) for d in a.defaults],
                    [(x.arg, text(x.annotation)) for x in a.kwonlyargs],
                    [text(d) for d in a.kw_defaults],
                    text(fn.returns),
                )
    return out


def _authored_ports() -> str:
    with tarfile.open(STATE / "source.tar.gz") as tar:
        member = tar.extractfile("src/l9_state/ports.py")
        assert member is not None
        return member.read().decode()


def test_state_ports_are_generated_exactly_as_authored():
    module, report = _state()
    authored = _protocol_signatures(_authored_ports())
    generated = _protocol_signatures(module.decode())
    assert len(authored) == 20
    assert generated == authored
    assert [g["class"] for g in report["generated"]] == [
        "StateStorePort",
        "ContractCatalogPort",
        "ScopeAuthorizationPort",
    ]
    assert report["authority_status"] == AUTHORITY_STATUS == "candidate_not_admitted"


def test_an_action_routed_port_is_not_given_an_invented_interface():
    _, report = _state()
    assert report["not_generated"] == [
        {
            "port_ref": "urn:l9:state:port:GateActions:1.0",
            "reason": "no contract_ref is a target-owned port-interface declaration",
        }
    ]


def test_types_no_contract_defines_are_explicit_any_aliases_never_guessed_imports():
    module, report = _state()
    tree = ast.parse(module.decode())
    imported = {
        (n.module, a.name)
        for n in tree.body
        if isinstance(n, ast.ImportFrom)
        for a in n.names
    }
    assert imported == {
        ("__future__", "annotations"),
        ("typing", "Any"),
        ("typing", "Protocol"),
    }
    aliases = {
        n.targets[0].id
        for n in tree.body
        if isinstance(n, ast.Assign) and getattr(n.value, "id", None) == "Any"
    }
    assert aliases == set(report["unresolved_annotation_names"])
    assert {"StoredRevision", "ExecutionBudget", "ScopeAuthorizationRequest"} <= aliases


def test_generation_is_deterministic_and_the_module_runs():
    first, _ = _state()
    second, _ = _state()
    assert first == second
    namespace: dict = {}
    exec(compile(first, "ports.py", "exec"), namespace)
    assert namespace["StateStorePort"]._is_protocol


def test_the_cli_writes_the_module_and_its_evidence(tmp_path, capsys):
    out = tmp_path / "ports"
    code = main(
        [
            "port-interfaces",
            "--topology",
            str(STATE / "product-topology.yaml"),
            "--repository-spec",
            str(STATE / "repository-spec.yaml"),
            "--output-dir",
            str(out),
        ]
    )
    report = yaml.safe_load(capsys.readouterr().out)
    assert code == 0 and report["status"] == "generated"
    assert (out / "ports.py").read_bytes() == _state()[0]
    assert (
        yaml.safe_load((out / "port-interfaces.yaml").read_text())["module_digest"]
        == (report["module_digest"])
    )


def test_content_to_record_declares_no_port_interface():
    """Its port contracts name inputs and outputs, not operations: nothing is determined."""
    spec = yaml.safe_load((CTR / "repository-spec.yaml").read_text())
    topology = yaml.safe_load((CTR / "product-topology.yaml").read_text())
    ports = [p for group in topology["ports"].values() for p in group]
    interfaces, skipped = declared_port_interfaces(
        ports, target_json_schema_documents(spec, CTR)
    )
    assert interfaces == []
    assert [s["port_ref"].split(":")[-2] for s in skipped] == [
        "GateCreate",
        "Content",
        "Extract",
        "Record",
    ]


# ─────────────────────────────────────────────────────────────────────────────
# Every declaration rule, broken once
# ─────────────────────────────────────────────────────────────────────────────

PORT = "urn:demo:port:Lookup:1.0"
REF = "urn:demo:contract:LookupPort:1.0"


def _declaration(**method):
    body = {
        "call_kind": "async",
        "parameters": [
            {"name": "key", "annotation": "str", "kind": "positional_or_keyword"}
        ],
        "returns": "str | None",
    }
    body.update(method)
    return {
        "$id": REF,
        "type": "object",
        "properties": {
            "port_ref": {"const": PORT},
            "implementation_ref": {"const": "src/demo/ports.py::LookupPort"},
            "methods": {
                "type": "object",
                "required": ["find"],
                "properties": {"find": {"const": body}},
            },
        },
    }


def _render(schema, port=PORT):
    interfaces, _ = declared_port_interfaces(
        [{"port_ref": port, "contract_refs": [REF]}], {REF: schema}
    )
    return render_port_interfaces(interfaces)[0].decode()


def test_a_minimal_declaration_renders_one_protocol():
    source = _render(_declaration())
    assert "class LookupPort(Protocol):" in source
    assert "async def find(self, key: str) -> str | None:" in source


@pytest.mark.parametrize(
    ("mutate", "message"),
    [
        (
            lambda d: d["properties"]["port_ref"].update(
                const="urn:demo:port:Other:1.0"
            ),
            "different port",
        ),
        (
            lambda d: d["properties"]["methods"].update(required=[]),
            "required methods differ",
        ),
        (
            lambda d: d["properties"]["methods"]["properties"]["find"]["const"].update(
                call_kind="thread"
            ),
            "call_kind",
        ),
        (
            lambda d: d["properties"]["methods"]["properties"]["find"]["const"][
                "parameters"
            ].insert(0, {"name": "k", "annotation": "str", "kind": "keyword_only"}),
            "out of order",
        ),
        (
            lambda d: d["properties"]["methods"]["properties"]["find"]["const"][
                "parameters"
            ][0].update(default="make()"),
            "not a literal",
        ),
        (
            lambda d: d["properties"]["methods"]["properties"]["find"]["const"].update(
                returns="datetime.datetime"
            ),
            "dotted annotation",
        ),
        (
            lambda d: d["properties"]["methods"]["properties"]["find"]["const"].update(
                returns="str |"
            ),
            "not a Python expression",
        ),
        (
            lambda d: d["properties"]["methods"]["properties"]["find"]["const"][
                "parameters"
            ][0].update(name="self"),
            "parameter name is invalid",
        ),
    ],
)
def test_an_invalid_declaration_refuses(mutate, message):
    schema = _declaration()
    mutate(schema)
    with pytest.raises(InvalidSpec, match=message):
        _render(schema)


def test_two_declarations_for_one_port_refuse():
    other = copy.deepcopy(_declaration())
    other["$id"] = "urn:demo:contract:Other:1.0"
    with pytest.raises(InvalidSpec, match="more than one interface declaration"):
        declared_port_interfaces(
            [{"port_ref": PORT, "contract_refs": [REF, other["$id"]]}],
            {REF: _declaration(), other["$id"]: other},
        )

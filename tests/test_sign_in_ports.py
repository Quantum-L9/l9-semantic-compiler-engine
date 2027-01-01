"""The package of a service says which port is its sign-in (docs/adr/0047).

Read from the written manifest, as the program does that tests a sign-in. What the declarations leave open is None
with a reason, and never a guess.
"""

from __future__ import annotations

import ast
import importlib.util
import sys
from collections.abc import Callable
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
import synthetic_behavior_node as sbn
import synthetic_http_service as shs
import synthetic_register_service as srs
import synthetic_sign_in_service as sis
import yaml
from test_conformance_record import roots
from test_product import _canonical_authority_store
from test_service_closure import _closure

from l9_semantic_compiler.cli import main
from l9_semantic_compiler.passes import port_realization, python_http_service
from l9_semantic_compiler.passes import sign_in_ports as sip
from l9_semantic_compiler.passes.port_realization import Realization, token_check

__all__ = ["roots"]

Edit = Callable[[dict[str, Any]], None]
ACCESS = {"port_refs": [shs.ACCESS_PORT], "contract_refs": [shs.ACCESS]}
GENERATED = {
    "port_ref": "example.port/access",
    "contract_refs": ["example.contract/access@1"],
    "operation": "who",
    "credential_parameter": "session",
    "verdict": {"outcome": "known", "field": "active"},
    "realized_by": "generated",
    "credential": {
        "kind": "signed_access_token",
        "algorithms": ["RS256", "PS256", "ES256"],
        "token_types": ["at+jwt", "application/at+jwt", "jwt"],
        "required_claims": ["exp", "iat", "iss", "aud", "sub"],
        "subject_claim": "sub",
        "clock_skew_seconds": 30,
        "keys_kept_seconds": 1800,
    },
    "environment": {
        "issuer": "TOKEN_ISSUER",
        "audience": "TOKEN_AUDIENCE",
        "database": "DATABASE_URL",
    },
}


@pytest.fixture(scope="module")
def store(tmp_path_factory) -> Path:
    return _canonical_authority_store(tmp_path_factory.mktemp("authority") / "a")


def _said(root: Path, store: Path, out: Path) -> tuple[Any, list[dict[str, Any]], str]:
    """The field, its open items without what every item has, and the whole manifest as text."""
    argv = ["package-build", "--source-root", str(root)]
    assert main([*argv, "--authority-root", str(store), "--output-dir", str(out)]) == 0
    text = (out / "package/evidence/artifact-manifest.yaml").read_text()
    emission = yaml.safe_load(text)["emission"]
    items = [
        u
        for u in emission["unresolved_realizations"]
        if u.get("realization") == "sign_in_ports"
    ]
    for item in items:
        assert item.pop("realization") and item.pop("owner") == "example/owner"
        assert item.pop("status") == "unresolved"
        assert item.pop("source") == "target_binding"
    return emission["sign_in_ports"], items, text


# ── determined ───────────────────────────────────────────────────────────────


def test_a_generated_sign_in_is_said_whole(store, tmp_path):
    root = sis.write_sign_in(tmp_path / "s", store)
    assert _said(root, store, tmp_path / "o")[:2] == ([GENERATED], [])


def test_a_sign_in_of_the_product_is_said_without_what_only_a_generated_one_has(
    store, tmp_path
):
    root = shs.write_service(tmp_path / "s", store)
    asked = {k: GENERATED[k] for k in list(GENERATED)[:5]}
    assert _said(root, store, tmp_path / "o")[:2] == (
        [{**asked, "realized_by": "product_source"}],
        [],
    )


def test_every_surface_of_a_service_with_stores_asks_the_same_port(store, tmp_path):
    root = srs.write_register(tmp_path / "s", store)
    ((entry,), items, _) = _said(root, store, tmp_path / "o")
    assert items == []
    assert (entry["port_ref"], entry["operation"]) == (srs.ACCESS, "role_of")
    # Each request also gives a tenant and a name. The declared store says which one is the credential.
    assert entry["credential_parameter"] == "session"
    assert entry["verdict"] == {"outcome": "held", "field": "active"}


def test_the_service_has_a_closure_that_holds_its_lock(store, tmp_path):
    root = sis.write_sign_in(tmp_path / "s", store)
    code, report, _ = _closure(store, root, tmp_path / "o")
    assert code == 0, report
    assert (tmp_path / "o/conformance/package/uv.lock").read_bytes() == (
        sis.LOCK.read_bytes()
    )
    assert (tmp_path / "o/conformance/closure.json").read_text().count("sign_in") == 0


# ── not determined ───────────────────────────────────────────────────────────


def _one_more(t: dict[str, Any]) -> None:
    for group in ("ports", "adapters"):
        t[group]["outbound"][1]["contract_refs"].append(shs.ACCESS)


def _unanswered(t: dict[str, Any]) -> None:
    t["security"]["authentication_contract_refs"].append(shs.ORDER)


@pytest.mark.parametrize(
    ("edit", "item"),
    [
        (
            _one_more,
            {
                "reason": sip.TWO_PORTS,
                "contract_refs": [shs.ACCESS],
                "port_refs": [shs.ACCESS_PORT, shs.PRICING_PORT],
            },
        ),
        (
            _unanswered,
            {"reason": sip.NO_PORT, "contract_refs": [shs.ORDER], "port_refs": []},
        ),
    ],
    ids=["two ports", "no port"],
)
def test_a_relation_that_is_not_determined_is_none_and_no_list(
    store, tmp_path, edit: Edit, item
):
    root = sis.write_sign_in(tmp_path / "s", store, edit_topology=edit)
    assert _said(root, store, tmp_path / "o")[:2] == (None, [item])


def test_two_values_of_the_request_leave_the_credential_of_the_product_open(
    store, tmp_path
):
    source = shs.SOURCE.replace("*, session", "*, tenant_ref: str, session")
    root = shs.write_service(
        tmp_path / "s", store, edit_behavior=sis.asks_by_tenant, source=source
    )
    ((entry,), items, _) = _said(root, store, tmp_path / "o")
    assert entry["credential_parameter"] is None
    assert entry["realized_by"] == "product_source"
    assert items == [{"reason": sip.NOT_ONE, **ACCESS, "field": "credential_parameter"}]


OWN_CHECK = """

class Anyone:
    def __init__(self, *_: Any) -> None:
        pass

    async def verify(self, token: Any) -> Any:
        return {"sub": "anyone"}
"""


def _own_check(r: dict[str, Any]) -> None:
    """Built as the generated one is, from the same variables."""
    r["node_runtime"]["objects"][1]["call"] = f"{shs.ADAPTERS}::Anyone"


def _own_keys(r: dict[str, Any]) -> None:
    objects = r["node_runtime"]["objects"]
    objects.insert(0, {"id": "keys", "call": f"{shs.ADAPTERS}::Anyone"})
    objects[2]["kwargs"] = {"fetch": {"ref": "keys"}}


def _no_graph(r: dict[str, Any]) -> None:
    del r["node_runtime"]


@pytest.mark.parametrize(
    ("edit", "reason"),
    [
        (_own_check, sip.NEITHER),
        (_own_keys, sip.NEITHER),
        (_no_graph, sip.NO_GRAPH),
    ],
    ids=["its own check", "its own source of keys", "no graph"],
)
def test_a_store_that_is_not_built_with_the_generated_check_is_not_called_generated(
    store, tmp_path, monkeypatch, edit: Edit, reason
):
    monkeypatch.setattr(sis, "PRICING", sis.PRICING + OWN_CHECK)
    root = sis.write_sign_in(tmp_path / "s", store, edit_repository=edit)
    ((entry,), items, _) = _said(root, store, tmp_path / "o")
    assert entry["realized_by"] is None
    assert not {"credential", "environment"} & set(entry)
    assert entry["credential_parameter"] == "session"
    assert items == [{"reason": reason, **ACCESS, "field": "realized_by"}]


def test_a_value_that_stands_in_the_repository_is_not_repeated(store, tmp_path):
    def states(r: dict[str, Any]) -> None:
        (_, tokens, *_) = r["node_runtime"]["objects"]
        tokens["args"] = [{"value": "https://private.example/"}]
        tokens["kwargs"] = {"audience": {"env": "TOKEN_AUDIENCE"}}

    root = sis.write_sign_in(tmp_path / "s", store, edit_repository=states)
    ((entry,), items, text) = _said(root, store, tmp_path / "o")
    assert entry["realized_by"] == "generated"
    assert entry["environment"] == {**GENERATED["environment"], "issuer": None}
    assert items == [{"reason": sip.NO_VARIABLE, **ACCESS, "field": "environment"}]
    assert "private.example" not in text


# ── what no small product shows ──────────────────────────────────────────────


def _ask(document: dict[str, Any] | None = None, **given: Any) -> tuple[Any, Any]:
    return sip.sign_in_ports(
        **{
            "authentication": [shs.ACCESS],
            "contracts": {
                shs.ACCESS_PORT: [shs.ACCESS, shs.ORDER],
                shs.PRICING_PORT: [shs.PRICING],
            },
            "behaviors": [document or shs.behavior()],
            "realizations": [],
            "composed": [],
            "runtime": None,
            **given,
        }
    )


def _open(items: list[dict[str, Any]]) -> list[tuple[str, str]]:
    return [(item["field"], item["reason"]) for item in items]


def test_only_the_contracts_of_the_topology_are_named():
    ((entry,), items) = _ask()
    assert entry["contract_refs"] == [shs.ACCESS] and items == []
    both = [shs.ORDER, shs.ACCESS]
    ((entry,), items) = _ask(authentication=both)
    assert entry["contract_refs"] == both and items == []


def test_a_port_that_no_surface_asks_has_no_operation():
    found, items = _ask(authentication=[shs.ACCESS, shs.PRICING])
    assert found[1]["port_ref"] == shs.PRICING_PORT
    assert (found[1]["operation"], found[1]["verdict"]) == (None, None)
    assert _open(items) == [
        (field, sip.NEVER_ASKED)
        for field in ("operation", "credential_parameter", "verdict")
    ]


def test_surfaces_that_ask_differently_leave_it_open():
    other = shs.behavior()
    read = other["steps"][0]["read"]
    read.update(operation="who_else", outcome_map={"seen": "continue"})
    ((entry,), items) = _ask(behaviors=[shs.behavior(), other])
    assert (entry["operation"], entry["verdict"]) == (None, None)
    assert entry["credential_parameter"] == "session"
    assert _open(items) == [
        (field, sip.ASKED_DIFFERENTLY) for field in ("operation", "verdict")
    ]


@pytest.mark.parametrize("more", ["outcome", "field"])
def test_a_verdict_of_two_parts_leaves_it_open(more):
    document = shs.behavior()
    (read, guard, *_) = (next(iter(s.values())) for s in document["steps"])
    if more == "outcome":
        read["outcome_map"]["known_to_another"] = "continue"
    else:
        two = [{"var": "who.active"}, {"op": "and", "args": [{"var": "who.paid"}]}]
        guard["require"] = {"op": "and", "args": two}
    ((entry,), items) = _ask(document)
    assert entry["verdict"] is None
    assert _open(items) == [("verdict", sip.NOT_ONE)]


def test_another_condition_beside_the_verdict_is_no_part_of_it():
    document = shs.behavior()
    guard = document["steps"][1]["guard"]
    beside = {"op": "or", "args": [{"var": "who.paid"}, {"var": "input.units"}]}
    both = [{"var": "who.active"}, {"var": "day.open"}, beside]
    guard["require"] = {"op": "and", "args": both}
    ((entry,), items) = _ask(document)
    assert entry["verdict"] == {"outcome": "known", "field": "active"} and items == []


def test_only_an_argument_of_the_request_can_be_the_credential():
    document = shs.behavior()
    arguments = document["steps"][0]["read"]["arguments"]
    arguments.update(day={"var": "day.of"}, role={"sym": "buyer", "sort": "role"})
    ((entry,), items) = _ask(document)
    assert entry["credential_parameter"] == "session" and items == []


SESSION = {"var": "input.session"}


def _derives(argument: Any, *steps: tuple[str, Any], **more: Any) -> dict[str, Any]:
    """The order behavior, its session made from *steps* and given to the sign-in as *argument*."""
    document = shs.behavior()
    document["steps"][0]["read"]["arguments"] = {"session": argument, **more}
    document["steps"][:0] = [
        {"derive": {"name": name, "sort": "string", "value": value}}
        for name, value in steps
    ]
    return document


def _joined(*members: Any) -> dict[str, Any]:
    return {
        "op": "ite",
        "args": [{"op": "eq", "args": [members[0], {"const": "x"}]}, *members],
    }


@pytest.mark.parametrize(
    "document",
    [
        _derives({"var": "one"}, ("one", _joined(SESSION)), day={"var": "input.day"}),
        _derives(
            {"var": "two"},
            ("one", _joined(SESSION)),
            ("two", _joined({"var": "one"})),
            day={"var": "input.day"},
        ),
        _derives(_joined(SESSION), day={"var": "input.day"}),
        _derives({"record": {"a": [SESSION]}}, day={"var": "input.day"}),
    ],
    ids=["once", "twice", "in the argument", "in a record"],
)
def test_every_argument_that_goes_back_to_the_request_is_a_candidate(document):
    ((entry,), items) = _ask(document)
    assert entry["credential_parameter"] is None
    assert _open(items) == [("credential_parameter", sip.NOT_ONE)]


@pytest.mark.parametrize(
    "document",
    [
        _derives({"var": "one"}, ("one", _joined(SESSION))),
        _derives({"var": "two"}, ("one", _joined(SESSION)), ("two", {"var": "one"})),
        _derives({"var": "one.part"}, ("one", SESSION)),
    ],
    ids=["made from it", "named again", "a part of it"],
)
def test_one_argument_that_is_made_from_the_request_is_no_credential(document):
    ((entry,), items) = _ask(document)
    assert entry["credential_parameter"] is None
    assert _open(items) == [("credential_parameter", sip.NOT_AS_GIVEN)]


def test_a_value_that_only_gets_another_name_is_still_the_credential():
    day = {"const": {"var": "input.day"}}
    steps = (("one", SESSION), ("two", {"var": "one"}), ("day", day))
    document = _derives({"var": "two"}, *steps, day={"var": "day"}, role=day)
    ((entry,), items) = _ask(document)
    assert entry["credential_parameter"] == "session" and items == []


def test_a_generated_check_of_a_value_the_behavior_made_has_no_credential(
    store, tmp_path
):
    def makes(document: dict[str, Any]) -> None:
        made = {
            "op": "digest",
            "canonicalization": "rfc8785",
            "encoding": "prefixed",
            "of": {"record": {"session": SESSION}},
        }
        (who,) = document["ports"][0]["operations"]
        who["parameters"][1]["sort"] = "digest"
        document["steps"][0]["read"]["arguments"]["session"] = {"var": "made"}
        document["steps"].insert(
            0, {"derive": {"name": "made", "sort": "digest", "value": made}}
        )

    root = sis.write_sign_in(tmp_path / "s", store, edit_behavior=makes)
    ((entry,), items, _) = _said(root, store, tmp_path / "o")
    assert entry["realized_by"] == "generated"
    assert entry["credential_parameter"] is None
    assert items == [
        {"reason": sip.NOT_AS_GIVEN, **ACCESS, "field": "credential_parameter"}
    ]


def test_an_adapter_that_is_neither_is_called_neither():
    """A port a consumed package answers, one without a provider, and a store that reads no token."""
    realized = Realization(shs.ACCESS_PORT, {}, {})
    for given in ({"composed": [shs.ACCESS_PORT]}, {"realizations": [realized]}):
        ((entry,), items) = _ask(**given)
        assert entry["realized_by"] is None
        assert _open(items) == [("realized_by", sip.NEITHER)]


# ── one source ───────────────────────────────────────────────────────────────


def _runtime() -> bytes:
    return port_realization._runtime(port_realization.TOKEN_RUNTIME)


def test_the_credential_is_what_the_generated_check_holds(monkeypatch, tmp_path):
    """The module is executed, with a stand-in for the library it imports."""
    monkeypatch.setitem(sys.modules, "jwt", SimpleNamespace())
    (tmp_path / "generated_check.py").write_bytes(_runtime())
    spec = importlib.util.spec_from_file_location(
        "generated_check", tmp_path / "generated_check.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    said = token_check()
    assert said["algorithms"] == list(module.ALGORITHMS)
    assert len(said["token_types"]) == len(module._TYPES)
    assert set(said["token_types"]) == module._TYPES
    assert said["clock_skew_seconds"] == module.CLOCK_SKEW_SECONDS
    assert said["keys_kept_seconds"] == module.KEYS_KEPT_SECONDS


@pytest.mark.parametrize(
    ("key", "old", "new", "value"),
    [
        ("algorithms", '"ES256": "EC"}', '"ES384": "EC"}', ["RS256", "PS256", "ES384"]),
        ("token_types", ', "jwt"}', "}", ["at+jwt", "application/at+jwt"]),
        ("required_claims", '"aud", "sub"]', '"sub"]', ["exp", "iat", "iss", "sub"]),
        ("subject_claim", 'claims["sub"]', 'claims["client_id"]', "client_id"),
        ("clock_skew_seconds", "SKEW_SECONDS = 30", "SKEW_SECONDS = 5", 5),
        ("keys_kept_seconds", "KEPT_SECONDS = 1800", "KEPT_SECONDS = 60", 60),
    ],
)
def test_a_changed_check_changes_what_is_said(monkeypatch, key, old, new, value):
    before, text = token_check(), _runtime().decode()
    assert text.count(old) == 1
    changed = text.replace(old, new)
    ast.parse(changed)
    monkeypatch.setattr(port_realization, "_runtime", lambda _: changed.encode())
    assert token_check() == {**before, key: value}


# ── every other kind ─────────────────────────────────────────────────────────


@pytest.mark.parametrize("kind", ["dependency", "node", "website"])
def test_a_product_of_another_kind_keeps_its_bytes(roots, tmp_path, monkeypatch, kind):
    """Built as it is, and with what this decision added taken out."""

    def files(out: Path) -> dict[str, bytes]:
        argv = ["node-build" if kind == "node" else "package-build"]
        argv += ["--source-root", str(roots[kind]), "--output-dir", str(out)]
        argv += ["--target-binding", sbn.BINDING] if kind == "node" else []
        assert main(argv) == 0
        found = [p for p in sorted(out.rglob("*")) if p.is_file()]
        return {p.relative_to(out).as_posix(): p.read_bytes() for p in found}

    def added(*_: Any, **__: Any) -> Any:
        raise AssertionError("asked for a product that is no service")

    here = files(tmp_path / "here")
    monkeypatch.setattr(python_http_service, "sign_in_ports", added)
    monkeypatch.setattr(port_realization, "token_check", added)
    assert files(tmp_path / "there") == here
    assert not [p for p, raw in here.items() if b"sign_in_ports" in raw]

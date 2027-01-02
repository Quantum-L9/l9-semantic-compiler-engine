"""Which outbound port of an HTTP service is its sign-in (docs/adr/0047).

A program outside this compiler has to test the sign-in of a service and cannot see which port that is. The
compiler knows it already: the topology names the authentication contracts, a port names the contracts it answers,
and the binding routes a surface only when its behavior asks such a port before anything else. So the product
states nothing new, and nothing here is concluded from a name.

What the declarations do not determine is ``None`` with an open item that gives the reason. A program never has to
tell a guess from a fact.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from .document_store import DOCUMENT_RUNTIME
from .port_realization import (
    STORE_RUNTIME,
    TOKEN_RUNTIME,
    Realization,
    token_check,
)

SIGN_IN_PORTS = "sign_in_ports"
GENERATED = "generated"
PRODUCT_SOURCE = "product_source"
TOKEN_CHECK = (f"/{TOKEN_RUNTIME}.py", "AccessTokens")
DATABASE = ((f"/{STORE_RUNTIME}.py", f"/{DOCUMENT_RUNTIME}.py"), "Database")

NO_PORT = "no_outbound_port_answers_the_authentication_contract"
TWO_PORTS = "more_than_one_outbound_port_answers_the_authentication_contract"
NEVER_ASKED = "no_surface_asks_this_port_first"
ASKED_DIFFERENTLY = "the_surfaces_do_not_ask_the_port_alike"
NOT_ONE = "the_behavior_contract_leaves_more_than_one_candidate"
NOT_AS_GIVEN = "the_credential_is_not_a_value_of_the_request_as_it_is"
NEITHER = "the_adapter_is_neither_a_generated_token_check_nor_product_source"
NO_GRAPH = "the_repository_spec_declares_no_node_runtime_construction_graph"
NO_VARIABLE = "not_read_from_an_environment_variable"


def _verdict_fields(require: Any, read: str) -> list[str]:
    """The fields of *read* that have to be true: one alone, or members of an ``and``."""
    if set(require) == {"var"}:
        name, _, field = str(require["var"]).partition(".")
        return [field] if name == read else []
    if require.get("op") != "and":
        return []
    return [f for member in require["args"] for f in _verdict_fields(member, read)]


def _names(value: Any) -> list[str]:
    """Every name an expression reads, at any depth. A constant reads none."""
    if isinstance(value, list):
        return [name for member in value for name in _names(member)]
    if not isinstance(value, Mapping) or "const" in value:
        return []
    own = [value["var"]] if isinstance(value.get("var"), str) else []
    return [*own, *(name for member in value.values() for name in _names(member))]


def _of_request(value: Mapping[str, Any], derived: Mapping[str, bool]) -> bool | None:
    """Whether *value* is one of the request as it is. None when nothing in it comes from the request.

    *derived* says the same of every name that was derived before, so any number of derivations is followed.
    """
    found = []
    for name in _names(value):
        head, _, rest = name.partition(".")
        if head == "input":
            found.append(True)
        elif head in derived:
            found.append(derived[head] and not rest)
    return (found == [True] and set(value) == {"var"}) if found else None


def _asked(document: Mapping[str, Any]) -> tuple[str, dict[str, list[Any]]] | None:
    """The port a behavior asks first, and every candidate for what a program has to know of that read."""
    read: Mapping[str, Any] | None = None
    derived: dict[str, bool] = {}
    for step in document["steps"]:
        ((kind, body),) = step.items()
        if kind == "read":
            if read is not None:
                return None
            read = body
            given = {
                name: origin
                for name, value in sorted(body["arguments"].items())
                if (origin := _of_request(value, derived)) is not None
            }
        elif kind == "derive" and read is None:
            origin = _of_request(body["value"], derived)
            if origin is not None:
                derived[body["name"]] = origin
        elif kind == "guard" and read is not None:
            fields = _verdict_fields(body["require"], read["name"])
            if fields:
                return read["port_ref"], {
                    "operation": [read["operation"]],
                    "credential_parameter": list(given),
                    "as_given": [name for name, as_it_is in given.items() if as_it_is],
                    "verdict": [
                        {"outcome": outcome, "field": field}
                        for outcome, target in read["outcome_map"].items()
                        if target == "continue"
                        for field in sorted(set(fields))
                    ],
                }
    return None


def _given(obj: Mapping[str, Any], *names: str) -> dict[str, Mapping[str, Any]]:
    """The arguments of a constructor by name; *names* are its parameters in order."""
    return {**dict(zip(names, obj["args"], strict=False)), **dict(obj["kwargs"])}


def _generated_environment(
    runtime: Mapping[str, Any], realization: Realization
) -> dict[str, str | None] | None:
    """The variables the constructed sign-in reads, or None when it is not built with the generated check.

    The graph is the product's. It can give the store a token check of its own, and then nothing the generated
    one asks is true of this service.
    """
    objects = {o["id"]: o for o in runtime["objects"]}
    (access,) = (
        o for o in objects.values() if o["realizes_port_ref"] == realization.port_ref
    )
    parts = _given(access, "database")
    used = {}
    for part, call in (("credentials", TOKEN_CHECK), ("database", DATABASE)):
        obj = objects.get(parts.get(part, {}).get("ref"))
        written = {f"{p}::{call[1]}" for p in realization.files if p.endswith(call[0])}
        if obj is None or obj["coordinate"] not in written:
            return None
        used[part] = obj
    asked = _given(used["credentials"], "issuer", "audience")
    if set(asked) != {"issuer", "audience"}:
        return None
    asked["database"] = _given(used["database"], "dsn").get("dsn", {})
    # The name of a variable and never a value: a stated issuer may be one that nobody is to publish.
    return {name: value.get("env") for name, value in asked.items()}


def sign_in_ports(
    *,
    authentication: Sequence[str],
    contracts: Mapping[str, Sequence[str]],
    behaviors: Sequence[Mapping[str, Any]],
    realizations: Sequence[Realization],
    composed: Sequence[str],
    runtime: Mapping[str, Any] | None,
) -> tuple[list[dict[str, Any]] | None, list[dict[str, Any]]]:
    """The sign-in ports of a service, and the open items.

    *authentication* are the contracts of the topology, *contracts* those of every outbound port, *behaviors* the
    resolved behavior contracts of the routed surfaces, and *composed* the ports a consumed package answers. None
    stands for a relation that is not determined: a list is always complete.
    """
    undetermined = [
        {
            "reason": TWO_PORTS if ports else NO_PORT,
            "contract_refs": [ref],
            "port_refs": ports,
        }
        for ref in authentication
        if len(ports := sorted(p for p, refs in contracts.items() if ref in refs)) != 1
    ]
    if undetermined:
        return None, undetermined
    realized = {r.port_ref: r for r in realizations}
    asked = [found for b in behaviors if (found := _asked(b)) is not None]
    entries: list[dict[str, Any]] = []
    unresolved: list[dict[str, Any]] = []
    for port_ref, refs in contracts.items():
        answered = [ref for ref in authentication if ref in refs]
        if not answered:
            continue

        def leave(
            field: str,
            reason: str,
            port_ref: str = port_ref,
            answered: list[str] = answered,
        ) -> None:
            unresolved.append(
                {
                    "reason": reason,
                    "contract_refs": answered,
                    "port_refs": [port_ref],
                    "field": field,
                }
            )

        here = [candidates for port, candidates in asked if port == port_ref]

        def one(field: str, here: list[dict[str, list[Any]]] = here) -> Any:
            """The one candidate every surface has, or None with the reason."""
            if not here:
                leave(field, NEVER_ASKED)
            elif any(candidates[field] != here[0][field] for candidates in here):
                leave(field, ASKED_DIFFERENTLY)
            elif len(here[0][field]) != 1:
                leave(field, NOT_ONE)
            else:
                return here[0][field][0]
            return None

        operation = one("operation")
        realization = realized.get(port_ref)
        # A generated check says itself which parameter it reads the token from.
        checked = (
            realization.credentials.get(operation) if realization is not None else None
        )
        credential = checked or one("credential_parameter")
        if credential is not None and not all(
            credential in c["as_given"] for c in here
        ):
            # A digest of what the caller sent, for example: nobody can choose it by what they send.
            leave("credential_parameter", NOT_AS_GIVEN)
            credential = None
        entry: dict[str, Any] = {
            "port_ref": port_ref,
            "contract_refs": answered,
            "operation": operation,
            "credential_parameter": credential,
            "verdict": one("verdict"),
            "realized_by": None,
        }
        entries.append(entry)
        if realization is None and port_ref not in composed:
            entry["realized_by"] = PRODUCT_SOURCE
        elif realization is None or checked is None:
            leave("realized_by", NEITHER)
        elif runtime is None:
            leave("realized_by", NO_GRAPH)
        elif (names := _generated_environment(runtime, realization)) is None:
            leave("realized_by", NEITHER)
        else:
            entry.update(
                realized_by=GENERATED, credential=token_check(), environment=names
            )
            if not all(names.values()):
                leave("environment", NO_VARIABLE)
    return entries, unresolved


__all__ = ["GENERATED", "PRODUCT_SOURCE", "SIGN_IN_PORTS", "sign_in_ports"]

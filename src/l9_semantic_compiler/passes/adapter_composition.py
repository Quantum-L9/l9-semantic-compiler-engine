"""How an outbound adapter calls a public surface of another compiled product (docs/adr/0031).

Realizes ``product_topology.schema.yaml#adapter_composition_resolution``, admitted by Semantic Foundation
v3.66.0. A composition maps each operation of the port to one surface of one consumed package, its request
from the operation's parameters, and every outcome of that surface to an outcome of the port. It is checked
here against documents only: the behavior contracts of the product that call the port, and the ones the
package attests and carries. Nothing is called and nothing is resolved by name.

A code under ``refusals`` makes the topology invalid for compilation. A code under ``unresolved`` leaves the
adapter an unresolved obligation. With neither, the adapter is completely determined and
:func:`compose` returns what an ``l9.implementation-ir/v4`` records of it.
"""

from __future__ import annotations

import copy
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from ..engine.canonical import digest
from .behavior_contract import DocumentTypes, behavior_contract_digest, is_text

COMPOSITION = "composition"
PACKAGE_UNRESOLVED = "composition_package_unresolved"
SURFACE_UNRESOLVED = "composition_surface_unresolved"
_OPAQUE = "opaque"
_CONSTRUCTED = ("record", "list")
_REMOTE = "invoke"
_READ = "read"
_ANSWERS_NOTHING = ("unavailable", "unknown")
_UNAVAILABLE = "unavailable"
_OPERATION_KEYS = {"operation", "surface", "request", "outcomes"}
_OUTCOME_KEYS = {"provider_outcomes", "outcome"}


@dataclass(frozen=True)
class ProvidedPackage:
    """One compiled package given to the build: its manifest, the digest recorded for it, its documents by ref."""

    product_ref: str
    version: str
    manifest: Mapping[str, Any]
    manifest_digest: str
    documents: Mapping[str, Mapping[str, Any]]


@dataclass(frozen=True)
class Composed:
    """The codes of one adapter's composition, as ``(code, where)``, and the resolved record without any.

    ``exports`` names the callable the package attests for each composed surface.
    """

    refusals: tuple[tuple[str, str], ...] = ()
    unresolved: tuple[tuple[str, str], ...] = ()
    record: Mapping[str, Any] | None = None
    exports: Mapping[str, Any] = field(default_factory=dict)


# ── values and the slots they enter ──────────────────────────────────────────


@dataclass(frozen=True)
class _Value:
    """What is known of one value: its sort, the values it can take when they are known, absence and null."""

    sort: str
    values: frozenset[str] | None = None
    optional: bool = False
    nullable: bool = False


@dataclass(frozen=True)
class _Operation:
    """One operation of a port, with every enum replaced by its values."""

    operation_class: str
    parameters: Mapping[str, _Value]
    outcomes: Mapping[str, tuple[str, Mapping[str, _Value]]]


def _mapping(value: Any) -> Mapping[str, Any]:
    return value if isinstance(value, Mapping) else {}


def _filled(value: Any) -> bool:
    return isinstance(value, list) and bool(value)


def _named(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _slot(entry: Mapping[str, Any], enums: Mapping[str, Sequence[str]]) -> _Value:
    values = enums.get(entry["sort"])
    return _Value(
        entry["sort"] if values is None else "enum",
        None if values is None else frozenset(values),
        entry["optional"],
        entry["nullable"],
    )


def _literal(value: Any) -> _Value | None:
    if value is None:
        return _Value("null", nullable=True)
    if isinstance(value, bool):
        return _Value("bool")
    if isinstance(value, int):
        return _Value("int") if DocumentTypes.is_integer(value) else None
    return _Value("string", frozenset({value})) if is_text(value) else None


def _fits(value: _Value | None, slot: _Value) -> bool:
    """``adapter_composition_resolution.fit``."""
    if (
        value is None
        or (value.optional and not slot.optional)
        or (value.nullable and not slot.nullable)
    ):
        return False
    if value.sort == "null" or slot.sort == _OPAQUE:
        return True
    if value.sort in _CONSTRUCTED:
        return False
    if slot.sort == "enum":
        # Known values are those of a literal, or of an enum of the other document.
        return value.values is not None and value.values <= (slot.values or frozenset())
    if slot.sort == "string":
        return value.sort in ("string", "enum", "digest")
    return value.sort == slot.sort


def _enums(document: Mapping[str, Any]) -> dict[str, Sequence[str]]:
    return {enum["id"]: enum["values"] for enum in document["enums"]}


def _port_operations(
    document: Mapping[str, Any], port_ref: str
) -> dict[str, _Operation]:
    enums = _enums(document)
    return {
        operation["operation"]: _Operation(
            operation["class"],
            {p["name"]: _slot(p, enums) for p in operation["parameters"]},
            {
                o["outcome"]: (
                    o["class"],
                    {f["name"]: _slot(f, enums) for f in o["fields"]},
                )
                for o in operation["outcomes"]
            },
        )
        for port in document["ports"]
        if port["port_ref"] == port_ref
        for operation in port["operations"]
    }


# ── the shape of the declaration ─────────────────────────────────────────────


def _value_declared(value: Any, *, request: bool) -> bool:
    if not isinstance(value, Mapping) or len(value) != 1:
        return False
    ((kind, body),) = value.items()
    if kind == "const":
        return _literal(body) is not None
    if request:
        return (kind == "parameter" and _named(body)) or (
            kind == "record"
            and isinstance(body, Mapping)
            and all(
                _named(k) and _value_declared(v, request=True) for k, v in body.items()
            )
        )
    return kind == "member" and _filled(body) and all(map(_named, body))


def _outcome_declared(entry: Any) -> bool:
    if not isinstance(entry, Mapping) or not (
        _OUTCOME_KEYS <= set(entry) <= _OUTCOME_KEYS | {"fields"}
    ):
        return False
    fields = entry.get("fields", {})
    return (
        _filled(entry["provider_outcomes"])
        and all(map(_named, entry["provider_outcomes"]))
        and _named(entry["outcome"])
        and isinstance(fields, Mapping)
        and all(
            _named(k) and _value_declared(v, request=False) for k, v in fields.items()
        )
    )


def _declared(composition: Any) -> bool:
    return (
        isinstance(composition, Mapping)
        and set(composition) == {"product_ref", "operations"}
        and _named(composition["product_ref"])
        and _filled(composition["operations"])
        and all(
            isinstance(op, Mapping)
            and set(op) == _OPERATION_KEYS
            and _named(op["operation"])
            and _named(op["surface"])
            and _value_declared(op["request"], request=True)
            and _filled(op["outcomes"])
            and all(map(_outcome_declared, op["outcomes"]))
            for op in composition["operations"]
        )
    )


# ── the request ──────────────────────────────────────────────────────────────


def _parameters_named(value: Mapping[str, Any]) -> set[str]:
    ((kind, body),) = value.items()
    if kind == "record":
        return {name for inner in body.values() for name in _parameters_named(inner)}
    return {body} if kind == "parameter" else set()


def _request_problem(
    request: Mapping[str, Any],
    parameters: Mapping[str, _Value],
    provider: Mapping[str, Any],
) -> str | None:
    """Why the provider's surface may not be given *request*, or None."""
    if differing := _parameters_named(request) ^ set(parameters):
        return f"parameters {sorted(differing)}"
    if set(request) == {"parameter"}:
        whole = parameters[request["parameter"]]
        if whole == _Value(_OPAQUE):
            return None
        return "the whole request is not one opaque value"
    if set(request) != {"record"}:
        return "the request is not a record"
    enums = _enums(provider)
    inputs = {tuple(i["path"]): _slot(i, enums) for i in provider["inputs"]}
    given: set[tuple[str, ...]] = set()

    def member(
        value: Mapping[str, Any], path: tuple[str, ...], read: bool
    ) -> str | None:
        """*read*: an input reads a record that holds this member."""
        ((kind, body),) = value.items()
        read = read or path in inputs
        if kind == "record":
            for name, inner in body.items():
                if problem := member(inner, (*path, name), read):
                    return problem
        if path not in inputs:
            if read or not path or (kind == "record" and body):
                return None
            return f"no input reads {'.'.join(path)}"
        given.add(path)
        got = (
            _Value("record")
            if kind == "record"
            else parameters[body]
            if kind == "parameter"
            else _literal(body)
        )
        if kind == "parameter" and parameters[body].sort == _OPAQUE:
            # The provider checks the members of an opaque value when it is called.
            given.update(p for p in inputs if p[: len(path)] == path)
        return None if _fits(got, inputs[path]) else f"{'.'.join(path)} does not fit"

    if problem := member(request, (), False):
        return problem
    missing = [
        ".".join(path)
        for path, slot in inputs.items()
        if not slot.optional and path not in given
    ]
    return f"no value for {missing}" if missing else None


# ── the outcomes ─────────────────────────────────────────────────────────────


def _member(
    types: DocumentTypes, result: Any, path: Sequence[str], site: Any
) -> tuple[bool, _Value | None]:
    """(the provider's outcome has the member at *site*, what is known of it)."""
    node = result
    for name in path:
        if not isinstance(node, Mapping) or set(node) != {"record"}:
            return True, None
        if name not in node["record"]:
            return False, None
        node = node["record"][name]
    if set(node) in ({"record"}, {"list"}):
        return True, _Value(next(iter(node)))
    if set(node) == {"const"}:
        return True, _literal(node["const"])
    if set(node) == {"sym", "sort"}:
        return True, _Value("enum", frozenset({node["sym"]}))
    sort, optional, nullable = types.of(node, site)
    if sort is None:
        return True, None
    values = types.enums.get(sort)
    return True, _Value(
        sort if values is None else "enum",
        None if values is None else frozenset(values),
        optional,
        nullable,
    )


def _judge_operation(
    declared: Mapping[str, Any],
    port: _Operation,
    provider: Mapping[str, Any],
    refuse: Callable[[str, str], None],
) -> None:
    name = declared["operation"]
    if port.operation_class != _READ:
        refuse("composition_operation_not_read", name)
    if (
        provider["ports"]
        or provider["effects"]
        or any(entry["from"] == "context" for entry in provider["inputs"])
    ):
        refuse("composition_surface_not_composable", declared["surface"])
        return
    if problem := _request_problem(declared["request"], port.parameters, provider):
        refuse("composition_request_incompatible", f"{name}: {problem}")
    types = DocumentTypes(provider)
    covered = [o for entry in declared["outcomes"] for o in entry["provider_outcomes"]]
    for outcome in types.outcomes:
        if outcome not in covered:
            refuse("composition_outcome_unmapped", f"{name}: {outcome}")
        elif covered.count(outcome) > 1:
            refuse("composition_outcome_ambiguous", f"{name}: {outcome}")
    for entry in declared["outcomes"]:
        if entry["outcome"] not in port.outcomes:
            refuse("composition_outcome_unknown", f"{name}: {entry['outcome']}")
            continue
        _judge_entry(name, entry, port.outcomes[entry["outcome"]], types, refuse)


def _judge_entry(
    name: str,
    entry: Mapping[str, Any],
    answer: tuple[str, Mapping[str, _Value]],
    types: DocumentTypes,
    refuse: Callable[[str, str], None],
) -> None:
    answer_class, slots = answer
    fields = entry.get("fields", {})
    held: set[str] = set()
    for extra in sorted(set(fields) - set(slots)):
        refuse("composition_field_incompatible", f"{name}: {extra} is not a field")
    for provided in entry["provider_outcomes"]:
        outcome = types.outcomes.get(provided)
        if outcome is None:
            refuse("composition_outcome_unknown", f"{name}: {provided}")
            continue
        if outcome["class"] in _ANSWERS_NOTHING and answer_class != _UNAVAILABLE:
            refuse("composition_outcome_promoted", f"{name}: {provided}")
        for site in types.sites_of(provided):
            for field_name, slot in slots.items():
                value = fields.get(field_name)
                present, got = False, None
                if value is not None and "const" in value:
                    present, got = True, _literal(value["const"])
                elif value is not None:
                    present, got = _member(
                        types, outcome["result"], value["member"], site
                    )
                    if present:
                        held.add(field_name)
                if not (_fits(got, slot) if present else slot.optional):
                    refuse(
                        "composition_field_incompatible",
                        f"{name}: {provided} -> {field_name}",
                    )
    for field_name, value in fields.items():
        if "member" in value and field_name in slots and field_name not in held:
            refuse(
                "composition_field_incompatible",
                f"{name}: no outcome of the entry has {'.'.join(value['member'])}",
            )


# ── adapter_composition_resolution ───────────────────────────────────────────


@dataclass
class _Codes:
    refusals: list[tuple[str, str]] = field(default_factory=list)
    unresolved: list[tuple[str, str]] = field(default_factory=list)

    def refuse(self, code: str, where: Any) -> None:
        if (code, str(where)) not in self.refusals:
            self.refusals.append((code, str(where)))

    def open(self, code: str, where: Any) -> None:
        self.unresolved.append((code, str(where)))

    def composed(
        self,
        record: Mapping[str, Any] | None = None,
        exports: Mapping[str, Any] | None = None,
    ) -> Composed:
        clean = not self.refusals and not self.unresolved
        return Composed(
            tuple(self.refusals),
            tuple(self.unresolved),
            record if clean else None,
            exports or {},
        )


def _wanted(
    declared: Mapping[str, Any],
    consumers: Iterable[Mapping[str, Any]],
    port_ref: str,
    codes: _Codes,
) -> dict[str, _Operation]:
    """The operations the product's behaviors call on the port, each mapped by exactly one entry."""
    wanted: dict[str, _Operation] = {}
    for document in consumers:
        for name, operation in _port_operations(document, port_ref).items():
            if wanted.setdefault(name, operation) != operation:
                codes.refuse("composition_operation_ambiguous", name)
    names = [operation["operation"] for operation in declared["operations"]]
    for name in sorted(set(names)):
        if names.count(name) > 1:
            codes.refuse("composition_operation_ambiguous", name)
        if name not in wanted:
            codes.refuse("composition_operation_unknown", name)
    for name in sorted(set(wanted) - set(names)):
        codes.refuse("composition_operation_unmapped", name)
    return wanted


def attested_surfaces(manifest: Mapping[str, Any]) -> dict[str, Mapping[str, Any]]:
    """Surface id -> what a package's manifest attests of its generated behavior."""
    entries = _mapping(manifest.get("emission")).get("generated_behavior") or []
    return {entry["surface"]: entry for entry in entries}


def compose(
    adapter: Mapping[str, Any],
    *,
    group: str,
    outbound_ports: Iterable[Any],
    products: Iterable[Mapping[str, Any]],
    pins: Mapping[str, Any],
    consumers: Iterable[Mapping[str, Any]],
    packages: Iterable[ProvidedPackage],
) -> Composed:
    """Judge the composition *adapter* declares.

    *products* are the entries of ``relationships.products``, *pins* the distribution version the product
    pins for each, and *consumers* its own behavior contracts.
    """
    codes = _Codes()
    declared: Any = adapter.get(COMPOSITION)
    if not _declared(declared):
        codes.refuse("composition_shape_invalid", adapter.get("adapter_ref"))
        return codes.composed()
    port_ref = adapter.get("realizes_port") or adapter.get("port_ref")
    if group != "outbound" or port_ref not in set(outbound_ports):
        codes.refuse("composition_not_outbound", port_ref)
    if adapter.get("implementation_ref") is not None:
        codes.refuse(
            "composition_implementation_conflict", adapter["implementation_ref"]
        )
    product = declared["product_ref"]
    if not any(
        _mapping(p).get("product_ref") == product and p.get("relation") != _REMOTE
        for p in products
    ):
        codes.refuse("composition_product_undeclared", product)
    wanted = _wanted(declared, consumers, str(port_ref), codes)

    given = [p for p in packages if p.product_ref == product]
    if len(given) != 1:
        codes.open(PACKAGE_UNRESOLVED, product)
        return codes.composed()
    (package,) = given
    if (
        package.manifest.get("product_ref") != product
        or package.version != pins.get(product)
        or digest(package.manifest) != package.manifest_digest
    ):
        codes.refuse("composition_package_mismatch", product)
        return codes.composed()
    attested = attested_surfaces(package.manifest)
    operations = []
    for operation in declared["operations"]:
        surface = attested.get(operation["surface"], {})
        ref = surface.get("behavior_contract_ref")
        document = package.documents.get(ref) if isinstance(ref, str) else None
        if document is None:
            codes.open(SURFACE_UNRESOLVED, operation["surface"])
            continue
        if behavior_contract_digest(document) != surface["behavior_contract_digest"]:
            codes.refuse("composition_package_mismatch", operation["surface"])
            continue
        operations.append(composed_operation(operation, surface))
        if operation["operation"] in wanted:
            _judge_operation(
                operation, wanted[operation["operation"]], document, codes.refuse
            )
    return codes.composed(
        {
            "product_ref": product,
            "package_manifest_digest": package.manifest_digest,
            "operations": operations,
        },
        {
            operation["surface"]: attested[operation["surface"]].get("exported_as")
            for operation in operations
        },
    )


def composed_operation(
    operation: Mapping[str, Any], attested: Mapping[str, Any]
) -> dict[str, Any]:
    """The declaration of one operation, exactly, plus the behavior contract the package attests for it."""
    return {
        "operation": operation["operation"],
        "surface": operation["surface"],
        "behavior_contract_ref": attested["behavior_contract_ref"],
        "behavior_contract_digest": attested["behavior_contract_digest"],
        "request": copy.deepcopy(operation["request"]),
        "outcomes": copy.deepcopy(operation["outcomes"]),
    }

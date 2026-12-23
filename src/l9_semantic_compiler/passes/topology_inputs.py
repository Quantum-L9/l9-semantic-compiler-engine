"""Candidate ProductTopology inputs: provider compatibility and pattern role placement.

Realizes ``product_topology.schema.yaml#provider_input_resolution`` and
``#pattern_role_resolution``, a Foundation candidate (v3.66.0, ADR-056) this compiler does not pin.
Without the named gate no caller reads these fields: they stay descriptive, and Stage 11 keeps
reporting BLK-1.

* Providers. Every ``bindings.provider_bindings`` entry is judged once for each port its adapter
  realizes, by the compiler's one evaluator (``passes/provider_compatibility.py``) over the pinned
  catalogs. No entry answers for another, a missing input stays unknown, a missing optional
  capability is a named degradation, and nothing is selected, ordered or failed over. An entry with
  an invalid input is not judged: it names the refusal and carries no result.
* Pattern roles. A coordinate ``{pattern_ref, source_field, item}`` places one obligation of a
  selected pattern on the port or adapter that declares it. Placement is where an obligation lives,
  never evidence that it holds.

A code under ``refusals`` makes the topology invalid; one under ``unresolved`` keeps an entry
``incompatible_until_resolved``. The codes are the candidate schema's own, checked against it when
it is loaded (:func:`undeclared_or_unimplemented`).
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from ..engine.errors import InvalidRequest
from .pattern_port_obligations import SOURCE_FIELD_OPERATORS
from .provider_compatibility import (
    ADMITTED,
    INCOMPATIBLE,
    RUNTIME,
    SEMANTIC,
    TIERS_REF,
    UNTIL_RESOLVED,
    CapabilitySemantics,
    admitted_semantics,
    evaluate,
)

TOPOLOGY_INPUTS_PENDING_ADMISSION_GATE = (
    "l9.semantic-compiler.gate/topology-provider-inputs-pending-foundation-admission@1"
)
TOPOLOGY_INPUTS_PENDING_ADMISSION = "TOPOLOGY_PROVIDER_INPUTS_PENDING_ADMISSION"

CAPABILITY_LISTS = ("required_capabilities", "optional_capabilities")
ENTRY_INPUTS = ("provider_binding_ref", "deployment_profile", "server_version")
PATTERN_ROLE_REFS = "pattern_role_refs"
COORDINATE = ("pattern_ref", "source_field", "item")
PLACEABLE_SOURCE_FIELDS = ("structure.nodes", "guarantees", "architecture_obligations")
_PORT_GROUPS = ("inbound", "outbound", "extension")
_ADAPTER_GROUPS = ("inbound", "outbound", "provider", "integration")
_PORT_LINKS = ("port_ref", "realizes_port")
_ADAPTER_PROVIDER_NAMES = ("provider", "provider_ref")
_UNKNOWN = "unknown"
_VERSION = re.compile(r"[0-9]+(?:\.[0-9]+)*\Z")
_COMPATIBLE = (SEMANTIC, RUNTIME)

# Schema block -> every code this module reports from it.
CODES: dict[str, frozenset[str]] = {
    "provider_input_resolution.unresolved": frozenset(
        {
            "provider_binding_undeclared",
            "provider_binding_unresolved",
            "provider_name_unconfirmed",
            "provider_not_permitted",
            "deployment_profile_not_covered",
            "port_capabilities_unjudged",
            "optional_capability_missing_without_degradation_contract",
            "optional_capability_unresolved",
        }
    ),
    "provider_input_resolution.refusals": frozenset(
        {
            "capability_list_invalid",
            "provider_binding_adapter_invalid",
            "provider_binding_ambiguous",
            "provider_binding_class_invalid",
            "provider_name_contradicted",
            "deployment_profile_undefined",
            "server_version_invalid",
        }
    ),
    "pattern_role_resolution.refusals": frozenset(
        {
            "pattern_role_ref_invalid",
            "pattern_not_selected",
            "pattern_not_admitted",
            "pattern_source_field_invalid",
            "pattern_item_unknown",
        }
    ),
}
# Entry shape -> the candidate fields read from it.
_CANDIDATE_FIELDS = {
    "port_binding_list": (*CAPABILITY_LISTS, PATTERN_ROLE_REFS),
    "adapter_requirement_list": (PATTERN_ROLE_REFS,),
    "binding_requirement_list": ("adapter_ref", *ENTRY_INPUTS, "technology_ref"),
}


@dataclass(frozen=True)
class TopologyInputsCandidate:
    """The candidate topology schema behind the gate, and its pending-admission label.

    Loaded only by ``product/topology_inputs_candidate.py``. The admitted pin never moves: the
    product's topology is still validated against the pinned schema, and only the fields above are
    read under the candidate.
    """

    schema: Mapping[str, Any]
    label: Mapping[str, Any]


def topology_inputs_gate(gate: Any) -> None:
    """The exact named gate, or a typed refusal (an unknown gate never silently compiles)."""
    if gate != TOPOLOGY_INPUTS_PENDING_ADMISSION_GATE:
        raise InvalidRequest(
            "unknown pending-admission gate for the topology provider inputs",
            diagnostics={
                "gate": gate,
                "expected": TOPOLOGY_INPUTS_PENDING_ADMISSION_GATE,
            },
        )


def undeclared_or_unimplemented(schema: Mapping[str, Any]) -> list[str]:
    """Where the candidate *schema* and this module differ; empty when they agree exactly."""
    problems: list[str] = []
    shapes = _mapping(schema.get("entry_shapes"))
    for shape, fields in _CANDIDATE_FIELDS.items():
        declared = _mapping(_mapping(shapes.get(shape)).get("fields"))
        problems += [f"entry_shapes.{shape}.{f}" for f in fields if f not in declared]
    for path, codes in CODES.items():
        block, member = path.split(".")
        if set(_mapping(_mapping(schema.get(block)).get(member))) != codes:
            problems.append(path)
    if _mapping(schema.get("provider_input_resolution")).get("evaluation") != TIERS_REF:
        problems.append("provider_input_resolution.evaluation")
    placeable = {f: SOURCE_FIELD_OPERATORS[f][0] for f in PLACEABLE_SOURCE_FIELDS}
    roles = _mapping(schema.get("pattern_role_resolution"))
    if roles.get("source_fields") != placeable:
        problems.append("pattern_role_resolution.source_fields")
    return problems


def declares_candidate_inputs(topology: Mapping[str, Any]) -> bool:
    """True when *topology* declares at least one candidate field, so the gate changes something."""
    return (
        declares_pattern_roles(topology)
        or any(map(_declares_capabilities, _ports(topology).values()))
        or any(
            k in entry for entry in _provider_entries(topology) for k in ENTRY_INPUTS
        )
    )


def declares_pattern_roles(topology: Mapping[str, Any]) -> bool:
    entries = [*_ports(topology).values(), *_adapters(topology)]
    return any(PATTERN_ROLE_REFS in entry for entry in entries)


# ─────────────────────────────────────────────────────────────────────────────
# Reading the topology
# ─────────────────────────────────────────────────────────────────────────────


def _mapping(value: Any) -> Mapping[str, Any]:
    return value if isinstance(value, Mapping) else {}


def _list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def _text(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _entries(section: Any, groups: Iterable[str]) -> list[Mapping[str, Any]]:
    return [
        entry
        for group in groups
        for entry in _list(_mapping(section).get(group))
        if isinstance(entry, Mapping)
    ]


def _ports(topology: Mapping[str, Any]) -> dict[str, Mapping[str, Any]]:
    return {
        port["port_ref"]: port
        for port in _entries(topology.get("ports"), _PORT_GROUPS)
        if _text(port.get("port_ref"))
    }


def _adapters(topology: Mapping[str, Any]) -> list[Mapping[str, Any]]:
    # An adapter's identity is its ``adapter_ref``; an ``id`` is descriptive (entry_shapes).
    return [
        adapter
        for adapter in _entries(topology.get("adapters"), _ADAPTER_GROUPS)
        if _text(adapter.get("adapter_ref"))
    ]


def _provider_entries(topology: Mapping[str, Any]) -> list[Mapping[str, Any]]:
    declared = _mapping(topology.get("bindings")).get("provider_bindings")
    return [entry for entry in _list(declared) if isinstance(entry, Mapping)]


def _realized_ports(
    adapter: Mapping[str, Any], ports: Mapping[str, Mapping[str, Any]]
) -> list[str]:
    links = [adapter.get(key) for key in _PORT_LINKS]
    return sorted({ref for ref in ports if ref in links})


def _tokens(port: Mapping[str, Any], key: str) -> list[str]:
    return [token for token in _list(port.get(key)) if _text(token)]


def _declares_capabilities(port: Mapping[str, Any]) -> bool:
    return any(key in port for key in CAPABILITY_LISTS)


def _name(value: Any) -> str | None:
    """A provider name in its comparison form (without case), or None when it is not text."""
    return value.strip().casefold() if _text(value) else None


# ─────────────────────────────────────────────────────────────────────────────
# Provider compatibility
# ─────────────────────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class ProviderAuthority:
    """The pinned catalogs a provider entry is judged against; both are admitted at the pin."""

    semantics: CapabilitySemantics
    bindings: Mapping[str, Mapping[str, Any]]
    provider_names: frozenset[str | None]

    @classmethod
    def from_catalogs(
        cls,
        technology_capabilities: Mapping[str, Any],
        binding_catalog: Mapping[str, Any],
    ) -> ProviderAuthority:
        bindings = {
            entry["id"]: entry
            for entry in _list(binding_catalog.get("bindings"))
            if isinstance(entry, Mapping) and _text(entry.get("id"))
        }
        technologies = [
            _mapping(entry).get("id")
            for entry in _list(technology_capabilities.get("technologies"))
        ]
        providers = [i for i, b in bindings.items() if b.get("class") == "provider"]
        return cls(
            semantics=admitted_semantics(technology_capabilities),
            bindings=bindings,
            provider_names=frozenset(map(_name, [*technologies, *providers])) - {None},
        )


@dataclass
class _Providers:
    topology: Mapping[str, Any]
    authority: ProviderAuthority
    contracts: frozenset[str]
    receipts: Sequence[Mapping[str, Any]]

    def __post_init__(self) -> None:
        self.ports = _ports(self.topology)
        self.adapters = _adapters(self.topology)
        self.declared = _provider_entries(self.topology)
        self.refusals: list[dict[str, Any]] = []
        self.invalid_ports: set[str] = set()
        providers = _mapping(self.topology.get("providers"))
        self.allowed = self._provider_list(providers.get("allowed"))
        self.prohibited = self._provider_list(providers.get("prohibited"))
        degradation = _mapping(self.topology.get("runtime")).get(
            "degradation_contract_refs"
        )
        self.degradation_contracts = [
            ref for ref in _list(degradation) if _text(ref) and ref in self.contracts
        ]

    @staticmethod
    def _provider_list(value: Any) -> set[str | None]:
        names = (
            entry.get("provider") if isinstance(entry, Mapping) else entry
            for entry in _list(value)
        )
        return {_name(name) for name in names} - {None}

    def refuse(self, code: str, at: Any) -> None:
        refusal = {"code": code, "at": at}
        if refusal not in self.refusals:
            self.refusals.append(refusal)

    def check_capability_lists(self) -> None:
        aliases = self.authority.semantics.aliases
        for ref, port in self.ports.items():
            named: list[str] = []
            for key in CAPABILITY_LISTS:
                if key in port and (
                    not isinstance(port[key], list) or not all(map(_text, port[key]))
                ):
                    self.invalid_ports.add(ref)
                named += [aliases.get(token, token) for token in _tokens(port, key)]
            if len(named) != len(set(named)):
                self.invalid_ports.add(ref)
            if ref in self.invalid_ports:
                self.refuse("capability_list_invalid", ref)

    def judged(self) -> list[tuple[Mapping[str, Any], Mapping[str, Any]]]:
        """(entry, adapter) for each entry the shape governs and whose adapter is exactly one."""
        forbidden = _list(_mapping(self.topology.get("adapters")).get("forbidden"))
        named = [entry.get("adapter_ref") for entry in self.declared]
        judged = []
        for entry in self.declared:
            ref = entry.get("adapter_ref")
            matches = [a for a in self.adapters if a["adapter_ref"] == ref]
            realized = [p for a in matches for p in _realized_ports(a, self.ports)]
            governed = any(key in entry for key in ENTRY_INPUTS) or any(
                _declares_capabilities(self.ports[p]) for p in realized
            )
            if not governed:
                continue
            if len(matches) != 1 or not realized or ref in forbidden:
                self.refuse("provider_binding_adapter_invalid", ref)
            elif named.count(ref) > 1:
                self.refuse("provider_binding_ambiguous", ref)
            else:
                judged.append((entry, matches[0]))
        return judged

    def binding_of(
        self, entry: Mapping[str, Any], adapter: Mapping[str, Any]
    ) -> tuple[Mapping[str, Any] | None, list[str], list[str]]:
        """The binding the entry names, the codes that keep it from resolving, its invalid inputs."""
        semantics = self.authority.semantics
        at = adapter["adapter_ref"]
        invalid: list[str] = []

        def refuse(code: str, where: Any) -> None:
            self.refuse(code, where)
            invalid.append(code)

        profile = entry.get("deployment_profile", _UNKNOWN)
        known_profile = profile in semantics.deployment_profiles
        if profile != _UNKNOWN and not known_profile:
            refuse("deployment_profile_undefined", at)
        version = entry.get("server_version", _UNKNOWN)
        if version != _UNKNOWN and not (
            isinstance(version, str) and _VERSION.match(version)
        ):
            refuse("server_version_invalid", at)
        ref = entry.get("provider_binding_ref", _UNKNOWN)
        if ref == _UNKNOWN:
            return None, ["provider_binding_undeclared"], invalid
        binding = self.authority.bindings.get(ref) if isinstance(ref, str) else None
        if binding is None:
            return None, ["provider_binding_unresolved"], invalid
        if binding.get("class") != "provider":
            refuse("provider_binding_class_invalid", ref)
            return None, [], invalid
        codes: list[str] = []
        technology = _mapping(binding.get("provider")).get("technology")
        identity = {_name(technology), _name(ref)}
        names = [adapter[key] for key in _ADAPTER_PROVIDER_NAMES if key in adapter]
        names += [entry["technology_ref"]] if "technology_ref" in entry else []
        for name in map(_name, names):
            if name in identity:
                continue
            if name in self.authority.provider_names:
                refuse("provider_name_contradicted", at)
            else:
                codes.append("provider_name_unconfirmed")
        if not identity & self.allowed or identity & self.prohibited:
            codes.append("provider_not_permitted")
        if known_profile and profile not in _list(binding.get("deployment_profiles")):
            codes.append("deployment_profile_not_covered")
        return binding, codes, invalid

    def not_judged(self, port_ref: str, invalid: Sequence[str]) -> dict[str, Any]:
        """What an entry says about *port_ref* when an input is invalid; empty when none is."""
        codes = {*invalid}
        if port_ref in self.invalid_ports:
            codes.add("capability_list_invalid")
        if not codes:
            return {}
        return {
            "result": None,
            "outcome": None,
            "invalid": sorted(codes),
            "unresolved": [],
            "required": {},
            "optional": {},
        }

    def evaluate(
        self,
        tokens: Sequence[str],
        binding: Mapping[str, Any] | None,
        entry: Mapping[str, Any],
    ) -> tuple[str, dict[str, dict[str, Any]]]:
        if binding is None:
            # Without a binding there is no fact about any token, so nothing is evaluated.
            return UNTIL_RESOLVED, {t: {"result": UNTIL_RESOLVED} for t in tokens}
        found = evaluate(
            tokens,
            semantics=self.authority.semantics,
            binding=binding,
            binding_admission=ADMITTED,
            deployment_profile=entry.get("deployment_profile", _UNKNOWN),
            server_version=entry.get("server_version", _UNKNOWN),
            receipts=self.receipts,
        )
        return found["overall"], {
            token: {"result": decided["result"], "rule": decided["rule"]}
            for token, decided in found["tokens"].items()
        }

    def judge(
        self, entry: Mapping[str, Any], adapter: Mapping[str, Any]
    ) -> list[dict[str, Any]]:
        binding, qualifiers, invalid = self.binding_of(entry, adapter)
        records = []
        for port_ref in _realized_ports(adapter, self.ports):
            port = self.ports[port_ref]
            codes = list(qualifiers)
            result, required = self.evaluate(
                _tokens(port, "required_capabilities"), binding, entry
            )
            optional: dict[str, dict[str, Any]] = {}
            for token in _tokens(port, "optional_capabilities"):
                decided, detail = self.evaluate([token], binding, entry)
                state = "unresolved"
                if decided in _COMPATIBLE:
                    state = "provided"
                elif decided != INCOMPATIBLE:
                    codes.append("optional_capability_unresolved")
                elif self.degradation_contracts:
                    state = "degraded"
                else:
                    codes.append(
                        "optional_capability_missing_without_degradation_contract"
                    )
                optional[token] = {"state": state, **detail[token]}
            if codes and result != INCOMPATIBLE:
                result = UNTIL_RESOLVED
            records.append(
                {
                    "adapter_ref": adapter["adapter_ref"],
                    "port_ref": port_ref,
                    "provider_binding_ref": entry.get("provider_binding_ref"),
                    "deployment_profile": entry.get("deployment_profile"),
                    "server_version": entry.get("server_version"),
                    "result": result,
                    "outcome": self.authority.semantics.outcomes[result],
                    "invalid": [],
                    "unresolved": sorted(set(codes)),
                    "required": required,
                    "optional": optional,
                    **self.not_judged(port_ref, invalid),
                }
            )
        return records

    def without_entry(self) -> tuple[list[dict[str, Any]], list[dict[str, str]]]:
        """Adapters of a port with capabilities that no entry names: unproven, or no provider."""
        named = [entry.get("adapter_ref") for entry in self.declared]
        undeclared, not_applicable = [], []
        for adapter in self.adapters:
            if adapter["adapter_ref"] in named:
                continue
            for port_ref in _realized_ports(adapter, self.ports):
                if not _declares_capabilities(self.ports[port_ref]):
                    continue
                where = {"adapter_ref": adapter["adapter_ref"], "port_ref": port_ref}
                if any(key in adapter for key in _ADAPTER_PROVIDER_NAMES):
                    undeclared.append(
                        {
                            **where,
                            "result": UNTIL_RESOLVED,
                            "outcome": self.authority.semantics.outcomes[
                                UNTIL_RESOLVED
                            ],
                            "invalid": [],
                            "unresolved": ["provider_binding_undeclared"],
                            "required": {},
                            "optional": {},
                            **self.not_judged(port_ref, ()),
                        }
                    )
                else:
                    not_applicable.append(where)
        return undeclared, not_applicable

    def substitutable(self, entries: Sequence[Mapping[str, Any]]) -> list[list[str]]:
        contracts = _mapping(self.topology.get("providers")).get(
            "substitution_contract_refs"
        )
        if not any(map(_text, _list(contracts))):
            return []
        by_port: dict[str, list[str]] = {}
        for entry in entries:
            if entry["result"] in _COMPATIBLE:
                by_port.setdefault(entry["port_ref"], []).append(entry["adapter_ref"])
        return sorted(sorted(refs) for refs in by_port.values() if len(refs) > 1)


def names_a_provider(topology: Mapping[str, Any]) -> bool:
    """True when *topology* names a provider anywhere, so a provider-free claim would be false."""
    allowed = _mapping(topology.get("providers")).get("allowed")
    return bool(
        _list(allowed)
        or _provider_entries(topology)
        or any(
            key in adapter
            for adapter in _adapters(topology)
            for key in _ADAPTER_PROVIDER_NAMES
        )
    )


def resolve_providers(
    topology: Mapping[str, Any],
    authority: ProviderAuthority,
    *,
    resolved_contracts: Iterable[str],
    receipts: Sequence[Mapping[str, Any]] = (),
) -> dict[str, Any]:
    """Judge every provider entry of *topology* on its own; select nothing.

    *resolved_contracts* are the contract identities the product's own declared contract authority
    resolves: a degradation contract outside them is not a contract, so it accepts no degradation.
    """
    providers = _Providers(topology, authority, frozenset(resolved_contracts), receipts)
    providers.check_capability_lists()
    judged = providers.judged()
    entries = [record for entry, a in judged for record in providers.judge(entry, a)]
    undeclared, not_applicable = providers.without_entry()
    entries += undeclared
    answered = {p for _, a in judged for p in _realized_ports(a, providers.ports)}
    return {
        "refusals": sorted(
            providers.refusals, key=lambda r: (str(r["code"]), str(r["at"]))
        ),
        "entries": entries,
        "not_applicable": not_applicable,
        "port_capabilities_unjudged": sorted(
            ref
            for ref, port in providers.ports.items()
            if _declares_capabilities(port) and ref not in answered
        ),
        "degradations": [
            {
                "port_ref": e["port_ref"],
                "adapter_ref": e["adapter_ref"],
                "capability": token,
                "contract_refs": list(providers.degradation_contracts),
            }
            for e in entries
            for token, detail in e["optional"].items()
            if detail["state"] == "degraded"
        ],
        "substitutable": providers.substitutable(entries),
    }


# ─────────────────────────────────────────────────────────────────────────────
# Pattern role placement
# ─────────────────────────────────────────────────────────────────────────────


def resolve_pattern_roles(
    topology: Mapping[str, Any], pattern_catalog: Mapping[str, Any] | None
) -> dict[str, Any]:
    """Which declared ports and adapters carry which obligation of the selected patterns.

    Without a catalog (None) what the topology alone decides is still refused, and every other
    coordinate is ``undecided``: neither placed nor refused.
    """
    patterns = {
        record["id"]: record
        for record in _list(_mapping(pattern_catalog).get("patterns"))
        if isinstance(record, Mapping) and _text(record.get("id"))
    }
    selected = _list(
        _mapping(topology.get("architecture")).get("required_pattern_refs")
    )
    refusals: list[dict[str, Any]] = []
    placed: dict[tuple[str, ...], list[str]] = {}
    holders = [*_ports(topology).items()]
    holders += [(a["adapter_ref"], a) for a in _adapters(topology)]
    for holder, entry in holders:
        if PATTERN_ROLE_REFS not in entry:
            continue
        declared = entry[PATTERN_ROLE_REFS]
        seen: set[tuple[str, ...]] = set()
        for ref in declared if isinstance(declared, list) else [None]:
            coordinate = _coordinate(ref)
            code = (
                "pattern_role_ref_invalid"
                if coordinate is None or coordinate in seen
                else _role_problem(
                    coordinate, selected, None if pattern_catalog is None else patterns
                )
            )
            if coordinate is None or code is not None:
                refusal = {"code": str(code), "at": holder}
                if refusal not in refusals:
                    refusals.append(refusal)
                continue
            seen.add(coordinate)
            placed.setdefault(coordinate, []).append(holder)
    accepted = [
        {
            **dict(zip(COORDINATE, coordinate)),
            "operator": SOURCE_FIELD_OPERATORS[coordinate[1]][0],
            "applies_to": sorted(applies_to),
        }
        for coordinate, applies_to in sorted(placed.items())
    ]
    return {
        "refusals": sorted(refusals, key=lambda r: (r["code"], str(r["at"]))),
        "placements": [] if pattern_catalog is None else accepted,
        "undecided": accepted if pattern_catalog is None else [],
    }


def _coordinate(ref: Any) -> tuple[str, ...] | None:
    """*ref* as (pattern_ref, source_field, item), or None unless it is exactly those texts."""
    if not isinstance(ref, Mapping) or set(ref) != set(COORDINATE):
        return None
    values = tuple(ref[key] for key in COORDINATE)
    return values if all(map(_text, values)) else None


def _role_problem(
    coordinate: tuple[str, ...],
    selected: Sequence[Any],
    patterns: Mapping[str, Mapping[str, Any]] | None,
) -> str | None:
    pattern_ref, source_field, item = coordinate
    if pattern_ref not in selected:
        return "pattern_not_selected"
    if patterns is not None and pattern_ref not in patterns:
        return "pattern_not_admitted"
    if source_field not in PLACEABLE_SOURCE_FIELDS:
        return "pattern_source_field_invalid"
    if patterns is None:
        return None
    declared: Any = patterns[pattern_ref]
    for part in source_field.split("."):
        declared = _mapping(declared).get(part)
    return None if item in _list(declared) else "pattern_item_unknown"

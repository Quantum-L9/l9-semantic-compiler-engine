"""ProductTopology inputs: provider compatibility and pattern role placement.

Realizes ``product_topology.schema.yaml#provider_input_resolution`` and
``#pattern_role_resolution``, admitted by Semantic Foundation v3.63.0 (docs/adr/0021) and read as
v3.66.0 states them (docs/adr/0026): a prohibited provider is refused. A lock at an earlier revision
has its own schema and is a replay: there they stay descriptive, and Stage 11 keeps reporting BLK-1.
Another schema revision is read only as a candidate, under the named gate.

* Providers. Every ``bindings.provider_bindings`` entry is judged once for each port its adapter
  realizes, by the compiler's one evaluator (``passes/provider_compatibility.py``) over the pinned
  catalogs. No entry answers for another, a missing input stays unknown, a missing optional
  capability is a named degradation, and nothing is selected, ordered or failed over. An entry with
  an invalid input is not judged: it names the refusal and carries no result.
* Compositions. ``adapter_composition_resolution`` says how an adapter calls a consumed product. Its
  text is known here and nothing derives from it yet, so a topology that declares one is refused.
* Pattern roles. A coordinate ``{pattern_ref, source_field, item}`` places one obligation of a
  selected pattern on the port or adapter that declares it. Placement is where an obligation lives,
  never evidence that it holds.

A code under ``refusals`` makes the topology invalid; one under ``unresolved`` keeps an entry
``incompatible_until_resolved``. The codes are the candidate schema's own. A candidate is accepted only
when every part of it that speaks about these inputs is, by digest, the text implemented here
(:data:`IMPLEMENTED_PARTS`); what it says about other subjects is not read.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from ..engine.canonical import digest
from ..engine.errors import InvalidRequest, LoweringUnavailable
from .pattern_port_obligations import SOURCE_FIELD_OPERATORS
from .provider_compatibility import (
    ADMITTED,
    INCOMPATIBLE,
    RUNTIME,
    SEMANTIC,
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
_ENTRY_PROVIDER_NAMES = ("technology_ref", "provider_binding_ref")
ADAPTER_COMPOSITION = "composition"
_UNKNOWN = "unknown"
_VERSION = re.compile(r"[0-9]+(?:\.[0-9]+)*\Z")
_COMPATIBLE = (SEMANTIC, RUNTIME)

# The parts of the candidate schema this module implements -> the semantic digest of each as it was
# implemented. The digest covers the text of every rule and code, so a part that keeps its names and
# changes its meaning is another part.
IMPLEMENTED_PARTS: dict[str, str] = {
    "entry_shapes.adapter_requirement_list": (
        "sha256:9e97eb80e9ee695dccb65093ce0b180934adbd9fbc3aa7159f7b5d5b23325936"
    ),
    "entry_shapes.binding_requirement_list": (
        "sha256:dee17c4dd871ff3cbf8bd4abefca7f33feee1caa4bf3d59c0dfc59384549dc68"
    ),
    "entry_shapes.capability_token_list": (
        "sha256:245f565933bd14e4ed0d285c5d727ed3a70918d5884e17a22b3743bed68e9d8d"
    ),
    "entry_shapes.pattern_obligation_coordinate_list": (
        "sha256:b482f95323431247ad0d1da20e47232a4b335d74e5e6a74a96558b76a6506406"
    ),
    "entry_shapes.port_binding_list": (
        "sha256:f6aa6406001a9216732fc1f564f4808c1a191e403d1e5fcc563e36e05d6c6cc2"
    ),
    "entry_shapes.purpose": (
        "sha256:beb5f8294b0f75592622e8bbfe4de0d46f82f904c518793bd19a45e357c536e8"
    ),
    "entry_shapes.server_version_line": (
        "sha256:74bac07788baae5dd16adb9a3f7a5b05b6fea920f3c596e9d66f13c7e055a70a"
    ),
    "pattern_role_resolution": (
        "sha256:8a228a562973151047296abc78a2a00de1d77f7872dc86c33cea88fd665b8e70"
    ),
    "properties.adapters": (
        "sha256:c2934faa5e48cb221894d7f043fe383ce31349be12b9ae306330421d15889c6a"
    ),
    "properties.architecture.fields.required_pattern_refs": (
        "sha256:f6e2946cc96f43d06c6141ca57ab60163503371fcc059536de3e508224cdd936"
    ),
    "properties.bindings": (
        "sha256:d2a9b1abdb8d3d15e15eae78ac7e1c6726a3878f74437e84130eb444675faf9f"
    ),
    "properties.ports": (
        "sha256:6afae7e12971f86f30d4a0215182d346bb82a76cb2c3f3ddf25bd46bc7432dcc"
    ),
    "properties.providers": (
        "sha256:c7db749c4cd05974cb814e0024ea6809085c8370d9186378253f42cbc7085b3e"
    ),
    "properties.runtime.fields.degradation_contract_refs": (
        "sha256:f6e2946cc96f43d06c6141ca57ab60163503371fcc059536de3e508224cdd936"
    ),
    "provider_input_resolution": (
        "sha256:3b37026488a42bde7d68a3a4a3571dd2859c4fd2f8a0c3f1b2448dcfa7037a2e"
    ),
    "required": (
        "sha256:ed57be7411e445b330ac66d8c5d4e472a175fc9200ebc8d4a559e643aedce7d7"
    ),
    "semantic_rules": (
        "sha256:9f29ba6cd57b919c05dda1716197af3a07d4402a3db0b24716cd42e7bc27a0b8"
    ),
}
# Parts whose text is known and whose use is refused (:func:`require_no_composition`). They are bound by
# digest like the others, so a changed one is noticed before anything is derived from it.
REFUSED_PARTS: dict[str, str] = {
    "adapter_composition_resolution": (
        "sha256:8c08764649e341d68e28ff9cb6fa839e769df5996b703df19090d1cf06eea22c"
    ),
    "entry_shapes.composed_outcome_list": (
        "sha256:4cc0bcaaabcdbcccd7ea954490fa6ed6c173ed7155c92456f39724014535a09a"
    ),
    "entry_shapes.composition_value": (
        "sha256:52c12161ec44c1144c69b8e557d419ec34f0a34006cf5923d4ddee0d32870cbe"
    ),
}
# Parts other subjects share: only the fields and rules that mention what this module reads count.
SHARED_PARTS = frozenset(
    {
        "entry_shapes.adapter_requirement_list",
        "entry_shapes.port_binding_list",
        "required",
        "semantic_rules",
    }
)
# Properties of other subjects whose name mentions one of these words, as they are admitted. Any
# other property that does is a statement about these inputs this module does not implement.
_OTHER_PROPERTIES: dict[str, Any] = {
    "properties.architecture.fields.forbidden_pattern_refs": "semantic_ref_list",
    "properties.architecture.fields.optional_pattern_refs": "semantic_ref_list",
    "properties.capabilities.fields.degraded_without": "capability_requirement_list",
    "properties.capabilities.fields.optional": "capability_requirement_list",
    "properties.capabilities.fields.provides": "capability_binding_list",
    "properties.capabilities.fields.requires": "capability_requirement_list",
    "properties.compatibility.fields.provider_compatibility_refs": "semantic_ref_list",
    "properties.conformance.fields.provider_conformance_refs": "semantic_ref_list",
    "properties.failure.fields.degradable_conditions": "semantic_ref_or_string_list",
    "properties.observability.fields.capability_metrics": "semantic_ref_or_string_list",
    "properties.observability.fields.provider_metrics": "semantic_ref_or_string_list",
    "properties.purpose.fields.capability_refs": "semantic_ref_list",
    "properties.purpose.required": ["statement", "capability_refs"],
}
_SUBJECT = re.compile(
    "provider|capabilit|pattern|port_ref|realizes_port|adapter_ref"
    "|server_version|deployment_profile|degrad|substitut",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class TopologyInputsCandidate:
    """The topology schema whose provider inputs and pattern roles are read, and its label.

    The pinned, admitted schema carries no label (``None``). A candidate one, loaded only by
    ``product/topology_inputs_candidate.py`` behind the gate, carries its pending-admission label. The
    product's topology is validated against the pinned schema in both cases.
    """

    schema: Mapping[str, Any]
    label: Mapping[str, Any] | None = None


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


def candidate_parts(schema: Mapping[str, Any]) -> dict[str, Any]:
    """Every part of *schema* that says something about what this module reads, by its path.

    Beside the implemented parts, that is any other block or property that mentions them. The rest of
    the schema belongs to other subjects and is never read. A part that is absent has the value None.
    """
    parts: dict[str, Any] = {}
    for path in IMPLEMENTED_PARTS:
        value: Any = schema
        for key in path.split("."):
            value = _mapping(value).get(key)
        parts[path] = _about_the_subject(value) if path in SHARED_PARTS else value
    blocks = {
        str(k): v for k, v in schema.items() if k not in ("entry_shapes", "properties")
    }
    shapes = _mapping(schema.get("entry_shapes"))
    blocks.update({f"entry_shapes.{k}": v for k, v in shapes.items()})
    blocks.update(_other_properties(_mapping(schema.get("properties"))))
    for path, value in blocks.items():
        name = path.rsplit(".", 1)[-1]
        if path not in parts and _SUBJECT.search(f"{name} {value}"):
            parts[path] = value
    return parts


def _other_properties(properties: Mapping[str, Any]) -> dict[str, Any]:
    """Every property outside the implemented parts, by path, without the ones known as admitted.

    A section named for the subject is one property, so it is named once. ``capabilities`` is not:
    it holds the semantic capabilities of the product, not the tokens of a port.
    """
    found: dict[str, Any] = {}
    for section, declared in properties.items():
        path = f"properties.{section}"
        whole = section != "capabilities" and _SUBJECT.search(str(section))
        if path in IMPLEMENTED_PARTS or whole or not isinstance(declared, Mapping):
            found[path] = declared
            continue
        for key, value in declared.items():
            if key == "fields" and isinstance(value, Mapping):
                found.update({f"{path}.fields.{k}": v for k, v in value.items()})
            else:
                found[f"{path}.{key}"] = value
    return {k: v for k, v in found.items() if v != _OTHER_PROPERTIES.get(k)}


def unimplemented_parts(schema: Mapping[str, Any]) -> list[str]:
    """The parts of the candidate *schema* whose meaning is not the one implemented here."""
    known = {**IMPLEMENTED_PARTS, **REFUSED_PARTS}
    return sorted(
        path
        for path, value in candidate_parts(schema).items()
        if value is None or digest(value) != known.get(path)
    )


def _about_the_subject(value: Any) -> Any:
    """A shared list or shape without the items, fields and rules of other subjects."""
    if isinstance(value, list):
        return [item for item in value if _SUBJECT.search(str(item))]
    kept: dict[Any, Any] = {}
    for key, inner in _mapping(value).items():
        if isinstance(inner, Mapping):
            inner = {k: v for k, v in inner.items() if _SUBJECT.search(f"{k} {v}")}
        kept[key] = _about_the_subject(inner) if isinstance(inner, list) else inner
    return kept or None


def declares_candidate_inputs(topology: Mapping[str, Any]) -> bool:
    """True when *topology* declares at least one candidate field, so the gate changes something."""
    return declares_pattern_roles(topology) or declares_provider_inputs(topology)


def adapter_compositions(topology: Mapping[str, Any]) -> list[str]:
    """Where *topology* declares how an adapter calls a consumed product, by adapter or position."""
    adapters = _mapping(topology.get("adapters"))
    return [
        str(entry.get("adapter_ref") or f"adapters.{group}.{index}")
        for group in _ADAPTER_GROUPS
        for index, entry in enumerate(_list(adapters.get(group)))
        if isinstance(entry, Mapping) and entry.get(ADAPTER_COMPOSITION) is not None
    ]


def require_no_composition(topology: Mapping[str, Any]) -> None:
    """Refuse what the admitted schema permits and this compiler does not lower, by adapter."""
    if composed := adapter_compositions(topology):
        raise LoweringUnavailable(
            "an adapter composition is admitted and this compiler does not lower it yet",
            diagnostics={
                "adapters": composed,
                "field": "adapters.outbound[].composition",
                "remedy": "bind the adapter with implementation_ref",
            },
        )


def declares_provider_inputs(topology: Mapping[str, Any]) -> bool:
    ports = _entries(topology.get("ports"), _PORT_GROUPS)
    return any(map(_declares_capabilities, ports)) or any(
        k in entry for entry in _provider_entries(topology) for k in ENTRY_INPUTS
    )


def declares_pattern_roles(topology: Mapping[str, Any]) -> bool:
    entries = _entries(topology.get("ports"), _PORT_GROUPS)
    entries += _entries(topology.get("adapters"), _ADAPTER_GROUPS)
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


def _provider_name_given(entry: Any) -> bool:
    return _text(entry.get("provider") if isinstance(entry, Mapping) else entry)


def _allowed_entry(entry: Any) -> bool:
    # A mapping that names its provider another way permits nothing (ADR-056), so it stays readable.
    return _provider_name_given(entry) or (
        isinstance(entry, Mapping) and entry.get("provider") is None
    )


# Every list this module reads from another section -> (what an entry is, the refusal otherwise).
_TEXT = (lambda entry: isinstance(entry, str), "is not a text")
_READ_LISTS: dict[str, tuple[Callable[[Any], bool], str]] = {
    "architecture.required_pattern_refs": _TEXT,
    "providers.allowed": (_allowed_entry, "names no provider"),
    "providers.prohibited": (_provider_name_given, "names no provider"),
    "providers.substitution_contract_refs": _TEXT,
    "runtime.degradation_contract_refs": _TEXT,
    "adapters.forbidden": _TEXT,
    **{
        path: (lambda entry: isinstance(entry, Mapping), "is not a mapping")
        for path in (
            "bindings.provider_bindings",
            *(f"ports.{group}" for group in _PORT_GROUPS),
            *(f"adapters.{group}" for group in _ADAPTER_GROUPS),
        )
    },
}


def unreadable_inputs(topology: Mapping[str, Any]) -> list[str]:
    """Each declaration this module reads whose shape it cannot read, by field.

    The readers below take a value of another shape for one that is not declared. A prohibition
    written as text would then prohibit nothing. Null is a declaration left open, as elsewhere.
    """
    problems = []
    for section in sorted({path.split(".")[0] for path in _READ_LISTS}):
        declared = topology.get(section)
        if declared is None:
            continue
        if not isinstance(declared, Mapping):
            problems.append(f"{section} is not a mapping")
            continue
        for path, (readable, refusal) in _READ_LISTS.items():
            value = declared.get(path.split(".")[1])
            if not path.startswith(f"{section}.") or value is None:
                continue
            if not isinstance(value, list):
                problems.append(f"{path} is not a list")
                continue
            for index, entry in enumerate(value):
                if not readable(entry):
                    problems.append(f"{path}[{index}] {refusal}")
                elif section in ("ports", "adapters") and isinstance(entry, Mapping):
                    problems += [
                        f"{path}[{index}].{key} is not a text"
                        for key in ("adapter_ref", *_PORT_LINKS)
                        if entry.get(key) is not None
                        and not isinstance(entry[key], str)
                    ]
    return problems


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


def _nameless(
    topology: Mapping[str, Any], section: str
) -> list[tuple[str, Mapping[str, Any]]]:
    """(where, entry) of every port or adapter without its ref; ``where`` is ``section.group.index``."""
    groups, ref = {
        "ports": (_PORT_GROUPS, "port_ref"),
        "adapters": (_ADAPTER_GROUPS, "adapter_ref"),
    }[section]
    return [
        (f"{section}.{group}.{index}", entry)
        for group in groups
        for index, entry in enumerate(_list(_mapping(topology.get(section)).get(group)))
        if isinstance(entry, Mapping) and not _text(entry.get(ref))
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


def _padded(version: Any, binding: Mapping[str, Any]) -> Any:
    """*version* with the trailing zero components that the binding's range writes out.

    ``3`` and ``3.0`` are one version line. The admitted evaluator compares component by component,
    so both reach it in the precision of the range; the evaluator does not change.
    """
    if not (isinstance(version, str) and _VERSION.match(version)):
        return version
    bounds = _mapping(binding.get("server_version_range")).values()
    width = max((len(str(bound).split(".")) for bound in bounds), default=0)
    return version + ".0" * (width - len(version.split(".")))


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
        # What names a provider and nothing judged. One judged entry never answers for another.
        self.unjudged: list[dict[str, Any]] = []
        self.ports = _ports(self.topology)
        self.adapters = _adapters(self.topology)
        self.declared = _provider_entries(self.topology)
        self.refusals: list[dict[str, Any]] = []
        self.invalid_ports: set[str] = set()
        providers = _mapping(self.topology.get("providers"))
        self.allowed = self._provider_list(providers.get("allowed"))
        self.prohibited = self._known_as(
            self._provider_list(providers.get("prohibited"))
        )
        # The holders that name one, by ``adapter_ref``. ``None`` stands for a holder without it.
        self.prohibited_at: set[Any] = set()
        # Said, never judged: ``prohibited`` also holds roles that no provider may take, as text, so
        # an unregistered name shows neither that a provider is meant nor that none is.
        self.unregistered = {
            key: [
                name
                for name in self._given_names(providers.get(key))
                if _name(name) not in self.authority.provider_names
            ]
            for key in ("allowed", "prohibited")
        }
        degradation = _mapping(self.topology.get("runtime")).get(
            "degradation_contract_refs"
        )
        self.degradation_contracts = [
            ref for ref in _list(degradation) if _text(ref) and ref in self.contracts
        ]

    @staticmethod
    def _given_names(value: Any) -> list[str]:
        names = (
            entry.get("provider") if isinstance(entry, Mapping) else entry
            for entry in _list(value)
        )
        return [name for name in names if isinstance(name, str) and _text(name)]

    def _provider_list(self, value: Any) -> set[str | None]:
        return {_name(name) for name in self._given_names(value)}

    def _known_as(self, names: set[str | None]) -> set[str | None]:
        """*names* with the other name of each: a provider binding and its technology are one."""
        pairs = (
            {_name(ref), _name(technology)}
            for ref, binding in self.authority.bindings.items()
            if _text(technology := _mapping(binding.get("provider")).get("technology"))
        )
        return names.union(*(pair for pair in pairs if pair & names))

    def check_prohibited(self) -> None:
        """No adapter and no entry, descriptive or not, may name a prohibited provider."""
        holders = [
            (adapter, _ADAPTER_PROVIDER_NAMES)
            for adapter in _entries(self.topology.get("adapters"), _ADAPTER_GROUPS)
        ] + [(entry, _ENTRY_PROVIDER_NAMES) for entry in self.declared]
        for holder, keys in holders:
            names = {_name(holder.get(key)) for key in keys} - {None}
            if self._known_as(names) & self.prohibited:
                at = holder.get("adapter_ref") or holder.get("id")
                self.refuse("provider_prohibited", at)
                self.prohibited_at.add(at)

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
        for index, entry in enumerate(self.declared):
            ref = entry.get("adapter_ref")
            matches = [a for a in self.adapters if a["adapter_ref"] == ref]
            realized = [p for a in matches for p in _realized_ports(a, self.ports)]
            governed = any(key in entry for key in ENTRY_INPUTS) or any(
                _declares_capabilities(self.ports[p]) for p in realized
            )
            if not governed:
                # Descriptive: no rule of the shape applies, so it says nothing about its provider.
                self.not_judged("entry_declares_no_input", ref, entry=index)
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
        if not identity & self.allowed:
            codes.append("provider_not_permitted")
        if known_profile and profile not in _list(binding.get("deployment_profiles")):
            codes.append("deployment_profile_not_covered")
        return binding, codes, invalid

    def check_identities(self) -> None:
        """A port that declares capabilities and no ``port_ref``: no entry can judge it."""
        for at, port in _nameless(self.topology, "ports"):
            if _declares_capabilities(port):
                self.refuse("capability_port_unidentified", at)

    def not_judged(self, reason: str, adapter_ref: Any, **where: int | str) -> None:
        self.unjudged.append({"adapter_ref": adapter_ref, **where, "reason": reason})

    def no_result(
        self, adapter_ref: Any, port_ref: str, invalid: Sequence[str]
    ) -> dict[str, Any]:
        """What an entry says about *port_ref* when an input is invalid; empty when none is."""
        codes = {*invalid}
        if adapter_ref in self.prohibited_at:
            codes.add("provider_prohibited")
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
            server_version=_padded(entry.get("server_version", _UNKNOWN), binding),
            receipts=[
                {
                    **receipt,
                    "provider_server_version": _padded(
                        receipt.get("provider_server_version"), binding
                    ),
                }
                for receipt in self.receipts
            ],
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
                    **self.no_result(adapter["adapter_ref"], port_ref, invalid),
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
                            **self.no_result(adapter["adapter_ref"], port_ref, ()),
                        }
                    )
                else:
                    not_applicable.append(where)
        answered = [*named, *(record["adapter_ref"] for record in undeclared)]
        for group, members in _mapping(self.topology.get("adapters")).items():
            if group == "forbidden":
                continue
            for index, adapter in enumerate(_list(members)):
                if not isinstance(adapter, Mapping):
                    continue
                if not any(key in adapter for key in _ADAPTER_PROVIDER_NAMES):
                    if group in _ADAPTER_GROUPS and not _text(
                        adapter.get("adapter_ref")
                    ):
                        # Nobody can name it, so no entry can judge it, whatever port it realizes.
                        self.not_judged(
                            "adapter_unidentified", None, at=f"{group}[{index}]"
                        )
                    continue
                ref = adapter.get("adapter_ref")
                if group not in _ADAPTER_GROUPS:
                    self.not_judged("provider_adapter_in_no_adapter_group", ref)
                elif not _text(ref) or ref not in answered:
                    self.not_judged("provider_adapter_has_no_entry", ref)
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
    groups = _mapping(topology.get("adapters"))
    # An adapter without its ref, or in a group no rule names, still names its provider.
    adapters = _entries(groups, [group for group in groups if group != "forbidden"])
    return bool(
        _list(allowed)
        or _provider_entries(topology)
        or any(
            key in adapter for adapter in adapters for key in _ADAPTER_PROVIDER_NAMES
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
    providers.check_identities()
    providers.check_capability_lists()
    providers.check_prohibited()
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
        "unjudged": providers.unjudged,
        "unregistered_names": providers.unregistered,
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


def descriptive_fields(
    topology: Mapping[str, Any], schema: Mapping[str, Any]
) -> list[dict[str, Any]]:
    """The fields the candidate does not list, in the sections that hold provider inputs.

    ``ports``, ``adapters`` and ``bindings`` with their entries, ``providers`` and ``runtime``.

    ``entry_shapes.purpose``: they are permitted and never make anything resolve. So a misspelt
    input is no refusal, and it is recorded here instead of vanishing.
    """
    shapes = _mapping(schema.get("entry_shapes"))
    found = []

    def record(at: str, entry: Mapping[str, Any], listed: Any) -> None:
        fields = sorted(str(key) for key in entry if key not in _mapping(listed))
        if fields:
            found.append({"at": at, "fields": fields})

    for section, groups, shape, identity in (
        ("ports", _PORT_GROUPS, "port_binding_list", "port_ref"),
        ("adapters", _ADAPTER_GROUPS, "adapter_requirement_list", "adapter_ref"),
        ("bindings", ("provider_bindings",), "binding_requirement_list", None),
        ("providers", (), "", None),
        ("runtime", (), "", None),
    ):
        declared = _mapping(topology.get(section))
        properties = _mapping(_mapping(schema.get("properties")).get(section))
        record(section, declared, properties.get("fields"))
        listed = _mapping(shapes.get(shape)).get("fields")
        for group in groups:
            for index, entry in enumerate(_list(declared.get(group))):
                if isinstance(entry, Mapping):
                    ref = entry.get(identity)
                    at = ref if _text(ref) else f"{section}.{group}[{index}]"
                    record(str(at), entry, listed)
    return found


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
    refusals: list[dict[str, Any]] = [
        {"code": "pattern_role_holder_unidentified", "at": at}
        for section in ("ports", "adapters")
        for at, entry in _nameless(topology, section)
        if PATTERN_ROLE_REFS in entry
    ]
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

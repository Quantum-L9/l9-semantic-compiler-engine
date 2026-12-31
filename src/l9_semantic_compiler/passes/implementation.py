"""Compilation Stage 14 (implementation): resolved ProductManifest -> l9.implementation-ir/v1, /v2 or /v3.

The structure, the dispositions and the semantic rules are canonical (``l9.schema/implementation-ir@1``
and its admitted successor ``@2``); this module only produces and checks them. Which of the two a
build emits is read from the selected target binding's own rules (:func:`binding_consumes_ir_v2`),
never from a product, a kind or a name. ``@3`` is a candidate, read only under the behavior-contract
gate for a binding whose rules declare it (docs/adr/0020). It is generic: nothing here names a
product, an action, a port or an adapter. Every obligation is lowered from the consumed manifest and the selected target
binding, and every disposition is one of ``generable``, ``bound`` or ``unresolved`` (plus, under
``@2`` and on the composition root only, ``consumer_owned``):

* ``generable`` only where the target binding's own map determines the obligation (the composition
  root) or an admitted behavior contract does. No behavior-contract kind is admitted, so without the
  named pending-admission gate no action behavior is generable. Under it, a target binding that maps
  ``generated_behavior`` makes an action generable from its product-owned document, and its inbound
  port and adapter exactly when every action routed to them is (docs/adr/0019). No algorithm is ever
  produced here.
* ``bound`` only where an ``implementation_ref`` declared in the manifest names existing code, verified
  against the product repository without executing or importing it.
* ``unresolved`` otherwise, recorded with its ``resolution_model`` result and never realized.

Refusals are typed compiler errors; a produced IR is returned only after the canonical shape and
every declared semantic rule hold.
"""

from __future__ import annotations

import ast
import copy
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field, replace
from functools import cached_property
from pathlib import Path, PurePosixPath
from typing import Any

from ..engine.canonical import digest
from ..engine.errors import (
    AmbiguousSemantics,
    InvalidSpec,
    InvalidTargetBinding,
    RevisionMismatch,
    StructuralValidationFailed,
    TargetBindingMissing,
    TargetCapabilityInsufficient,
    UnresolvedReference,
    UnsatisfiedPrecondition,
)
from .adapter_composition import COMPOSITION, Composed
from .behavior_contract import (
    BehaviorRefusal,
    behavior_contract_digest,
    resolve_behavior_contracts,
)
from .conformance import POST_BUILD_GATES
from .declared_selection import (
    SelectionRefused,
    SelectionUndeclared,
    evaluate_selection,
)
from .python_behavior import adapter_problem, returns_only_records
from .realized_source import (
    ONLY_RAISES,
    answers_none_of,
    declared_unavailable,
    only_raises,
)
from .validate import schema_violations

IMPLEMENTATION_IR_SCHEMA = "l9.implementation-ir/v1"
# l9.implementation-ir/v2 (l9.schema/implementation-ir@2) is admitted at the pinned Foundation
# revision (product/compiler.py pins implementation_ir_v2.schema.yaml; docs/adr/0012). The admitted
# route emits it exactly for a target binding whose own rules declare CONSUMES_IMPLEMENTATION_IR_V2_RULE,
# from the pinned schema; every other binding keeps the v1 output. The named pending-admission gate
# below is re-scoped, not removed: it remains the only way to read a *candidate* v2 authority (schema
# and binding catalog at an explicit unadmitted revision), and its output is still labelled pending
# admission and read by no admitted consumer. Modelled on the PHASE-F1-2 membership-closure gate
# (#127), which also outlived its subject's admission.
IMPLEMENTATION_IR_V2_SCHEMA = "l9.implementation-ir/v2"
IMPLEMENTATION_IR_V2_SCHEMA_ARTIFACT = "l9.schema/implementation-ir@2"
IMPLEMENTATION_IR_V1_SCHEMA_ARTIFACT = "l9.schema/implementation-ir@1"
IMPLEMENTATION_IR_V2_PENDING_ADMISSION_GATE = (
    "l9.semantic-compiler.gate/implementation-ir-v2-pending-foundation-admission@1"
)
IMPLEMENTATION_IR_V2_PENDING_ADMISSION = "IMPLEMENTATION_IR_V2_PENDING_ADMISSION"
# Target-binding rule (binding_catalog.yaml): the binding lowers only l9.implementation-ir/v2. A
# binding that declares it is lowered from l9.schema/implementation-ir@2; one that does not is
# lowered from @1. The rule is the binding's, so no product kind or binding id is named here.
CONSUMES_IMPLEMENTATION_IR_V2_RULE = "consumes_only_l9_implementation_ir_v2_lowered_from_a_manifest_satisfying_the_resolved_manifest_gate"
# The same rule of a binding that lowers only l9.implementation-ir/v3 (l9.schema/implementation-ir@3), a
# candidate read only under the behavior-contract pending-admission gate (docs/adr/0020).
IMPLEMENTATION_IR_V3_SCHEMA = "l9.implementation-ir/v3"
IMPLEMENTATION_IR_V3_SCHEMA_ARTIFACT = "l9.schema/implementation-ir@3"
CONSUMES_IMPLEMENTATION_IR_V3_RULE = "consumes_only_l9_implementation_ir_v3_lowered_from_a_manifest_satisfying_the_resolved_manifest_gate"
# l9.implementation-ir/v4 (l9.schema/implementation-ir@4, admitted by Semantic Foundation v3.66.0): v3 plus the
# authentication contracts and the runtime identity a service answers with, and adapter compositions
# (docs/adr/0030, 0031).
IMPLEMENTATION_IR_V4_SCHEMA = "l9.implementation-ir/v4"
IMPLEMENTATION_IR_V4_SCHEMA_ARTIFACT = "l9.schema/implementation-ir@4"
CONSUMES_IMPLEMENTATION_IR_V4_RULE = "consumes_only_l9_implementation_ir_v4_lowered_from_a_manifest_satisfying_the_resolved_manifest_gate"
AUTHENTICATION_CONTRACT_REFS = "authentication_contract_refs"
RUNTIME_IDENTITY_REF = "runtime_identity_ref"
PUBLIC_PROGRAMMATIC_SURFACES = "public_programmatic_surfaces"
# l9.schema/implementation-ir@2 interfaces.public_programmatic_surfaces item: exactly these keys.
PUBLIC_SURFACE_KEYS = ("id", "capability_ref", "contract_ref")
# The one further key l9.schema/implementation-ir@3 admits in that item, and only optionally.
BEHAVIOR_CONTRACT_REF = "behavior_contract_ref"
COMPILATION_PROFILE = "l9.compilation/product-build@1"
STAGE = "implementation"
DISPOSITIONS = ("generable", "bound", "unresolved")
# resolution_model.yaml result_domain minus `resolved`.
UNRESOLVED_RESULTS = ("unresolved", "incompatible", "unsat", "ambiguous")
COMPOSITION_ROOT_MAP = "composition_root"
# Binding rule (binding_catalog.yaml, l9.binding/python-dependency-package@1): the binding emits no
# composition root because the consumer owns the process lifecycle (product_kinds.yaml
# kinds.dependency.requires consumer_owned_process_lifecycle).
CONSUMER_LIFECYCLE_RULE = (
    "emits_no_composition_root_process_entrypoint_or_lifecycle_control_because_the_consumer_owns"
    "_the_process_lifecycle"
)
CONSUMER_LIFECYCLE_ROOT_REASON = (
    "binding declares no composition root (consumer-owned process lifecycle), but the loaded "
    "implementation IR schema requires composition.root with disposition generable, bound or "
    "unresolved (consumer_owned is admitted only from Semantic Foundation v3.58.0); owner "
    "Quantum-L9/.github"
)
# Semantic Foundation v3.58.0 (admitted at Quantum-L9/.github c40374846c35772be570371b50f52d6f4f61417b,
# ADR-050; Quantum-L9/.github#305 option A): l9.schema/implementation-ir@2 adds the composition-root
# disposition ``consumer_owned`` with an optional ``reason`` / ``owner_ref``, valid only when the selected
# binding declares CONSUMER_LIFECYCLE_RULE. Whether a loaded schema admits it is read from that schema's
# own disposition enum (ImplementationAuthority.admits_consumer_owned_root), never assumed: under a schema
# without it the obligation stays ``unresolved`` with CONSUMER_LIFECYCLE_ROOT_REASON.
CONSUMER_OWNED = "consumer_owned"
CONSUMER_OWNED_ROOT_REASON = (
    "the selected target binding declares that the consumer owns the process lifecycle, so the "
    "product has no composition root of its own to emit or bind"
)
# Target-binding maps and rules (binding_catalog.yaml) by which a binding realizes generated behavior.
# A binding without the first map realizes none, whatever the manifest names.
GENERATED_BEHAVIOR_MAP = "generated_behavior"
GENERATED_INBOUND_PORT_MAP = "generated_inbound_port"
GENERATED_INBOUND_ADAPTER_MAP = "generated_inbound_adapter"
GENERATED_OUTBOUND_PORT_MAP = "generated_outbound_port"
GENERATED_OUTBOUND_ADAPTER_MAP = "generated_outbound_adapter"
INTERFACE_ACTION_MAP = "inbound_interface_action"
BOUND_OUTBOUND_PORT_RULE = "every_outbound_port_that_generated_behavior_calls_is_bound_and_otherwise_the_action_is_unresolved"
BOUND_OR_GENERATED_OUTBOUND_PORT_RULE = "every_outbound_port_that_generated_behavior_calls_is_bound_or_generated_and_otherwise_the_surface_is_unresolved"
RECORD_RESULT_RULE = "an_action_whose_behavior_contract_can_return_a_value_that_is_neither_a_record_nor_a_replay_is_refused"
# A binding that states this rule is chosen only by a caller that names it.
NAMED_ONLY_RULE = "is_selected_only_when_named_explicitly_and_is_never_the_implied_choice_of_a_product_that_names_no_target_binding"
_PORT_GROUPS = ("inbound", "outbound", "extension")
_COORDINATE_SEPARATOR = "::"


def binding_consumes_ir_v2(binding: Any) -> bool:
    """True only when *binding*'s own rules declare that it consumes ``l9.implementation-ir/v2``."""
    return isinstance(binding, Mapping) and CONSUMES_IMPLEMENTATION_IR_V2_RULE in (
        binding.get("rules") or ()
    )


def binding_consumes_ir_v3(binding: Any) -> bool:
    """True only when *binding*'s own rules declare that it consumes ``l9.implementation-ir/v3``."""
    return isinstance(binding, Mapping) and CONSUMES_IMPLEMENTATION_IR_V3_RULE in (
        binding.get("rules") or ()
    )


def binding_consumes_ir_v4(binding: Any) -> bool:
    """True only when *binding*'s own rules declare that it consumes ``l9.implementation-ir/v4``."""
    return isinstance(binding, Mapping) and CONSUMES_IMPLEMENTATION_IR_V4_RULE in (
        binding.get("rules") or ()
    )


def binding_generates_behavior(binding: Any) -> bool:
    """True only when *binding* maps generated behavior, so a behavior contract may reach it."""
    maps = binding.get("maps") if isinstance(binding, Mapping) else None
    return isinstance(maps, Mapping) and bool(maps.get(GENERATED_BEHAVIOR_MAP))


@dataclass(frozen=True)
class ImplementationAuthority:
    """The exact canonical Stage 14 authority: one revision, its pinned catalogs.

    ``behavior_contracts`` maps a behavior-contract ref to its resolved content; a reference outside
    it never supports ``generable``. ``behavior_schema`` is the pinned admitted schema, for a target
    binding that maps generated behavior, or a candidate one under its named gate. Only
    :func:`bind_behavior_contracts` fills ``behavior_contracts`` and ``behavior_refusals`` from it.
    """

    revision: str
    schema: Mapping[str, Any]
    binding_catalog: Mapping[str, Any]
    technology_catalog: Mapping[str, Any]
    behavior_contracts: Mapping[str, Any] = field(default_factory=dict)
    behavior_schema: Mapping[str, Any] | None = None
    behavior_refusals: Mapping[str, BehaviorRefusal] = field(default_factory=dict)
    # adapter_ref -> how the product build judged the composition it declares (docs/adr/0031).
    compositions: Mapping[Any, Composed] = field(default_factory=dict)
    # implementation_refs the product declares to have no provider (passes/realized_source.py).
    unavailable: frozenset[str] = frozenset()

    @property
    def revision_ref(self) -> str:
        owner = (self.schema.get("authority") or {}).get("owner", "")
        return f"{owner}@{self.revision}"

    def binding(self, ref: Any) -> dict | None:
        found = [
            entry
            for entry in self.binding_catalog.get("bindings") or []
            if isinstance(entry, dict) and entry.get("id") == ref
        ]
        return found[0] if len(found) == 1 else None

    def technologies(self) -> set[str]:
        return {
            str(entry.get("id"))
            for entry in self.technology_catalog.get("technologies") or []
            if isinstance(entry, dict) and entry.get("id")
        }

    @property
    def rules(self) -> tuple[str, ...]:
        return tuple(self.schema.get("semantic_rules") or ())

    @property
    def emits_v2(self) -> bool:
        """True only when the loaded schema is ``l9.schema/implementation-ir@2``.

        That is the pinned admitted schema for a binding that declares
        CONSUMES_IMPLEMENTATION_IR_V2_RULE, or a candidate schema under the named gate.
        """
        return self.schema.get("artifact_id") == IMPLEMENTATION_IR_V2_SCHEMA_ARTIFACT

    @property
    def emits_v3(self) -> bool:
        """True only when the loaded schema is ``l9.schema/implementation-ir@3``."""
        return self.schema.get("artifact_id") == IMPLEMENTATION_IR_V3_SCHEMA_ARTIFACT

    @property
    def emits_v4(self) -> bool:
        """True only when the loaded schema is ``l9.schema/implementation-ir@4``."""
        return self.schema.get("artifact_id") == IMPLEMENTATION_IR_V4_SCHEMA_ARTIFACT

    @property
    def carries_surface_behavior(self) -> bool:
        """True when a public surface of this IR may name the behavior contract it is generated from."""
        return self.emits_v3 or self.emits_v4

    @property
    def carries_public_surfaces(self) -> bool:
        """True when the IR this schema describes carries the product's public surfaces."""
        return self.emits_v2 or self.carries_surface_behavior

    @property
    def public_surface_keys(self) -> tuple[tuple[str, ...], tuple[str, ...]]:
        """(required, optional) keys of a public surface entry under this schema."""
        return PUBLIC_SURFACE_KEYS, (
            (BEHAVIOR_CONTRACT_REF,) if self.carries_surface_behavior else ()
        )

    @property
    def admits_consumer_owned_root(self) -> bool:
        """True only when this schema's composition-root disposition enum names ``consumer_owned``."""
        root = (
            (
                (
                    (
                        (self.schema.get("properties") or {}).get("composition") or {}
                    ).get("properties")
                    or {}
                ).get("root")
                or {}
            ).get("properties")
            or {}
        ).get("disposition") or {}
        return CONSUMER_OWNED in (root.get("enum") or ())

    @property
    def ir_schema(self) -> str:
        if self.emits_v4:
            return IMPLEMENTATION_IR_V4_SCHEMA
        if self.emits_v3:
            return IMPLEMENTATION_IR_V3_SCHEMA
        return (
            IMPLEMENTATION_IR_V2_SCHEMA if self.emits_v2 else IMPLEMENTATION_IR_SCHEMA
        )


def require_consumed_ir(authority: ImplementationAuthority, binding_ref: Any) -> None:
    """Refuse a gated build whose ImplementationIR contract is not the one the binding consumes.

    A pending-admission gate brings its own contract, and the binding's own rules name the one it
    lowers. No gate writes another contract for it. A rule that names no version admits ``@1`` and
    its successor ``@2``, as it did before there was a third; ``@3`` and ``@4`` need a rule that names them.
    """
    binding = authority.binding(binding_ref)
    if (
        binding_consumes_ir_v3(binding) != authority.emits_v3
        or binding_consumes_ir_v4(binding) != authority.emits_v4
        or (binding_consumes_ir_v2(binding) and not authority.emits_v2)
    ):
        raise TargetCapabilityInsufficient(
            "this pending-admission gate does not emit the ImplementationIR the target binding "
            "consumes",
            diagnostics={"binding_ref": binding_ref, "emitted": authority.ir_schema},
        )


def bind_behavior_contracts(
    authority: ImplementationAuthority,
    *,
    binding_ref: Any,
    topology: Mapping[str, Any],
    repository: Mapping[str, Any],
    repo_root: Path,
    compositions: Mapping[Any, Composed] | None = None,
) -> ImplementationAuthority:
    """*authority* with this product's behavior contracts resolved: the one injection of them.

    *compositions* is what the product build found of each adapter composition.

    Every site that judges an ImplementationIR calls it with the authority it uses, so a document that
    changed since Stage 14 is read again and makes the IR stale. An authority without a
    behavior-contract schema, or a binding that maps no generated behavior, is returned unchanged.
    """
    binding = authority.binding(binding_ref) or {}
    if authority.behavior_schema is None or not binding_generates_behavior(binding):
        return authority
    require_consumed_ir(authority, binding_ref)
    resolution = resolve_behavior_contracts(
        topology=topology,
        repository=repository,
        repo_root=repo_root,
        schema=authority.behavior_schema,
    )
    return replace(
        authority,
        behavior_contracts=resolution.contracts,
        behavior_refusals=resolution.refused,
        compositions=compositions or {},
        unavailable=declared_unavailable(repository, repo_root),
    )


# ─────────────────────────────────────────────────────────────────────────────
# implementation_ref source coordinates (product_topology.schema.yaml#entry_shapes)
# ─────────────────────────────────────────────────────────────────────────────


def verify_source_coordinate(
    coordinate: Any, repo_root: Path
) -> tuple[str, str] | None:
    """None when *coordinate* names existing code under *repo_root*, else (result, reason).

    Form: ``<repository-relative POSIX path>[::<top-level symbol>]``. The path may be neither
    absolute nor escape *repo_root* (symlinks included). A symbol must name exactly one top-level
    definition; it is checked by parsing Python source, never importing or executing it. A symbol
    in a language this compiler cannot parse stays unresolved rather than assumed.
    """
    if (
        not isinstance(coordinate, str)
        or not coordinate.strip()
        or "\x00" in coordinate
    ):
        return "incompatible", "implementation_ref is not a source coordinate"
    parts = coordinate.split(_COORDINATE_SEPARATOR)
    if len(parts) > 2 or not parts[0]:
        return "incompatible", "implementation_ref does not have the coordinate form"
    raw_path, symbol = parts[0], (parts[1] if len(parts) == 2 else None)
    if symbol is not None and not symbol.isidentifier():
        return "incompatible", "implementation_ref symbol is not an identifier"
    posix = PurePosixPath(raw_path)
    if "\\" in raw_path or posix.is_absolute() or ".." in posix.parts:
        return (
            "incompatible",
            "implementation_ref path is absolute or escapes the repository",
        )
    try:
        root = repo_root.resolve()
        target = (root / posix).resolve()
        if target != root and root not in target.parents:
            return "incompatible", "implementation_ref path escapes the repository"
        if not target.is_file():
            return "unresolved", "implementation_ref names no existing file"
    except (OSError, ValueError):
        return "incompatible", "implementation_ref path cannot be resolved"
    if symbol is None:
        return None
    if target.suffix != ".py":
        return (
            "unresolved",
            "implementation_ref symbol cannot be verified in this source language",
        )
    try:
        module = ast.parse(target.read_bytes(), filename=str(posix))
    except (SyntaxError, ValueError, OSError):
        return "unresolved", "implementation_ref source cannot be parsed"
    matches = sum(1 for name in _top_level_names(module) if name == symbol)
    if matches == 0:
        return "unresolved", "implementation_ref symbol is not a top-level definition"
    if matches > 1:
        return "ambiguous", "implementation_ref symbol is defined more than once"
    return None


def _is_overload(node: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
    return any(
        (isinstance(d, ast.Name) and d.id == "overload")
        or (isinstance(d, ast.Attribute) and d.attr == "overload")
        for d in node.decorator_list
    )


def _top_level_names(module: ast.Module) -> Iterable[str]:
    """Top-level names that exist at runtime: ``@overload`` stubs and bare annotations do not."""
    for node in module.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if not _is_overload(node):
                yield node.name
        elif isinstance(node, ast.ClassDef):
            yield node.name
        elif isinstance(node, ast.Assign):
            yield from (t.id for t in node.targets if isinstance(t, ast.Name))
        elif (
            isinstance(node, ast.AnnAssign)
            and isinstance(node.target, ast.Name)
            and node.value is not None
        ):
            yield node.target.id


# ─────────────────────────────────────────────────────────────────────────────
# Manifest reading (shared by producer and validator; no classification here)
# ─────────────────────────────────────────────────────────────────────────────


def manifest_self_digest(manifest: Mapping[str, Any]) -> str:
    return digest({k: v for k, v in manifest.items() if k != "manifest_digest"})


def _section(manifest: Mapping[str, Any], name: str) -> Mapping[str, Any]:
    value = manifest.get(name)
    return value if isinstance(value, Mapping) else {}


def manifest_actions(manifest: Mapping[str, Any]) -> list[dict]:
    actions = _section(manifest, "interfaces").get("actions") or []
    return (
        [a for a in actions if isinstance(a, dict)] if isinstance(actions, list) else []
    )


def manifest_forbidden(manifest: Mapping[str, Any]) -> list[Any]:
    forbidden = _section(manifest, "interfaces").get("forbidden_actions") or []
    return list(forbidden) if isinstance(forbidden, list) else []


def manifest_public_surfaces(manifest: Mapping[str, Any]) -> list[Any] | None:
    """The manifest's public programmatic surfaces, entry for entry; None when undeclared."""
    interfaces = _section(manifest, "interfaces")
    if PUBLIC_PROGRAMMATIC_SURFACES not in interfaces:
        return None
    surfaces = interfaces.get(PUBLIC_PROGRAMMATIC_SURFACES)
    return copy.deepcopy(surfaces) if isinstance(surfaces, list) else surfaces


# The lists of interface entries of a ProductTopology: what a product offers to be called or received.
_INTERFACE_LISTS = (
    "actions",
    "public_programmatic_surfaces",
    "command_surfaces",
    "event_surfaces",
)

# The product kinds whose target bindings ask for no interface entry: a website offers what it has by its routes.
KINDS_WITHOUT_INTERFACE_ENTRIES = frozenset({"website"})


def capabilities_without_operation(manifest: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Every capability the product provides that nothing it offers can reach.

    product_topology.schema.yaml relates the two in both directions: an interface entry and a port name
    their ``capability_ref``, and a provided capability names its ``contract_refs``. A capability is reached
    when an interface entry or an inbound port names it or takes or returns one of its contracts. No admitted
    rule demands that each one is, so this is reported and refuses nothing. ``boundary.owns`` is free text and
    is not judged. A kind whose binding asks for no interface entry reaches its capabilities otherwise, so
    nothing is said of it.
    """
    if _section(manifest, "product").get("kind") in KINDS_WITHOUT_INTERFACE_ENTRIES:
        return []
    interfaces = _section(manifest, "interfaces")
    offered = [
        entry
        for name in _INTERFACE_LISTS
        for entry in (interfaces.get(name) or [])
        if isinstance(entry, Mapping)
    ] + [port for group, port in manifest_ports(manifest) if group == "inbound"]
    named = {str(entry.get("capability_ref")) for entry in offered}
    contracts = {
        str(ref)
        for entry in offered
        for ref in (
            entry.get("contract_ref"),
            entry.get("result_contract_ref"),
            *(entry.get("contract_refs") or ()),
        )
    }
    return [
        {
            "capability_ref": capability["capability_ref"],
            "contract_refs": list(capability.get("contract_refs") or []),
            "result": "unresolved",
            "reason": "no interface entry or inbound port names the capability or one of its contracts",
            "owner": _section(manifest, "product").get("id"),
        }
        for capability in _section(manifest, "capabilities").get("provides") or []
        if isinstance(capability, Mapping)
        and isinstance(capability.get("capability_ref"), str)
        and capability["capability_ref"] not in named
        and contracts.isdisjoint(map(str, capability.get("contract_refs") or ()))
    ]


def manifest_authentication_refs(manifest: Mapping[str, Any]) -> Any:
    """``security.authentication_contract_refs`` as the manifest has it, or None when it declares none."""
    return copy.deepcopy(
        _section(manifest, "security").get(AUTHENTICATION_CONTRACT_REFS)
    )


def manifest_runtime_identity(manifest: Mapping[str, Any]) -> Any:
    """``identity.dimensions.runtime.identity_ref`` of the manifest, or None when it declares none."""
    value: Any = _section(manifest, "identity")
    for key in ("dimensions", "runtime", "identity_ref"):
        value = value.get(key) if isinstance(value, Mapping) else None
    return value


def malformed_public_surfaces(
    manifest: Mapping[str, Any], optional: tuple[str, ...] = ()
) -> list[dict]:
    """Manifest surface entries the item shape does not admit.

    Not a mapping, missing or extra keys, or a value that is not a reference (a non-blank string).

    *optional* are the keys the schema admits besides the required ones; ``@2`` admits none. Such an
    entry is an unresolved realization and is never lowered, truncated or completed.
    """
    surfaces = manifest_public_surfaces(manifest)
    if surfaces is None:
        return []
    if not isinstance(surfaces, list):
        return [{"index": None, "reason": "public_programmatic_surfaces is not a list"}]
    found = []
    for index, entry in enumerate(surfaces):
        if not isinstance(entry, Mapping):
            found.append({"index": index, "reason": "entry is not a mapping"})
            continue
        missing = sorted(set(PUBLIC_SURFACE_KEYS) - set(entry))
        extra = sorted(
            str(k) for k in set(entry) - set(PUBLIC_SURFACE_KEYS) - set(optional)
        )
        blank = [
            k
            for k in (*PUBLIC_SURFACE_KEYS, *optional)
            if k in entry and not (isinstance(entry[k], str) and entry[k].strip())
        ]
        if missing or extra or blank:
            problem = {"index": index, "missing": missing, "extra": extra}
            found.append({**problem, "not_a_reference": blank} if blank else problem)
    return found


def repeated_public_surface_ids(manifest: Mapping[str, Any]) -> list[str]:
    """Surface ids more than one entry carries, sorted; a repeated id names no one surface."""
    ids = [surface.get("id") for surface, _ in surface_routes(manifest)]
    return sorted({i for i in ids if isinstance(i, str) and ids.count(i) > 1})


def unserved_public_surfaces(manifest: Mapping[str, Any]) -> list[dict]:
    """Surfaces whose contract no inbound port carries: nothing could realize them."""
    return [
        {"id": surface.get("id"), "contract_ref": surface.get("contract_ref")}
        for surface, ports in surface_routes(manifest)
        if not ports
    ]


def manifest_consequential(manifest: Mapping[str, Any]) -> list[Any]:
    ops = _section(manifest, "effects").get("consequential_operations") or []
    return list(ops) if isinstance(ops, list) else []


def manifest_ports(manifest: Mapping[str, Any]) -> list[tuple[str, dict]]:
    ports = _section(manifest, "ports")
    return [
        (group, entry)
        for group in _PORT_GROUPS
        for entry in (ports.get(group) or [])
        if isinstance(entry, dict)
    ]


def manifest_adapters(manifest: Mapping[str, Any]) -> list[dict]:
    adapters = _section(manifest, "adapters")
    return [
        entry
        for group, entries in adapters.items()
        if group != "forbidden" and isinstance(entries, list)
        for entry in entries
        if isinstance(entry, dict)
    ]


def adapter_port(adapter: Mapping[str, Any]) -> Any:
    return adapter.get("realizes_port") or adapter.get("port_ref")


def adapter_provider(adapter: Mapping[str, Any]) -> Any:
    return adapter.get("provider_ref") or adapter.get("provider")


def allowed_providers(manifest: Mapping[str, Any]) -> set[Any]:
    allowed = _section(manifest, "providers").get("allowed") or []
    return {
        entry.get("provider_ref") or entry.get("provider")
        for entry in allowed
        if isinstance(entry, dict)
    }


def inbound_routes(manifest: Mapping[str, Any]) -> dict[Any, list[Any]]:
    """Action id -> the inbound port refs whose contract_refs carry its request contract."""
    inbound = [entry for group, entry in manifest_ports(manifest) if group == "inbound"]
    return {
        action.get("id"): [
            port.get("port_ref")
            for port in inbound
            if action.get("contract_ref") in (port.get("contract_refs") or [])
        ]
        for action in manifest_actions(manifest)
    }


def surface_routes(manifest: Mapping[str, Any]) -> list[tuple[dict, list[Any]]]:
    """Each public surface entry with the inbound port refs whose contract_refs carry its contract.

    One pair per entry, in manifest order and never keyed by id, so no entry can hide another.

    The same correspondence :func:`inbound_routes` reads for an action: l9.schema/implementation-ir@2
    records that a surface's contract also appears on an inbound port and encodes no other
    surface-to-port field, so none is read here. A malformed entry routes nowhere; lowering refuses
    it by its own rule.
    """
    surfaces = manifest_public_surfaces(manifest)
    if not isinstance(surfaces, list):
        return []
    inbound = [entry for group, entry in manifest_ports(manifest) if group == "inbound"]
    return [
        (
            surface,
            [
                port.get("port_ref")
                for port in inbound
                if surface["contract_ref"] in (port.get("contract_refs") or [])
            ],
        )
        for surface in surfaces
        if isinstance(surface, dict) and isinstance(surface.get("contract_ref"), str)
    ]


def _routed_surface_ids(manifest: Mapping[str, Any]) -> list[tuple[str, list[Any]]]:
    """:func:`surface_routes` by surface id; an entry whose id is no text is refused by its shape."""
    return [
        (surface["id"], ports)
        for surface, ports in surface_routes(manifest)
        if isinstance(surface.get("id"), str)
    ]


def required_ports(
    manifest: Mapping[str, Any], *, public_surfaces: bool = False
) -> set[Any]:
    """A port is required unless no adapter realizes it and no inbound action routes to it.

    With *public_surfaces* (l9.implementation-ir/v2 only, the IR that carries them), an inbound port
    serving a declared public programmatic surface is required too. Such a port is the product's
    public contract: left optional it could be neither bound nor a realization blocker, so a product
    whose only public port is unrealized would be accepted. v1 has no surface field and is unchanged.
    """
    realized = {adapter_port(a) for a in manifest_adapters(manifest)}
    routed = {ref for refs in inbound_routes(manifest).values() for ref in refs}
    served = (
        {ref for _, refs in surface_routes(manifest) for ref in refs}
        if public_surfaces
        else set()
    )
    return {
        port.get("port_ref")
        for _, port in manifest_ports(manifest)
        if port.get("port_ref") in realized | routed | served
    }


# Stage identifiers the build gate can place relative to this pass. This is the compiler's own
# executable vocabulary for judging a material unknown's declared ``blocks``, not canonical
# semantics: it names only stages this compiler already models -- its own two build commands, the
# product's ``conformance.final_conformance_required`` proof, and the ``product_admission``
# operation. An identifier outside it cannot be placed before or after the build, so it refuses.
BUILD_STAGES = frozenset({"implementation_build", "node_build"})
POST_BUILD_STAGES = frozenset({"final_conformance", "product_admission"})
RECOGNIZED_STAGES = BUILD_STAGES | POST_BUILD_STAGES
# The one gate a build may set aside, and only when staged records explain every gap behind it.
UNKNOWNS_GATE = "unresolved_hard_semantic_gaps_empty"
_GATE_ENTRY = "resolved_manifest_gate:"


def _deferred_entries(gate: Mapping[str, Any]) -> set[str]:
    """The ``unresolved`` entries a failing post-build gate explains, one per gate."""
    return {
        f"{_GATE_ENTRY}{name}"
        for name in POST_BUILD_GATES
        if name in gate and gate[name] is not True
    }


def _record_failures(
    index: int, record: Any, unresolved: list[Any], stages: frozenset[str]
) -> list[str]:
    """Why one ``unresolved_unknowns`` record cannot be trusted to place its unknown."""
    if not isinstance(record, Mapping):
        return [f"unknown_record_malformed:{index}"]
    rid = record.get("id")
    if not isinstance(rid, str) or not rid.strip():
        return [f"unknown_unidentified:{index}"]
    failures: list[str] = []
    if not isinstance(record.get("entry"), str) or record["entry"] not in unresolved:
        failures.append(f"unknown_record_unbound:{rid}")
    blocks = record.get("blocks")
    if not isinstance(blocks, list) or not blocks:
        # A string-form unknown, or a mapping that names no stage, gives no evidence of which
        # stage it blocks; the absence of evidence is never read as "blocks nothing".
        return [*failures, f"unknown_unclassified:{rid}"]
    if not all(isinstance(b, str) and b.strip() for b in blocks) or len(
        set(blocks)
    ) != len(blocks):
        return [*failures, f"unknown_classification_malformed:{rid}"]
    failures.extend(
        f"unknown_stage_unrecognized:{rid}:{stage}"
        for stage in blocks
        if stage not in RECOGNIZED_STAGES
    )
    if stages & set(blocks):
        failures.append(f"unknown_blocks_stage:{rid}")
    return failures


def _staged_failures(
    gate: Mapping[str, Any],
    unresolved: list[Any],
    records: Any,
    resolved: bool,
    stages: frozenset[str],
) -> list[str]:
    """Build refusals for a manifest that carries stage-classified unknown records.

    The unknowns gate is set aside only when every ``unresolved`` entry is accounted for: each is
    either a failing gate already refused by name, or a material unknown whose record is valid,
    bound to that exact entry, and classified only into recognized stages after the build. Any
    other entry -- a missing authority revision, an authority-lock or kind-exception failure --
    remains a hard semantic gap and refuses.
    """
    if not isinstance(records, list):
        return ["unknown_records_malformed"]
    failures: list[str] = []
    for index, record in enumerate(records):
        failures.extend(_record_failures(index, record, unresolved, stages))
    mappings = [r for r in records if isinstance(r, Mapping)]
    for key, label in (
        ("id", "unknown_duplicate"),
        ("entry", "unknown_entry_duplicate"),
    ):
        values = [str(r.get(key)) for r in mappings if r.get(key) is not None]
        failures.extend(
            sorted(f"{label}:{v}" for v in {v for v in values if values.count(v) > 1})
        )
    accounted = {r.get("entry") for r in mappings if isinstance(r.get("entry"), str)}
    for entry in unresolved:
        if entry in accounted:
            continue
        if isinstance(entry, str) and entry.startswith(_GATE_ENTRY):
            name = entry[len(_GATE_ENTRY) :]
            if name == UNKNOWNS_GATE or (name in gate and gate[name] is not True):
                continue
        failures.append(f"unresolved_unaccounted:{entry}")
    if UNKNOWNS_GATE not in gate:
        failures.append(f"{UNKNOWNS_GATE}_missing")
    elif records and gate[UNKNOWNS_GATE] is True:
        # The gate says no material unknown remains while records say some do.
        failures.append("unknown_records_contradict_gate")
    elif not records and gate[UNKNOWNS_GATE] is not True:
        # A failed unknowns gate with no staged record to explain it is never set aside.
        failures.append(UNKNOWNS_GATE)
    if resolved and (records or unresolved):
        failures.append("product_build_resolved_contradiction")
    return failures


def manifest_gate_failures(
    manifest: Mapping[str, Any],
    resolved: bool,
    stages: frozenset[str] = BUILD_STAGES,
) -> list[str]:
    """Refusals that stop a build, as distinct from refusals that stop admission.

    A manifest is ``resolved`` only when every gate passes and no material unknown remains, and
    that stays the admission rule. Building is a narrower question: the artifact can be produced,
    and must then say what it does not claim. So when the manifest carries stage-classified
    ``unresolved_unknowns``, the unknowns gate alone may be set aside, and only when those
    records completely and validly explain every unresolved entry (:func:`_staged_failures`);
    every other gate is judged normally. A manifest without those records cannot say which stage
    an unknown blocks, so the original fail-closed rule stands unchanged for it.

    The Stage 8/12 gates (:data:`POST_BUILD_GATES`) are judged after the build, by
    :func:`post_build_gate_failures`: they keep ``resolved`` false and block final conformance and
    admission, but a build does not wait on the conformance apparatus. Only their own failing
    gate entries are set aside; a ``resolved`` claim beside a failing one is a contradiction.

    *stages* are the build stages an unknown must not block. By default it is every one; only the analysis
    of ``implementation-build`` asks for its own stage alone (docs/adr/0040).
    """
    gate = manifest.get("resolved_manifest_gate")
    unresolved = manifest.get("unresolved")
    records = manifest.get("unresolved_unknowns", None)
    failures: list[str] = []
    if not isinstance(gate, Mapping) or not gate:
        gate_failures = ["resolved_manifest_gate_missing"]
        deferred: set[str] = set()
    else:
        deferred = _deferred_entries(gate)
        gate_failures = sorted(
            k
            for k, passed in gate.items()
            if passed is not True and k not in POST_BUILD_GATES
        )
    # A `resolved` claim beside a failing post-build gate contradicts the gate.
    contradiction = (
        ["product_build_resolved_contradiction"] if resolved and deferred else []
    )
    if "unresolved_unknowns" not in manifest:
        remaining = (
            [e for e in unresolved if e not in deferred]
            if isinstance(unresolved, list)
            else unresolved
        )
        if not resolved and (remaining or not deferred):
            failures.append("product_build_unresolved")
        failures.extend(gate_failures + contradiction)
        if remaining:
            failures.append("manifest_unresolved_not_empty")
        return failures
    if not isinstance(gate, Mapping) or not gate:
        gate = {}
    failures.extend(k for k in gate_failures if k != UNKNOWNS_GATE)
    if not isinstance(unresolved, list):
        failures.append("manifest_unresolved_malformed")
        unresolved = []
    failures.extend(_staged_failures(gate, unresolved, records, resolved, stages))
    failures.extend(c for c in contradiction if c not in failures)
    if not resolved and not failures and not records and not deferred:
        # `resolved` is false with no failing gate and no record to explain it: the manifest
        # contradicts itself, and a build never proceeds on an incoherent claim.
        failures.append("product_build_unresolved")
    return failures


def post_build_gate_failures(
    manifest: Mapping[str, Any], resolved: bool, stage: str
) -> list[str]:
    """Refusals that stop a post-build stage: ``final_conformance`` or ``product_admission``.

    ``final_conformance`` is refused by every failing Stage 8/12 gate (:data:`POST_BUILD_GATES`).
    ``product_admission`` keeps the admission rule unchanged: every failing gate, and a manifest
    that is not ``resolved``. A build that proceeded past those gates is never accepted on them.
    """
    if stage not in POST_BUILD_STAGES:
        raise InvalidSpec(
            "not a post-build stage",
            diagnostics={
                "stage": stage,
                "post_build_stages": sorted(POST_BUILD_STAGES),
            },
        )
    gate = manifest.get("resolved_manifest_gate")
    if not isinstance(gate, Mapping) or not gate:
        return ["resolved_manifest_gate_missing"]
    if stage == "final_conformance":
        return sorted(k for k in POST_BUILD_GATES if k in gate and gate[k] is not True)
    failures = sorted(k for k, passed in gate.items() if passed is not True)
    if not resolved:
        failures.append("manifest_not_resolved")
    return failures


# ─────────────────────────────────────────────────────────────────────────────
# Producer
# ─────────────────────────────────────────────────────────────────────────────


def _admit_inputs(
    manifest: Mapping[str, Any],
    topology_ir: Mapping[str, Any],
    resolved: bool,
    authority: ImplementationAuthority,
    binding_ref: str,
    stages: frozenset[str],
) -> dict:
    """Every refusal that precedes lowering; returns the admitted binding entry."""
    failures = manifest_gate_failures(manifest, resolved, stages)
    if failures:
        raise UnsatisfiedPrecondition(
            "ProductManifest does not satisfy the resolved-manifest gate",
            diagnostics={"failed": failures},
        )
    declared = manifest.get("manifest_digest")
    if declared != manifest_self_digest(manifest):
        raise RevisionMismatch(
            "ProductManifest digest does not bind its own content (stale or forged)",
            diagnostics={
                "declared": declared,
                "observed": manifest_self_digest(manifest),
            },
        )
    topology = topology_ir.get("payload")
    topology_digest = topology_ir.get("source_digest")
    source = _section(manifest, "source_topology")
    if (
        not isinstance(topology, Mapping)
        or topology_digest != source.get("digest")
        or topology_digest
        != _section(manifest, "provenance").get("product_topology_digest")
    ):
        raise RevisionMismatch(
            "the consumed topology is not the ProductManifest's exact source topology",
            diagnostics={
                "topology_digest": topology_digest,
                "manifest_source": dict(source),
            },
        )
    for name in (
        "interfaces",
        "effects",
        *(("security", "runtime") if authority.emits_v4 else ()),
    ):
        if manifest.get(name) != topology.get(name):
            raise RevisionMismatch(
                f"ProductManifest {name} do not preserve the source topology declaration",
                diagnostics={"section": name},
            )
    binding = authority.binding(binding_ref)
    if binding is None:
        raise TargetBindingMissing(
            "target binding is not an admitted binding at the implementation authority",
            diagnostics={
                "binding_ref": binding_ref,
                "authority": authority.revision_ref,
            },
        )
    if (
        binding.get("class") != "target"
        or binding.get("source_ir") != "implementation_ir"
    ):
        raise InvalidTargetBinding(
            "target binding does not lower implementation_ir",
            diagnostics={"binding_ref": binding_ref},
        )
    kind = _section(manifest, "product").get("kind")
    applies = (binding.get("applies_to") or {}).get("product_kind")
    if applies != kind:
        raise TargetCapabilityInsufficient(
            f"target binding applies to ProductKind {applies}, not {kind}",
            diagnostics={"binding_ref": binding_ref, "product_kind": kind},
        )
    target = binding.get("target") or {}
    unknown = sorted(
        str(target.get(key))
        for key in ("technology", "transport_technology")
        if target.get(key) is not None
        and target.get(key) not in authority.technologies()
    )
    if unknown or not target.get("technology"):
        raise TargetCapabilityInsufficient(
            "target binding names a technology the registry does not admit",
            diagnostics={"binding_ref": binding_ref, "unknown": unknown},
        )
    _admit_interfaces(manifest, surface_operations=authority.emits_v4)
    if authority.carries_public_surfaces:
        _admit_public_surfaces(manifest, authority.public_surface_keys[1])
    return binding


def _admit_public_surfaces(
    manifest: Mapping[str, Any], optional: tuple[str, ...]
) -> None:
    """From v2 on: every declared public surface is well formed, uniquely named and served.

    A surface no inbound port serves is refused as an interface action with no inbound port is:
    lowered, it would leave no obligation to block on, and the product would read as realizable.
    """
    # An entry the item shape does not admit is an unresolved realization and is never lowered,
    # truncated or completed, so no IR is produced from this manifest.
    malformed = malformed_public_surfaces(manifest, optional)
    if malformed:
        raise UnsatisfiedPrecondition(
            "a public programmatic surface entry is an unresolved realization; it is never lowered",
            diagnostics={"entries": malformed},
        )
    repeated = repeated_public_surface_ids(manifest)
    if repeated:
        raise AmbiguousSemantics(
            "public programmatic surface ids are not unique",
            diagnostics={"surface_ids": repeated},
        )
    unserved = unserved_public_surfaces(manifest)
    if unserved:
        raise UnresolvedReference(
            "a public programmatic surface's contract is on no inbound port",
            diagnostics={"surfaces": unserved},
        )


def _admit_interfaces(
    manifest: Mapping[str, Any], *, surface_operations: bool = False
) -> None:
    """Contradictory interface or effect declarations have no admissible lowering.

    With *surface_operations* a consequential operation may also be a public surface: a service offers
    its operations as surfaces and has no interface action (docs/adr/0030).
    """
    actions = manifest_actions(manifest)
    ids = {
        i for i in (a.get("id") for a in actions) if isinstance(i, str) and i.strip()
    }
    forbidden = manifest_forbidden(manifest)
    problems = []
    if len(ids) != len(actions):
        problems.append("action ids are missing or repeated")
    if any(not isinstance(ref, str) for ref in forbidden):
        problems.append("a forbidden action is no action id")
    elif ids & set(forbidden):
        problems.append("a forbidden action is declared as an interface action")
    offered = ids | (
        # An entry of another shape is refused by _admit_public_surfaces.
        {
            s.get("id")
            for s in manifest_public_surfaces(manifest) or []
            if isinstance(s, Mapping)
        }
        if surface_operations
        else set()
    )
    if any(
        not isinstance(ref, str) or ref not in offered
        for ref in manifest_consequential(manifest)
    ):
        problems.append(
            "a consequential operation is not a declared interface action"
            + (" or public programmatic surface" if surface_operations else "")
        )
    effect_classes = _section(manifest, "effects").get("effect_classes")
    for action in actions:
        if not action.get("contract_ref") or not action.get("effect_class"):
            problems.append(
                f"action {action.get('id')} lacks a request contract or effect class"
            )
        elif (
            isinstance(effect_classes, list)
            and action["effect_class"] not in effect_classes
        ):
            problems.append(f"action {action.get('id')} has an undeclared effect class")
    if problems:
        raise InvalidSpec(
            "ProductManifest interface declarations are contradictory",
            diagnostics={"problems": problems},
        )
    for action_id, ports in inbound_routes(manifest).items():
        if len(ports) != 1:
            raise AmbiguousSemantics(
                "an interface action does not route to exactly one inbound port",
                diagnostics={"action_ref": action_id, "inbound_ports": ports},
            )
    # An adapter may name its port and its provider under either canonical key; when it names
    # both and they differ, the declaration is contradictory and no choice is made silently.
    for adapter in manifest_adapters(manifest):
        for first, second in (
            ("realizes_port", "port_ref"),
            ("provider_ref", "provider"),
        ):
            if (
                adapter.get(first) is not None
                and adapter.get(second) is not None
                and adapter.get(first) != adapter.get(second)
            ):
                raise AmbiguousSemantics(
                    f"an adapter declares conflicting {first} and {second}",
                    diagnostics={"adapter_ref": adapter.get("adapter_ref")},
                )


@dataclass(frozen=True)
class Classification:
    """The canonical disposition of one obligation, derived only from manifest, binding and code."""

    disposition: str
    result: str | None = None
    reason: str | None = None
    implementation_ref: Any = None
    behavior_contract_ref: Any = None
    # The unresolved obligations this one is unresolved because of; empty when it has its own reason.
    # Reported beside the ImplementationIR (:func:`blocker_diagnostics`), never part of it.
    waits_for: tuple[Any, ...] = ()


# The dispositions of an obligation that a build realizes.
_REALIZED = ("bound", "generable")


def _unresolved(result: str, reason: str, **extra: Any) -> Classification:
    return Classification("unresolved", result, reason, **extra)


def classify_obligations(
    manifest: Mapping[str, Any],
    *,
    binding_ref: Any,
    binding: Mapping[str, Any],
    authority: ImplementationAuthority,
    repo_root: Path,
) -> dict[tuple[str, Any], Classification]:
    """Every realizable obligation, keyed ``(kind, ref)``, in manifest order.

    This is the single classification both the producer and the validator use: the producer
    emits it, and the validator refuses any IR whose dispositions, results, coordinates or
    behavior-contract references depart from it.
    """
    out: dict[tuple[str, Any], Classification] = {}
    required = required_ports(
        manifest, public_surfaces=authority.carries_public_surfaces
    )

    def bound(coordinate: Any, *, judged: bool = True) -> Classification:
        """*coordinate* names existing code; *judged* code answers at least one call as well."""
        failure = verify_source_coordinate(coordinate, repo_root)
        if (
            failure is None
            and judged
            and coordinate not in authority.unavailable
            and only_raises(coordinate, repo_root)
        ):
            failure = "unresolved", ONLY_RAISES
        if failure is not None:
            return _unresolved(*failure)
        return Classification("bound", implementation_ref=coordinate)

    for group, port in manifest_ports(manifest):
        ref, coordinate = port.get("port_ref"), port.get("implementation_ref")
        if ref not in required:
            out[("port", ref)] = _unresolved(
                "unresolved", "optional port declares no adapter and no inbound action"
            )
        elif coordinate is None:
            out[("port", ref)] = _unresolved(
                "unresolved", "required port declares no implementation_ref"
            )
        else:
            # An outbound port names its interface, whose methods need no body. An inbound one names
            # the implementation of its actions.
            out[("port", ref)] = bound(coordinate, judged=group == "inbound")
    ports = {ref for kind, ref in out if kind == "port"}
    allowed = allowed_providers(manifest)
    for adapter in manifest_adapters(manifest):
        ref, coordinate = adapter.get("adapter_ref"), adapter.get("implementation_ref")
        provider = adapter_provider(adapter)
        if adapter_port(adapter) not in ports:
            out[("adapter", ref)] = _unresolved(
                "incompatible", "adapter realizes no declared port"
            )
        elif provider is not None and provider not in allowed:
            out[("adapter", ref)] = _unresolved(
                "incompatible", "adapter provider is not admitted"
            )
        elif adapter.get(COMPOSITION) is not None:
            out[("adapter", ref)] = _classify_composition(ref, binding, authority)
        elif coordinate is None:
            out[("adapter", ref)] = _unresolved(
                "unresolved", "adapter declares no implementation_ref"
            )
        else:
            out[("adapter", ref)] = bound(coordinate)
    _classify_generated_outbound(manifest, binding, out)
    routes = inbound_routes(manifest)
    for action in manifest_actions(manifest):
        ref = action.get("id")
        # Read from the manifest only: lowering takes action routing only from manifest interfaces.
        behavior_ref = action.get("behavior_contract_ref")
        inbound = out.get(("port", (routes.get(ref) or [None])[0]))
        if behavior_ref is not None:
            out[("action", ref)] = _classify_behavior(
                behavior_ref,
                manifest=manifest,
                binding=binding,
                authority=authority,
                repo_root=repo_root,
                classified=out,
            )
        elif inbound is not None and inbound.disposition == "bound":
            out[("action", ref)] = Classification(
                "bound", implementation_ref=inbound.implementation_ref
            )
        else:
            out[("action", ref)] = _unresolved(
                "unresolved",
                "inbound port realizing the action is not bound",
                waits_for=() if inbound is None else (routes[ref][0],),
            )
    if authority.carries_surface_behavior:
        for surface in contracted_surfaces(manifest):
            out[("surface", surface.get("id"))] = _classify_behavior(
                surface[BEHAVIOR_CONTRACT_REF],
                manifest=manifest,
                binding=binding,
                authority=authority,
                repo_root=repo_root,
                classified=out,
                action=False,
            )
    _classify_generated_inbound(
        manifest, binding, routes, out, surfaces=authority.carries_surface_behavior
    )
    root = f"{binding_ref}#{COMPOSITION_ROOT_MAP}"
    out[("root", root)] = composition_root_classification(
        binding, consumer_owned_admitted=authority.admits_consumer_owned_root
    )
    return out


def contracted_surfaces(manifest: Mapping[str, Any]) -> list[Mapping[str, Any]]:
    """The manifest's public surfaces that name a behavior contract, in order.

    One whose id is no text is left to the shape of the ImplementationIR, which refuses it.
    """
    surfaces = manifest_public_surfaces(manifest)
    return [
        surface
        for surface in (surfaces if isinstance(surfaces, list) else [])
        if isinstance(surface, Mapping)
        and isinstance(surface.get("id"), str)
        and surface.get(BEHAVIOR_CONTRACT_REF) is not None
    ]


def _classify_behavior(
    ref: Any,
    *,
    manifest: Mapping[str, Any],
    binding: Mapping[str, Any],
    authority: ImplementationAuthority,
    repo_root: Path,
    classified: Mapping[tuple[str, Any], Classification],
    action: bool = True,
) -> Classification:
    """An action or public surface with a behavior contract: generable, or unresolved with the reason."""

    def unresolved(result: str, reason: str, *waits_for: Any) -> Classification:
        return _unresolved(
            result, reason, behavior_contract_ref=ref, waits_for=waits_for
        )

    refused = authority.behavior_refusals.get(ref) if isinstance(ref, str) else None
    if refused is not None:
        return unresolved(refused.result, refused.reason)
    document = authority.behavior_contracts.get(ref) if isinstance(ref, str) else None
    if document is None:
        return unresolved(
            "unresolved", "behavior-contract coordinate kind is not admitted"
        )
    if action and not (binding.get("maps") or {}).get(INTERFACE_ACTION_MAP):
        return unresolved(
            "unresolved", "target binding maps no realization of an interface action"
        )
    rules = binding.get("rules") or ()
    if RECORD_RESULT_RULE in rules and not returns_only_records(document):
        return unresolved(
            "incompatible",
            "behavior contract can return a value that is neither a record nor a replay",
        )
    if not {BOUND_OUTBOUND_PORT_RULE, BOUND_OR_GENERATED_OUTBOUND_PORT_RULE}.isdisjoint(
        rules
    ):
        for port in document["ports"]:
            problem = _called_port_problem(
                port, manifest, repo_root, classified, authority
            )
            if problem is not None:
                called = classified.get(("port", port["port_ref"]))
                open_port = called is not None and called.disposition not in _REALIZED
                return unresolved(
                    "unresolved",
                    f"{port['port_ref']}: {problem}",
                    *((port["port_ref"],) if open_port else ()),
                )
    return Classification("generable", behavior_contract_ref=ref)


def _classify_composition(
    ref: Any, binding: Mapping[str, Any], authority: ImplementationAuthority
) -> Classification:
    """An outbound adapter that declares a composition: generable, or unresolved with the reason."""
    if not authority.emits_v4 or not (binding.get("maps") or {}).get(
        GENERATED_OUTBOUND_ADAPTER_MAP
    ):
        return _unresolved(
            "unresolved", "target binding maps no generated outbound adapter"
        )
    composed = authority.compositions.get(ref)
    if composed is None:
        return _unresolved("unresolved", "adapter composition was not judged")
    if composed.record is None:
        codes = [*composed.refusals, *composed.unresolved]
        return _unresolved(
            "unresolved", "; ".join(f"{code}: {where}" for code, where in codes)
        )
    return Classification("generable")


def _classify_generated_outbound(
    manifest: Mapping[str, Any],
    binding: Mapping[str, Any],
    out: dict[tuple[str, Any], Classification],
) -> None:
    """An outbound port without an implementation_ref whose every adapter is generable is generable."""
    if not (binding.get("maps") or {}).get(GENERATED_OUTBOUND_PORT_MAP):
        return
    for group, port in manifest_ports(manifest):
        ref = port.get("port_ref")
        adapters = [
            adapter.get("adapter_ref")
            for adapter in manifest_adapters(manifest)
            if adapter_port(adapter) == ref
        ]
        realizing = [out[("adapter", a)].disposition for a in adapters]
        if (
            group != "outbound"
            or port.get("implementation_ref") is not None
            or not realizing
        ):
            continue
        if set(realizing) == {"generable"}:
            out[("port", ref)] = Classification("generable")
        else:
            waiting = [
                a for a in adapters if out[("adapter", a)].disposition not in _REALIZED
            ]
            out[("port", ref)] = replace(out[("port", ref)], waits_for=tuple(waiting))


def _called_port_problem(
    port: Mapping[str, Any],
    manifest: Mapping[str, Any],
    repo_root: Path,
    classified: Mapping[tuple[str, Any], Classification],
    authority: ImplementationAuthority,
) -> str | None:
    """Why generated behavior cannot call this outbound port, or None.

    The port and exactly one adapter that realizes it are bound or generated. The class of a bound adapter
    defines every declared operation as a method the generated call fits; a generated one is written from
    those operations. An adapter that answers no operation any behavior of the product calls on the port is no
    realization, unless the product declares that the port has no provider.
    """
    ref = port["port_ref"]
    found = classified.get(("port", ref))
    if found is None or found.disposition not in _REALIZED:
        return "an outbound port that generated behavior calls is not bound"
    adapters = [
        classified[("adapter", adapter.get("adapter_ref"))]
        for adapter in manifest_adapters(manifest)
        if adapter_port(adapter) == ref
    ]
    bound = [a for a in adapters if a.disposition in _REALIZED]
    if len(bound) != 1:
        return f"{len(bound)} bound adapters realize a port that generated behavior calls; one is needed"
    if bound[0].disposition == "generable":
        return None
    adapter = bound[0].implementation_ref
    problem = adapter_problem(repo_root, adapter, port["operations"])
    if problem is None and adapter not in authority.unavailable:
        called = {
            operation["operation"]
            for document in authority.behavior_contracts.values()
            for other in document["ports"]
            if other["port_ref"] == ref
            for operation in other["operations"]
        }
        if answers_none_of(adapter, repo_root, called):
            return ONLY_RAISES
    return problem


def _classify_generated_inbound(
    manifest: Mapping[str, Any],
    binding: Mapping[str, Any],
    routes: Mapping[Any, list[Any]],
    out: dict[tuple[str, Any], Classification],
    *,
    surfaces: bool,
) -> None:
    """Inbound ports and adapters the binding generates, once every operation they serve is judged.

    A port serves the actions routed to it and, with *surfaces* (``@3`` only), the public surfaces
    whose contract it carries. A port or adapter is generable exactly when the binding maps a generated
    realization for it, every operation it serves is generable and the manifest gives it no
    implementation_ref; with one it is ambiguous. A port that also serves another operation keeps the
    classification it already has.
    """
    maps = binding.get("maps") or {}
    if not maps.get(GENERATED_BEHAVIOR_MAP):
        return
    serving = _routed_surface_ids(manifest) if surfaces else []
    served_as = "operation its port serves" if surfaces else "action routed to its port"
    for group, port in manifest_ports(manifest):
        ref = port.get("port_ref")
        # A surface without a behavior contract has no classification of its own.
        keys = [("action", a) for a, refs in routes.items() if refs == [ref]] + [
            ("surface", s) for s, refs in serving if ref in refs
        ]
        served = [out.get(key) for key in keys]
        if group != "inbound" or not any(c and c.behavior_contract_ref for c in served):
            continue
        generated = all(c is not None and c.disposition == "generable" for c in served)
        waiting = tuple(
            operation
            for (_, operation), c in zip(keys, served, strict=True)
            if c is not None and c.disposition not in _REALIZED
        )
        entries = [
            (("port", ref), port, GENERATED_INBOUND_PORT_MAP),
            *(
                (
                    ("adapter", adapter.get("adapter_ref")),
                    adapter,
                    GENERATED_INBOUND_ADAPTER_MAP,
                )
                for adapter in manifest_adapters(manifest)
                if adapter_port(adapter) == ref
            ),
        ]
        for key, entry, name in entries:
            declared = entry.get("implementation_ref") is not None
            if out[key].result == "incompatible":
                continue
            if generated and declared and maps.get(name):
                out[key] = _unresolved(
                    "ambiguous",
                    f"{key[0]} declares an implementation_ref but every {served_as} is generable",
                )
            elif generated and not declared and maps.get(name):
                out[key] = Classification("generable")
            elif not generated and not declared and maps.get(name):
                # An action without a behavior contract is open in itself here, not for want of this port.
                for served_key in keys:
                    if ref in out[served_key].waits_for:
                        out[served_key] = replace(out[served_key], waits_for=())
                out[key] = _unresolved(
                    "unresolved",
                    f"{key[0]} declares no implementation_ref and not every {served_as} is "
                    "generable",
                    waits_for=waiting,
                )


def composition_root_classification(
    binding: Mapping[str, Any], *, consumer_owned_admitted: bool = False
) -> Classification:
    """The composition-root obligation of ``binding``.

    ``generable`` only when the binding maps a composition root. A binding that declares the
    consumer-lifecycle rule (no composition root by design) is ``consumer_owned`` with
    CONSUMER_OWNED_ROOT_REASON when the loaded schema admits that disposition (implementation-ir@2
    at Semantic Foundation v3.58.0 or later). Under a schema without it (implementation-ir@1, or @2
    before v3.58.0) it stays ``unresolved`` and the reason names that schema conflict and its owner
    instead of a missing map, so the Unknown is tracked where it can be resolved and never defaulted
    here. Anything else is ``unresolved`` for a missing map.
    """
    if (binding.get("maps") or {}).get(COMPOSITION_ROOT_MAP):
        return Classification("generable")
    if CONSUMER_LIFECYCLE_RULE in (binding.get("rules") or ()):
        if consumer_owned_admitted:
            return Classification(CONSUMER_OWNED, reason=CONSUMER_OWNED_ROOT_REASON)
        return _unresolved("unresolved", CONSUMER_LIFECYCLE_ROOT_REASON)
    return _unresolved("unresolved", "target binding does not map a composition root")


def _disposition_fields(c: Classification) -> dict[str, Any]:
    fields: dict[str, Any] = {"disposition": c.disposition}
    if c.implementation_ref is not None:
        fields["implementation_ref"] = c.implementation_ref
    if c.behavior_contract_ref is not None:
        fields["behavior_contract_ref"] = c.behavior_contract_ref
    return fields


def expected_dependencies(ports: list[dict], adapters: list[dict]) -> list[dict]:
    """Every required port, in port order, with every bound or generated adapter that realizes it."""
    return [
        {
            "port_ref": port.get("port_ref"),
            "satisfied_by": sorted(
                a.get("adapter_ref")
                for a in adapters
                if a.get("disposition") in ("bound", "generable")
                and a.get("realizes_port_ref") == port.get("port_ref")
            ),
        }
        for port in ports
        if port.get("required") is True
    ]


def lower_implementation_ir(
    *,
    manifest: Mapping[str, Any],
    topology_ir: Mapping[str, Any],
    resolved: bool,
    authority: ImplementationAuthority,
    binding_ref: str,
    repo_root: Path,
    compiler_version: str,
    pattern_placements: Iterable[Mapping[str, Any]] = (),
    stages: frozenset[str] = BUILD_STAGES,
) -> dict:
    """Lower one resolved ProductManifest to a validated ImplementationIR, or raise a typed refusal.

    *pattern_placements* are the selected patterns' obligations a port or adapter declares it
    carries (``{obligation_ref, applies_to}``); each becomes a conformance obligation of exactly
    those elements. None is ever reported as satisfied here. *stages*: :func:`manifest_gate_failures`.
    """
    binding = _admit_inputs(
        manifest, topology_ir, resolved, authority, binding_ref, stages
    )
    product = _section(manifest, "product")
    classified = classify_obligations(
        manifest,
        binding_ref=binding_ref,
        binding=binding,
        authority=authority,
        repo_root=repo_root,
    )
    required = required_ports(
        manifest, public_surfaces=authority.carries_public_surfaces
    )
    ports = [
        {
            "port_ref": port.get("port_ref"),
            "direction": group,
            "contract_refs": list(port.get("contract_refs") or []),
            "required": port.get("port_ref") in required,
            **_disposition_fields(classified[("port", port.get("port_ref"))]),
        }
        for group, port in manifest_ports(manifest)
    ]
    adapters = []
    for adapter in manifest_adapters(manifest):
        entry: dict[str, Any] = {
            "adapter_ref": adapter.get("adapter_ref"),
            "realizes_port_ref": adapter_port(adapter),
        }
        if adapter_provider(adapter) is not None:
            entry["provider_ref"] = adapter_provider(adapter)
        entry.update(
            _disposition_fields(classified[("adapter", adapter.get("adapter_ref"))])
        )
        if adapter.get(COMPOSITION) is not None and entry["disposition"] == "generable":
            composed = authority.compositions[adapter["adapter_ref"]]
            entry[COMPOSITION] = copy.deepcopy(dict(composed.record or {}))
        adapters.append(entry)
    consequential = set(manifest_consequential(manifest))
    routes = inbound_routes(manifest)
    actions = []
    for action in manifest_actions(manifest):
        ref = action["id"]
        entry = {
            "action_ref": ref,
            "request_contract_ref": action["contract_ref"],
            "effect_class": action["effect_class"],
            "consequential": ref in consequential,
            "inbound_port_ref": routes[ref][0],
            "behavior": _disposition_fields(classified[("action", ref)]),
        }
        if action.get("result_contract_ref") is not None:
            entry["result_contract_ref"] = action["result_contract_ref"]
        actions.append(entry)
    root_key = ("root", f"{binding_ref}#{COMPOSITION_ROOT_MAP}")
    root: dict[str, Any] = {
        "binding_map": COMPOSITION_ROOT_MAP,
        "disposition": classified[root_key].disposition,
    }
    if classified[root_key].disposition == CONSUMER_OWNED:
        root["reason"] = classified[root_key].reason
    unresolved = [
        {"obligation_ref": ref, "result": c.result, "reason": c.reason}
        for (_, ref), c in classified.items()
        if c.disposition == "unresolved"
    ]
    behavior_contracts = [
        {
            "ref": ref,
            "digest": behavior_contract_digest(authority.behavior_contracts[ref]),
        }
        for ref in sorted(
            {
                c.behavior_contract_ref
                for c in classified.values()
                if c.disposition == "generable" and c.behavior_contract_ref is not None
            }
        )
    ]
    conformance_section = _section(manifest, "conformance")
    conformance = [
        {"obligation_ref": ref, "applies_to": [product.get("id")]}
        for key in ("profile_refs", "negative_proof_refs")
        for ref in (conformance_section.get(key) or [])
    ] + [
        {
            "obligation_ref": placement["obligation_ref"],
            "applies_to": list(placement["applies_to"]),
        }
        for placement in pattern_placements
    ]
    provenance = _section(manifest, "provenance")
    interfaces: dict[str, Any] = {
        "actions": actions,
        "forbidden_actions": manifest_forbidden(manifest),
    }
    if authority.carries_public_surfaces:
        # Present exactly when the manifest declares them, preserved entry for entry.
        surfaces = manifest_public_surfaces(manifest)
        if surfaces is not None:
            interfaces[PUBLIC_PROGRAMMATIC_SURFACES] = surfaces
    authentication = manifest_authentication_refs(manifest)
    if authority.emits_v4 and authentication is not None:
        interfaces[AUTHENTICATION_CONTRACT_REFS] = authentication
    runtime_identity = manifest_runtime_identity(manifest)
    ir = {
        "schema": authority.ir_schema,
        "subject": {
            "product_ref": product.get("id"),
            "product_kind": product.get("kind"),
            "archetype_ref": product.get("archetype_ref"),
            "manifest_digest": manifest["manifest_digest"],
            **(
                {RUNTIME_IDENTITY_REF: runtime_identity}
                if authority.emits_v4 and runtime_identity is not None
                else {}
            ),
        },
        "authority": {
            "authority_revision": authority.revision_ref,
            "compilation_profile_ref": COMPILATION_PROFILE,
            "stage": STAGE,
        },
        "target": {
            "binding_ref": binding_ref,
            **{
                key: binding["target"][key]
                for key in ("technology", "transport_technology")
                if binding["target"].get(key) is not None
            },
        },
        "interfaces": interfaces,
        "ports": ports,
        "adapters": adapters,
        "composition": {
            "root": root,
            "dependencies": expected_dependencies(ports, adapters),
        },
        "conformance": conformance,
        "unresolved": unresolved,
        "provenance": {
            "manifest_digest": manifest["manifest_digest"],
            "product_topology_digest": provenance.get("product_topology_digest"),
            "repository_spec_digest": provenance.get("repository_spec_digest"),
            "workflow_spec_digest": provenance.get("workflow_spec_digest"),
            "behavior_contracts": behavior_contracts,
            "compiler": {"compiler_version": compiler_version},
        },
    }
    violations = implementation_ir_violations(
        ir,
        manifest=manifest,
        resolved=resolved,
        authority=authority,
        repo_root=repo_root,
        stages=stages,
    )
    if violations:
        raise StructuralValidationFailed(
            "produced ImplementationIR violates its canonical contract",
            diagnostics={"violations": violations},
        )
    return ir


def select_declared_binding(
    manifest: Mapping[str, Any],
    *,
    resolved: bool,
    authority: ImplementationAuthority,
    binding_ref: str,
    product_kinds: Mapping[str, Any] | None,
) -> dict[str, Any] | None:
    """W2-RG02: evaluate the target binding's declared ``selection`` block (candidate route only).

    Returns None, changing nothing, unless the authority's ImplementationIR contract carries public
    surfaces (``@2``, or ``@3`` under its named pending-admission gate) and the binding declares a
    ``selection`` block. A manifest that fails the resolved-manifest gate is left to lowering, which
    refuses it first. A declaration outside the closed vocabulary is never a selection
    (``InvalidTargetBinding``); a path clause whose declared ``otherwise`` applies refuses the
    binding (``TargetCapabilityInsufficient``).
    """
    if not authority.carries_public_surfaces:
        return None
    binding = authority.binding(binding_ref)
    if binding is None or "selection" not in binding:
        return None
    if manifest_gate_failures(manifest, resolved):
        return None
    if not isinstance(product_kinds, Mapping):
        raise InvalidTargetBinding(
            "binding selection needs the admitted product kinds catalog",
            diagnostics={"binding_ref": binding_ref},
        )
    try:
        return evaluate_selection(
            manifest,
            binding_ref=binding_ref,
            binding=binding,
            binding_catalog=authority.binding_catalog,
            product_kinds=product_kinds,
        )
    except SelectionUndeclared as error:
        raise InvalidTargetBinding(
            "the target binding's declared selection is not evaluable; it is never a selection",
            diagnostics={"binding_ref": binding_ref, "selection": error.code},
        ) from None
    except SelectionRefused as refusal:
        raise TargetCapabilityInsufficient(
            f"the target binding's declared selection refuses this product: {refusal.outcome['result']}",
            diagnostics={"binding_ref": binding_ref, "selection": refusal.outcome},
        ) from None


def realization_blockers(ir: Mapping[str, Any]) -> list[dict]:
    """Unresolved obligations that a required realization depends on (optional ports excluded)."""
    optional = {
        p.get("port_ref") for p in ir.get("ports") or [] if not p.get("required")
    }
    return [
        u for u in ir.get("unresolved") or [] if u.get("obligation_ref") not in optional
    ]


def blocker_diagnostics(
    ir: Mapping[str, Any],
    *,
    manifest: Mapping[str, Any],
    authority: ImplementationAuthority,
    repo_root: Path,
) -> list[dict[str, Any]]:
    """Why each :func:`realization_blockers` entry of *ir* is unresolved: what to correct comes first.

    An entry with ``follows_from`` is unresolved only because the obligations it names are. One whose behavior
    contract is refused carries that document, each violated rule and its line. *authority* is the one the IR
    was lowered with, so nothing is judged twice differently.
    """
    blocking = {b.get("obligation_ref") for b in realization_blockers(ir)}
    if not blocking:
        return []
    binding_ref = (ir.get("target") or {}).get("binding_ref")
    classified = classify_obligations(
        manifest,
        binding_ref=binding_ref,
        binding=authority.binding(binding_ref) or {},
        authority=authority,
        repo_root=repo_root,
    )
    entries = []
    for (kind, ref), found in classified.items():
        if found.disposition != "unresolved" or ref not in blocking:
            continue
        entry: dict[str, Any] = {
            "obligation_ref": ref,
            "kind": kind,
            "result": found.result,
            "reason": found.reason,
        }
        refused = authority.behavior_refusals.get(found.behavior_contract_ref)
        if refused is not None:
            entry["behavior_contract_ref"] = found.behavior_contract_ref
            entry.update(refused.record())
        waits = [w for w in found.waits_for if w in blocking]
        if waits:
            entry["follows_from"] = waits
        entries.append(entry)
    return sorted(entries, key=lambda e: "follows_from" in e)


# ─────────────────────────────────────────────────────────────────────────────
# implementation-contract-validator/v1: shape + every declared semantic rule
# ─────────────────────────────────────────────────────────────────────────────

RuleCheck = Callable[["_RuleContext"], Iterable[str]]


@dataclass(frozen=True)
class _RuleContext:
    ir: Mapping[str, Any]
    manifest: Mapping[str, Any]
    resolved: bool
    authority: ImplementationAuthority
    repo_root: Path
    stages: frozenset[str] = BUILD_STAGES

    def actions(self) -> list[dict]:
        found = (self.ir.get("interfaces") or {}).get("actions") or []
        return [a for a in found if isinstance(a, dict)]

    def ports(self) -> list[dict]:
        return [p for p in self.ir.get("ports") or [] if isinstance(p, dict)]

    def adapters(self) -> list[dict]:
        return [a for a in self.ir.get("adapters") or [] if isinstance(a, dict)]

    def obligations(self) -> list[tuple[Any, dict]]:
        """(obligation_ref, disposition-bearing entry) for every realizable obligation."""
        return [(ref, entry) for (_, ref), entry in self.keyed_obligations()]

    def keyed_obligations(self) -> list[tuple[tuple[str, Any], dict]]:
        root = (self.ir.get("composition") or {}).get("root") or {}
        binding = (self.ir.get("target") or {}).get("binding_ref")
        return (
            [
                (("action", a.get("action_ref")), a.get("behavior") or {})
                for a in self.actions()
            ]
            + [(("port", p.get("port_ref")), p) for p in self.ports()]
            + [(("adapter", a.get("adapter_ref")), a) for a in self.adapters()]
            + [(("root", f"{binding}#{COMPOSITION_ROOT_MAP}"), root)]
        )

    def surfaces(self) -> list[dict]:
        """The IR's public surfaces, for ``@3`` only: before it no surface carries behavior."""
        if not self.authority.carries_surface_behavior:
            return []
        found = (self.ir.get("interfaces") or {}).get(PUBLIC_PROGRAMMATIC_SURFACES)
        return [s for s in found or [] if isinstance(s, dict)]

    def maps(self) -> Mapping[str, Any]:
        binding_ref = (self.ir.get("target") or {}).get("binding_ref")
        return (self.authority.binding(binding_ref) or {}).get("maps") or {}

    def generable_surface(self, surface: Mapping[str, Any]) -> bool:
        """Whether a surface's behavior contract supports generable and the binding realizes it."""
        ref = surface.get(BEHAVIOR_CONTRACT_REF)
        return (
            isinstance(ref, str)
            and ref in self.authority.behavior_contracts
            and bool(self.maps().get(GENERATED_BEHAVIOR_MAP))
            and surface.get("id") not in self._surfaces_over_an_unbound_port
        )

    @cached_property
    def _surfaces_over_an_unbound_port(self) -> frozenset[Any]:
        """Surfaces a binding that needs every called port bound or generated leaves unresolved."""
        binding_ref = (self.ir.get("target") or {}).get("binding_ref")
        binding = self.authority.binding(binding_ref) or {}
        if BOUND_OR_GENERATED_OUTBOUND_PORT_RULE not in (binding.get("rules") or ()):
            return frozenset()
        return frozenset(
            ref
            for (kind, ref), found in (self.classification() or {}).items()
            if kind == "surface" and found.disposition == "unresolved"
        )

    def unresolved_surfaces(self) -> list[Any]:
        """The ids of the surfaces whose behavior contract does not support generable."""
        return [
            s.get("id")
            for s in self.surfaces()
            if s.get(BEHAVIOR_CONTRACT_REF) is not None
            and not self.generable_surface(s)
        ]

    def classification(self) -> dict[tuple[str, Any], Classification] | None:
        """The canonical classification for this IR's manifest and binding, or None if unbound."""
        binding_ref = (self.ir.get("target") or {}).get("binding_ref")
        binding = self.authority.binding(binding_ref)
        if binding is None:
            return None
        return classify_obligations(
            self.manifest,
            binding_ref=binding_ref,
            binding=binding,
            authority=self.authority,
            repo_root=self.repo_root,
        )


def _rule_manifest_gate(c: _RuleContext) -> Iterable[str]:
    yield from (
        f"manifest gate: {f}"
        for f in manifest_gate_failures(c.manifest, c.resolved, c.stages)
    )


def _rule_manifest_digest(c: _RuleContext) -> Iterable[str]:
    consumed = c.manifest.get("manifest_digest")
    if consumed != manifest_self_digest(c.manifest):
        yield "consumed manifest digest does not bind its content"
    if (c.ir.get("subject") or {}).get("manifest_digest") != consumed:
        yield "subject.manifest_digest is not the consumed manifest digest"
    if (c.ir.get("provenance") or {}).get("manifest_digest") != consumed:
        yield "provenance.manifest_digest is not the consumed manifest digest"


def _rule_subject(c: _RuleContext) -> Iterable[str]:
    subject, product = c.ir.get("subject") or {}, _section(c.manifest, "product")
    for ir_key, manifest_key in (
        ("product_ref", "id"),
        ("product_kind", "kind"),
        ("archetype_ref", "archetype_ref"),
    ):
        if subject.get(ir_key) != product.get(manifest_key):
            yield f"subject.{ir_key} differs from the manifest product"


def _rule_target(c: _RuleContext) -> Iterable[str]:
    target = c.ir.get("target") or {}
    binding = c.authority.binding(target.get("binding_ref"))
    if binding is None:
        yield "target binding is not admitted at the implementation authority"
        return
    if (
        binding.get("class") != "target"
        or binding.get("source_ir") != "implementation_ir"
    ):
        yield "target binding does not lower implementation_ir"
    if (binding.get("applies_to") or {}).get("product_kind") != _section(
        c.manifest, "product"
    ).get("kind"):
        yield "target binding does not apply to the subject's ProductKind"
    declared = binding.get("target") or {}
    for key in ("technology", "transport_technology"):
        if target.get(key) != declared.get(key):
            yield f"target.{key} is not the binding's"
        if (
            target.get(key) is not None
            and target.get(key) not in c.authority.technologies()
        ):
            yield f"target.{key} is not a registered technology"
    if (c.ir.get("authority") or {}).get(
        "authority_revision"
    ) != c.authority.revision_ref:
        yield "authority_revision is not the implementation authority revision"


def _rule_actions_exact(c: _RuleContext) -> Iterable[str]:
    declared = manifest_actions(c.manifest)
    if [a.get("action_ref") for a in c.actions()] != [a.get("id") for a in declared]:
        yield "interface actions differ from the manifest's in identity or order"
        return
    for ir_action, action in zip(c.actions(), declared):
        if ir_action.get("request_contract_ref") != action.get("contract_ref"):
            yield f"{action.get('id')}: request contract differs from the manifest"
        if ir_action.get("result_contract_ref") != action.get("result_contract_ref"):
            yield f"{action.get('id')}: result contract differs from the manifest"
        if ir_action.get("effect_class") != action.get("effect_class"):
            yield f"{action.get('id')}: effect class differs from the manifest"
        routes = inbound_routes(c.manifest).get(action.get("id")) or []
        if routes != [ir_action.get("inbound_port_ref")]:
            yield f"{action.get('id')}: inbound port is not the manifest's unique route"
        declared_ref = action.get("behavior_contract_ref")
        if (ir_action.get("behavior") or {}).get(
            "behavior_contract_ref"
        ) != declared_ref:
            yield f"{action.get('id')}: behavior_contract_ref differs from the manifest"


def _rule_consequential(c: _RuleContext) -> Iterable[str]:
    consequential = set(manifest_consequential(c.manifest))
    for action in c.actions():
        if action.get("consequential") is not (
            action.get("action_ref") in consequential
        ):
            yield f"{action.get('action_ref')}: consequential flag differs from manifest effects"


def _rule_forbidden(c: _RuleContext) -> Iterable[str]:
    forbidden = (c.ir.get("interfaces") or {}).get("forbidden_actions")
    if forbidden != manifest_forbidden(c.manifest):
        yield "forbidden actions differ from the manifest's"
    if set(forbidden or []) & {a.get("action_ref") for a in c.actions()}:
        yield "a forbidden action is an interface action"


def _rule_public_surfaces(c: _RuleContext) -> Iterable[str]:
    interfaces = c.ir.get("interfaces") or {}
    declared = manifest_public_surfaces(c.manifest)
    if declared is None:
        if PUBLIC_PROGRAMMATIC_SURFACES in interfaces:
            yield "public programmatic surfaces present but the manifest declares none"
    elif interfaces.get(PUBLIC_PROGRAMMATIC_SURFACES) != declared:
        yield "public programmatic surfaces differ from the manifest's, entry for entry"


def _rule_public_surface_entries(c: _RuleContext) -> Iterable[str]:
    optional = c.authority.public_surface_keys[1]
    for entry in malformed_public_surfaces(c.manifest, optional):
        yield f"public programmatic surface entry {entry.get('index')} is an unresolved realization: {entry}"
    for surface_id in repeated_public_surface_ids(c.manifest):
        yield f"public programmatic surface id {surface_id} is not unique"
    for surface in unserved_public_surfaces(c.manifest):
        yield f"public programmatic surface {surface['id']} is served by no inbound port"


def _rule_ports_adapters_exact(c: _RuleContext) -> Iterable[str]:
    declared_ports = manifest_ports(c.manifest)
    if [p.get("port_ref") for p in c.ports()] != [
        p.get("port_ref") for _, p in declared_ports
    ]:
        yield "ports differ from the manifest's"
    else:
        for ir_port, (group, port) in zip(c.ports(), declared_ports):
            if ir_port.get("direction") != group:
                yield f"{port.get('port_ref')}: direction differs from the manifest"
            if ir_port.get("contract_refs") != list(port.get("contract_refs") or []):
                yield f"{port.get('port_ref')}: contracts differ from the manifest"
    declared_adapters = manifest_adapters(c.manifest)
    if [a.get("adapter_ref") for a in c.adapters()] != [
        a.get("adapter_ref") for a in declared_adapters
    ]:
        yield "adapters differ from the manifest's"
    else:
        for ir_adapter, adapter in zip(c.adapters(), declared_adapters):
            if ir_adapter.get("realizes_port_ref") != adapter_port(adapter):
                yield f"{adapter.get('adapter_ref')}: realized port differs from the manifest"
    # The composition wiring is the ports and adapters themselves: every required port, in port
    # order, satisfied by exactly the bound adapters that realize it. Partial wiring is refused.
    dependencies = (c.ir.get("composition") or {}).get("dependencies")
    if dependencies != expected_dependencies(c.ports(), c.adapters()):
        yield "composition dependencies are not exactly the required ports and their bound adapters"


def _rule_port_required(c: _RuleContext) -> Iterable[str]:
    surfaces = c.authority.carries_public_surfaces
    required = required_ports(c.manifest, public_surfaces=surfaces)
    basis = (
        "adapters, actions and public surfaces" if surfaces else "adapters and actions"
    )
    for port in c.ports():
        if port.get("required") is not (port.get("port_ref") in required):
            yield f"{port.get('port_ref')}: required flag is not derived from {basis}"


def _rule_bound(c: _RuleContext) -> Iterable[str]:
    declared = {
        p.get("port_ref"): p.get("implementation_ref")
        for _, p in manifest_ports(c.manifest)
    }
    declared.update(
        {
            a.get("adapter_ref"): a.get("implementation_ref")
            for a in manifest_adapters(c.manifest)
        }
    )
    for action in c.actions():
        declared[action.get("action_ref")] = declared.get(
            action.get("inbound_port_ref")
        )
    for ref, entry in c.obligations():
        if entry.get("disposition") != "bound":
            continue
        coordinate = entry.get("implementation_ref")
        if coordinate is None or coordinate != declared.get(ref):
            yield f"{ref}: bound without the manifest's exact implementation_ref"
        elif verify_source_coordinate(coordinate, c.repo_root) is not None:
            yield f"{ref}: bound implementation_ref does not name existing code"


# (direction of the port, is a port and not an adapter) -> the binding map that generates it.
_GENERATED_MAPS = {
    ("inbound", True): GENERATED_INBOUND_PORT_MAP,
    ("inbound", False): GENERATED_INBOUND_ADAPTER_MAP,
    ("outbound", True): GENERATED_OUTBOUND_PORT_MAP,
    ("outbound", False): GENERATED_OUTBOUND_ADAPTER_MAP,
}


def _rule_generable(c: _RuleContext) -> Iterable[str]:
    maps = (
        c.authority.binding((c.ir.get("target") or {}).get("binding_ref")) or {}
    ).get("maps") or {}
    root = (c.ir.get("composition") or {}).get("root") or {}
    if root.get("disposition") == "generable" and not maps.get(COMPOSITION_ROOT_MAP):
        yield "composition root is generable without a binding map"
    for action in c.actions():
        behavior = action.get("behavior") or {}
        if behavior.get("disposition") == "generable" and not behavior.get(
            "behavior_contract_ref"
        ):
            yield f"{action.get('action_ref')}: generable behavior without a behavior contract"
    direction = {p.get("port_ref"): str(p.get("direction")) for p in c.ports()}
    for entry in c.ports() + c.adapters():
        port = "port_ref" in entry
        served = entry.get("port_ref" if port else "realizes_port_ref")
        name = _GENERATED_MAPS.get((direction.get(served, ""), port))
        if entry.get("disposition") == "generable" and not (name and maps.get(name)):
            yield f"{entry.get('port_ref') or entry.get('adapter_ref')}: no binding map generates it"


def _behavior_contract_entries(c: _RuleContext) -> list[dict]:
    entries = (c.ir.get("provenance") or {}).get("behavior_contracts") or []
    return [e for e in entries if isinstance(e, dict)]


def _rule_behavior_contract_admitted(c: _RuleContext) -> Iterable[str]:
    generable = [
        (a.get("behavior") or {}).get("behavior_contract_ref")
        for a in c.actions()
        if (a.get("behavior") or {}).get("disposition") == "generable"
    ] + [s[BEHAVIOR_CONTRACT_REF] for s in c.surfaces() if c.generable_surface(s)]
    listed = [e.get("ref") for e in _behavior_contract_entries(c)]
    for ref in generable:
        if ref not in c.authority.behavior_contracts:
            yield f"{ref}: behavior contract is not an admitted behavior contract"
        if listed.count(ref) != 1:
            yield f"{ref}: not listed exactly once in provenance.behavior_contracts"
    for ref in listed:
        if ref not in generable:
            yield f"{ref}: listed behavior contract supports no generable action"


def _rule_behavior_contract_digest(c: _RuleContext) -> Iterable[str]:
    for entry in _behavior_contract_entries(c):
        ref = entry.get("ref")
        if not isinstance(ref, str) or ref not in c.authority.behavior_contracts:
            yield f"{ref}: no resolved content to bind (stale or unadmitted)"
        elif entry.get("digest") != behavior_contract_digest(
            c.authority.behavior_contracts[ref]
        ):
            yield f"{ref}: digest differs from the resolved content (stale)"


def _rule_unresolved_listed(c: _RuleContext) -> Iterable[str]:
    entries = [u for u in c.ir.get("unresolved") or [] if isinstance(u, dict)]
    listed = [u.get("obligation_ref") for u in entries]
    unresolved = [
        ref for ref, e in c.obligations() if e.get("disposition") == "unresolved"
    ] + c.unresolved_surfaces()
    if len(listed) != len(set(listed)):
        yield "an obligation is listed in unresolved more than once"
    if set(listed) != set(unresolved):
        yield "unresolved list differs from the obligations whose disposition is unresolved"
    for ref, entry in c.obligations():
        if entry.get("disposition") == "unresolved" and entry.get("implementation_ref"):
            yield f"{ref}: unresolved obligation carries an implementation_ref"
    unrealized = {
        a.get("adapter_ref")
        for a in c.adapters()
        if a.get("disposition") not in ("bound", "generable")
    }
    for dependency in (c.ir.get("composition") or {}).get("dependencies") or []:
        if set(dependency.get("satisfied_by") or []) & unrealized:
            yield f"{dependency.get('port_ref')}: satisfied by an unrealized adapter"


def _rule_unresolved_typed(c: _RuleContext) -> Iterable[str]:
    classified = c.classification() or {}
    by_ref = {ref: cls for (_, ref), cls in classified.items()}
    for entry in c.ir.get("unresolved") or []:
        ref = entry.get("obligation_ref")
        if entry.get("result") not in UNRESOLVED_RESULTS:
            yield f"{ref}: result is not a non-resolved resolution result"
        if not isinstance(entry.get("reason"), str) or not entry["reason"].strip():
            yield f"{ref}: reason is missing"
        expected = by_ref.get(ref)
        if expected is not None and entry.get("result") != expected.result:
            yield f"{ref}: result {entry.get('result')} is not this obligation's ({expected.result})"


def _rule_no_invention(c: _RuleContext) -> Iterable[str]:
    declared = {a.get("adapter_ref"): a for a in manifest_adapters(c.manifest)}
    allowed = allowed_providers(c.manifest)
    optional = {p.get("port_ref") for p in c.ports() if not p.get("required")}
    for adapter in c.adapters():
        source = declared.get(adapter.get("adapter_ref"))
        if source is None:
            yield f"{adapter.get('adapter_ref')}: adapter is not declared by the manifest"
            continue
        if adapter.get("provider_ref") != adapter_provider(source):
            yield f"{adapter.get('adapter_ref')}: provider is not the manifest's"
        if adapter.get("disposition") == "bound" and adapter.get(
            "provider_ref"
        ) not in allowed | {None}:
            yield f"{adapter.get('adapter_ref')}: bound to a provider that is not admitted"
        if adapter.get("realizes_port_ref") in optional:
            yield f"{adapter.get('adapter_ref')}: realizes an optional port"
    for port in c.ports():
        if port.get("port_ref") in optional and port.get("disposition") != "unresolved":
            yield f"{port.get('port_ref')}: optional port is realized"
    ports = {p.get("port_ref") for p in c.ports()}
    for dependency in (c.ir.get("composition") or {}).get("dependencies") or []:
        if (
            dependency.get("port_ref") not in ports
            or dependency.get("port_ref") in optional
        ):
            yield f"{dependency.get('port_ref')}: dependency names no required port"
        for ref in dependency.get("satisfied_by") or []:
            if ref not in declared or adapter_port(declared[ref]) != dependency.get(
                "port_ref"
            ):
                yield f"{dependency.get('port_ref')}: satisfied by an adapter that does not realize it"


def _rule_dispositions(c: _RuleContext) -> Iterable[str]:
    """Each disposition is one of the three, and is the one its canonical definition gives.

    A verifiable binding recorded as ``unresolved``, a binding-mapped obligation recorded as
    ``unresolved``, or an action ``bound`` through an inbound port that is not bound, all name a
    disposition the obligation does not have.
    """
    classified = c.classification()
    for key, entry in c.keyed_obligations():
        ref, disposition = key[1], entry.get("disposition")
        if disposition not in DISPOSITIONS:
            yield f"{ref}: disposition is not generable, bound or unresolved"
        elif classified is not None and key in classified:
            if disposition != classified[key].disposition:
                yield (
                    f"{ref}: disposition {disposition} is not its canonical "
                    f"disposition {classified[key].disposition}"
                )


def _rule_dispositions_consumer_owned(c: _RuleContext) -> Iterable[str]:
    """v3.58.0: the closed disposition rule with its one exception, ``consumer_owned`` on the root."""
    classified = c.classification()
    for key, entry in c.keyed_obligations():
        ref, disposition = key[1], entry.get("disposition")
        allowed = DISPOSITIONS + ((CONSUMER_OWNED,) if key[0] == "root" else ())
        if disposition not in allowed:
            yield (
                f"{ref}: disposition is not generable, bound or unresolved"
                + (" or consumer_owned" if key[0] == "root" else "")
            )
        elif classified is not None and key in classified:
            if disposition != classified[key].disposition:
                yield (
                    f"{ref}: disposition {disposition} is not its canonical "
                    f"disposition {classified[key].disposition}"
                )


def _root_and_binding(c: _RuleContext) -> tuple[dict, dict]:
    root = (c.ir.get("composition") or {}).get("root") or {}
    binding = c.authority.binding((c.ir.get("target") or {}).get("binding_ref")) or {}
    return root, binding


def _rule_consumer_owned_requires_lifecycle_rule(c: _RuleContext) -> Iterable[str]:
    root, binding = _root_and_binding(c)
    if root.get("disposition") == CONSUMER_OWNED and CONSUMER_LIFECYCLE_RULE not in (
        binding.get("rules") or ()
    ):
        yield "composition root is consumer_owned but the target binding does not declare the consumer-owned process lifecycle"


def _rule_consumer_owned_carries_reason_and_emits_nothing(
    c: _RuleContext,
) -> Iterable[str]:
    root, binding = _root_and_binding(c)
    if root.get("disposition") != CONSUMER_OWNED:
        return
    reason, owner = root.get("reason"), root.get("owner_ref")
    if not ((isinstance(reason, str) and reason.strip()) or owner):
        yield "consumer_owned composition root carries neither a non-empty reason nor an owner_ref"
    if (binding.get("maps") or {}).get(COMPOSITION_ROOT_MAP):
        yield "consumer_owned composition root has a binding map that would emit a composition root"


def _rule_reason_owner_only_on_consumer_owned(c: _RuleContext) -> Iterable[str]:
    root, _ = _root_and_binding(c)
    if root.get("disposition") != CONSUMER_OWNED and (
        "reason" in root or "owner_ref" in root
    ):
        yield "composition root carries reason or owner_ref but its disposition is not consumer_owned"


# l9.schema/implementation-ir@3: what a surface, an inbound port and its adapter may be. A surface entry
# carries no disposition, so its rules are judged by what the IR lists.


def _unresolved_results(c: _RuleContext) -> dict[Any, Any]:
    return {
        u.get("obligation_ref"): u.get("result") for u in c.ir.get("unresolved") or []
    }


def _rule_surface_generable(c: _RuleContext) -> Iterable[str]:
    listed = {e.get("ref") for e in _behavior_contract_entries(c)}
    unresolved = _unresolved_results(c)
    for surface in c.surfaces():
        ref = surface.get(BEHAVIOR_CONTRACT_REF)
        generated = ref in listed and surface.get("id") not in unresolved
        if ref is not None and generated != c.generable_surface(surface):
            yield (
                f"{surface.get('id')}: recorded as {'' if generated else 'not '}generable against its "
                "behavior contract and target binding"
            )


def _rule_surface_unresolved(c: _RuleContext) -> Iterable[str]:
    unresolved = _unresolved_results(c)
    for surface_id in c.unresolved_surfaces():
        if surface_id not in unresolved:
            yield f"{surface_id}: its behavior contract does not support generable and it is not unresolved"


def _served(c: _RuleContext, port_ref: Any) -> list[tuple[str, Any, bool]]:
    """(kind, id, generable) of every operation the IR's inbound port serves."""
    contracts = {
        ref
        for p in c.ports()
        if p.get("port_ref") == port_ref
        for ref in p.get("contract_refs") or []
    }
    return [
        (
            "action",
            a.get("action_ref"),
            (a.get("behavior") or {}).get("disposition") == "generable",
        )
        for a in c.actions()
        if a.get("inbound_port_ref") == port_ref
    ] + [
        ("surface", s.get("id"), c.generable_surface(s))
        for s in c.surfaces()
        if s.get("contract_ref") in contracts
    ]


def _inbound_entries(c: _RuleContext) -> Iterable[tuple[Any, dict, str, bool]]:
    """(port ref, entry, map name, has a manifest implementation_ref) of inbound ports and adapters."""
    inbound = {p.get("port_ref") for p in c.ports() if p.get("direction") == "inbound"}
    declared = {
        ("port", p.get("port_ref"))
        for _, p in manifest_ports(c.manifest)
        if p.get("implementation_ref") is not None
    } | {
        ("adapter", a.get("adapter_ref"))
        for a in manifest_adapters(c.manifest)
        if a.get("implementation_ref") is not None
    }
    for port in c.ports():
        ref = port.get("port_ref")
        if ref in inbound:
            yield ref, port, GENERATED_INBOUND_PORT_MAP, ("port", ref) in declared
    for adapter in c.adapters():
        ref = adapter.get("realizes_port_ref")
        if ref in inbound:
            key = ("adapter", adapter.get("adapter_ref"))
            yield ref, adapter, GENERATED_INBOUND_ADAPTER_MAP, key in declared


def _rule_inbound_serves(c: _RuleContext) -> Iterable[str]:
    actions = inbound_routes(c.manifest)
    surfaces = _routed_surface_ids(c.manifest)
    for port in c.ports():
        ref = port.get("port_ref")
        if port.get("direction") != "inbound":
            continue
        declared = {("action", a) for a, refs in actions.items() if ref in refs}
        declared |= {("surface", s) for s, refs in surfaces if ref in refs}
        if declared != {(kind, i) for kind, i, _ in _served(c, ref)}:
            yield f"{ref}: does not serve exactly the operations the manifest routes to it"


def _rule_inbound_generable(c: _RuleContext) -> Iterable[str]:
    for port_ref, entry, name, declared in _inbound_entries(c):
        served = _served(c, port_ref)
        expected = (
            bool(c.maps().get(name))
            and bool(served)
            and all(generable for _, _, generable in served)
            and not declared
        )
        if (entry.get("disposition") == "generable") != expected:
            yield (
                f"{entry.get('adapter_ref') or port_ref}: disposition {entry.get('disposition')}, "
                f"but it is {'' if expected else 'not '}generable by what it serves"
            )


def _rule_inbound_ambiguous(c: _RuleContext) -> Iterable[str]:
    unresolved = _unresolved_results(c)
    for port_ref, entry, name, declared in _inbound_entries(c):
        served = _served(c, port_ref)
        ref = entry.get("adapter_ref") or port_ref
        if (
            declared
            and c.maps().get(name)
            and served
            and all(generable for _, _, generable in served)
            and unresolved.get(ref) not in ("ambiguous", "incompatible")
        ):
            yield f"{ref}: has an implementation_ref although every operation it serves is generable"


def _rule_outbound_never_generable(c: _RuleContext) -> Iterable[str]:
    inbound = {p.get("port_ref") for p in c.ports() if p.get("direction") == "inbound"}
    for entry in c.ports() + c.adapters():
        port_ref = entry.get("port_ref") or entry.get("realizes_port_ref")
        if entry.get("disposition") == "generable" and port_ref not in inbound:
            yield f"{entry.get('adapter_ref') or port_ref}: an outbound or extension obligation is generable"


def _rule_extension_never_generable(c: _RuleContext) -> Iterable[str]:
    extension = {
        p.get("port_ref") for p in c.ports() if p.get("direction") == "extension"
    }
    for entry in c.ports() + c.adapters():
        port_ref = entry.get("port_ref") or entry.get("realizes_port_ref")
        if entry.get("disposition") == "generable" and port_ref in extension:
            yield f"{entry.get('adapter_ref') or port_ref}: an extension obligation is generable"


def _outbound_adapters(c: _RuleContext) -> list[tuple[dict, Mapping[str, Any]]]:
    """(IR adapter, its manifest declaration) of every adapter that realizes an outbound port."""
    outbound = {
        p.get("port_ref") for p in c.ports() if p.get("direction") == "outbound"
    }
    declared = {a.get("adapter_ref"): a for a in manifest_adapters(c.manifest)}
    return [
        (adapter, declared.get(adapter.get("adapter_ref")) or {})
        for adapter in c.adapters()
        if adapter.get("realizes_port_ref") in outbound
    ]


def _rule_outbound_adapter_generable(c: _RuleContext) -> Iterable[str]:
    mapped = bool(c.maps().get(GENERATED_OUTBOUND_ADAPTER_MAP))
    for adapter, declared in _outbound_adapters(c):
        ref = adapter.get("adapter_ref")
        composed = c.authority.compositions.get(ref)
        expected = (
            mapped
            and declared.get(COMPOSITION) is not None
            and declared.get("implementation_ref") is None
            and composed is not None
            and composed.record is not None
        )
        if (adapter.get("disposition") == "generable") != expected:
            yield (
                f"{ref}: disposition {adapter.get('disposition')}, but it is "
                f"{'' if expected else 'not '}generable by its composition"
            )


def _rule_outbound_port_generable(c: _RuleContext) -> Iterable[str]:
    declared = {p.get("port_ref"): p for _, p in manifest_ports(c.manifest)}
    for port in c.ports():
        ref = port.get("port_ref")
        if port.get("direction") != "outbound":
            continue
        realizing = [
            a.get("disposition") for a in c.adapters() if a["realizes_port_ref"] == ref
        ]
        expected = (
            bool(realizing)
            and all(d == "generable" for d in realizing)
            and (declared.get(ref) or {}).get("implementation_ref") is None
        )
        if (port.get("disposition") == "generable") != expected:
            yield f"{ref}: disposition {port.get('disposition')} does not follow from its adapters"


def _rule_composition_unresolved(c: _RuleContext) -> Iterable[str]:
    unresolved = _unresolved_results(c)
    for ref, composed in c.authority.compositions.items():
        if composed.refusals:
            yield f"{ref}: its composition is refused, and a refused topology is never lowered"
        elif composed.unresolved and ref not in unresolved:
            yield f"{ref}: its composition is unresolved and it is not listed in unresolved"


def _consumed_digests(manifest: Mapping[str, Any]) -> dict[Any, Any]:
    """product_ref -> the package manifest digest the ProductManifest was resolved against."""
    consumed = _section(manifest, "provenance").get("consumed_packages") or []
    return {
        entry.get("product_ref"): entry.get("manifest_digest") for entry in consumed
    }


def _rule_composition_exact(c: _RuleContext) -> Iterable[str]:
    for adapter, declared in _outbound_adapters(c):
        ref, recorded = adapter.get("adapter_ref"), adapter.get(COMPOSITION)
        if (recorded is not None) != (
            adapter.get("disposition") == "generable"
            and declared.get(COMPOSITION) is not None
        ):
            yield f"{ref}: carries a composition exactly when it is generable from one"
        if recorded is None:
            continue
        composed = c.authority.compositions.get(ref)
        stated = {
            "product_ref": recorded.get("product_ref"),
            "operations": [
                {
                    k: v
                    for k, v in operation.items()
                    if k not in ("behavior_contract_ref", "behavior_contract_digest")
                }
                for operation in recorded.get("operations") or []
            ],
        }
        if stated != declared.get(COMPOSITION):
            yield f"{ref}: its composition differs from the manifest declaration"
        elif composed is None or recorded != composed.record:
            yield f"{ref}: its composition is not what the package attests"


def _rule_composition_current(c: _RuleContext) -> Iterable[str]:
    consumed = _consumed_digests(c.manifest)
    for adapter, _ in _outbound_adapters(c):
        recorded = adapter.get(COMPOSITION)
        if recorded is not None and recorded.get(
            "package_manifest_digest"
        ) != consumed.get(recorded.get("product_ref")):
            yield f"{adapter.get('adapter_ref')}: composed with another package than the manifest's"


def _rule_composed_behavior_apart(c: _RuleContext) -> Iterable[str]:
    composed = {
        operation.get("behavior_contract_ref")
        for adapter in c.adapters()
        for operation in (adapter.get(COMPOSITION) or {}).get("operations") or []
    }
    for entry in _behavior_contract_entries(c):
        if entry.get("ref") in composed:
            yield f"{entry.get('ref')}: a behavior contract of a consumed package is in provenance"


def _rule_authentication_refs(c: _RuleContext) -> Iterable[str]:
    recorded = (c.ir.get("interfaces") or {}).get(AUTHENTICATION_CONTRACT_REFS)
    if recorded != manifest_authentication_refs(c.manifest):
        yield "interfaces.authentication_contract_refs differs from the manifest"


def _rule_runtime_identity(c: _RuleContext) -> Iterable[str]:
    recorded = (c.ir.get("subject") or {}).get(RUNTIME_IDENTITY_REF)
    if recorded != manifest_runtime_identity(c.manifest):
        yield "subject.runtime_identity_ref differs from the manifest"


def _rule_provenance(c: _RuleContext) -> Iterable[str]:
    provenance, declared = (
        c.ir.get("provenance") or {},
        _section(c.manifest, "provenance"),
    )
    for key in (
        "product_topology_digest",
        "repository_spec_digest",
        "workflow_spec_digest",
    ):
        if provenance.get(key) != declared.get(key):
            yield f"provenance.{key} differs from the manifest"


def _rule_no_product_meaning(c: _RuleContext) -> Iterable[str]:
    yield from _undeclared_fields(c.ir, c.authority.schema, "$")


def _undeclared_fields(value: Any, descriptor: Any, path: str) -> Iterable[str]:
    """Fields the canonical shape does not declare carry meaning the IR may not add."""
    if not isinstance(descriptor, Mapping):
        return
    if descriptor.get("type") == "object" and isinstance(value, Mapping):
        if "properties" not in descriptor:
            # A composition's request and fields are the manifest's, which their own rule compares.
            return
        fields = descriptor["properties"] or {}
        for key, child in value.items():
            if key not in fields:
                yield f"{path}.{key}: field is not declared by the ImplementationIR contract"
            else:
                yield from _undeclared_fields(child, fields[key], f"{path}.{key}")
    elif descriptor.get("type") == "array" and isinstance(value, list):
        for index, item in enumerate(value):
            yield from _undeclared_fields(
                item, descriptor.get("items"), f"{path}[{index}]"
            )


RULE_CHECKS: dict[str, RuleCheck] = {
    "implementation_ir_is_lowered_only_from_a_manifest_satisfying_the_resolved_manifest_gate": _rule_manifest_gate,
    "subject_and_provenance_manifest_digest_are_the_consumed_manifest_digest": _rule_manifest_digest,
    "subject_product_kind_and_archetype_equal_the_manifest_product": _rule_subject,
    "target_binding_is_admitted_and_its_applies_to_and_source_ir_admit_the_subject": _rule_target,
    "interface_actions_are_exactly_the_manifest_interfaces_actions_with_no_addition_omission_or_reordering_of_identity": _rule_actions_exact,
    "consequential_is_true_exactly_for_the_manifest_effects_consequential_operations": _rule_consequential,
    "forbidden_actions_are_exactly_the_manifest_interfaces_forbidden_actions_and_none_is_an_interface_action": _rule_forbidden,
    "ports_and_adapters_are_exactly_the_manifest_ports_and_adapters": _rule_ports_adapters_exact,
    "a_port_is_required_unless_the_manifest_declares_no_adapter_and_no_inbound_action_for_it": _rule_port_required,
    "bound_requires_an_admitted_implementation_ref_preserved_exactly_from_the_manifest": _rule_bound,
    "generable_requires_a_behavior_contract_ref_or_a_target_binding_map_that_determines_the_obligation": _rule_generable,
    "a_behavior_contract_ref_supports_generable_only_when_it_resolves_to_an_admitted_behavior_contract_listed_exactly_once_in_provenance_behavior_contracts_and_every_listed_entry_is_so_referenced": _rule_behavior_contract_admitted,
    "each_provenance_behavior_contract_digest_is_the_semantic_digest_of_that_contracts_resolved_content_and_a_mismatch_makes_the_implementation_ir_and_its_target_artifacts_stale": _rule_behavior_contract_digest,
    "unresolved_obligations_are_listed_in_unresolved_and_are_never_realized": _rule_unresolved_listed,
    "each_unresolved_entry_result_is_the_resolution_model_result_for_that_obligation_and_never_resolved_and_its_reason_only_explains_it": _rule_unresolved_typed,
    "no_optional_port_receives_an_invented_adapter_or_provider": _rule_no_invention,
    "no_disposition_named_or_implied_other_than_generable_bound_or_unresolved": _rule_dispositions,
    "provenance_digests_equal_the_manifest_provenance_digests": _rule_provenance,
    "implementation_ir_adds_no_product_meaning_and_is_never_semantic_authority": _rule_no_product_meaning,
}

# l9.schema/implementation-ir@2 (candidate, gate only): every v1 rule unchanged plus one.
V2_RULE_CHECKS: dict[str, RuleCheck] = {
    **RULE_CHECKS,
    "public_programmatic_surfaces_are_exactly_the_manifest_interfaces_public_programmatic_surfaces_preserved_entry_for_entry_in_order_and_present_exactly_when_the_manifest_declares_them": _rule_public_surfaces,
    "a_manifest_public_programmatic_surface_entry_lacking_id_capability_ref_or_contract_ref_or_carrying_any_other_key_is_an_unresolved_realization_and_is_never_lowered_truncated_or_completed": _rule_public_surface_entries,
}


# Semantic Foundation v3.58.0 declared revision of l9.schema/implementation-ir@2 (Quantum-L9/.github#305
# option A, ADR-050): the v2 rules plus the consumer_owned composition-root rules. Selected only for a
# schema that admits the disposition (ImplementationAuthority.admits_consumer_owned_root).
V2_CONSUMER_OWNED_RULE_CHECKS: dict[str, RuleCheck] = {
    # The revision replaces the closed disposition rule with its consumer_owned exception.
    **{
        rule: check
        for rule, check in V2_RULE_CHECKS.items()
        if rule
        != "no_disposition_named_or_implied_other_than_generable_bound_or_unresolved"
    },
    "no_disposition_named_or_implied_other_than_generable_bound_or_unresolved_except_consumer_owned_on_the_composition_root": _rule_dispositions_consumer_owned,
    "composition_root_consumer_owned_is_valid_only_when_the_selected_target_binding_rules_declare_"
    + CONSUMER_LIFECYCLE_RULE: _rule_consumer_owned_requires_lifecycle_rule,
    "a_consumer_owned_composition_root_carries_a_non_empty_reason_or_an_owner_ref_and_emits_no_composition_root": _rule_consumer_owned_carries_reason_and_emits_nothing,
    "reason_and_owner_ref_appear_on_the_composition_root_only_when_its_disposition_is_consumer_owned": _rule_reason_owner_only_on_consumer_owned,
}


# l9.schema/implementation-ir@3 (candidate, gate only): the v2 rules, one of them for the wider entry
# shape, plus the rules of a public surface that names a behavior contract.
V3_RULE_CHECKS: dict[str, RuleCheck] = {
    **{
        rule: check
        for rule, check in V2_CONSUMER_OWNED_RULE_CHECKS.items()
        if check is not _rule_public_surface_entries
    },
    "a_manifest_public_programmatic_surface_entry_lacking_id_capability_ref_or_contract_ref_or_carrying_any_key_other_than_those_and_behavior_contract_ref_is_an_unresolved_realization_and_is_never_lowered_truncated_or_completed": _rule_public_surface_entries,
    "a_public_programmatic_surface_is_generable_exactly_when_its_behavior_contract_ref_supports_generable_and_the_selected_target_binding_maps_generated_behavior": _rule_surface_generable,
    "a_public_programmatic_surface_whose_behavior_contract_ref_does_not_support_generable_is_listed_in_unresolved_by_its_id_and_is_never_realized_by_a_bound_implementation": _rule_surface_unresolved,
    "an_inbound_port_serves_exactly_the_actions_that_name_it_and_the_public_programmatic_surfaces_whose_contract_ref_is_among_its_contract_refs_and_an_inbound_adapter_serves_what_its_port_serves": _rule_inbound_serves,
    "an_inbound_port_or_its_adapter_is_generable_exactly_when_the_selected_target_binding_maps_a_generated_realization_for_it_and_it_serves_at_least_one_operation_and_every_operation_it_serves_is_generable_and_the_manifest_gives_it_no_implementation_ref": _rule_inbound_generable,
    "an_inbound_port_or_its_adapter_with_a_manifest_implementation_ref_is_ambiguous_and_listed_in_unresolved_exactly_when_the_selected_target_binding_maps_a_generated_realization_for_it_and_it_serves_at_least_one_operation_and_every_operation_it_serves_is_generable": _rule_inbound_ambiguous,
    "an_outbound_or_extension_port_and_its_adapters_are_never_generable": _rule_outbound_never_generable,
}


# l9.schema/implementation-ir@4: the v3 rules, with the closed outbound rule replaced by the ones of an adapter
# composition (docs/adr/0031), plus the two fields of a service.
V4_RULE_CHECKS: dict[str, RuleCheck] = {
    **{
        rule: check
        for rule, check in V3_RULE_CHECKS.items()
        if check is not _rule_outbound_never_generable
    },
    "an_extension_port_and_its_adapters_are_never_generable": _rule_extension_never_generable,
    "an_outbound_adapter_is_generable_exactly_when_the_manifest_gives_it_a_composition_and_no_implementation_ref_and_adapter_composition_resolution_reports_no_code_for_it_and_the_selected_target_binding_maps_generated_outbound_adapter": _rule_outbound_adapter_generable,
    "an_outbound_port_is_generable_exactly_when_it_has_an_adapter_and_every_adapter_that_realizes_it_is_generable_and_the_manifest_gives_it_no_implementation_ref": _rule_outbound_port_generable,
    "an_outbound_adapter_whose_composition_has_an_unresolved_code_is_listed_in_unresolved_and_one_with_a_refusal_is_never_lowered": _rule_composition_unresolved,
    "adapter_composition_is_the_manifest_declaration_preserved_exactly_plus_the_package_manifest_digest_and_each_surface_behavior_contract_ref_and_digest_the_package_attests": _rule_composition_exact,
    "a_changed_package_manifest_digest_or_behavior_contract_digest_makes_the_implementation_ir_and_its_target_artifacts_stale": _rule_composition_current,
    "a_behavior_contract_of_a_consumed_package_stands_in_the_adapter_composition_only_and_never_in_provenance_behavior_contracts": _rule_composed_behavior_apart,
    "authentication_contract_refs_equal_the_manifest_security_authentication_contract_refs_and_are_present_exactly_when_the_manifest_declares_them": _rule_authentication_refs,
    "runtime_identity_ref_equals_the_manifest_identity_dimensions_runtime_identity_ref_and_is_present_exactly_when_the_manifest_declares_it": _rule_runtime_identity,
}


def _rule_checks(authority: ImplementationAuthority) -> dict[str, RuleCheck]:
    if authority.emits_v4:
        return V4_RULE_CHECKS
    if authority.emits_v3:
        return V3_RULE_CHECKS
    if authority.emits_v2:
        return (
            V2_CONSUMER_OWNED_RULE_CHECKS
            if authority.admits_consumer_owned_root
            else V2_RULE_CHECKS
        )
    return RULE_CHECKS


def implementation_ir_violations(
    ir: Any,
    *,
    manifest: Mapping[str, Any],
    resolved: bool,
    authority: ImplementationAuthority,
    repo_root: Path,
    stages: frozenset[str] = BUILD_STAGES,
) -> list[dict]:
    """``implementation-contract-validator/v1``: the canonical shape, then every declared rule.

    A rule the canonical contract declares but this validator does not implement is itself a
    violation, so a contract amendment can never pass unchecked. A shape failure stops evaluation:
    cross-field rules presuppose the shape.
    """
    shape = schema_violations(ir, authority.schema)
    if shape:
        return [{"rule": "shape", "detail": shape[0]}]
    context = _RuleContext(ir, manifest, resolved, authority, repo_root, stages)
    violations = []
    checks = _rule_checks(authority)
    for rule in authority.rules:
        check = checks.get(rule)
        if check is None:
            violations.append(
                {"rule": rule, "detail": "rule is not implemented by this validator"}
            )
            continue
        violations.extend({"rule": rule, "detail": detail} for detail in check(context))
    return violations

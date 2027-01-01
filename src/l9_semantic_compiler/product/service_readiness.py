"""What the admitted rules ask of a ``service``, and what one product shows for each (docs/adr/0044).

``birth-closure --birth-ready`` prints this for a service. Each entry names every admitted rule that states it, so
a rule written in several files is one check. A verdict is one of three:

- ``fulfilled``: the inputs or an artifact of this build show it, and ``evidence`` says which;
- ``missing``: ``field`` names the declaration or the artifact that is absent or says otherwise;
- ``not_decidable``: no input this compiler reads settles it. ``question`` states what is open and ``owner`` who
  answers it. It never counts as fulfilled.

No admitted rule says when a service is ready, or that these requirements are all of them. So the document has no
state that says ready, whatever the verdicts are.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from ..passes.birth_ready import (
    BLOCKED_PACKAGE_BIRTH_OBLIGATIONS,
    is_externally_owned,
    verify_package_birth_ready,
)
from ..passes.declared_shapes import says_nothing
from ..passes.node_deploy import ASGI_SERVER_MODULE
from ..passes.python_dependency import SURFACE_MAP

SERVICE_REQUIREMENTS_SCHEMA = "l9.semantic-compiler.service-requirements/v1"
FULFILLED, MISSING, NOT_DECIDABLE = "fulfilled", "missing", "not_decidable"
PRODUCT, REVIEWER = "the product", "a reviewer"
FOUNDATION, CONFORMANCE = "Quantum-L9/.github", "Quantum-L9/l9-conformance"
HTTP_SERVICE_BINDING = "l9.binding/python-http-service@1"
GATE_REGISTRATION_FILE = ".l9/gate-registration.json"
NOT_DEFINED = "birth_ready_not_defined_for_product_kind"
# The question that would have to be answered first: what a repository of this kind is born with.
OPEN_REQUEST = "R24"
OPEN_REQUESTS_FILE = (
    "docs/campaigns/SCE-FULL-PRODUCT-REALIZATION-01/FOUNDATION-REQUESTS.md"
)
NO_READINESS_RULE = (
    "no admitted rule says when a service is ready, or that the requirements listed here are all of them; "
    f"what a repository of each kind is born with is open request {OPEN_REQUEST} to {FOUNDATION} "
    f"({OPEN_REQUESTS_FILE})"
)

_KIND = "product_kinds.yaml#kinds.service"
_ARCHETYPE = "service_archetypes.yaml#l9.service-archetype/standalone-service@1"
_KIND_RULE = "architecture_rules.yaml#l9.arch-rule/product-kind-service@1"
_EFFECT_RULE = "architecture_rules.yaml#l9.arch-rule/consequential-capability@1"
_TOPOLOGY = "product_topology.schema.yaml#semantic_rules"
_CONTRACT = "contracts.yaml#l9.contract/product-kind@1.guarantees"
_VOCABULARY = "vocabulary.yaml#direct_service_invocation.rules"
_BINDING = f"binding_catalog.yaml#{HTTP_SERVICE_BINDING}"
_GATE = "product_manifest.schema.yaml#resolved_manifest_gate"
GATE_PREDICATES = (
    "source_product_topology_valid",
    "product_kind_resolved",
    "product_archetype_resolved",
    "product_kind_exception_absent_or_exactly_bound_and_admitted",
    "governance_profile_separate_from_identity",
    "identity_resolution_contract_resolved",
    "identity_topology_resolved",
    "hard_requirements_resolved",
    "capability_closure_resolved",
    "architecture_obligations_resolved",
    "required_ports_resolved",
    "required_adapters_resolved",
    "product_relationships_resolved",
    "provider_bindings_admissible",
    "admission_requirements_resolved",
    "conformance_requirements_resolved",
    "authority_boundaries_valid",
    "unresolved_hard_semantic_gaps_empty",
)
_KIND_EXCEPTION = "product_kind_exception_absent_or_exactly_bound_and_admitted"
EFFECT_OBLIGATIONS = (
    "explicit_authority_boundary",
    "receipt_support",
    "failure_semantics",
    "reconciliation_or_unknown_handling",
)


@dataclass
class ServiceEvidence:
    """What one run has made so far. A stage that did not run leaves its value ``None``."""

    topology: Mapping[str, Any]
    target_binding: str | None = None
    gate_exposure: Sequence[str] = ()
    product_manifest: Mapping[str, Any] | None = None
    package_manifest: Mapping[str, Any] | None = None
    closure: Mapping[str, Any] | None = None
    birth_files: Mapping[str, bytes] | None = None
    birth_unknowns: Sequence[Mapping[str, Any]] = ()
    # The declared runtime dependencies when none of them is a server this compiler knows.
    no_known_server_in: Sequence[str] = ()
    # Rules of the kind the authority lock states: one this table does not name is listed as undecided.
    admitted_rules: Iterable[str] = field(default_factory=tuple)


def _mapping(value: Any) -> Mapping[str, Any]:
    return value if isinstance(value, Mapping) else {}


def _strings(value: Any) -> list[str]:
    """The entries of a list that name something. ``Unknown`` is how an author says that nothing is known."""
    items = value if isinstance(value, (list, tuple)) else ()
    return [
        i
        for i in items
        if isinstance(i, str) and i.strip() and i.strip().lower() != "unknown"
    ]


def _at(document: Any, path: str) -> Any:
    for step in path.split("."):
        document = _mapping(document).get(step)
    return document


def _unreadable(seen: ServiceEvidence, *paths: str) -> dict[str, str] | None:
    """Missing, with the first section of *paths* that says something nobody can read; None when all can be."""
    for path in paths:
        steps = path.split(".")
        for depth in range(1, len(steps) + 1):
            name = ".".join(steps[:depth])
            value = _at(seen.topology, name)
            if not says_nothing(value) and not isinstance(value, Mapping):
                return _no(
                    name, "is not a mapping, so it does not show what it leaves out"
                )
    return None


def _yes(evidence: str) -> dict[str, str]:
    return {"verdict": FULFILLED, "evidence": evidence}


def _no(name: str, detail: str) -> dict[str, str]:
    return {"verdict": MISSING, "field": name, "detail": detail, "owner": PRODUCT}


def _open(question: str, owner: str) -> dict[str, str]:
    return {"verdict": NOT_DECIDABLE, "question": question, "owner": owner}


def _equals(seen: ServiceEvidence, path: str, wanted: Any) -> dict[str, str]:
    value = _at(seen.topology, path)
    if type(value) is type(wanted) and value == wanted:
        return _yes(f"{path}: {str(value).lower() if value is False else value}")
    return _no(
        path, f"is {value!r}, and the admitted rule asks for {wanted!r} of a service"
    )


def _identities(seen: ServiceEvidence) -> dict[Any, str | None]:
    """The identity each declared dimension names; None for one that names none anybody can read."""
    found: dict[Any, str | None] = {}
    for name, entry in _mapping(_at(seen.topology, "identity.dimensions")).items():
        named = _strings([_mapping(entry).get("identity_ref")])
        found[name] = named[0].strip() if named else None
    return found


def _dimension(seen: ServiceEvidence, name: str) -> dict[str, str]:
    """The declared identity of one dimension. But for the product's own, one that another has is none."""
    path = f"identity.dimensions.{name}.identity_ref"
    identities = _identities(seen)
    ref = identities.get(name)
    if ref is None:
        return _no(path, f"the product declares no {name} identity")
    if name == "product":
        return _yes(f"{path}: {ref}")
    shared = sorted(
        str(n) for n, other in identities.items() if n != name and other == ref
    )
    if shared:
        return _no(
            path,
            f"{ref} is the {', '.join(shared)} identity too, and no one of its own",
        )
    if identities.get("product") is None:
        return _open(
            f"whether {ref} is the product's own identity; identity.dimensions.product names none",
            PRODUCT,
        )
    return _yes(f"{path}: {ref}")


def _not_collapsed(seen: ServiceEvidence) -> dict[str, str]:
    path = "identity.dimensions"
    unreadable = _unreadable(seen, path)
    if unreadable:
        return unreadable
    identities = _identities(seen)
    if not identities:
        return _no(path, "the product declares no identity dimension")
    named = [ref for ref in identities.values() if ref is not None]
    same = [
        str(n)
        for n, ref in identities.items()
        if ref is not None and named.count(ref) > 1
    ]
    if same:
        return _no(path, f"not each has an identity of its own: {', '.join(same)}")
    nameless = [str(n) for n, ref in identities.items() if ref is None]
    if nameless:
        return _open(
            f"whether {', '.join(nameless)} has an identity of its own; the declaration names none "
            "that can be read",
            PRODUCT,
        )
    return _yes(
        f"{path}: {', '.join(map(str, identities))}, each with an identity of its own"
    )


def _identity_contract(seen: ServiceEvidence) -> dict[str, str]:
    path, wanted = "identity.identity_contract_refs", "l9.contract/identity-topology@1"
    if wanted in _strings(_at(seen.topology, path)):
        return _yes(f"{path}: {wanted}")
    return _no(path, f"does not name {wanted}")


def _conditional_dimension(
    seen: ServiceEvidence, name: str, question: str
) -> dict[str, str]:
    declared = _dimension(seen, name)
    if declared["verdict"] == FULFILLED:
        return declared
    return _open(
        f"{question}, and {declared.get('detail') or declared['question']}", PRODUCT
    )


def _entry_modes(seen: ServiceEvidence) -> dict[str, str]:
    path = "consumption.public_entry_modes"
    modes = _strings(_at(seen.topology, path))
    if modes:
        return _yes(f"{path}: {', '.join(modes)}")
    return _no(path, "the product declares no entry mode of the endpoint it operates")


def _authentication(seen: ServiceEvidence) -> dict[str, str]:
    path = "security.authentication_contract_refs"
    declared = _at(seen.topology, path)
    refs = _strings(declared)
    named = {
        ref
        for group in _mapping(seen.topology.get("contracts")).values()
        for ref in _strings(group)
    }
    if not refs:
        return _no(path, "the product declares no authentication contract")
    if len(refs) != len(declared):
        return _no(path, "holds an entry that names no contract anybody can read")
    unknown = sorted(set(refs) - named)
    if unknown:
        return _no(path, f"not declared under contracts: {', '.join(unknown)}")
    return _yes(f"{path}: {', '.join(refs)}, each declared under contracts")


def _no_constellation(seen: ServiceEvidence) -> dict[str, str]:
    path = "identity.dimensions.constellation"
    unreadable = _unreadable(seen, "identity.dimensions")
    if unreadable:
        return unreadable
    if "constellation" in _mapping(_at(seen.topology, "identity.dimensions")):
        return _no(path, "is declared, and is forbidden for a service")
    return _yes(f"{path} is not declared")


def _no_gate(seen: ServiceEvidence) -> dict[str, str]:
    if seen.gate_exposure:
        return _no(
            ", ".join(seen.gate_exposure),
            "exposes the product through Gate, which a service never is",
        )
    if GATE_REGISTRATION_FILE in (seen.birth_files or {}):
        return _no(GATE_REGISTRATION_FILE, "the birth package registers it with Gate")
    unreadable = _unreadable(seen, "communication", "consumption")
    if unreadable:
        return unreadable
    for path in (
        "consumption.public_entry_modes",
        "communication.transport_contract_refs",
    ):
        value = _at(seen.topology, path)
        if not says_nothing(value) and not (
            isinstance(value, list) and len(_strings(value)) == len(value)
        ):
            return _no(
                path,
                "is not a list in which every entry names something, so it does not show that Gate is not in it",
            )
    return _yes("no Gate transport contract and no gate_action entry mode is declared")


def _classes(seen: ServiceEvidence) -> dict[str, str]:
    path = "conformance.required_classes"
    declared = _strings(_at(seen.topology, path))
    absent = [c for c in ("core", "runtime") if c not in declared]
    if absent:
        return _no(path, f"does not name {', '.join(absent)}")
    return _yes(f"{path}: {', '.join(declared)}")


def _capability(seen: ServiceEvidence) -> dict[str, str]:
    path = "capabilities.provides"
    entries = _at(seen.topology, path)
    refs = [
        e["capability_ref"]
        for e in (entries if isinstance(entries, list) else ())
        if isinstance(e, Mapping) and _strings([e.get("capability_ref")])
    ]
    if refs:
        return _yes(f"{path}: {', '.join(refs)}")
    return _no(path, "the product declares no capability it provides")


def _provider(seen: ServiceEvidence) -> dict[str, str]:
    path = "providers.provider_independence_required"
    declared = _equals(seen, path, True)
    if declared["verdict"] == MISSING:
        return declared
    return _open(
        "whether a provider decides any meaning this product owns; the topology only declares that it "
        "must not",
        PRODUCT,
    )


def _unrealized(seen: ServiceEvidence) -> dict[str, list[Mapping[str, Any]]] | None:
    """The package's open items by the realization they name, or None when no package was built."""
    if seen.package_manifest is None:
        return None
    entries = _mapping(seen.package_manifest.get("emission")).get(
        "unresolved_realizations"
    )
    items: dict[str, list[Mapping[str, Any]]] = {}
    for entry in entries if isinstance(entries, list) else ():
        item = _mapping(entry)
        name = item.get("realization") or item.get("predicate")
        items.setdefault(str(name), []).append(item)
    return items


_NO_PACKAGE = (
    "package-build",
    "no package was built or taken from a store, and it is what shows this; the other refusals say why",
)
_DISTRIBUTION = re.compile(r"\s*([A-Za-z0-9](?:[A-Za-z0-9._-]*[A-Za-z0-9])?)")
_CONTRACT_ITEMS = ("health", "readiness")
# Each has a requirement above; an item of any other name is listed as this compiler's own.
_JUDGED_ITEMS = (
    *_CONTRACT_ITEMS,
    SURFACE_MAP,
    "open_paths",
    "authentication_port",
    "asgi_server",
)


def _health(seen: ServiceEvidence) -> dict[str, str]:
    items = _unrealized(seen)
    if items is None:
        return _no(*_NO_PACKAGE)
    contracts = sorted(
        ref
        for name in _CONTRACT_ITEMS
        for item in items.get(name, ())
        for ref in _strings(item.get("contract_refs"))
    )
    if any(name in items for name in _CONTRACT_ITEMS):
        return _open(
            f"whether {', '.join(contracts)} asks for more than the mapped answers of /health and "
            "/ready; that is in the text of the contract",
            PRODUCT,
        )
    return _yes(
        "the generated package answers /health and /ready, and no contract asks for more"
    )


def _surfaces(seen: ServiceEvidence) -> dict[str, str]:
    items = _unrealized(seen)
    if items is None:
        return _no(*_NO_PACKAGE)
    left = items.get(SURFACE_MAP)
    if left:
        return {
            **_no(
                "interfaces.public_programmatic_surfaces",
                "; ".join(f"{i.get('surface')}: {i.get('reason')}" for i in left),
            ),
            "owner": ", ".join(sorted({str(i.get("owner") or PRODUCT) for i in left})),
        }
    return _yes("the package realizes every declared surface")


def _boundary(seen: ServiceEvidence) -> dict[str, str]:
    items = _unrealized(seen)
    if items is None:
        return _no(*_NO_PACKAGE)
    if "authentication_port" in items:
        ports = ", ".join(
            ref
            for item in items["authentication_port"]
            for ref in _strings(item.get("port_refs"))
        )
        return _open(
            f"whether the port {ports} conforms to the authentication contract; the package build only "
            "shows that every routed behavior asks it first",
            PRODUCT,
        )
    return _yes("the package build refuses a routed behavior without the boundary")


def _asgi_server(seen: ServiceEvidence) -> dict[str, str]:
    items = _unrealized(seen)
    if items is None:
        return _no(*_NO_PACKAGE)
    if "asgi_server" in items:
        return _no(
            "packaging.runtime_dependencies",
            "the repository spec declares no runtime dependency, so no ASGI server",
        )
    if seen.no_known_server_in:
        return _open(
            f"whether one of {', '.join(seen.no_known_server_in)} is an ASGI server; this compiler knows "
            f"only {ASGI_SERVER_MODULE}",
            PRODUCT,
        )
    return _yes(f"packaging.runtime_dependencies declares {ASGI_SERVER_MODULE}")


def no_known_server_in(repository: Any) -> list[str]:
    """The declared runtime dependencies when none installs, in every environment, the server this compiler knows."""
    declared = _at(repository, "packaging.runtime_dependencies")
    dependencies = [str(d) for d in declared] if isinstance(declared, list) else []
    for text in dependencies:
        name = _DISTRIBUTION.match(text)
        if (
            name
            # A marker leaves the dependency out somewhere.
            and ";" not in text
            and re.sub(r"[-_.]+", "-", name[1]).lower() == ASGI_SERVER_MODULE
        ):
            return []
    return dependencies


def _package_built(seen: ServiceEvidence) -> dict[str, str]:
    if seen.package_manifest is None:
        return _no(*_NO_PACKAGE)
    return _yes(
        "the package build refuses a product against each of these, and made one"
    )


def _cases(seen: ServiceEvidence) -> dict[str, str]:
    if seen.closure:
        return _yes("every declared conformance case is compiled into the closure")
    return _no(
        "conformance/closure.json",
        "no conformance closure was built; the refusals of its stages say why",
    )


def _predicate(seen: ServiceEvidence, name: str) -> dict[str, str]:
    if seen.product_manifest is None:
        return _no(
            "product-build",
            "no ProductManifest was built, and its gate is what shows this",
        )
    path = f"resolved_manifest_gate.{name}"
    if _at(seen.product_manifest, path) is True:
        return _yes(f"{path}: true")
    gate = _mapping(seen.product_manifest.get("resolved_manifest_gate"))
    if (
        name == _KIND_EXCEPTION
        and name not in gate
        and "kind_exception_ref" not in _mapping(seen.topology.get("product"))
    ):
        # The gate has this predicate only for a product that declares an exception.
        return _yes("the product declares no exception to its kind")
    gaps = (
        _strings(seen.product_manifest.get("unresolved"))
        if name == "unresolved_hard_semantic_gaps_empty"
        else []
    )
    return _no(path, "; ".join(gaps) or "the gate of the ProductManifest is not true")


@dataclass(frozen=True)
class Requirement:
    name: str
    rules: tuple[str, ...]
    judge: Any


def _of_kind(*names: str) -> tuple[str, ...]:
    return tuple(f"{_KIND}.{name}" for name in names)


def _asks(question: str, owner: str) -> Any:
    return lambda seen: _open(question, owner)


# One entry per question. Every rule that states it is named, so none of the pinned release is unaccounted for.
REQUIREMENTS: tuple[Requirement, ...] = (
    Requirement(
        "direct_service_invocation",
        (
            *_of_kind("consumption_model"),
            f"{_KIND_RULE}.direct_service_invocation",
            f"{_CONTRACT}.service_means_direct_service_invocation_plus_independent_runtime_outside_the_constellation",
            f"{_VOCABULARY}.product_kind_service_declares_this_value_and_never_remote_invocation",
        ),
        lambda s: _equals(s, "consumption.model", "direct_service_invocation"),
    ),
    Requirement(
        "independent_runtime",
        (*_of_kind("deployment_model"), f"{_KIND_RULE}.independent_runtime"),
        lambda s: _equals(s, "deployment.model", "independent_runtime"),
    ),
    Requirement(
        "product_identity",
        _of_kind("identity_dimensions.product_identity"),
        lambda s: _dimension(s, "product"),
    ),
    Requirement(
        "release_identity",
        (
            *_of_kind("identity_dimensions.release_identity"),
            f"{_ARCHETYPE}.properties.independent_release_identity",
        ),
        lambda s: _dimension(s, "release"),
    ),
    Requirement(
        "independent_runtime_identity",
        (
            *_of_kind(
                "identity_dimensions.runtime_identity",
                "requires.independent_runtime_identity",
            ),
            f"{_KIND_RULE}.independent_runtime_identity",
            f"{_ARCHETYPE}.properties.independent_runtime_identity",
        ),
        lambda s: _dimension(s, "runtime"),
    ),
    Requirement(
        "identity_dimensions_are_not_collapsed",
        (f"{_TOPOLOGY}.identity_dimensions_must_not_be_collapsed",),
        _not_collapsed,
    ),
    Requirement(
        "identity_contract", _of_kind("identity_contract_ref"), _identity_contract
    ),
    Requirement(
        "declared_operated_endpoint",
        (
            *_of_kind("requires.declared_operated_endpoint"),
            f"{_TOPOLOGY}.a_product_of_kind_service_declares_at_least_one_consumption_public_entry_mode",
        ),
        _entry_modes,
    ),
    Requirement(
        "declared_authentication_contract",
        (
            *_of_kind("requires.declared_authentication_contract"),
            f"{_KIND_RULE}.declared_authentication_contract",
            f"{_TOPOLOGY}.a_product_of_kind_service_declares_at_least_one_security_authentication_contract_ref_and_each_names_a_contract_the_topology_declares_under_contracts",
        ),
        _authentication,
    ),
    Requirement(
        "explicit_constellation_non_participation",
        (
            *_of_kind("requires.explicit_constellation_non_participation"),
            f"{_TOPOLOGY}.a_product_of_kind_service_declares_communication_constellation_boundary_required_as_false_and_an_absent_value_is_invalid_never_read_as_false",
        ),
        lambda s: _equals(s, "communication.constellation_boundary_required", False),
    ),
    Requirement(
        "no_independent_constellation_identity",
        (
            *_of_kind(
                "requires.no_independent_constellation_identity",
                "forbidden.independent_constellation_identity_as_service",
            ),
            f"{_KIND_RULE}.no_independent_constellation_identity",
        ),
        _no_constellation,
    ),
    Requirement(
        "no_implicit_gate_registration",
        (
            *_of_kind("forbidden.implicit_gate_registration"),
            f"{_ARCHETYPE}.forbidden.implicit_gate_registration",
        ),
        _no_gate,
    ),
    Requirement(
        "conformance_classes",
        (
            f"{_ARCHETYPE}.requires.conformance_classes.core",
            f"{_ARCHETYPE}.requires.conformance_classes.runtime",
        ),
        _classes,
    ),
    Requirement(
        "bounded_capability",
        (f"{_ARCHETYPE}.properties.bounded_capability",),
        _capability,
    ),
    Requirement(
        "independent_health_and_readiness",
        (
            *_of_kind("requires.independent_health_and_readiness"),
            f"{_KIND_RULE}.independent_health_and_readiness",
            f"{_ARCHETYPE}.properties.independent_health_and_readiness",
            f"{_BINDING}.a_declared_health_or_readiness_contract_that_asks_for_more_than_the_mapped_answer_is_an_unresolved_realization",
        ),
        _health,
    ),
    Requirement(
        "actor_identity_when_consequential_authorship_exists",
        _of_kind("requires.actor_identity_when_consequential_authorship_exists"),
        lambda s: _conditional_dimension(
            s,
            "actor",
            "whether the product has consequential authorship; no field states it",
        ),
    ),
    Requirement(
        "surface_identity_when_multiple_execution_surfaces_exist",
        _of_kind("requires.surface_identity_when_multiple_execution_surfaces_exist"),
        lambda s: _conditional_dimension(
            s,
            "surface",
            "whether the product has several execution surfaces; no field states it",
        ),
    ),
    Requirement(
        "provider_does_not_become_semantic_owner",
        (f"{_ARCHETYPE}.forbidden.provider_becomes_semantic_owner",),
        _provider,
    ),
    Requirement(
        "provider_identity_is_not_the_product_identity",
        _of_kind("forbidden.provider_identity_as_product_identity"),
        _asks(
            "whether a declared identity is a provider's; no field says which identities are",
            PRODUCT,
        ),
    ),
    Requirement(
        "every_invoked_l9_product_is_a_declared_relationship",
        (
            *_of_kind("requires.every_invoked_l9_product_is_a_declared_relationship"),
            f"{_TOPOLOGY}.a_product_of_kind_service_names_every_l9_product_it_invokes_in_relationships_products_with_relation_invoke_and_its_contract",
        ),
        _asks(
            "whether the product's own source invokes an L9 product that relationships.products does "
            "not name",
            REVIEWER,
        ),
    ),
    Requirement(
        "no_direct_invocation_of_a_node_capability",
        _of_kind("forbidden.direct_invocation_of_a_node_capability"),
        _asks(
            "whether the product invokes a capability of a node without Gate", REVIEWER
        ),
    ),
    Requirement(
        "no_gate_admitted_capability_at_a_direct_endpoint",
        _of_kind("forbidden.gate_admitted_capability_offered_at_a_direct_endpoint"),
        _asks(
            "whether an operation of this endpoint is a capability admitted through Gate",
            REVIEWER,
        ),
    ),
    Requirement(
        "authentication_contract_names_every_public_path",
        (
            f"{_TOPOLOGY}.the_authentication_contract_of_a_product_of_kind_service_names_every_deliberately_public_path",
        ),
        _asks(
            "whether the authentication contract names every path that is public on purpose; that is in "
            "the text of the contract",
            PRODUCT,
        ),
    ),
    *(
        Requirement(name, (f"{_GATE}.{name}",), lambda s, n=name: _predicate(s, n))
        for name in GATE_PREDICATES
    ),
    Requirement(
        "conformance_cases_are_resolved",
        (
            "conformance_model.yaml#global_rules.unresolved_semantics_do_not_compile_to_false_conformance",
        ),
        _cases,
    ),
    Requirement(
        "product_release_requirements",
        (
            "contracts.yaml#l9.contract/product-release@1.requires.applicable_product_kind_requirements_are_resolved",
        ),
        _asks("whether the release resolves them; it is judged at release", PRODUCT),
    ),
    Requirement(
        "product_release_admission",
        _of_kind("admission_model.rule"),
        _asks(
            "whether the release is admitted; building or deploying it does not admit it",
            FOUNDATION,
        ),
    ),
)
# Of the 28 rules of the binding: these eight refuse a product, the six below leave something open that the product
# or another repository closes, and the other fourteen bind what the compiler generates and ask nothing of a product.
_BINDING_REFUSALS = (
    "consumes_only_l9_implementation_ir_v4_lowered_from_a_manifest_satisfying_the_resolved_manifest_gate",
    "applies_only_to_a_resolved_manifest_of_product_kind_service_and_every_other_kind_is_refused",
    "a_surface_id_that_is_not_one_rfc_3986_path_segment_of_unreserved_characters_or_equals_health_or_ready_is_refused_and_never_renamed",
    "an_implementation_ir_without_authentication_contract_refs_or_runtime_identity_ref_is_refused",
    "a_behavior_with_an_input_from_context_is_refused_because_this_binding_has_no_verified_context",
    "every_other_outbound_port_and_adapter_implementation_is_bound_by_manifest_implementation_ref_and_verified_not_regenerated",
    "unresolved_contract_port_adapter_or_implementation_ref_fails_closed",
    "is_selected_only_when_named_explicitly_and_is_never_the_implied_choice_of_a_product_that_names_no_target_binding",
)
_BINDING_REQUIREMENTS: tuple[Requirement, ...] = (
    Requirement(
        "the_binding_refuses_nothing",
        tuple(f"{_BINDING}.{rule}" for rule in _BINDING_REFUSALS),
        _package_built,
    ),
    Requirement(
        "every_public_surface_is_realized",
        (
            f"{_BINDING}.a_public_programmatic_surface_without_generable_behavior_is_an_unresolved_realization_and_is_never_routed",
            f"{_BINDING}.every_outbound_port_that_generated_behavior_calls_is_bound_or_generated_and_otherwise_the_surface_is_unresolved",
        ),
        _surfaces,
    ),
    Requirement(
        "every_surface_meets_the_authentication_boundary",
        (
            f"{_BINDING}.a_surface_whose_behavior_does_not_meet_the_authentication_boundary_is_refused",
        ),
        _boundary,
    ),
    Requirement(
        "asgi_server_is_declared",
        (
            f"{_BINDING}.the_asgi_server_is_a_runtime_dependency_the_product_declares_and_is_never_added_by_this_binding",
        ),
        _asgi_server,
    ),
    Requirement(
        "final_conformance",
        (
            f"{_BINDING}.final_conformance_is_required_before_generated_artifacts_count_as_realized",
        ),
        _asks("whether the closure passes when it is executed", CONFORMANCE),
    ),
)


def _has_consequential_effect(seen: ServiceEvidence) -> bool | None:
    """Whether the topology declares one; None when its effects say something nobody can read."""
    if _unreadable(seen, "effects"):
        return None
    operations = _at(seen.topology, "effects.consequential_operations")
    if says_nothing(operations):
        return False
    return True if isinstance(operations, list) else None


def _effect_obligation(seen: ServiceEvidence) -> dict[str, str]:
    if _has_consequential_effect(seen) is None:
        return _open(
            "whether the product has a consequential effect; its effects cannot be read",
            PRODUCT,
        )
    return _open(
        "how a product states it; no admitted rule names the field", FOUNDATION
    )


_EFFECT_REQUIREMENTS: tuple[Requirement, ...] = tuple(
    Requirement(
        name,
        (f"{_EFFECT_RULE}.{name}",),
        _effect_obligation,
    )
    for name in EFFECT_OBLIGATIONS
)


def all_requirements() -> tuple[Requirement, ...]:
    return (*REQUIREMENTS, *_BINDING_REQUIREMENTS, *_EFFECT_REQUIREMENTS)


def _not_applicable(seen: ServiceEvidence) -> list[dict[str, Any]]:
    """What was considered and asks nothing of this product, and why."""
    groups = (
        (
            _BINDING_REQUIREMENTS,
            seen.target_binding in (None, HTTP_SERVICE_BINDING),
            f"they are rules of {HTTP_SERVICE_BINDING}, and the target binding is {seen.target_binding}",
        ),
        (
            _EFFECT_REQUIREMENTS,
            _has_consequential_effect(seen) is not False,
            "the product declares no consequential operation (effects.consequential_operations)",
        ),
    )
    return [
        {"requirements": [r.name for r in group], "reason": reason}
        for group, applies, reason in groups
        if not applies
    ]


def _applicable(seen: ServiceEvidence) -> list[Requirement]:
    return [
        *REQUIREMENTS,
        *(
            _BINDING_REQUIREMENTS
            if seen.target_binding in (None, HTTP_SERVICE_BINDING)
            else ()
        ),
        *(_EFFECT_REQUIREMENTS if _has_consequential_effect(seen) is not False else ()),
    ]


def admitted_kind_rules(product_kinds: Any) -> list[str]:
    """Each requirement and prohibition the admitted catalog states for a service, as this table names them."""
    kind = _at(product_kinds, "kinds.service")
    return [
        f"{_KIND}.{group}.{name}"
        for group in (
            "requires",
            "forbidden",
            "identity_dimensions",
            "required_patterns",
        )
        for name in _strings(_mapping(kind).get(group))
    ]


def _birth_requirements(seen: ServiceEvidence) -> list[dict[str, str]]:
    """What this repository's own decisions ask of a birth package. No admitted rule states it."""
    conformance = _mapping(seen.topology.get("conformance"))
    classes = _strings(conformance.get("required_classes"))
    verdict = verify_package_birth_ready(
        package_manifest=seen.package_manifest or {},
        birth_files=seen.birth_files or {},
        birth_unknowns=seen.birth_unknowns,
        # It reads nothing else of the topology, and the classes only as a list.
        topology={"conformance": {**conformance, "required_classes": classes}},
        product_manifest=seen.product_manifest or {},
    )
    items = _unrealized(seen) or {}
    stated = {f"resolved_manifest_gate:{name}" for name in GATE_PREDICATES}
    return [
        *(
            {
                "requirement": str(m["obligation"]),
                "verdict": MISSING,
                "field": str(m["field"]),
                "detail": str(m.get("detail") or m.get("reason") or "")
                + (f" (blocks {m['blocks']})" if m.get("blocks") else ""),
                # No declaration of a product settles it: the admitted records name no role for a service.
                "owner": FOUNDATION if m["field"] == "repository.role" else PRODUCT,
            }
            for m in verdict["missing"]
            # The admitted gate has its own entries above.
            if m["field"] not in stated
        ),
        *(
            {
                "requirement": "package.birth.unknown",
                "verdict": MISSING,
                "field": str(u.get("field")),
                "detail": str(u.get("reason") or ""),
                "owner": "Quantum-L9/l9-deploy",
            }
            for u in seen.birth_unknowns
            if is_externally_owned(str(u.get("field") or ""))
        ),
        *(
            {
                "requirement": "package.unresolved_realization",
                "verdict": MISSING,
                "field": name,
                "detail": str(item.get("reason") or "not realized by the package"),
                "owner": str(item.get("owner") or PRODUCT),
            }
            for name, listed in items.items()
            for item in listed
            if name not in _JUDGED_ITEMS
        ),
        *(
            {
                "requirement": o["obligation"],
                "verdict": NOT_DECIDABLE,
                "question": o["detail"],
                "owner": o["owner"],
            }
            for o in BLOCKED_PACKAGE_BIRTH_OBLIGATIONS
        ),
    ]


def judge_service(seen: ServiceEvidence) -> dict[str, Any]:
    """Every applicable requirement with its verdict. The document never says that the service is ready."""
    judged = [
        {"requirement": r.name, "rules": list(r.rules), **r.judge(seen)}
        for r in _applicable(seen)
    ]
    named = {rule for r in all_requirements() for rule in r.rules}
    judged.extend(
        {
            "requirement": rule.rsplit(".", 1)[-1],
            "rules": [rule],
            **_open(
                "whether the product fulfils it; this compiler has no check for the rule",
                REVIEWER,
            ),
        }
        for rule in seen.admitted_rules
        if rule not in named
    )
    birth = _birth_requirements(seen)
    return {
        "schema": SERVICE_REQUIREMENTS_SCHEMA,
        "ready": False,
        "status": "refused",
        "reason": NO_READINESS_RULE,
        "open_request": OPEN_REQUEST,
        "counts": {
            verdict: sum(e["verdict"] == verdict for e in judged)
            for verdict in (FULFILLED, MISSING, NOT_DECIDABLE)
        },
        "requirements": judged,
        "not_applicable": _not_applicable(seen),
        "birth_requirements_of_this_compiler": birth,
        "grants_authority": False,
    }


def service_refusals(judged: Mapping[str, Any]) -> list[dict[str, str]]:
    """One refusal per requirement that is missing or undecided, and last the one that always stands."""
    refusals = []
    for group, prefix in (
        ("requirements", "service_requirement"),
        ("birth_requirements_of_this_compiler", "service_birth_requirement"),
    ):
        for entry in judged[group]:
            if entry["verdict"] == MISSING:
                text = f"{entry['requirement']}: {entry['detail']}"
                name = entry["field"]
            elif entry["verdict"] == NOT_DECIDABLE:
                text = f"not decidable here: {entry['question']} (answered by: {entry['owner']})"
                name = entry["requirement"]
            else:
                continue
            refusals.append(
                {
                    "stage": "birth_ready",
                    "code": f"{prefix}_{entry['verdict']}",
                    "field": name,
                    "detail": text,
                }
            )
    refusals.append(
        {
            "stage": "birth_ready",
            "code": NOT_DEFINED,
            "field": "--birth-ready",
            "detail": NO_READINESS_RULE,
        }
    )
    return refusals

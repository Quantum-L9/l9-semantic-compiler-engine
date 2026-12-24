"""The shape of every declaration the compiler's stages read, judged before it is read.

The readers ask a declaration ``is it a mapping?`` and take ``no`` for ``it is not declared``. A malformed
value was therefore dropped: ``adapters.outbound: true`` gave architecture documents without adapters and no
unknown. Here a value that says something in another shape is refused and named. A value that says nothing
(null, an empty text, list or mapping, whatever the field holds otherwise) stays what it was: not declared.

Only the shape is judged, and never more strictly than the pinned l9.schema/product-topology@1 where that says
one. Where it says none, a row stands here only for a field that a reader of the compiler needs in that shape;
tests/test_declared_shapes.py names each reader. What a declaration of the right shape leaves open is the
reader's own unknown.

``compile_product`` asks this as soon as its three inputs are read. Under the topology-inputs gate the check of
``topology_inputs`` is asked before it. Where both refuse a field they say the same of it; that check alone
also refuses an empty value of the wrong shape, which counts as not declared here. A field whose reader has
its own refusal for another shape (``build.target_binding_refs``, ``ownership``, ``deployment``,
``node_runtime``, ``packaging``) is not in the table.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator, Mapping
from typing import Any

from ..engine.errors import InvalidSpec

TOPOLOGY, REPOSITORY, WORKFLOW = "product-topology", "repository-spec", "workflow-spec"

_SHAPES: dict[str, Callable[[Any], bool]] = {
    "mapping": lambda value: isinstance(value, Mapping),
    "list": lambda value: isinstance(value, list),
    "text": lambda value: isinstance(value, str),
    "flag": lambda value: isinstance(value, bool),
    "text or mapping": lambda value: isinstance(value, (str, Mapping)),
}

# path -> shape. ``[]`` after a name is every entry of that list and ``*`` every member of a mapping. The
# top-level sections of a topology are mappings in l9.schema/product-topology@1.
_PORT = {"port_ref": "text", "implementation_ref": "text"}
_ADAPTER = {
    "adapter_ref": "text",
    "realizes_port": "text",
    "port_ref": "text",
    "implementation_ref": "text",
}


def _entries(path: str, fields: Mapping[str, str]) -> dict[str, str]:
    return {
        path: "list",
        f"{path}[]": "mapping",
        **{f"{path}[].{name}": shape for name, shape in fields.items()},
    }


def _texts(*paths: str) -> dict[str, str]:
    return {
        key: shape
        for path in paths
        for key, shape in ((path, "list"), (f"{path}[]", "text"))
    }


def _each(shape: str, *paths: str) -> dict[str, str]:
    return dict.fromkeys(paths, shape)


DECLARED_SHAPES: dict[str, dict[str, str]] = {
    TOPOLOGY: {
        **_each(
            "mapping",
            *("product", "identity", "purpose", "boundary", "requirements"),
            *("capabilities", "consumption", "deployment", "architecture"),
            *("contracts", "interfaces", "ports", "adapters", "relationships"),
            *("bindings", "providers", "technology", "state", "runtime"),
            *("communication", "effects", "admission", "lifecycle", "conformance"),
            *("distribution", "build", "provenance", "unknowns"),
            *("identity.dimensions", "identity.dimensions.*", "identity.resolution"),
            "unknowns.non_material[].decided_profile_identities",
        ),
        **_each(
            "text",
            *("product.id", "product.kind", "product.archetype_ref", "product.status"),
            *("identity.semantic_owner", "identity.dimensions.*.identity_ref"),
            *("purpose.statement", "purpose.primary_responsibility"),
        ),
        "conformance.final_conformance_required": "flag",
        **_texts(
            *("purpose.non_goals", "boundary.does_not_own"),
            *("identity.identity_contract_refs", "purpose.capability_refs"),
            *("capabilities.forbidden", "interfaces.forbidden_actions"),
            *("consumption.forbidden_consumption_modes", "contracts.public"),
            "architecture.required_pattern_refs",
            *("adapters.forbidden", "effects.consequential_operations"),
            *("effects.effect_classes", "lifecycle.applicable_state_refs"),
            *("conformance.required_classes", "conformance.profile_refs"),
            *("distribution.artifact_forms", "consumption.public_entry_modes"),
            "communication.transport_contract_refs",
            "runtime.degradation_contract_refs",
        ),
        **_each("list", "requirements.hard_constraints", "unknowns.material"),
        **_each(
            "text or mapping", "requirements.hard_constraints[]", "unknowns.material[]"
        ),
        # What an entry of these is, their readers judge.
        **_each(
            "list",
            *("providers.allowed", "providers.prohibited"),
            *("conformance.fixture_case_refs", "unknowns.non_material"),
        ),
        **_entries("identity.bindings", _each("text", "dimension", "source", "rule")),
        **_entries("capabilities.provides", _each("text", "capability_ref")),
        **_entries(
            "interfaces.actions",
            _each("text", "id", "contract_ref", "result_contract_ref", "effect_class"),
        ),
        **_entries("ports.inbound", _PORT),
        **_entries("ports.outbound", _PORT),
        **_entries("ports.extension", _PORT),
        **_entries("adapters.inbound", _ADAPTER),
        **_entries("adapters.outbound", _ADAPTER),
        **_entries("adapters.provider", _ADAPTER),
        **_entries("adapters.integration", _ADAPTER),
    },
    REPOSITORY: {
        **_each(
            "mapping",
            *("repository", "product_binding", "mission", "commands"),
            *("commands.repository_execution", "commands.repository_execution.phases"),
        ),
        **_each(
            "text",
            *("repository.name", "repository.status"),
            *("mission.summary", "mission.repository_responsibility"),
            *("commands.validate", "commands.repository_execution.facade"),
            "commands.repository_execution.facade_source",
            "commands.repository_execution.implementation",
            "commands.repository_execution.phases.*",
            "packaging.distribution_name",
        ),
        **_texts(
            *("product_binding.rules", "authority_order"),
            "repository_structure.documentation_roots",
        ),
    },
    WORKFLOW: {"validation": "mapping", "validation.witnesses": "list"},
}


def says_nothing(value: Any) -> bool:
    """Null, an empty text, list or mapping: what an author writes for a declaration left open."""
    return value is None or (
        isinstance(value, (str, list, tuple, Mapping)) and not value
    )


def _found(value: Any, names: list[str], at: str = "") -> Iterator[tuple[str, Any]]:
    """Every declared value at a path of the table, with the path that names its list entries."""
    if not names:
        yield at, value
        return
    name, *rest = names
    if name == "*":
        for key, child in value.items() if isinstance(value, Mapping) else ():
            yield from _found(child, rest, f"{at}.{key}")
        return
    entries = name.endswith("[]")
    key = name.removesuffix("[]")
    if not isinstance(value, Mapping) or key not in value:
        return
    child, where = value[key], f"{at}.{key}" if at else key
    if not entries:
        yield from _found(child, rest, where)
    elif isinstance(child, list):
        for index, entry in enumerate(child):
            yield from _found(entry, rest, f"{where}[{index}]")


def shape_problems(name: str, document: Any) -> list[str]:
    """``<document>: <path> is not a <shape>`` for every declaration of another shape than its reader's."""
    return [
        f"{name}: {where} is not a {shape}"
        for path, shape in DECLARED_SHAPES[name].items()
        for where, value in _found(document, path.split("."))
        if not says_nothing(value) and not _SHAPES[shape](value)
    ]


def require_declared_shapes(
    topology: Any, repository: Any, workflow: Any = None
) -> None:
    """Refuse declarations a reader would take for absent ones or fail on, naming every such field."""
    problems = [
        *shape_problems(TOPOLOGY, topology),
        *shape_problems(REPOSITORY, repository),
        *shape_problems(WORKFLOW, workflow),
    ]
    if problems:
        raise InvalidSpec(
            "a declaration does not have the shape its readers need",
            diagnostics={"problems": sorted(problems)},
        )


_ACTION_FIELDS = ("id", "contract_ref", "result_contract_ref", "effect_class")


def require_action_fields(topology: Mapping[str, Any]) -> None:
    """Refuse an interface action that leaves out a field the conformance closure copies.

    An empty list or mapping as ``id`` names no action, and the closure looks actions up by it.
    """
    actions = (topology.get("interfaces") or {}).get("actions") or []
    problems = [
        f"{TOPOLOGY}: interfaces.actions[{index}].{name} is not declared"
        for index, action in enumerate(actions)
        for name in _ACTION_FIELDS
        if isinstance(action, Mapping)
        and (
            name not in action
            or (name == "id" and isinstance(action[name], (list, Mapping)))
        )
    ]
    if problems:
        raise InvalidSpec(
            "an interface action does not declare what its conformance closure states",
            diagnostics={"problems": problems},
        )

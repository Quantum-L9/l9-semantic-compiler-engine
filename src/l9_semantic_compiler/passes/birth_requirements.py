"""Birth requirements of one compiled product (ADR-0007): conformance need, profile admission, class.

Pure functions over the declared ProductTopology and RepositorySpec. Nothing is inferred from a
repository name, a file layout or a catalog the compiler does not read:

* conformance is **required** exactly when the topology declares
  ``conformance.final_conformance_required: true`` -- the product's own statement that it is not
  realized without a final conformance proof, which needs a compiled closure to run against;
* the **profile admission candidates** are one entry per declared ``conformance.required_classes``
  class, scoped by the product's ``kind`` and ``archetype_ref`` (the scope l9-conformance catalog
  profiles declare). A candidate names a profile only where the product declares one: a
  ``conformance.profile_refs`` entry it is bound to, or the structured decision record
  ``unknowns.non_material[].decided_profile_identities.by_class``. Otherwise ``profile_ref`` is
  ``None`` -- an explicit gap, never a guessed identity (L9-UNKNOWN-001). A candidate is what
  ``.github`` must admit; it is never itself admission (L9-PROMOTION-001);
* the **birth class** is the RepositorySpec's ``repository.birth_class`` when declared, else
  ``org_seeded_self_governed`` for a ``node`` product (constellation nodes are seeded by the org and
  self-governed thereafter), else a typed Unknown: the compiler never defaults a class for any other
  kind.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any

from ..engine.errors import InvalidSpec

BIRTH_REQUIREMENTS_SCHEMA = "l9.semantic-compiler.birth-requirements/v1"
NODE_BIRTH_CLASS = "org_seeded_self_governed"
_CLASS_NAME = re.compile(r"^[a-z][a-z0-9_]*\Z")
_DECISION_SOURCE = (
    "product-topology: unknowns.non_material[{id}].decided_profile_identities.by_class"
)


def _mapping(value: Any) -> Mapping[str, Any]:
    return value if isinstance(value, Mapping) else {}


def _strings(value: Any, field: str) -> list[str]:
    if value is None:
        return []
    if not isinstance(value, list) or not all(isinstance(v, str) and v for v in value):
        raise InvalidSpec(
            f"{field} must be a list of non-empty strings", diagnostics={"field": field}
        )
    return list(value)


def conformance_requirement(topology: Mapping[str, Any]) -> dict[str, Any]:
    """Whether the product requires a compiled conformance closure, and the declared basis."""
    conformance = _mapping(topology.get("conformance"))
    final = conformance.get("final_conformance_required")
    if final is not None and not isinstance(final, bool):
        raise InvalidSpec(
            "conformance.final_conformance_required must be a boolean",
            diagnostics={"field": "conformance.final_conformance_required"},
        )
    return {
        "required": final is True,
        "basis": "product-topology: conformance.final_conformance_required"
        if final is True
        else None,
        "required_classes": _strings(
            conformance.get("required_classes"), "conformance.required_classes"
        ),
        "profile_refs": _strings(
            conformance.get("profile_refs"), "conformance.profile_refs"
        ),
    }


def _decided_profiles(topology: Mapping[str, Any]) -> dict[str, tuple[str, str]]:
    """class -> (profile ref, source) from structured decision records; ambiguity is refused."""
    decided: dict[str, tuple[str, str]] = {}
    unknowns = _mapping(topology.get("unknowns")).get("non_material") or []
    for entry in unknowns if isinstance(unknowns, list) else []:
        record = _mapping(_mapping(entry).get("decided_profile_identities"))
        by_class = record.get("by_class")
        if by_class is None:
            continue
        if not isinstance(by_class, Mapping) or not all(
            isinstance(k, str) and isinstance(v, str) and v for k, v in by_class.items()
        ):
            raise InvalidSpec(
                "decided_profile_identities.by_class must map class names to profile refs",
                diagnostics={"unknown_id": _mapping(entry).get("id")},
            )
        source = _DECISION_SOURCE.format(id=_mapping(entry).get("id"))
        for cls, ref in by_class.items():
            if cls in decided and decided[cls][0] != ref:
                raise InvalidSpec(
                    "two decision records name different profiles for one conformance class",
                    diagnostics={
                        "class": cls,
                        "profiles": sorted({decided[cls][0], ref}),
                    },
                )
            decided[cls] = (ref, source)
    return decided


def admission_candidates(topology: Mapping[str, Any]) -> list[dict[str, Any]]:
    """One candidate per required class; the profile is named only where the product declares it."""
    product = _mapping(topology.get("product"))
    requirement = conformance_requirement(topology)
    declared = set(requirement["profile_refs"])
    decided = _decided_profiles(topology)
    candidates = []
    for cls in requirement["required_classes"]:
        ref, source = decided.get(cls, (None, None))
        candidates.append(
            {
                "conformance_class": cls,
                "scope": {
                    "product_kind": product.get("kind"),
                    "archetype_ref": product.get("archetype_ref"),
                },
                "profile_ref": ref,
                "profile_source": source,
                "bound_in_profile_refs": ref is not None and ref in declared,
                "unknown": None
                if ref is not None
                else {
                    "kind": "fixture_profile_identity_undeclared",
                    "reason": f"the product declares no fixture profile for conformance class {cls}",
                },
            }
        )
    return candidates


def birth_class(
    topology: Mapping[str, Any], repository: Mapping[str, Any]
) -> dict[str, Any]:
    """The repository class the factory must birth this product with, and why."""
    declared = _mapping(repository.get("repository")).get("birth_class")
    kind = _mapping(topology.get("product")).get("kind")
    if declared is not None:
        if not isinstance(declared, str) or not _CLASS_NAME.match(declared):
            raise InvalidSpec(
                "repository.birth_class must be a repository class name",
                diagnostics={"field": "repository.birth_class", "value": declared},
            )
        return {"value": declared, "basis": "repository-spec: repository.birth_class"}
    if kind == "node":
        return {
            "value": NODE_BIRTH_CLASS,
            "basis": "product-topology: product.kind=node",
        }
    return {
        "value": None,
        "basis": None,
        "unknown": {
            "kind": "birth_class_undeclared",
            "field": "repository.birth_class",
            "reason": f"product kind {kind!r} has no birth class rule; declare repository.birth_class",
        },
    }

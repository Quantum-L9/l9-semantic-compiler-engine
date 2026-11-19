"""Target-binding selection from the pinned catalog (ADR-0010).

``node-build`` takes the target binding explicitly. That stays the only admitted form for a
product whose catalog offers a choice, because an implicit ``latest`` is a moving target. The one
case where the coordinate adds nothing is a pinned catalog that declares **exactly one** binding
applicable to the product's kind and lowering; there the choice is not a choice, and demanding the
string only invites a hand-typed guess.

This module resolves that single case and refuses every other: no applicable binding, several
applicable bindings (naming each candidate coordinate), or a catalog that is not bound. It reads
the already-verified Stage 14 authority, so the answer is a fact of the pinned revision.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from ..engine.errors import AmbiguousSemantics, UnresolvedReference
from ..product.compiler import ImplementationAuthority

TARGET_TECHNOLOGY = "python"
TARGET_TRANSPORT = "gate-sdk"


def applicable_bindings(
    authority: ImplementationAuthority, product_kind: Any
) -> list[dict[str, Any]]:
    """Catalog bindings that declare this product kind and the Python Gate lowering."""
    found = []
    for entry in authority.binding_catalog.get("bindings") or []:
        if not isinstance(entry, Mapping):
            continue
        target = entry.get("target")
        applies_to = entry.get("applies_to")
        if not isinstance(target, Mapping) or not isinstance(applies_to, Mapping):
            continue
        if (
            applies_to.get("product_kind") == product_kind
            and target.get("technology") == TARGET_TECHNOLOGY
            and target.get("transport_technology") == TARGET_TRANSPORT
        ):
            found.append(dict(entry))
    return found


def resolve_target_binding(
    authority: ImplementationAuthority, product_kind: Any
) -> str:
    """The single applicable binding coordinate, or a typed refusal naming every candidate."""
    return select_target_binding(authority, product_kind)["binding"]


def select_target_binding(
    authority: ImplementationAuthority, product_kind: Any
) -> dict[str, Any]:
    """The coordinate *and* the reason it was not typed by the caller.

    A resolved binding is only defensible if the build says why it did not need the caller to name
    it. The reason is returned as evidence (catalog revision and the single candidate), so the
    command's output distinguishes "the caller chose this" from "the pinned catalog left no
    choice" without either being silent.
    """
    candidates = applicable_bindings(authority, product_kind)
    refs = sorted(str(entry.get("id")) for entry in candidates if entry.get("id"))
    if not refs:
        raise UnresolvedReference(
            "the pinned binding catalog declares no target binding for this product kind",
            diagnostics={
                "field": "--target-binding",
                "product_kind": product_kind,
                "required_target": {
                    "technology": TARGET_TECHNOLOGY,
                    "transport_technology": TARGET_TRANSPORT,
                },
                "revision": authority.revision,
            },
        )
    if len(refs) > 1:
        raise AmbiguousSemantics(
            "several target bindings apply; name one explicitly",
            diagnostics={
                "field": "--target-binding",
                "product_kind": product_kind,
                "candidates": refs,
                "revision": authority.revision,
            },
        )
    return {
        "binding": refs[0],
        "selection": "unique_applicable_catalog_entry",
        "product_kind": product_kind,
        "catalog_revision": authority.revision,
        "candidates": refs,
    }


__all__ = [
    "applicable_bindings",
    "resolve_target_binding",
    "select_target_binding",
]

"""Target-binding selection from the pinned catalog (ADR-0010).

``node-build`` takes the target binding explicitly. That stays the only admitted form for a
product whose catalog offers a choice, because an implicit ``latest`` is a moving target. The one
case where the coordinate adds nothing is a pinned catalog that declares **exactly one** binding
applicable to the product's kind and lowering; there the choice is not a choice, and demanding the
string only invites a hand-typed guess.

This module resolves that single case and refuses every other: no applicable binding, several
applicable bindings (naming each candidate coordinate), or a catalog that is not bound. It reads
the already-verified Stage 14 authority, so the answer is a fact of the pinned revision.

Selection is product-kind aware (DEP-C, ADR-0007 amendment): a binding applies when it is a
``class: target`` entry whose ``applies_to.product_kind`` is the product's kind. Its target
technology and transport are the binding's own, never a constant, so a kind whose binding has no
Gate transport is selected by the same rule as ``node``. A kind with no applicable binding is a
typed refusal; there is no fallback to another kind's binding.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from ..engine.errors import AmbiguousSemantics, UnresolvedReference
from ..product.compiler import ImplementationAuthority
from .implementation import NAMED_ONLY_RULE

# A kind whose target binding was admitted after the oldest revisions this compiler replays. Under a
# lock bound at an earlier revision the catalog holds no binding for the kind; the refusal then names
# the admission, so the remedy is a lock at a later revision and not an open admission. For
# ``dependency``: requested in Quantum-L9/.github#305, admitted by v3.55.0 (ADR-046).
ADMITTED_SINCE = {
    "dependency": {
        "binding_ref": "l9.binding/python-dependency-package@1",
        "revision": "88f6f96c2c1d7b61d7be3ede05df603f2174110b",
        "release": "v3.55.0",
    }
}


def applicable_bindings(
    authority: ImplementationAuthority, product_kind: Any
) -> list[dict[str, Any]]:
    """Catalog target bindings that declare this product kind; their target is their own.

    A binding that states :data:`.implementation.NAMED_ONLY_RULE` is never a candidate of a selection.
    """
    found = []
    for entry in authority.binding_catalog.get("bindings") or []:
        if not isinstance(entry, Mapping) or entry.get("class") != "target":
            continue
        target = entry.get("target")
        applies_to = entry.get("applies_to")
        if not isinstance(target, Mapping) or not isinstance(applies_to, Mapping):
            continue
        if NAMED_ONLY_RULE in (entry.get("rules") or ()):
            continue
        if applies_to.get("product_kind") == product_kind:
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
        admitted = ADMITTED_SINCE.get(str(product_kind))
        message = (
            f"the pinned binding catalog at revision {authority.revision} declares no target "
            f"binding for product kind {product_kind!r}"
        )
        diagnostics: dict[str, Any] = {
            "field": "--target-binding",
            "product_kind": product_kind,
            "catalog_revision": authority.revision,
            "revision": authority.revision,
        }
        if admitted:
            message += (
                f"; {admitted['binding_ref']} is admitted since Quantum-L9/.github"
                f"@{admitted['revision'][:8]} ({admitted['release']}), after this lock's revision"
            )
            diagnostics["admitted_since"] = dict(admitted)
        raise UnresolvedReference(message, diagnostics=diagnostics)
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

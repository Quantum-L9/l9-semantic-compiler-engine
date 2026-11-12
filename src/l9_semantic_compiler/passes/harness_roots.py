"""Conformance harness roots: ``repository_structure.conformance_harness_roots`` (operator decision).

CANDIDATE PLUMBING (R5). A product may keep conformance-only source (the realization of its harness
surface) in declared harness roots. The node never carries that source:

(a) every harness root is disjoint, on path segments, from every ``provider_separation`` path
    (``gate_binding`` included) and from every other harness root, and never equals or contains an
    ``implementation_roots`` entry; a violation is a typed refusal;
(b) node-build refuses to package any file under a harness root, and verification refuses a node
    directory or manifest that holds one;
(c) the static import closure from the Gate binding never enters a harness root; the refusal names
    the importing module;
(d) every harness-surface ``implementation_ref`` path lies under exactly one harness root.

The field is optional. A product whose topology declares ``conformance.harness_surface_ref`` and
does not declare harness roots is refused: undeclared harness source has no separation to check.

Against ``implementation_roots`` (operator ruling Q1, nesting allowed): a harness root may sit
inside an implementation root, but may never equal or contain one; (b) and (c) carry the separation
of a nested harness.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any

from ..engine.errors import InvalidSpec, OutputPathForbidden, UnresolvedReference

FIELD = "repository_structure.conformance_harness_roots"


def _segments(path: str) -> tuple[str, ...]:
    return tuple(p for p in path.split("/") if p)


def _path(value: Any, field: str) -> tuple[str, ...]:
    if not isinstance(value, str) or "\\" in value or value.startswith("/"):
        raise InvalidSpec(
            "declared path is not a relative POSIX path",
            diagnostics={"field": field, "observed": value},
        )
    parts = _segments(value)
    if not parts or any(p in (".", "..") for p in parts):
        raise InvalidSpec(
            "declared path is empty or not normalized",
            diagnostics={"field": field, "observed": value},
        )
    return parts


def contains(outer: tuple[str, ...], inner: tuple[str, ...]) -> bool:
    return inner[: len(outer)] == outer


def overlaps(a: tuple[str, ...], b: tuple[str, ...]) -> bool:
    return contains(a, b) or contains(b, a)


def declared_harness_roots(
    structure: Mapping[str, Any],
) -> tuple[tuple[str, ...], ...] | None:
    """The validated harness roots, or ``None`` when the field is absent."""
    if "conformance_harness_roots" not in structure:
        return None
    value = structure["conformance_harness_roots"]
    if not isinstance(value, list) or not value:
        raise InvalidSpec(
            "conformance harness roots are not a non-empty list",
            diagnostics={"field": FIELD},
        )
    roots = tuple(_path(v, FIELD) for v in value)
    for i, a in enumerate(roots):
        for b in roots[i + 1 :]:
            if overlaps(a, b):
                raise InvalidSpec(
                    "conformance harness roots overlap each other",
                    diagnostics={
                        "field": FIELD,
                        "roots": ["/".join(a), "/".join(b)],
                    },
                )
    return roots


def _provider_paths(structure: Mapping[str, Any]) -> list[tuple[str, str]]:
    separation = structure.get("provider_separation")
    if separation is None:
        return []
    if not isinstance(separation, Mapping):
        raise InvalidSpec(
            "provider separation is not a mapping",
            diagnostics={"field": "repository_structure.provider_separation"},
        )
    found = []
    for group, paths in separation.items():
        if not isinstance(paths, list):
            continue  # a prose rule, not a path group
        for value in paths:
            field = f"repository_structure.provider_separation.{group}"
            found.append((field, "/".join(_path(value, field))))
    return found


def check_disjoint(
    roots: Iterable[tuple[str, ...]], structure: Mapping[str, Any]
) -> None:
    """Rule (a): no harness root overlaps a provider-separation path or equals/contains an
    implementation root (it may nest inside one)."""
    provider = _provider_paths(structure)
    implementation = structure.get("implementation_roots") or []
    if not isinstance(implementation, list):
        raise InvalidSpec(
            "implementation roots are not a list",
            diagnostics={"field": "repository_structure.implementation_roots"},
        )
    impl_paths = [
        _path(v, "repository_structure.implementation_roots") for v in implementation
    ]
    for root in roots:
        for impl in impl_paths:
            if contains(root, impl):
                raise InvalidSpec(
                    "conformance harness root equals or contains an implementation root",
                    diagnostics={
                        "field": FIELD,
                        "root": "/".join(root),
                        "implementation_root": "/".join(impl),
                    },
                )
        for field, path in provider:
            if overlaps(root, _segments(path)):
                raise InvalidSpec(
                    "conformance harness root overlaps a provider separation path",
                    diagnostics={
                        "field": FIELD,
                        "root": "/".join(root),
                        "overlaps": {"field": field, "path": path},
                    },
                )


def harness_root_of(path: str, roots: Iterable[tuple[str, ...]]) -> str | None:
    parts = _segments(path)
    for root in roots:
        if contains(root, parts):
            return "/".join(root)
    return None


def require_declared_for_surface(
    topology: Mapping[str, Any], roots: tuple[tuple[str, ...], ...] | None
) -> None:
    """A declared harness surface without declared harness roots fails closed."""
    conformance = topology.get("conformance")
    surface = (
        conformance.get("harness_surface_ref")
        if isinstance(conformance, Mapping)
        else None
    )
    if surface is not None and roots is None:
        raise InvalidSpec(
            "a harness surface is declared but no conformance harness roots are",
            diagnostics={
                "field": FIELD,
                "harness_surface_ref": "conformance.harness_surface_ref",
            },
        )


def check_packaged_paths(
    paths: Iterable[str], roots: Iterable[tuple[str, ...]]
) -> None:
    """Rule (b): no node artifact lies under a harness root."""
    roots = tuple(roots)
    found = sorted(
        {
            p: root for p in paths if (root := harness_root_of(p, roots)) is not None
        }.items()
    )
    if found:
        raise OutputPathForbidden(
            "node artifact lies under a conformance harness root",
            diagnostics={"harness": [{"path": p, "root": r} for p, r in found]},
        )


def check_implementation_refs(
    surface: Mapping[str, Any], roots: tuple[tuple[str, ...], ...]
) -> None:
    """Rule (d): every harness-surface implementation_ref path lies under exactly one harness root."""
    entries = [
        (group, entry)
        for group in ("harness_controls", "harness_observations")
        for entry in surface.get(group) or []
    ]
    for group, entry in entries:
        ref = entry.get("implementation_ref") if isinstance(entry, Mapping) else None
        if not isinstance(ref, str) or "::" not in ref:
            raise UnresolvedReference(
                "harness surface entry names no implementation_ref path::symbol",
                diagnostics={"group": group, "observed": ref},
            )
        path = ref.partition("::")[0]
        parts = _path(path, f"{group}.implementation_ref")
        matching = [root for root in roots if contains(root, parts)]
        if len(matching) != 1:
            raise UnresolvedReference(
                "harness implementation_ref does not lie under exactly one harness root",
                diagnostics={
                    "implementation_ref": ref,
                    "roots": ["/".join(r) for r in matching],
                },
            )

"""Repository-operations renderers for ``l9.binding/repository-operations-pyproject@1`` and
``l9.binding/repository-operations-makefile@1``.

CANDIDATE PLUMBING. ``l9.repository-operations-ir/v1`` is catalogued at Quantum-L9/.github but has
no schema yet, so this module takes no IR document: it takes values already resolved by the caller,
keyed exactly by the binding's own ``maps`` vocabulary, and refuses anything the binding does not
declare. It never resolves, defaults or infers a value; an unresolved required field fails closed
with the exact missing key, and an unresolved operation omits its target.

Rendering is deterministic and structural: TOML strings are escaped by this module (never
interpolated), the result is re-parsed with ``tomllib`` and must equal the intended document, and
Makefile recipes are rebuilt from argv lists with shell quoting and ``$`` escaping.
"""

from __future__ import annotations

import re
import shlex
import tomllib
from collections.abc import Mapping, Sequence
from typing import Any

from ..engine.errors import (
    InvalidTargetBinding,
    LoweringUnavailable,
    RenderFailed,
    UnresolvedReference,
)

PYPROJECT_BINDING = "l9.binding/repository-operations-pyproject@1"
MAKEFILE_BINDING = "l9.binding/repository-operations-makefile@1"

# Required pyproject fields, each with the binding rule that makes it required.
_PYPROJECT_REQUIRED: dict[str, str] = {
    "package_identity": "package_identity_must_resolve_from_authoritative_repository_or_product_input",
    "version_declaration": "version_declaration_must_resolve_from_authoritative_versioning_intent",
    "python_runtime_constraint": "unresolved_required_project_metadata_fails_closed",
    "dependency_intent": "dependency_ranges_and_groups_must_be_authoritatively_resolved",
    "build_system": "build_backend_and_build_requirements_must_be_authoritatively_resolved",
    "package_layout": "unresolved_required_project_metadata_fails_closed",
}
_PYPROJECT_OPTIONAL = ("description", "optional_dependency_groups", "cli_entrypoints")
_SETUPTOOLS_BACKEND = "setuptools.build_meta"

_DIST_NAME = re.compile(r"^[A-Za-z0-9]([A-Za-z0-9._-]*[A-Za-z0-9])?$")
_ENTRYPOINT = re.compile(
    r"^[A-Za-z_][A-Za-z0-9_]*(\.[A-Za-z_][A-Za-z0-9_]*)*:[A-Za-z_][A-Za-z0-9_]*(\.[A-Za-z_][A-Za-z0-9_]*)*$"
)
_PACKAGE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*(\.[A-Za-z_][A-Za-z0-9_]*)*$")
_RELATIVE_DIR = re.compile(
    r"^[A-Za-z0-9_][A-Za-z0-9_.-]*(/[A-Za-z0-9_][A-Za-z0-9_.-]*)*$"
)
_MAKE_TARGET_ORDER = ("build", "test", "validate")
# Commands that succeed without performing any operation (makefile@1 dummy_success_targets_are_forbidden).
_DUMMY_COMMANDS = frozenset({"true", ":", "exit", "/bin/true", "/usr/bin/true"})
RESOLVED = "resolved"


def _require_binding(
    binding: Mapping[str, Any], ref: str, artifact: str
) -> Mapping[str, Any]:
    maps = binding.get("maps")
    target = binding.get("target") or {}
    if (
        binding.get("id") != ref
        or not isinstance(maps, Mapping)
        or target.get("artifact") != artifact
    ):
        raise InvalidTargetBinding(
            "binding is not the pinned repository-operations binding",
            diagnostics={"expected": ref, "observed": binding.get("id")},
        )
    return maps


def _strings(value: Any) -> bool:
    return isinstance(value, list) and all(isinstance(v, str) and v for v in value)


# ─────────────────────────────────────────────────────────────────────────────
# pyproject.toml
# ─────────────────────────────────────────────────────────────────────────────


def lower_pyproject(
    binding: Mapping[str, Any],
    resolved: Mapping[str, Any],
    *,
    ecosystem: str | None,
) -> dict[str, Any]:
    """The structured pyproject document for exactly the resolved binding fields.

    ``resolved`` holds only values the caller resolved from authoritative repository or product
    input; a key that is absent or ``None`` is unresolved.
    """
    maps = _require_binding(binding, PYPROJECT_BINDING, "pyproject.toml")
    if ecosystem != "python":
        raise UnresolvedReference(
            "pyproject applies only when the Python ecosystem is resolved",
            diagnostics={
                "rule": "applies_only_when_python_ecosystem_is_resolved",
                "ecosystem": ecosystem,
            },
        )
    undeclared = sorted(k for k in resolved if k not in maps)
    if undeclared:
        raise InvalidTargetBinding(
            "fields are not declared by the binding", diagnostics={"fields": undeclared}
        )
    missing = [
        {"field": k, "rule": rule}
        for k, rule in _PYPROJECT_REQUIRED.items()
        if resolved.get(k) is None
    ]
    if missing:
        raise UnresolvedReference(
            "required project metadata is unresolved", diagnostics={"missing": missing}
        )

    name = resolved["package_identity"]
    version = resolved["version_declaration"]
    requires_python = resolved["python_runtime_constraint"]
    dependencies = resolved["dependency_intent"]
    build = resolved["build_system"]
    layout = resolved["package_layout"]
    if not isinstance(name, str) or not _DIST_NAME.match(name):
        raise UnresolvedReference(
            "package identity is not a distribution name",
            diagnostics={"field": "package_identity"},
        )
    for key, value in (
        ("version_declaration", version),
        ("python_runtime_constraint", requires_python),
    ):
        if not isinstance(value, str) or not value.strip() or value != value.strip():
            raise UnresolvedReference(
                "required string is not resolved", diagnostics={"field": key}
            )
    if not isinstance(dependencies, list) or not all(
        isinstance(d, str) and d for d in dependencies
    ):
        raise UnresolvedReference(
            "dependency intent is not a resolved list",
            diagnostics={"field": "dependency_intent"},
        )
    if (
        not isinstance(build, Mapping)
        or set(build) != {"requires", "build-backend"}
        or not _strings(build["requires"])
        or not isinstance(build["build-backend"], str)
        or not build["build-backend"]
    ):
        raise UnresolvedReference(
            "build system is not resolved", diagnostics={"field": "build_system"}
        )
    # Explicit layout only (F-M2-2): one package-dir mapping and every package listed by name;
    # setuptools auto-discovery is never relied on.
    package_dir = layout.get("package_dir") if isinstance(layout, Mapping) else None
    packages = layout.get("packages") if isinstance(layout, Mapping) else None
    if (
        not isinstance(layout, Mapping)
        or set(layout) != {"package_dir", "packages"}
        or not isinstance(package_dir, Mapping)
        or not package_dir
        or not all(
            isinstance(k, str)
            and isinstance(v, str)
            and _RELATIVE_DIR.match(v)
            and (k == "" or _PACKAGE.match(k))
            for k, v in package_dir.items()
        )
        or not _strings(packages)
        or not packages
        or not all(_PACKAGE.match(n) for n in packages)
        or len(packages) != len(set(packages))
    ):
        raise UnresolvedReference(
            "package layout is not resolved", diagnostics={"field": "package_layout"}
        )
    if build["build-backend"] != _SETUPTOOLS_BACKEND:
        # Package discovery configuration is backend-specific; only one realization is known here.
        raise LoweringUnavailable(
            "package discovery is not realizable for this build backend",
            diagnostics={"build_backend": build["build-backend"]},
        )

    project: dict[str, Any] = {
        "name": name,
        "version": version,
        "requires-python": requires_python,
        "dependencies": list(dependencies),
    }
    description = resolved.get("description")
    if description is not None:
        if not isinstance(description, str):
            raise UnresolvedReference(
                "description is not a string", diagnostics={"field": "description"}
            )
        project["description"] = description
    groups = resolved.get("optional_dependency_groups")
    if groups is not None:
        if not isinstance(groups, Mapping) or not all(
            isinstance(k, str)
            and _DIST_NAME.match(k)
            and isinstance(v, list)
            and all(isinstance(d, str) and d for d in v)
            for k, v in groups.items()
        ):
            raise UnresolvedReference(
                "optional dependency groups are not resolved",
                diagnostics={"field": "optional_dependency_groups"},
            )
        project["optional-dependencies"] = {k: list(groups[k]) for k in sorted(groups)}
    scripts = resolved.get("cli_entrypoints")
    if scripts is not None:
        if not isinstance(scripts, Mapping) or not all(
            isinstance(k, str)
            and _DIST_NAME.match(k)
            and isinstance(v, str)
            and _ENTRYPOINT.match(v)
            for k, v in scripts.items()
        ):
            raise UnresolvedReference(
                "cli entrypoints are not resolved",
                diagnostics={"field": "cli_entrypoints"},
            )
        project["scripts"] = {k: scripts[k] for k in sorted(scripts)}
    return {
        "build-system": {
            "requires": list(build["requires"]),
            "build-backend": build["build-backend"],
        },
        "project": project,
        "tool": {
            "setuptools": {
                "packages": sorted(packages),
                "package-dir": {k: package_dir[k] for k in sorted(package_dir)},
            }
        },
    }


def _toml_string(value: str) -> str:
    out = ['"']
    for ch in value:
        code = ord(ch)
        if ch == '"':
            out.append('\\"')
        elif ch == "\\":
            out.append("\\\\")
        elif ch == "\t":
            out.append("\\t")
        elif code < 0x20 or code == 0x7F:
            out.append(f"\\u{code:04X}")
        elif 0xD800 <= code <= 0xDFFF:
            raise RenderFailed("string holds an unpaired surrogate")
        else:
            out.append(ch)
    out.append('"')
    return "".join(out)


def _toml_value(value: Any) -> str:
    if isinstance(value, str):
        return _toml_string(value)
    if isinstance(value, list) and all(isinstance(v, str) for v in value):
        return "[" + ", ".join(_toml_string(v) for v in value) + "]"
    raise RenderFailed(
        "unsupported TOML value", diagnostics={"type": type(value).__name__}
    )


def _toml_key(key: str) -> str:
    return key if re.fullmatch(r"[A-Za-z0-9_-]+", key) else _toml_string(key)


def _toml_tables(
    prefix: tuple[str, ...], table: Mapping[str, Any], lines: list[str]
) -> None:
    scalars = [(k, v) for k, v in table.items() if not isinstance(v, Mapping)]
    nested = [(k, v) for k, v in table.items() if isinstance(v, Mapping)]
    if scalars or not nested:
        if prefix:
            if lines:
                lines.append("")
            lines.append("[" + ".".join(_toml_key(p) for p in prefix) + "]")
        lines.extend(f"{_toml_key(k)} = {_toml_value(v)}" for k, v in scalars)
    for key, value in nested:
        _toml_tables(prefix + (key,), value, lines)


def render_pyproject(document: Mapping[str, Any]) -> bytes:
    """Deterministic TOML for a lowered pyproject document; re-parsed and compared before return."""
    lines: list[str] = []
    for key in ("build-system", "project", "tool"):
        if key in document:
            _toml_tables((key,), document[key], lines)
    text = "\n".join(lines) + "\n"
    try:
        parsed = tomllib.loads(text)
    except tomllib.TOMLDecodeError as exc:
        raise RenderFailed("rendered pyproject is not valid TOML") from exc
    if parsed != document:
        raise RenderFailed(
            "rendered pyproject does not round-trip to the lowered document"
        )
    return text.encode("utf-8")


# ─────────────────────────────────────────────────────────────────────────────
# Makefile facade
# ─────────────────────────────────────────────────────────────────────────────


def lower_makefile(
    binding: Mapping[str, Any], operations: Mapping[str, Any]
) -> dict[str, Any]:
    """The Makefile payload: one target per resolved, applicable operation the binding maps.

    Each operation is ``{"status": "resolved", "argv": [...]}`` realized from the repository's own
    operation declaration. Any other status omits the target and is reported as omitted.
    """
    maps = _require_binding(binding, MAKEFILE_BINDING, "Makefile")
    unknown = sorted(k for k in operations if k not in maps)
    if unknown:
        raise InvalidTargetBinding(
            "operations require a successor binding version",
            diagnostics={
                "rule": "additional_operator_targets_require_a_successor_binding_version",
                "operations": unknown,
            },
        )
    targets: list[dict[str, Any]] = []
    omitted: list[dict[str, Any]] = []
    for name in _MAKE_TARGET_ORDER:
        if name not in maps:
            continue
        op = operations.get(name)
        if not isinstance(op, Mapping) or op.get("status") != RESOLVED:
            status = op.get("status") if isinstance(op, Mapping) else None
            omitted.append({"operation": name, "status": status or "missing"})
            continue
        argv = op.get("argv")
        if not _strings(argv) or not argv:
            raise UnresolvedReference(
                "operation realization is not an argv list",
                diagnostics={"operation": name},
            )
        if any(ch in a for a in argv for ch in ("\n", "\r", "\0")):
            raise RenderFailed(
                "operation argument holds a line break", diagnostics={"operation": name}
            )
        if argv[0] in _DUMMY_COMMANDS:
            raise UnresolvedReference(
                "dummy success target is forbidden",
                diagnostics={
                    "rule": "dummy_success_targets_are_forbidden",
                    "operation": name,
                },
            )
        targets.append({"name": maps[name], "argv": list(argv)})
    if not targets:
        raise UnresolvedReference(
            "no repository operation is resolved; nothing to render",
            diagnostics={"omitted": omitted},
        )
    return {"targets": targets, "omitted": omitted}


def argv_from_command(command: str) -> list[str]:
    """Split one declared shell command into argv; refuse anything that is not a plain command."""
    if not isinstance(command, str) or not command.strip():
        raise UnresolvedReference("operation command is empty")
    lexer = shlex.shlex(command, posix=True, punctuation_chars=True)
    lexer.whitespace_split = True
    argv = list(lexer)
    if any(set(a) <= set("();<>|&") for a in argv):
        raise UnresolvedReference(
            "operation command is not a single plain command",
            diagnostics={"command": command},
        )
    return argv


def render_makefile(payload: Mapping[str, Any]) -> bytes:
    targets: Sequence[Mapping[str, Any]] = payload["targets"]
    names = [t["name"] for t in targets]
    lines = [
        "# Generated from l9.binding/repository-operations-makefile@1. Derived; not semantic authority.",
        ".PHONY: " + " ".join(names),
    ]
    for target in targets:
        recipe = " ".join(shlex.quote(a) for a in target["argv"]).replace("$", "$$")
        lines += ["", f"{target['name']}:", f"\t{recipe}"]
    return ("\n".join(lines) + "\n").encode("utf-8")

"""``l9.harness-surface/v1`` and ``/v2``: the product-authored harness surface consumed by Stage 8.

The canonical shape is ``harness_surface.schema.yaml`` (``l9.schema/harness-surface@1``, F1 candidate
v3.40.0, not admitted). Every declared ``semantic_rules`` entry has exactly one check below; a declared
rule without a check is itself a violation. Two rules need evidence beyond the document and fail
closed without it: that every ``implementation_ref`` names existing product-owned code (the product
repository root) and that no harness ref is a Gate action (the consumed interface actions).

Nothing here creates, imports or executes harness code: an implementation is verified by parsing the
named file for a top-level definition of the named symbol.

``l9.harness-surface/v2`` (``l9.schema/harness-surface@2``, Semantic Foundation v3.51.0 candidate,
``Quantum-L9/.github#306``, not admitted) is v1 plus the optional ``data_files``: the
product-relative paths of the files the harness reads. Its three added rules are checked below:

* the path form (unique, repository-relative POSIX, naming a file, never escaping);
* the evidence rule: an existing regular file, reached through no symlink, outside the harness root;
  it fails closed when the product root or the harness root is not supplied;
* emission: each declared path is a literal path (no pattern, so nothing is inferred), and, when the
  caller supplies what it emitted, the emitted set is exactly the declared set.

The raw-bytes sha256 is bound by the emitter (:func:`..passes.driver_factory.declared_harness_data_files`)
and verified again by the independent runner; the declaration never stands in for it.
"""

from __future__ import annotations

import ast
import posixpath
import re
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any

from .validate import schema_violations

HARNESS_SURFACE_SCHEMA = "l9.harness-surface/v1"
HARNESS_SURFACE_SCHEMA_V2 = "l9.harness-surface/v2"
_PATTERN_CHARS = frozenset("*?[]{}")
_PORT_KINDS = frozenset({"fault_injection", "internal_setup"})
_SYMBOL = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*\Z")


@dataclass(frozen=True)
class _Context:
    doc: Mapping[str, Any]
    schema_descriptor: Mapping[str, Any]
    repo_root: Path | None
    interface_actions: frozenset[str] | None
    harness_root: str | None = None
    emitted_data_files: frozenset[str] | None = None

    def entries(self) -> list[tuple[str, Mapping[str, Any], str]]:
        found = []
        for group, key in (
            ("harness_controls", "control_ref"),
            ("harness_observations", "observation_ref"),
        ):
            for i, entry in enumerate(self.doc[group]):
                found.append((f"$.{group}[{i}]", entry, entry[key]))
        return found


RuleCheck = Callable[[_Context], Iterable[str]]


def declared_data_files(doc: Any) -> list[str]:
    """The ``data_files`` a v2 surface declares, in document order; ``[]`` for v1 or none."""
    if not isinstance(doc, Mapping):
        return []
    files = doc.get("data_files")
    return list(files) if isinstance(files, list) else []


def data_file_problem(path: Any) -> str | None:
    """Why *path* is not a repository-relative POSIX file path that stays inside, or None."""
    if not isinstance(path, str) or not path:
        return "data file is not a non-empty string"
    if "\\" in path or PurePosixPath(path).is_absolute():
        return "path is not a repository-relative POSIX path"
    if path.endswith("/"):
        return "path names a directory, not a file"
    normalized = posixpath.normpath(path)
    if normalized != path:
        return "path is not in normal form"
    if normalized in (".", "..") or normalized.startswith("../"):
        return "path escapes the repository"
    return None


def implementation_ref_problem(ref: Any) -> str | None:
    """Why *ref* is not ``<repository-relative POSIX path>[::<top-level symbol>]``, or None."""
    if not isinstance(ref, str) or not ref:
        return "implementation_ref is not a string"
    path, sep, symbol = ref.partition("::")
    if sep and not _SYMBOL.match(symbol):
        return f"symbol {symbol!r} is not a top-level identifier"
    if not path or "\\" in path or PurePosixPath(path).is_absolute():
        return "path is not a repository-relative POSIX path"
    normalized = posixpath.normpath(path)
    if normalized == ".." or normalized.startswith("../") or normalized == ".":
        return "path escapes the repository"
    return None


def _defines(tree: ast.Module, symbol: str) -> bool:
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and (
            node.name == symbol
        ):
            return True
        targets: list[ast.expr] = []
        if isinstance(node, ast.Assign):
            targets = list(node.targets)
        elif isinstance(node, ast.AnnAssign):
            targets = [node.target]
        if any(isinstance(t, ast.Name) and t.id == symbol for t in targets):
            return True
    return False


def _rule_unique(c: _Context) -> Iterable[str]:
    seen: set[str] = set()
    for loc, _, ref in c.entries():
        if ref in seen:
            yield f"{loc}: ref {ref} is not unique across the surface"
        seen.add(ref)


def _rule_target_port(c: _Context) -> Iterable[str]:
    for i, control in enumerate(c.doc["harness_controls"]):
        named = bool(control.get("target_port_ref"))
        if control["kind"] == "fault_injection" and not named:
            yield f"$.harness_controls[{i}]: a fault_injection control names no target_port_ref"
        elif named and control["kind"] not in _PORT_KINDS:
            yield f"$.harness_controls[{i}]: a {control['kind']} control names a target port"


def _rule_ref_form(c: _Context) -> Iterable[str]:
    for loc, entry, _ in c.entries():
        problem = implementation_ref_problem(entry["implementation_ref"])
        if problem is not None:
            yield f"{loc}.implementation_ref: {problem}"


def _rule_code_exists(c: _Context) -> Iterable[str]:
    if c.repo_root is None:
        yield "implementation code existence cannot be decided: no product repository was supplied"
        return
    root = c.repo_root.resolve()
    for loc, entry, _ in c.entries():
        ref = entry["implementation_ref"]
        if implementation_ref_problem(ref) is not None:
            continue  # the form rule reports it
        path, _, symbol = ref.partition("::")
        # Every path part, parents included, must be a non-symlink inside the repository root
        # (as declared_sources._entry_file): a symlinked parent never satisfies the rule.
        candidate = root
        linked = False
        for part in PurePosixPath(posixpath.normpath(path)).parts:
            candidate = candidate / part
            if candidate.is_symlink():
                linked = True
                break
        if linked or not candidate.is_file() or root not in candidate.resolve().parents:
            yield f"{loc}.implementation_ref: {path} is not a file in the product repository"
            continue
        if not symbol:
            continue
        try:
            tree = ast.parse(candidate.read_bytes(), filename=path)
        except SyntaxError:
            yield f"{loc}.implementation_ref: {path} does not parse"
            continue
        if not _defines(tree, symbol):
            yield f"{loc}.implementation_ref: {path} defines no top-level {symbol}"


def _rule_data_file_form(c: _Context) -> Iterable[str]:
    seen: set[str] = set()
    for i, path in enumerate(declared_data_files(c.doc)):
        problem = data_file_problem(path)
        if problem is not None:
            yield f"$.data_files[{i}]: {problem}"
            continue
        if path in seen:
            yield f"$.data_files[{i}]: {path} is not unique"
        seen.add(path)


def _rule_data_file_exists(c: _Context) -> Iterable[str]:
    files = declared_data_files(c.doc)
    if not files:
        return
    if c.repo_root is None:
        yield "data file existence cannot be decided: no product repository was supplied"
        return
    if not c.harness_root:
        yield "data file harness-root containment cannot be decided: no harness root was supplied"
        return
    root = c.repo_root.resolve()
    harness = PurePosixPath(posixpath.normpath(c.harness_root.rstrip("/")))
    for i, path in enumerate(files):
        if data_file_problem(path) is not None:
            continue  # the form rule reports it
        posix = PurePosixPath(path)
        if posix == harness or harness in posix.parents:
            yield f"$.data_files[{i}]: {path} lies inside the harness root {harness}"
            continue
        candidate = root
        linked = False
        for part in posix.parts:
            candidate = candidate / part
            if candidate.is_symlink():
                linked = True
                break
        if linked:
            yield f"$.data_files[{i}]: {path} is reached through a symlink"
        elif not candidate.is_file() or root not in candidate.resolve().parents:
            yield f"$.data_files[{i}]: {path} is not a regular file in the product repository"


def _rule_data_file_emission(c: _Context) -> Iterable[str]:
    files = declared_data_files(c.doc)
    for i, path in enumerate(files):
        if isinstance(path, str) and _PATTERN_CHARS & set(path):
            yield f"$.data_files[{i}]: {path} is a pattern; a data file is declared, never inferred"
    if c.emitted_data_files is None:
        return
    declared = {p for p in files if isinstance(p, str)}
    for path in sorted(c.emitted_data_files - declared):
        yield f"emitted data file {path} is not declared"
    for path in sorted(declared - c.emitted_data_files):
        yield f"declared data file {path} was not emitted"


def _rule_not_gate_action(c: _Context) -> Iterable[str]:
    if c.interface_actions is None:
        yield "gate-action disjointness cannot be decided: no interface actions were supplied"
        return
    for loc, _, ref in c.entries():
        if ref in c.interface_actions:
            yield f"{loc}: {ref} is a Gate interface action"


def _undeclared(value: Any, descriptor: Any, path: str) -> Iterable[str]:
    if not isinstance(descriptor, Mapping):
        return
    if descriptor.get("type") == "object" and isinstance(value, Mapping):
        fields = descriptor.get("properties")
        if fields is None:
            return
        for key, child in value.items():
            if key not in fields:
                yield f"{path}.{key}: field is not declared by the harness-surface contract"
            else:
                yield from _undeclared(child, fields[key], f"{path}.{key}")
    elif descriptor.get("type") == "array" and isinstance(value, list):
        for index, item in enumerate(value):
            yield from _undeclared(item, descriptor.get("items"), f"{path}[{index}]")


def _rule_no_law(c: _Context) -> Iterable[str]:
    yield from _undeclared(c.doc, c.schema_descriptor, "$")


RULE_CHECKS: dict[str, RuleCheck] = {
    "control_refs_and_observation_refs_are_unique_across_the_surface": _rule_unique,
    "a_fault_injection_control_declares_a_target_port_ref_and_only_fault_injection_and_internal_setup_controls_name_one": _rule_target_port,
    "every_implementation_ref_is_a_repository_relative_posix_path_with_an_optional_top_level_symbol_that_never_escapes_the_repository": _rule_ref_form,
    "every_implementation_ref_names_existing_product_owned_code_and_is_verified_never_regenerated": _rule_code_exists,
    "no_harness_control_or_observation_is_a_gate_action_and_the_surface_grants_none": _rule_not_gate_action,
    "the_harness_surface_adds_no_law_and_is_never_semantic_authority": _rule_no_law,
    "data_files_are_unique_repository_relative_posix_paths_that_name_a_file_and_never_escape_the_repository": _rule_data_file_form,
    "every_data_file_names_an_existing_regular_product_file_that_is_not_a_symlink_lies_outside_the_harness_root_and_is_bound_by_the_sha256_of_its_raw_bytes_at_realization": _rule_data_file_exists,
    "only_declared_data_files_are_emitted_and_no_data_file_is_inferred": _rule_data_file_emission,
}

EVIDENCE_RULES = frozenset(
    {
        "every_implementation_ref_names_existing_product_owned_code_and_is_verified_never_regenerated",
        "no_harness_control_or_observation_is_a_gate_action_and_the_surface_grants_none",
        "every_data_file_names_an_existing_regular_product_file_that_is_not_a_symlink_lies_outside_the_harness_root_and_is_bound_by_the_sha256_of_its_raw_bytes_at_realization",
    }
)


def _descriptor(schema: Mapping[str, Any]) -> dict[str, Any]:
    return {k: schema[k] for k in ("type", "required", "properties") if k in schema}


_PIN_RULE = "schema_pin_malformed"


def _pin_problem(schema: Mapping[str, Any]) -> list[dict[str, str]]:
    """T5-G: a pinned schema without declared semantic_rules is malformed, never shape-only."""
    rules = schema.get("semantic_rules")
    if (
        not isinstance(rules, list)
        or not rules
        or not all(isinstance(r, str) and r for r in rules)
    ):
        return [
            {
                "rule": _PIN_RULE,
                "detail": "the pinned schema declares no semantic_rules list",
            }
        ]
    return []


def harness_surface_violations(
    doc: Any,
    schema: Mapping[str, Any],
    *,
    repo_root: Path | None,
    interface_actions: Iterable[str] | None,
    rules: Sequence[str] | None = None,
    harness_root: str | None = None,
    emitted_data_files: Iterable[str] | None = None,
) -> list[dict[str, str]]:
    """Shape first, then every declared rule (or the given subset)."""
    pin = _pin_problem(schema)
    if pin:
        return pin
    shape = schema_violations(doc, _descriptor(schema))
    if shape:
        return [{"rule": "shape", "detail": shape[0]}]
    context = _Context(
        doc,
        _descriptor(schema),
        repo_root,
        None if interface_actions is None else frozenset(interface_actions),
        harness_root,
        None if emitted_data_files is None else frozenset(emitted_data_files),
    )
    declared = list(schema.get("semantic_rules") or [])
    violations: list[dict[str, str]] = []
    for rule in declared if rules is None else rules:
        check = RULE_CHECKS.get(rule)
        if check is None or rule not in declared:
            violations.append(
                {"rule": rule, "detail": "rule is not implemented by this validator"}
            )
            continue
        violations.extend({"rule": rule, "detail": d} for d in check(context))
    return violations

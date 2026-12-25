"""Compiled node documentation: README.md, AGENTS.md, llm.txt, ARCHITECTURE.md (ADR-0005).

A born node's four root documents are compiled from the node's semantic inputs only: the compiled
ProductManifest, the ProductTopology and RepositorySpec IR payloads, the ProductKind entry the
pinned authority catalog binds the declared kind to, and the repository-contract index this same
build emits. Nothing is hand-written and nothing is copied from a template.

Rules (``l9.contract/projection@1``, ``l9.contract/derived-artifact@1``, ``L9-UNKNOWN-001``):

* every statement is a declared value copied verbatim, attributed to the field it came from;
* a value the inputs do not determine is rendered ``unresolved`` with the reason, never guessed;
* identical inputs render byte-identical bytes;
* the only product-authored text is a declared prose file, carried into one marker-delimited
  region per document with its source path and digest; everything else is compiler-owned and a
  hand edit outside the region is drift.

The documents are derived and non-authoritative: they restate inputs, and where they and those
inputs disagree, the inputs win.
"""

from __future__ import annotations

import posixpath
import re
from collections.abc import Mapping, Sequence
from pathlib import Path, PurePosixPath
from typing import Any

from ..engine.canonical import canonical_json, digest_bytes
from ..engine.errors import AmbiguousSemantics, UnresolvedReference
from ..repo_contracts import (
    BLOCK_BEGIN,
    COMPILED_DOCUMENTS,
    render_agents_contracts_block,
)
from .operating_rules import (
    OPERATING_RULES_ROLE,
    load_operating_rules,
    render_operating_rules,
)

COMPILED_DOCUMENTS_SCHEMA = "l9.compiled-documents/v1"
COMPILED_DOCUMENT_TARGET = "compiled-document"
README_FILE = "README.md"
AGENTS_FILE = "AGENTS.md"
CLAUDE_FILE = "CLAUDE.md"
LLM_FILE = "llm.txt"
ARCHITECTURE_DOC_FILE = "ARCHITECTURE.md"
COMPILED_DOCUMENT_FILES = (
    COMPILED_DOCUMENTS  # AGENTS.md, ARCHITECTURE.md, README.md, llm.txt
)

# The one declaration of product-authored prose: a RepositorySpec source_surfaces.authoritative
# entry with this semantic role, whose file name is the document it is carried into, under a
# declared repository_structure.documentation_roots entry. No new RepositorySpec field.
PROSE_ROLE = "compiled_document_prose"
PROSE_BEGIN = "<!-- l9:product-prose:begin"
PROSE_END = "<!-- l9:product-prose:end -->"
HEADER_MARKER = "<!-- l9:compiled-document"
UNRESOLVED = "unresolved"

# W2-RG06: the birth-package binding is cited only for a node product. No admitted .github target
# binding applies to any other kind (a dependency binding is pending admission), so its citation is
# the literal ``unresolved`` with a named reason: never the node binding, never another kind's.
NODE_BIRTH_BINDING = "l9.binding/node-birth-package@1"
UNRESOLVED_BINDING = UNRESOLVED


def binding_unresolved_reason(kind: Any) -> str:
    return f"no admitted .github target binding applies to product kind {kind!r}"


def cited_binding(kind: Any) -> str:
    """The binding a repository contract or compiled document cites for a product of *kind*."""
    return NODE_BIRTH_BINDING if kind == "node" else UNRESOLVED_BINDING


# Core-owned files: Core's `tools.l9_repo stamp` provides them; this compiler never emits them.
_CORE_NOTE = (
    "Core-owned (provided by Core at birth, never emitted by this compiler)"  # ADR-0004
)
_MARKER = re.compile(r"<!--\s*l9:")


def _unresolved(reason: str) -> dict[str, str]:
    return {UNRESOLVED: reason}


def _is_unresolved(value: Any) -> bool:
    return isinstance(value, Mapping) and set(value) == {UNRESOLVED}


def _text(value: Any) -> str | None:
    """A declared non-empty string, whitespace-normalized; ``Unknown`` is not a value."""
    if not isinstance(value, str) or not value.strip():
        return None
    if value.strip().casefold() == "unknown":
        return None
    return " ".join(value.split())


def _strings(value: Any) -> list[str] | None:
    if not isinstance(value, list) or not all(
        isinstance(v, str) and v.strip() for v in value
    ):
        return None
    return [" ".join(v.split()) for v in value]


def _get(mapping: Any, path: str) -> Any:
    value = mapping
    for part in path.split("."):
        value = value.get(part) if isinstance(value, Mapping) else None
    return value


def _declared_text(source: Any, path: str, label: str) -> Any:
    value = _text(_get(source, path))
    return value if value is not None else _unresolved(f"{label} declares no {path}")


def _declared_list(source: Any, path: str, label: str) -> Any:
    value = _strings(_get(source, path))
    return value if value is not None else _unresolved(f"{label} declares no {path}")


def _constraints(source: Any, path: str, label: str) -> Any:
    """A declared list of texts and inline constraints, in its order; none is dropped.

    ``semantic_ref_or_inline_constraint_list`` fixes no field of an inline constraint, so one is
    written as it is declared.
    """
    declared = _get(source, path)
    found = []
    for entry in declared if isinstance(declared, list) else []:
        text = " ".join(entry.split()) if isinstance(entry, str) else None
        if isinstance(entry, Mapping) and entry:
            text = canonical_json(dict(entry)).decode("utf-8")
        if not text:
            return _unresolved(f"{label} declares a {path} entry that states nothing")
        found.append(text)
    return found or _unresolved(f"{label} declares no {path}")


# ─────────────────────────────────────────────────────────────────────────────
# Declared product prose
# ─────────────────────────────────────────────────────────────────────────────


def _refuse(message: str, field: str, **diagnostics: Any) -> UnresolvedReference:
    return UnresolvedReference(message, diagnostics={"field": field, **diagnostics})


def _declared_surfaces(
    repository: Mapping[str, Any], role: str
) -> list[Mapping[str, Any]]:
    """Every ``source_surfaces.authoritative`` entry declared with the semantic *role*."""
    surfaces = _get(repository, "source_surfaces.authoritative")
    if surfaces is None:
        return []
    if not isinstance(surfaces, Mapping):
        raise _refuse(
            "authoritative source surfaces are malformed",
            "source_surfaces.authoritative",
        )
    return [
        entry
        for group in surfaces.values()
        if isinstance(group, list)
        for entry in group
        if isinstance(entry, Mapping) and entry.get("semantic_role") == role
    ]


def _documentation_file(
    repository: Mapping[str, Any], repo_root: Path, raw: Any, label: str
) -> tuple[str, Path]:
    """The normalized path and file of one declared *label*, under a documentation root."""
    field = "source_surfaces.authoritative[].path"
    roots = _strings(_get(repository, "repository_structure.documentation_roots"))
    if not roots:
        raise _refuse(
            f"{label} is declared but the RepositorySpec declares no documentation root",
            "repository_structure.documentation_roots",
        )
    if not isinstance(raw, str) or not raw or "\\" in raw:
        raise _refuse(f"{label} path is not a repository path", field, path=raw)
    normalized = posixpath.normpath(raw)
    parts = PurePosixPath(normalized).parts
    if PurePosixPath(raw).is_absolute() or parts[:1] == ("..",):
        raise _refuse(f"{label} path escapes the repository", field, path=raw)
    root_parts = [PurePosixPath(posixpath.normpath(r)).parts for r in roots]
    if not any(len(parts) > len(r) and parts[: len(r)] == r for r in root_parts):
        raise _refuse(
            f"{label} lies outside every declared documentation root",
            field,
            path=raw,
            documentation_roots=roots,
        )
    base = repo_root.resolve()
    path = (base / normalized).resolve()
    if base not in path.parents or not path.is_file():
        raise _refuse(f"{label} file does not exist", field, path=raw)
    return normalized, path


def declared_prose(
    repository: Mapping[str, Any], repo_root: Path
) -> dict[str, dict[str, str]]:
    """``{document: {source, digest, text}}`` for every declared prose file.

    Refused, naming the field: a malformed declaration, a path outside every declared
    documentation root or escaping the repository, a file name that is not one of the four
    compiled documents, two declarations for one document, an unreadable or non-UTF-8 file, or
    prose that carries an ``l9:`` marker (a marker inside prose would make the region ambiguous).
    """
    prose: dict[str, dict[str, str]] = {}
    field = "source_surfaces.authoritative[].path"
    for entry in _declared_surfaces(repository, PROSE_ROLE):
        raw = entry.get("path")
        normalized, path = _documentation_file(
            repository, repo_root, raw, "product prose"
        )
        document = PurePosixPath(normalized).name
        if document not in COMPILED_DOCUMENT_FILES:
            raise _refuse(
                "product prose file name names no compiled document",
                field,
                path=raw,
                documents=list(COMPILED_DOCUMENT_FILES),
            )
        if document in prose:
            raise AmbiguousSemantics(
                "two product prose files are declared for one document",
                diagnostics={
                    "field": field,
                    "document": document,
                    "paths": [prose[document]["source"], normalized],
                },
            )
        content = path.read_bytes()
        try:
            text = content.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise _refuse("product prose is not UTF-8", field, path=raw) from exc
        if _MARKER.search(text):
            raise _refuse("product prose carries an l9: marker", field, path=raw)
        prose[document] = {
            "source": normalized,
            "digest": digest_bytes(content),
            "text": text.strip("\n"),
        }
    return prose


def declared_operating_rules(
    repository: Mapping[str, Any], repo_root: Path
) -> dict[str, dict[str, Any]]:
    """The declared operating rules per document (ADR-0011); empty when none are declared."""
    entries = _declared_surfaces(repository, OPERATING_RULES_ROLE)
    if not entries:
        return {}
    if len(entries) > 1:
        raise AmbiguousSemantics(
            "two operating rules files are declared",
            diagnostics={
                "field": "source_surfaces.authoritative[].path",
                "paths": [entry.get("path") for entry in entries],
            },
        )
    source, path = _documentation_file(
        repository, repo_root, entries[0].get("path"), "operating rules"
    )
    return load_operating_rules(path, source, repo_root)


# ─────────────────────────────────────────────────────────────────────────────
# Facts: every value is declared or explicitly unresolved
# ─────────────────────────────────────────────────────────────────────────────


def _kind_law(kind_entry: Mapping[str, Any] | None, kind: Any) -> dict[str, Any]:
    if kind_entry is None:
        reason = (
            f"the pinned ProductKind catalog binds no entry for kind {kind!r}"
            if isinstance(kind, str)
            else "the ProductManifest declares no product.kind"
        )
        return {
            "requires": _unresolved(reason),
            "forbidden": _unresolved(reason),
            "required_patterns": _unresolved(reason),
        }
    return {
        key: _declared_list(kind_entry, key, f"ProductKind {kind!r}")
        for key in ("requires", "forbidden", "required_patterns")
    }


def _actions(manifest: Mapping[str, Any]) -> Any:
    actions = _get(manifest, "interfaces.actions")
    if not isinstance(actions, list):
        return _unresolved("the ProductManifest declares no interfaces.actions")
    rows = []
    for action in actions:
        if not isinstance(action, Mapping) or not _text(action.get("id")):
            return _unresolved("an interfaces.actions entry declares no id")
        rows.append(
            {
                key: _text(action.get(key)) or UNRESOLVED
                for key in ("id", "contract_ref", "result_contract_ref", "effect_class")
            }
        )
    return rows


def _ports(manifest: Mapping[str, Any]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for direction in ("inbound", "outbound"):
        ports = _get(manifest, f"ports.{direction}")
        if not isinstance(ports, list):
            result[direction] = _unresolved(
                f"the ProductManifest declares no ports.{direction}"
            )
            continue
        result[direction] = [
            {
                key: _text(p.get(key)) or UNRESOLVED
                for key in ("port_ref", "name", "implementation_ref")
            }
            for p in ports
            if isinstance(p, Mapping)
        ]
    return result


def _adapters(manifest: Mapping[str, Any]) -> Any:
    adapters = manifest.get("adapters")
    if not isinstance(adapters, Mapping):
        return _unresolved("the ProductManifest declares no adapters")
    rows = []
    for group in ("inbound", "outbound", "provider", "integration"):
        for a in adapters.get(group) or []:
            if isinstance(a, Mapping):
                rows.append(
                    {
                        "group": group,
                        **{
                            key: _text(a.get(key)) or UNRESOLVED
                            for key in (
                                "adapter_ref",
                                "realizes_port",
                                "implementation_ref",
                            )
                        },
                    }
                )
    return rows


def _execution(repository: Mapping[str, Any]) -> dict[str, Any]:
    execution = _get(repository, "commands.repository_execution")
    validate = _declared_text(repository, "commands.validate", "the RepositorySpec")
    if not isinstance(execution, Mapping):
        return {
            "facade": _unresolved(
                "the RepositorySpec declares no commands.repository_execution"
            ),
            "phases": _unresolved(
                "the RepositorySpec declares no commands.repository_execution.phases"
            ),
            "implementation": _unresolved(
                "the RepositorySpec declares no commands.repository_execution"
            ),
            "validate": validate,
        }
    phases = execution.get("phases")
    rendered_phases: Any
    if (
        isinstance(phases, Mapping)
        and phases
        and all(isinstance(k, str) and _text(v) for k, v in phases.items())
    ):
        rendered_phases = [
            {"phase": str(k), "leaf": str(_text(v))} for k, v in phases.items()
        ]
    else:
        rendered_phases = _unresolved(
            "the RepositorySpec declares no commands.repository_execution.phases"
        )
    return {
        "facade": _declared_text(execution, "facade", "commands.repository_execution"),
        "phases": rendered_phases,
        "implementation": _declared_text(
            execution, "implementation", "commands.repository_execution"
        ),
        "validate": validate,
    }


def _identity_dimensions(manifest: Mapping[str, Any]) -> Any:
    dimensions = _get(manifest, "identity.dimensions")
    if not isinstance(dimensions, Mapping):
        return _unresolved("the ProductManifest declares no identity.dimensions")
    rows = []
    for name in sorted(dimensions):
        value = dimensions[name]
        ref = _text(value.get("identity_ref")) if isinstance(value, Mapping) else None
        rows.append({"dimension": str(name), "identity_ref": ref or UNRESOLVED})
    return rows


def _node_facts(node: Mapping[str, Any] | None, kind: Any) -> dict[str, Any]:
    """The facts of the package this build made, or why there is none; worded for its kind."""
    if node is None:
        reason = (
            f"no {'node package' if kind == 'node' else 'package'} was built "
            "(repo-contracts compiles declared inputs only)"
        )
        return {
            "package": _unresolved(reason),
            "distribution": _unresolved(reason),
            "entrypoint": _unresolved(reason),
            "target_binding": _unresolved(reason),
            "binding_rules": _unresolved(reason),
            "realized": _unresolved(reason),
        }
    distribution = node.get("distribution")
    name = (
        _text(distribution.get("name")) if isinstance(distribution, Mapping) else None
    )
    version = (
        _text(distribution.get("version"))
        if isinstance(distribution, Mapping)
        else None
    )
    return {
        "package": _text(node.get("package"))
        or _unresolved("the node declares no package"),
        "distribution": f"{name} {version}"
        if name and version
        else _unresolved("the RepositorySpec declares no node distribution"),
        "entrypoint": node.get("entrypoint")
        or _unresolved(
            "the RepositorySpec declares no node_runtime construction graph"
        ),
        "target_binding": _text(node.get("target_binding"))
        or _unresolved("no target binding"),
        "binding_rules": _strings(node.get("binding_rules"))
        or _unresolved("the target binding declares no rules"),
        "realized": "false (requires a final conformance receipt from l9-conformance)",
    }


def document_facts(
    *,
    repository: Mapping[str, Any],
    topology: Mapping[str, Any],
    manifest: Mapping[str, Any],
    kind_entry: Mapping[str, Any] | None,
    coordinate: str,
    sources: Mapping[str, str],
    upstream: str | None,
    contracts: Sequence[Mapping[str, str]],
    emitted: Sequence[str],
    node: Mapping[str, Any] | None,
) -> dict[str, Any]:
    """The compiled facts every document renders from; each one declared or ``unresolved``."""
    kind = _get(manifest, "product.kind")
    spec = "the RepositorySpec"
    product = "the ProductTopology"
    return {
        "identity": {
            "repository": coordinate,
            "name": _declared_text(repository, "repository.name", spec),
            "product_ref": _declared_text(
                manifest, "product.id", "the ProductManifest"
            ),
            "semantic_owner": _declared_text(
                manifest, "identity.semantic_owner", "the ProductManifest"
            ),
            "kind": _declared_text(manifest, "product.kind", "the ProductManifest"),
            "archetype_ref": _declared_text(
                manifest, "product.archetype_ref", "the ProductManifest"
            ),
            "dimensions": _identity_dimensions(manifest),
        },
        "status": {
            "repository": _declared_text(repository, "repository.status", spec),
            "product": _declared_text(topology, "product.status", product),
            "lifecycle": _declared_list(
                manifest, "lifecycle.applicable_state_refs", "the ProductManifest"
            ),
            "authority_status": "candidate_not_admitted",
        },
        "mission": {
            "summary": _declared_text(repository, "mission.summary", spec),
            "repository_responsibility": _declared_text(
                repository, "mission.repository_responsibility", spec
            ),
            "purpose": _declared_text(topology, "purpose.statement", product),
            "primary_responsibility": _declared_text(
                topology, "purpose.primary_responsibility", product
            ),
        },
        "capabilities": [
            str(_text(c.get("capability_ref")))
            for c in _get(manifest, "capabilities.provides") or []
            if isinstance(c, Mapping) and _text(c.get("capability_ref"))
        ]
        or _unresolved("the ProductManifest declares no capabilities.provides"),
        "actions": _actions(manifest),
        "consequential_actions": _declared_list(
            manifest, "effects.consequential_operations", "the ProductManifest"
        ),
        "forbidden_actions": _strings(_get(manifest, "interfaces.forbidden_actions"))
        or [],
        "forbidden_adapters": _strings(_get(manifest, "adapters.forbidden")) or [],
        "ports": _ports(manifest),
        "adapters": _adapters(manifest),
        "gate": {
            "kind_law": _kind_law(kind_entry, kind),
            "hard_constraints": _constraints(
                manifest, "requirements.hard_constraints", "the ProductManifest"
            ),
            "identity_bindings": [
                {
                    "dimension": _text(b.get("dimension")) or UNRESOLVED,
                    "source": _text(b.get("source")) or UNRESOLVED,
                    "rule": _text(b.get("rule")) or UNRESOLVED,
                }
                for b in _get(manifest, "identity.bindings") or []
                if isinstance(b, Mapping)
            ],
        },
        "execution": _execution(repository),
        "ci": {
            "core_owned": ["Makefile", ".l9/repo-workflow.json", "requirements-ci.txt"],
            "facade_source": _declared_text(
                repository,
                "commands.repository_execution.facade_source",
                spec,
            ),
            "ci_consumer": ".l9/ci.json"
            if ".l9/ci.json" in emitted
            else _unresolved("this build emits no .l9/ci.json"),
        },
        "conformance": {
            "required_classes": _declared_list(
                manifest, "conformance.required_classes", "the ProductManifest"
            ),
            "final_conformance_required": _get(
                manifest, "conformance.final_conformance_required"
            )
            is True,
        },
        "ownership": {
            "owns": _declared_list(repository, "ownership.owns", spec),
            "does_not_own": _declared_list(repository, "ownership.does_not_own", spec),
            "product_does_not_own": _declared_list(
                topology, "boundary.does_not_own", product
            ),
            "non_goals": _declared_list(topology, "purpose.non_goals", product),
        },
        "authority": {
            "order": _declared_list(repository, "authority_order", spec),
            "binding_rules": _declared_list(repository, "product_binding.rules", spec),
            "sources": [
                {"input": key, "path": sources[key]}
                for key in (
                    "product_topology",
                    "repository_spec",
                    "workflow_spec",
                    "authority_lock",
                )
                if key in sources
            ],
            "upstream": upstream
            or _unresolved("the authority lock declares no source repository"),
        },
        "contracts": [{"path": c["path"], "schema": c["schema"]} for c in contracts],
        "node": _node_facts(node, kind),
    }


# ─────────────────────────────────────────────────────────────────────────────
# Rendering
# ─────────────────────────────────────────────────────────────────────────────


def _v(value: Any) -> str:
    if _is_unresolved(value):
        return f"`{UNRESOLVED}`: {value[UNRESOLVED]}"
    if isinstance(value, bool):
        return "true" if value else "false"
    return f"`{value}`" if _CODE.fullmatch(str(value)) else str(value)


_CODE = re.compile(r"[A-Za-z0-9_.:/@\-#+]+")


def _bullets(value: Any, *, code: bool = True) -> list[str]:
    if _is_unresolved(value):
        return [f"- {_v(value)}"]
    if not value:
        return ["- none declared"]
    return [f"- `{v}`" if code else f"- {v}" for v in value]


def _table(headers: Sequence[str], rows: Any, keys: Sequence[str]) -> list[str]:
    if _is_unresolved(rows):
        return [f"- {_v(rows)}"]
    if not rows:
        return ["- none declared"]
    lines = [
        "| " + " | ".join(headers) + " |",
        "|" + "|".join(" --- " for _ in headers) + "|",
    ]
    for row in rows:
        lines.append(
            "| "
            + " | ".join(
                f"`{UNRESOLVED}`" if row[k] == UNRESOLVED else f"`{row[k]}`"
                for k in keys
            )
            + " |"
        )
    return lines


def _header(document: str, facts: Mapping[str, Any]) -> list[str]:
    binding = cited_binding(facts["identity"]["kind"])
    return [
        f"{HEADER_MARKER} schema={COMPILED_DOCUMENTS_SCHEMA} document={document} "
        f"generator=l9-semantic-compiler binding={binding} "
        f"authority_status=candidate_not_admitted -->",
        f"<!-- Compiled from the {'node' if facts['identity']['kind'] == 'node' else 'product'}'s "
        "semantic inputs. Do not edit: a hand edit outside the "
        "product-prose region is drift. Regenerate with l9-semantic-compiler. -->",
    ]


def _prose(document: str, prose: Mapping[str, Mapping[str, str]]) -> list[str]:
    region = prose.get(document)
    if region is None:
        return []
    return [
        f"{PROSE_BEGIN} source={region['source']} digest={region['digest']} -->",
        region["text"],
        PROSE_END,
        "",
    ]


def _title(facts: Mapping[str, Any]) -> str:
    name = facts["identity"]["name"]
    return name if isinstance(name, str) else facts["identity"]["repository"]


def _status_lines(facts: Mapping[str, Any]) -> list[str]:
    status = facts["status"]
    return [
        f"- Repository status: {_v(status['repository'])} (RepositorySpec `repository.status`)",
        f"- Product status: {_v(status['product'])} (ProductTopology `product.status`)",
        _binding_status_line(facts["identity"]["kind"], status["authority_status"]),
        f"- Realized: {_v(facts['node']['realized'])}",
    ]


def _binding_status_line(kind: Any, authority_status: Any) -> str:
    if kind == "node":
        return (
            f"- Generated artifacts: `{authority_status}` until a `.github` binding "
            f"admits `{NODE_BIRTH_BINDING}`"
        )
    return (
        f"- Generated artifacts: `{authority_status}`; binding {UNRESOLVED_BINDING}: "
        f"{binding_unresolved_reason(kind)}"
    )


def _identity_lines(facts: Mapping[str, Any]) -> list[str]:
    i = facts["identity"]
    return [
        f"- Repository: {_v(i['repository'])}",
        f"- Product: {_v(i['product_ref'])}",
        f"- Semantic owner: {_v(i['semantic_owner'])}",
        f"- Product kind: {_v(i['kind'])}",
        f"- Archetype: {_v(i['archetype_ref'])}",
    ]


def _phases_heading(facade: Any, rules: Mapping[str, Any] | None) -> str:
    """Documents without operating rules keep the fixed heading they were compiled with."""
    if rules is None:
        return "## Execution phases (make-v1)"
    known = "" if _is_unresolved(facade) else f" ({facade})"
    return f"## Execution phases{known}"


def _execution_lines(facts: Mapping[str, Any]) -> list[str]:
    e = facts["execution"]
    lines = [
        f"- Facade: {_v(e['facade'])} (Core-generated `Makefile`; never hand-edited)",
        f"- Implementation: {_v(e['implementation'])}",
    ]
    if _is_unresolved(e["phases"]):
        lines.append(f"- Phases: {_v(e['phases'])}")
    else:
        lines += [f"- `make {p['phase']}` -> `{p['leaf']}`" for p in e["phases"]]
    lines.append(f"- Repository-semantic validate command: {_v(e['validate'])}")
    return lines


def _ci_lines(facts: Mapping[str, Any]) -> list[str]:
    ci = facts["ci"]
    return [
        "- CI is owned by Core; this repository implements only the `repo-*` leaves the "
        "facade routes to.",
        f"- {_CORE_NOTE}: " + ", ".join(f"`{p}`" for p in ci["core_owned"]),
        f"- Facade source: {_v(ci['facade_source'])}",
        f"- CI consumer metadata: {_v(ci['ci_consumer'])}",
    ]


def _gate_lines(facts: Mapping[str, Any]) -> list[str]:
    gate = facts["gate"]
    law = gate["kind_law"]
    kind = facts["identity"]["kind"]
    lines = [
        f"ProductKind `{kind}` (pinned `.github` ProductKind catalog) requires:"
        if isinstance(kind, str)
        else "ProductKind requires:",
        *_bullets(law["requires"]),
        "",
        "and forbids:",
        *_bullets(law["forbidden"]),
        "",
        "Required architecture patterns:",
        *_bullets(law["required_patterns"]),
        "",
        "Product hard constraints (ProductManifest `requirements.hard_constraints`):",
        *_bullets(gate["hard_constraints"], code=False),
    ]
    if gate["identity_bindings"]:
        lines += [
            "",
            "Runtime identity bindings (ProductManifest `identity.bindings`):",
        ]
        lines += [
            f"- `{b['dimension']}` from {b['source']}: {b['rule']}"
            for b in gate["identity_bindings"]
        ]
    node = facts["node"]
    if _is_unresolved(node["target_binding"]):
        lines += ["", f"Target binding: {_v(node['target_binding'])}"]
    else:
        lines += [
            "",
            f"Target binding {_v(node['target_binding'])} rules:",
            *_bullets(node["binding_rules"]),
        ]
    return lines


def _contracts_lines(facts: Mapping[str, Any]) -> list[str]:
    return [f"- `{c['path']}` (`{c['schema']}`)" for c in facts["contracts"]] or [
        "- none emitted"
    ]


def _ownership_lines(facts: Mapping[str, Any]) -> list[str]:
    o = facts["ownership"]
    return [
        "Owns (RepositorySpec `ownership.owns`):",
        *_bullets(o["owns"]),
        "",
        "Does not own (RepositorySpec `ownership.does_not_own`):",
        *_bullets(o["does_not_own"]),
        "",
        "Product boundary does not own (ProductTopology `boundary.does_not_own`):",
        *_bullets(o["product_does_not_own"], code=False),
    ]


def _provenance_lines(facts: Mapping[str, Any]) -> list[str]:
    a = facts["authority"]
    lines = [
        "This file is derived from the inputs below and restates no product meaning of its own. "
        "Where it and they disagree, they win.",
        "",
    ]
    lines += [f"- {s['input']}: `{s['path']}`" for s in a["sources"]]
    lines.append(f"- Upstream semantic authority: {_v(a['upstream'])}")
    return lines


def render_readme(facts: Mapping[str, Any], prose: Mapping[str, Any]) -> str:
    m = facts["mission"]
    lines = [
        *_header(README_FILE, facts),
        "",
        f"# {_title(facts)}",
        "",
        f"{_v(m['summary'])}",
        "",
        *_prose(README_FILE, prose),
        "## Status",
        "",
        *_status_lines(facts),
        "",
        "## Identity",
        "",
        *_identity_lines(facts),
        "",
        "## Purpose",
        "",
        f"{_v(m['purpose'])}",
        "",
        f"Primary responsibility: {_v(m['primary_responsibility'])}",
        "",
        "## Capabilities",
        "",
        *_bullets(facts["capabilities"]),
        "",
        "## Public actions",
        "",
        f"Gate and transport law: [{ARCHITECTURE_DOC_FILE}]({ARCHITECTURE_DOC_FILE}).",
        "",
        *_table(
            ("Action", "Request contract", "Result contract", "Effect class"),
            facts["actions"],
            ("id", "contract_ref", "result_contract_ref", "effect_class"),
        ),
        "",
        "Consequential actions:",
        *_bullets(facts["consequential_actions"]),
        "",
        "Forbidden actions (never registered):",
        *_bullets(facts["forbidden_actions"]),
        "",
        "## Running",
        "",
        f"- Package: {_v(facts['node']['package'])}",
        f"- Distribution: {_v(facts['node']['distribution'])}",
        f"- Entrypoint: {_v(facts['node']['entrypoint'])}",
        "",
        *_execution_lines(facts),
        "",
        "## What this repository does not own",
        "",
        *_bullets(facts["ownership"]["does_not_own"]),
        "",
        "## Repository contracts",
        "",
        *_contracts_lines(facts),
        "",
        "## Provenance",
        "",
        *_provenance_lines(facts),
    ]
    return "\n".join(lines) + "\n"


def _compiled_scope(rules: Mapping[str, Any] | None) -> str:
    """Which root documents are compiled; operating rules can add ``CLAUDE.md`` to the four."""
    if rules is None:
        return "The compiled documents (`README.md`, `AGENTS.md`, `llm.txt`, `ARCHITECTURE.md`)"
    return "The compiled documents (each opens with an `l9:compiled-document` line)"


def render_agents(
    facts: Mapping[str, Any],
    prose: Mapping[str, Any],
    rules: Mapping[str, Any] | None = None,
) -> str:
    lines = [
        *_header(AGENTS_FILE, facts),
        "",
        f"# Agent contract: {_title(facts)}",
        "",
        *_prose(AGENTS_FILE, prose),
        *(render_operating_rules(rules) if rules is not None else []),
        "## Rules for agents",
        "",
        f"- {_compiled_scope(rules)} and "
        "every file listed under Repository contracts are compiler-owned: regenerate them, never "
        "edit them by hand.",
        "- Values marked `unresolved` are not determined by the inputs; never default or infer "
        "them.",
        "",
        "Product binding rules (RepositorySpec `product_binding.rules`):",
        *_bullets(facts["authority"]["binding_rules"]),
        "",
        "## Authority order",
        "",
        "RepositorySpec `authority_order`, highest first:",
        "",
        *_bullets(facts["authority"]["order"]),
        "",
        "## Identity and status",
        "",
        *_identity_lines(facts),
        *_status_lines(facts),
        "",
        "## Gate and transport law",
        "",
        *_gate_lines(facts),
        "",
        _phases_heading(facts["execution"]["facade"], rules),
        "",
        *_execution_lines(facts),
        "",
        "## CI ownership",
        "",
        *_ci_lines(facts),
        "",
        "## Ownership",
        "",
        *_ownership_lines(facts),
        "",
        render_agents_contracts_block(facts["contracts"]).rstrip("\n"),
    ]
    return "\n".join(lines) + "\n"


def render_claude(
    facts: Mapping[str, Any],
    prose: Mapping[str, Any],
    rules: Mapping[str, Any] | None = None,
) -> str:
    """``CLAUDE.md`` when operating rules name it (ADR-0011).

    ``claude`` carries the values of ``l9.binding/repository-agent-claude@1``, so nothing the plain
    projection states is lost.
    """
    claude = facts["claude"]
    lines = [
        *_header(CLAUDE_FILE, facts),
        "",
        f"# Claude contract: {_title(facts)}",
        "",
        *(render_operating_rules(rules) if rules is not None else []),
        "## Contract",
        "",
        f"- Product: {_v(facts['identity']['product_ref'])}",
        f"- Validation: {_v(facts['execution']['validate'])}",
        "",
        "This file is a projection. The projection itself never grants or decides:",
        *_bullets(claude["forbidden"], code=False),
        "",
        *_provenance_lines(facts),
    ]
    return "\n".join(lines) + "\n"


def render_architecture(facts: Mapping[str, Any], prose: Mapping[str, Any]) -> str:
    c = facts["conformance"]
    lines = [
        *_header(ARCHITECTURE_DOC_FILE, facts),
        "",
        f"# Architecture: {_title(facts)}",
        "",
        *_prose(ARCHITECTURE_DOC_FILE, prose),
        "## Identity",
        "",
        *_identity_lines(facts),
        "",
        "Identity dimensions (ProductManifest `identity.dimensions`):",
        "",
        *_table(
            ("Dimension", "Identity"),
            facts["identity"]["dimensions"],
            ("dimension", "identity_ref"),
        ),
        "",
        "## Lifecycle",
        "",
        *_status_lines(facts),
        "",
        "Applicable lifecycle states (ProductManifest `lifecycle.applicable_state_refs`):",
        *_bullets(facts["status"]["lifecycle"]),
        "",
        "## Ports",
        "",
        "Inbound:",
        "",
        *_table(
            ("Port", "Name", "Implementation"),
            facts["ports"]["inbound"],
            ("port_ref", "name", "implementation_ref"),
        ),
        "",
        "Outbound:",
        "",
        *_table(
            ("Port", "Name", "Implementation"),
            facts["ports"]["outbound"],
            ("port_ref", "name", "implementation_ref"),
        ),
        "",
        "## Adapters",
        "",
        *_table(
            ("Group", "Adapter", "Realizes port", "Implementation"),
            facts["adapters"],
            ("group", "adapter_ref", "realizes_port", "implementation_ref"),
        ),
        "",
        "Forbidden adapters (ProductManifest `adapters.forbidden`):",
        *_bullets(facts["forbidden_adapters"]),
        "",
        "## Gate and transport law",
        "",
        *_gate_lines(facts),
        "",
        "## Conformance",
        "",
        "Required conformance classes (ProductManifest `conformance.required_classes`):",
        *_bullets(c["required_classes"]),
        "",
        f"- Final conformance required before realization: {_v(c['final_conformance_required'])}",
        "",
        "## Boundaries",
        "",
        *_ownership_lines(facts),
        "",
        "Product non-goals (ProductTopology `purpose.non_goals`):",
        *_bullets(facts["ownership"]["non_goals"], code=False),
        "",
        "## Repository contracts",
        "",
        *_contracts_lines(facts),
        "",
        "## Provenance",
        "",
        *_provenance_lines(facts),
    ]
    return "\n".join(lines) + "\n"


def render_llm(facts: Mapping[str, Any], prose: Mapping[str, Any]) -> str:
    m = facts["mission"]
    i = facts["identity"]
    actions = facts["actions"]
    lines = [
        *_header(LLM_FILE, facts),
        "",
        f"# {_title(facts)}",
        "",
        f"> {_v(m['summary'])}",
        "",
        *_prose(LLM_FILE, prose),
        f"- repository: {_v(i['repository'])}",
        f"- product: {_v(i['product_ref'])}",
        f"- kind: {_v(i['kind'])}",
        f"- archetype: {_v(i['archetype_ref'])}",
        f"- repository status: {_v(facts['status']['repository'])}",
        f"- product status: {_v(facts['status']['product'])}",
        "- kind requires: "
        + (
            _v(facts["gate"]["kind_law"]["requires"])
            if _is_unresolved(facts["gate"]["kind_law"]["requires"])
            else ", ".join(f"`{r}`" for r in facts["gate"]["kind_law"]["requires"])
        ),
        "",
        "## Actions",
        "",
    ]
    if _is_unresolved(actions):
        lines.append(f"- {_v(actions)}")
    else:
        lines += [
            f"- `{a['id']}`: `{a['contract_ref']}` -> `{a['result_contract_ref']}`"
            for a in actions
        ] or ["- none declared"]
    lines += [
        "",
        "## Documents",
        "",
        f"- [README.md]({README_FILE}): purpose, actions, running",
        f"- [ARCHITECTURE.md]({ARCHITECTURE_DOC_FILE}): ports, adapters, Gate law, conformance",
        f"- [AGENTS.md]({AGENTS_FILE}): agent rules, authority order, execution phases",
        "",
        "## Contracts",
        "",
        *_contracts_lines(facts),
    ]
    return "\n".join(lines) + "\n"


_RENDERERS = {
    README_FILE: render_readme,
    AGENTS_FILE: render_agents,
    LLM_FILE: render_llm,
    ARCHITECTURE_DOC_FILE: render_architecture,
}
_RULE_RENDERERS = {AGENTS_FILE: render_agents, CLAUDE_FILE: render_claude}


def document_payload(
    document: str,
    facts: Mapping[str, Any],
    prose: Mapping[str, Any],
    rules: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """The ``compiled-document`` TargetIR payload: the document name, its facts and its prose.

    ``operating_rules`` is present only when a declared rule names the document (ADR-0011).
    """
    region = prose.get(document)
    declared = (rules or {}).get(document)
    return {
        **({"operating_rules": dict(declared)} if declared is not None else {}),
        "schema": COMPILED_DOCUMENTS_SCHEMA,
        "document": document,
        "facts": dict(facts),
        "prose": {document: dict(region)} if region is not None else {},
    }


def render_compiled_document(payload: Mapping[str, Any]) -> bytes:
    """Render one ``compiled-document`` payload to its bytes (deterministic)."""
    document = payload.get("document")
    renderer = _RENDERERS.get(str(document))
    rules = payload.get("operating_rules")
    if rules is not None:
        renderer = _RULE_RENDERERS.get(str(document))
    if renderer is None or payload.get("schema") != COMPILED_DOCUMENTS_SCHEMA:
        raise ValueError(f"not a compiled document payload: {document!r}")
    text = renderer(
        payload["facts"],
        payload.get("prose") or {},
        *([rules] if rules is not None else []),
    )
    if text.count(BLOCK_BEGIN) > 1:
        raise ValueError("compiled document holds more than one contracts block")
    return text.encode("utf-8")

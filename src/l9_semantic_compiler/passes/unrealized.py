"""Everything a product declares that a build does not realize, in one report (docs/adr/0040).

``residual_obligations`` counts what the lowering of the workflow leaves open, and nothing else. A build
could therefore say ``total: 0`` beside ports that answer nothing and sources no pass read. This report
keeps five lists apart, each with the coordinates of its entries:

``unread_sources``      an authoritative source whose content no pass of the command used
``unread_sections``     a block of the topology, the RepositorySpec or the WorkflowSpec no pass interprets
``unbound_operations``  an operation nothing realizes: open in the ImplementationIR, or answered as unavailable
``open_obligations``    what the WorkflowSpec leaves to the product, and any other open obligation
``provider_gaps``       a port or adapter without a provider, or a required capability nobody provides

A list that could not be computed says why and has no count. Then there is no total either, so ``0`` is
only written when every list was looked at. ``unbound_operations`` then names what is known already, or says
that nothing is, and is complete in neither case. One fact can stand in two lists: a port without a provider is
a gap, and each of its operations is unbound.

It is a report. It decides nothing, and it changes no file, status or exit code.
"""

from __future__ import annotations

import posixpath
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from ..engine.source_reads import SourceReads

SCHEMA = "l9.semantic-compiler.unrealized-declarations/v1"
LISTS = (
    "unread_sources",
    "unread_sections",
    "unbound_operations",
    "open_obligations",
    "provider_gaps",
)
STOPPED = "the command stopped before every pass ran"
NONE_KNOWN = "no declared port realization says so of an operation; the others were not looked at"
NOTHING_READ = "a declared port realization is refused, not current or not readable, so none was read"

# The top-level blocks some pass of this compiler interprets. Any other declared block is reported, so a
# block a later Foundation adds is never passed over in silence. tests/test_unrealized_block_lists.py compares
# both lists with the blocks the source of the passes reads.
READ_TOPOLOGY = frozenset(
    {
        *("schema", "product", "identity", "purpose", "boundary", "requirements"),
        *("capabilities", "consumption", "deployment", "contracts", "architecture"),
        *("interfaces", "ports", "adapters", "relationships", "bindings", "providers"),
        *("communication", "state", "runtime", "security", "effects", "admission"),
        *("lifecycle", "conformance", "distribution", "technology", "build"),
        *("provenance", "unknowns"),
    }
)
READ_REPOSITORY = frozenset(
    {
        *("schema", "repository", "product_binding", "mission", "ownership"),
        *("authority_order", "capabilities", "commands"),
        *("source_surfaces", "repository_structure", "packaging", "node_runtime"),
        *("port_realizations", "projection_compilation", "provenance", "unknowns"),
        *("deployment", "local_call_module"),
    }
)


def _mapping(value: Any) -> Mapping[str, Any]:
    return value if isinstance(value, Mapping) else {}


def _entries(value: Any) -> list[Mapping[str, Any]]:
    return (
        [e for e in value if isinstance(e, Mapping)] if isinstance(value, list) else []
    )


def _says_nothing(value: Any) -> bool:
    return value is None or value in ({}, [], "")


def _strings(value: Any) -> set[str]:
    """Every text anywhere in *value*."""
    found: set[str] = set()
    pending = [value]
    while pending:
        node = pending.pop()
        if isinstance(node, str):
            found.add(node)
        elif isinstance(node, Mapping):
            pending.extend(node.values())
        elif isinstance(node, list):
            pending.extend(node)
    return found


def unread_sources(
    topology: Mapping[str, Any],
    repository: Mapping[str, Any],
    reads: SourceReads,
    repo_root: Path,
    digest_bound: Mapping[str, str] | None,
) -> list[dict[str, Any]]:
    """Every declared source whose content was not used, and whether its digest at least was bound."""
    groups = _mapping(_mapping(repository.get("source_surfaces")).get("authoritative"))
    for_conformance = _strings(topology.get("conformance"))
    found = []
    for group, entries in groups.items():
        for index, entry in enumerate(entries if isinstance(entries, list) else []):
            path = entry.get("path") if isinstance(entry, Mapping) else None
            if not isinstance(path, str) or not path or reads.covers(repo_root / path):
                continue
            coordinate = entry.get("coordinate")
            found.append(
                {
                    "path": posixpath.normpath(path),
                    "semantic_role": entry.get("semantic_role"),
                    **({"coordinate": coordinate} if coordinate is not None else {}),
                    "declared_at": f"repository-spec#source_surfaces.authoritative.{group}[{index}]",
                    "digest_bound": isinstance(coordinate, str)
                    and coordinate in (digest_bound or {}),
                    # birth-closure reads what topology.conformance names; no other command does.
                    **(
                        {"read_by": "birth-closure"}
                        if isinstance(coordinate, str) and coordinate in for_conformance
                        else {}
                    ),
                }
            )
    return found


def unread_sections(
    topology: Mapping[str, Any],
    repository: Mapping[str, Any],
    workflow_lowering: Mapping[str, Any],
) -> list[dict[str, Any]]:
    """Every declared block no pass interprets, by document."""
    return [
        *(
            {"document": name, "section": key}
            for name, document, read in (
                ("product-topology", topology, READ_TOPOLOGY),
                ("repository-spec", repository, READ_REPOSITORY),
            )
            for key, value in document.items()
            if key not in read and not _says_nothing(value)
        ),
        *(
            {
                "document": "workflow-spec",
                "section": section,
                # Its witnesses are the declared witness suite (docs/adr/0034).
                **({"read_by": "birth-closure"} if section == "validation" else {}),
            }
            for section in workflow_lowering["sections_not_covered"]
        ),
    ]


def _open_by_kind(ir: Mapping[str, Any]) -> dict[str, list[dict[str, Any]]]:
    """The unresolved entries of *ir* as operations, provider places and everything else."""
    interfaces = _mapping(ir.get("interfaces"))
    operations = {e.get("action_ref") for e in _entries(interfaces.get("actions"))} | {
        e.get("id") for e in _entries(interfaces.get("public_programmatic_surfaces"))
    }
    kinds: dict[Any, str] = {}
    for kind, key in (("port", "port_ref"), ("adapter", "adapter_ref")):
        kinds |= {e.get(key): kind for e in _entries(ir.get(f"{kind}s"))}
    found: dict[str, list[dict[str, Any]]] = {
        "operation": [],
        "provider": [],
        "other": [],
    }
    for entry in _entries(ir.get("unresolved")):
        ref = entry.get("obligation_ref")
        record = {"ref": ref, "reason": entry.get("reason")}
        if ref in operations:
            found["operation"].append({"operation": ref, "reason": entry.get("reason")})
        elif ref in kinds:
            found["provider"].append({"kind": kinds[ref], **record})
        else:
            found["other"].append(record)
    return found


def _unavailable(realizations: Sequence[Mapping[str, Any]]) -> list[Mapping[str, Any]]:
    return [r for r in realizations if r.get("unbound_operations")]


def _unavailable_operations(
    realizations: Sequence[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    """Every operation a declared port realization answers as unavailable."""
    return [
        {
            "operation": operation,
            "port_ref": record["port_ref"],
            "declared_at": _mapping(record.get("document")).get("path"),
            "reason": record.get("reason"),
        }
        for record in _unavailable(realizations)
        for operation in record["unbound_operations"]
    ]


def _known_unbound(
    ir: Mapping[str, Any] | None, realizations: Sequence[Mapping[str, Any]] | None
) -> dict[str, Any]:
    """What is known of the unbound operations although the list is not computed."""
    known = [
        *(_open_by_kind(ir)["operation"] if ir is not None else ()),
        *_unavailable_operations(realizations or ()),
    ]
    if not known:
        return {"none_known": NOTHING_READ if realizations is None else NONE_KNOWN}
    # What is known comes from the ImplementationIR alone then, and the list says so.
    unread = {"realizations_not_read": NOTHING_READ} if realizations is None else {}
    return {"complete": False, "known": known, **unread}


def unrealized_declarations(
    *,
    command: str,
    topology: Mapping[str, Any],
    repository: Mapping[str, Any],
    repo_root: Path,
    reads: SourceReads | None,
    digest_bound: Mapping[str, str] | None,
    workflow_lowering: Mapping[str, Any] | None,
    ir: Mapping[str, Any] | None,
    residuals: Mapping[str, Any] | None,
    realizations: Sequence[Mapping[str, Any]] | None,
    capabilities: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """The report of one command. An input that is None is one the command did not get to."""
    lists: dict[str, list[dict[str, Any]] | None] = dict.fromkeys(LISTS)
    if reads is not None:
        lists["unread_sources"] = unread_sources(
            topology, repository, reads, repo_root, digest_bound
        )
    if workflow_lowering is not None:
        lists["unread_sections"] = unread_sections(
            topology, repository, workflow_lowering
        )
    if ir is not None:
        opened = _open_by_kind(ir)
        if residuals is not None:
            lists["open_obligations"] = [
                *(
                    {
                        "id": entry["id"],
                        "kind": entry["kind"],
                        "declared_at": f"workflow-spec#{entry.get('field')}",
                    }
                    for entry in residuals["residual_obligations"]
                ),
                *opened["other"],
            ]
        if realizations is not None:
            unavailable = _unavailable(realizations)
            lists["unbound_operations"] = [
                *opened["operation"],
                *_unavailable_operations(realizations),
            ]
            lists["provider_gaps"] = [
                *opened["provider"],
                *(
                    {
                        "kind": "port",
                        "ref": record["port_ref"],
                        "reason": record.get("reason"),
                    }
                    for record in unavailable
                ),
                *(
                    {
                        "kind": "capability",
                        "ref": need["capability_ref"],
                        "reason": "no consumed package provides it",
                    }
                    for need in capabilities
                    if need.get("provided_by") is None
                ),
            ]
    missing = [name for name in LISTS if lists[name] is None]
    return {
        "schema": SCHEMA,
        "command": command,
        **{
            name: {
                "computed": False,
                "reason": STOPPED,
                **(
                    _known_unbound(ir, realizations)
                    if name == "unbound_operations"
                    else {}
                ),
            }
            if entries is None
            else {"computed": True, "count": len(entries), "entries": entries}
            for name, entries in lists.items()
        },
        **(
            {"not_computed": missing}
            if missing
            else {"total": sum(len(entries or ()) for entries in lists.values())}
        ),
    }


__all__ = [
    "LISTS",
    "READ_REPOSITORY",
    "READ_TOPOLOGY",
    "SCHEMA",
    "unread_sections",
    "unread_sources",
    "unrealized_declarations",
]

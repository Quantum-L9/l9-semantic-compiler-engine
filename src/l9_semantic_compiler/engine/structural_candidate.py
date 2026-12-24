"""The unadmitted ``l9.binding/json-schema-2020-12@2`` authority, under its named gate only.

The structural-requirements schema and the binding are Foundation candidates. They are read from git
objects at one exact revision, never from a working tree, and only these two catalogs are read: any
other difference at that revision is not consumed. Nothing compiled under the gate is admitted.
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ..passes.enforcing_json_schema import (
    ENFORCING_JSON_SCHEMA_TARGET,
    JSON_SCHEMA_2_BINDING,
    JSON_SCHEMA_IR,
    require_enforcing_binding,
)
from ..passes.structural_requirements import (
    STRUCTURAL_REQUIREMENTS_ARTIFACT,
    STRUCTURAL_REQUIREMENTS_SCHEMA,
    consumed_grammar,
    require_implemented_grammar,
)
from .candidate_authority import safe_candidate_blob_at, strict_candidate_preflight
from .canonical import digest
from .errors import InvalidRequest, InvalidSpec, TargetBindingMissing
from .registry import _GitObjectStore

JSON_SCHEMA_2_PENDING_ADMISSION_GATE = (
    "l9.semantic-compiler.gate/json-schema-2-pending-foundation-admission@1"
)
JSON_SCHEMA_2_PENDING_ADMISSION = "JSON_SCHEMA_2_PENDING_ADMISSION"
_SCHEMA_CATALOG = "semantics/structural_requirements_ir.schema.yaml"
_BINDING_CATALOG = "semantics/binding_catalog.yaml"
_BINDING_CATALOG_ID = "l9.binding-catalog/global@1"
_REVISION = re.compile(r"[0-9a-f]{40}\Z")


@dataclass(frozen=True)
class StructuralCandidate:
    """The candidate grammar and binding, with the label every output carries."""

    schema: Mapping[str, Any]
    binding: Mapping[str, Any]
    label: dict[str, Any]

    def local_binding(self) -> dict[str, Any]:
        """The binding as the local registry holds one; the catalog entry travels unchanged.

        What a keyword enforces is stated by the entry and by the grammar of its source IR, so both
        are in the binding definition: a change of either reaches every stage input, the incremental
        snapshot and the receipt.
        """
        return {
            "id": JSON_SCHEMA_2_BINDING,
            "source_ir": STRUCTURAL_REQUIREMENTS_SCHEMA,
            "target_ir": JSON_SCHEMA_IR,
            "target": ENFORCING_JSON_SCHEMA_TARGET,
            "catalog_entry": dict(self.binding),
            "source_grammar_digest": digest(consumed_grammar(self.schema)),
        }


def _catalog(
    store: _GitObjectStore, tree: str, path: str
) -> tuple[dict[str, Any], dict[str, Any]]:
    raw = safe_candidate_blob_at(store, tree, path)
    document = strict_candidate_preflight(path, raw)
    if not isinstance(document, dict):
        raise InvalidSpec(
            "candidate catalog is not a mapping", diagnostics={"catalog": path}
        )
    try:
        semantic_digest = digest(document)
    except TypeError as exc:
        raise InvalidSpec(
            "candidate catalog holds a value that is not JSON",
            diagnostics={"catalog": path, "reason": str(exc)},
        ) from exc
    record = {
        "catalog": path,
        "artifact_id": document.get("artifact_id"),
        "sha256": "sha256:" + hashlib.sha256(raw).hexdigest(),
        "semantic_digest": semantic_digest,
        "authority_status": "candidate",
    }
    return document, record


def structural_candidate(
    *, gate: Any, authority_root: str | Path | None, candidate_revision: Any
) -> StructuralCandidate:
    """Read the candidate at an exact revision; an unknown gate or a partial request is refused."""
    if gate != JSON_SCHEMA_2_PENDING_ADMISSION_GATE:
        raise InvalidRequest(
            f"unknown pending-admission gate for {JSON_SCHEMA_2_BINDING}",
            diagnostics={
                "gate": gate,
                "expected": JSON_SCHEMA_2_PENDING_ADMISSION_GATE,
            },
        )
    if (
        authority_root is None
        or not isinstance(candidate_revision, str)
        or not _REVISION.match(candidate_revision)
    ):
        raise InvalidRequest(
            "the candidate is read only from an authority root at an exact revision",
            diagnostics={
                "authority_root": authority_root is not None,
                "candidate_revision": candidate_revision,
            },
        )
    store = _GitObjectStore(Path(authority_root))
    tree = store.commit_tree(candidate_revision)
    schema, schema_record = _catalog(store, tree, _SCHEMA_CATALOG)
    const = ((schema.get("properties") or {}).get("schema") or {}).get("const")
    if (
        schema.get("artifact_id") != STRUCTURAL_REQUIREMENTS_ARTIFACT
        or const != STRUCTURAL_REQUIREMENTS_SCHEMA
    ):
        raise InvalidSpec(
            f"candidate schema is not {STRUCTURAL_REQUIREMENTS_ARTIFACT}",
            diagnostics={
                "artifact_id": schema.get("artifact_id"),
                "schema_const": const,
            },
        )
    require_implemented_grammar(schema)
    catalog, binding_record = _catalog(store, tree, _BINDING_CATALOG)
    if catalog.get("artifact_id") != _BINDING_CATALOG_ID:
        raise InvalidSpec(
            "candidate binding catalog is not the canonical binding catalog",
            diagnostics={"artifact_id": catalog.get("artifact_id")},
        )
    entries = [
        entry
        for entry in catalog.get("bindings") or []
        if isinstance(entry, dict) and entry.get("id") == JSON_SCHEMA_2_BINDING
    ]
    if len(entries) != 1:
        raise TargetBindingMissing(
            f"{JSON_SCHEMA_2_BINDING} is not one entry at the candidate revision",
            diagnostics={"entries": len(entries), "revision": candidate_revision},
        )
    require_enforcing_binding(entries[0])
    label = {
        "gate": JSON_SCHEMA_2_PENDING_ADMISSION_GATE,
        "status": JSON_SCHEMA_2_PENDING_ADMISSION,
        "admitted": False,
        "operational_realization": "not_claimed",
        "candidate_authority_revision": candidate_revision,
        "candidate_catalogs": [schema_record, binding_record],
        "binding_digest": digest(entries[0]),
    }
    return StructuralCandidate(schema, entries[0], label)

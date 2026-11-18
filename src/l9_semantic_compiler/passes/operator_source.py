"""Receipts for operator-scoped sources.

This path does not call CanonicalAuthority.resolve_source. A source that is
marked canonical, or that is already a canonical registry entry, is refused.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import yaml

CONTRACT_REL = "semantics/operator_source_contract.yaml"
REGISTRY_REL = "semantics/canonical_sources.yaml"
ARTIFACT_ID = "l9.compiler/operator-source@1"
RECEIPT_SCHEMA = "l9.operator-source-receipt/v1"


class OperatorSourceError(Exception):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def _load(path: Path) -> dict[str, Any]:
    document = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(document, dict):
        raise OperatorSourceError("CONTRACT_SHAPE")
    return document


def _registered_canonical(root: Path, relative: str) -> bool:
    registry = _load(root / REGISTRY_REL)
    sources = registry.get("sources")
    if not isinstance(sources, list):
        raise OperatorSourceError("REGISTRY_SHAPE")
    for entry in sources:
        if not isinstance(entry, dict):
            continue
        if entry.get("path") == relative and entry.get("canonical") is True:
            return True
    return False


def emit_operator_receipt(root: Path, source_class: str) -> bytes:
    """Return the canonical receipt bytes for one operator source class."""
    contract = _load(root / CONTRACT_REL)
    if contract.get("canonical") is not False:
        raise OperatorSourceError("CONTRACT_CANONICAL")
    if contract.get("artifact_id") != ARTIFACT_ID:
        raise OperatorSourceError("CONTRACT_ID")
    if contract.get("not_global_semantic_law") is not True:
        raise OperatorSourceError("GLOBAL_FLAG")
    classes = contract.get("source_classes")
    declared = classes.get(source_class) if isinstance(classes, dict) else None
    if not isinstance(declared, dict):
        raise OperatorSourceError("UNKNOWN_SOURCE_CLASS")
    if declared.get("canonical") is not False:
        raise OperatorSourceError("SOURCE_MARKED_CANONICAL")
    relative = declared.get("operator_artifact")
    if not isinstance(relative, str) or relative.startswith("semantics/"):
        raise OperatorSourceError("ARTIFACT_PATH")
    if _registered_canonical(root, relative):
        raise OperatorSourceError("REGISTERED_CANONICAL")
    artifact = root / relative
    if not artifact.is_file():
        raise OperatorSourceError("ARTIFACT_MISSING")
    digest = "sha256:" + hashlib.sha256(artifact.read_bytes()).hexdigest()
    body = {
        "artifact_id": ARTIFACT_ID,
        "authority_class": "operator_scoped",
        "not_global_semantic_law": True,
        "schema": RECEIPT_SCHEMA,
        "source_class": source_class,
        "source_digest": digest,
        "source_path": relative,
    }
    return (
        json.dumps(body, sort_keys=True, separators=(",", ":")).encode("utf-8") + b"\n"
    )

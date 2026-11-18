"""Operator-scoped receipts stay out of the global canonical registry."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest
import yaml

from l9_semantic_compiler.passes.operator_source import (
    OperatorSourceError,
    emit_operator_receipt,
)

DOCTRINE = b"operator-doctrine-bytes\n"


def _tree(root: Path, *, register: bool) -> None:
    semantics = root / "semantics"
    strategy = root / "strategy"
    semantics.mkdir()
    strategy.mkdir()
    (strategy / "OPERATOR_DOCTRINE.yaml").write_bytes(DOCTRINE)
    contract = {
        "schema": "l9.operator-source-contract/v1",
        "artifact_id": "l9.compiler/operator-source@1",
        "canonical": False,
        "not_global_semantic_law": True,
        "source_classes": {
            "operator_doctrine": {
                "operator_artifact": "strategy/OPERATOR_DOCTRINE.yaml",
                "canonical": False,
            }
        },
    }
    (semantics / "operator_source_contract.yaml").write_text(
        yaml.safe_dump(contract), encoding="utf-8"
    )
    sources = []
    if register:
        sources.append(
            {
                "id": "l9.source/operator-doctrine@1",
                "path": "strategy/OPERATOR_DOCTRINE.yaml",
                "canonical": True,
            }
        )
    (semantics / "canonical_sources.yaml").write_text(
        yaml.safe_dump({"sources": sources}), encoding="utf-8"
    )


def test_operator_receipt_names_the_source_and_is_not_canonical(tmp_path: Path) -> None:
    _tree(tmp_path, register=False)
    raw = emit_operator_receipt(tmp_path, "operator_doctrine")
    receipt = json.loads(raw)
    assert receipt["authority_class"] == "operator_scoped"
    assert receipt["not_global_semantic_law"] is True
    assert receipt["source_path"] == "strategy/OPERATOR_DOCTRINE.yaml"
    assert receipt["source_digest"] == "sha256:" + hashlib.sha256(DOCTRINE).hexdigest()
    assert "canonical_sources" not in receipt


def test_canonical_registration_is_rejected(tmp_path: Path) -> None:
    _tree(tmp_path, register=True)
    with pytest.raises(OperatorSourceError) as caught:
        emit_operator_receipt(tmp_path, "operator_doctrine")
    assert caught.value.code == "REGISTERED_CANONICAL"


def test_marked_canonical_source_class_is_rejected(tmp_path: Path) -> None:
    _tree(tmp_path, register=False)
    path = tmp_path / "semantics" / "operator_source_contract.yaml"
    document = yaml.safe_load(path.read_text(encoding="utf-8"))
    document["source_classes"]["operator_doctrine"]["canonical"] = True
    path.write_text(yaml.safe_dump(document), encoding="utf-8")
    with pytest.raises(OperatorSourceError) as caught:
        emit_operator_receipt(tmp_path, "operator_doctrine")
    assert caught.value.code == "SOURCE_MARKED_CANONICAL"

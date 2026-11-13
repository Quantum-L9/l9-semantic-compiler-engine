"""Coordinate -> file resolution for product-declared fixture cases and harness surfaces (candidate)."""

from __future__ import annotations

import os
from pathlib import Path

import pytest
import yaml

from l9_semantic_compiler.engine.canonical import digest, digest_bytes
from l9_semantic_compiler.engine.errors import (
    AmbiguousSemantics,
    RevisionMismatch,
    UnresolvedReference,
)
from l9_semantic_compiler.passes.declared_sources import resolve_declared_source

REF = "urn:example:fixtures:Cases:1.0"
BODY = b"schema: l9.fixture-ir/v1\n# authored\n"


def _repo(tmp_path: Path, *entries) -> dict:
    (tmp_path / "fixtures").mkdir()
    (tmp_path / "fixtures" / "cases.yaml").write_bytes(BODY)
    return {"source_surfaces": {"authoritative": {"fixtures": list(entries)}}}


def test_resolves_the_one_declaring_source_by_raw_bytes(tmp_path):
    repo = _repo(tmp_path, {"path": "fixtures/cases.yaml", "coordinate": REF})
    src = resolve_declared_source(
        repo, tmp_path, REF, expected_digest=digest_bytes(BODY), basis="raw_bytes"
    )
    assert (src.path, src.content) == ("fixtures/cases.yaml", BODY)


def test_semantic_basis_ignores_formatting(tmp_path):
    repo = _repo(tmp_path, {"path": "fixtures/cases.yaml", "coordinate": REF})
    expected = digest(yaml.safe_load(BODY))
    assert (
        resolve_declared_source(
            repo, tmp_path, REF, expected_digest=expected, basis="semantic"
        ).digest
        == expected
    )


def test_digest_mismatch_is_refused(tmp_path):
    repo = _repo(tmp_path, {"path": "fixtures/cases.yaml", "coordinate": REF})
    with pytest.raises(RevisionMismatch):
        resolve_declared_source(
            repo, tmp_path, REF, expected_digest=digest_bytes(b"x"), basis="raw_bytes"
        )


@pytest.mark.parametrize(
    "entries, error",
    [
        ((), UnresolvedReference),
        (
            ({"path": "fixtures/cases.yaml", "coordinate": "other"},),
            UnresolvedReference,
        ),
        (
            (
                {"path": "fixtures/cases.yaml", "coordinate": REF},
                {"path": "fixtures/cases.yaml", "coordinate": REF},
            ),
            AmbiguousSemantics,
        ),
        (({"path": "../cases.yaml", "coordinate": REF},), UnresolvedReference),
        (({"path": "fixtures/absent.yaml", "coordinate": REF},), UnresolvedReference),
        (({"path": "fixtures", "coordinate": REF},), UnresolvedReference),
    ],
)
def test_unresolvable_declarations_are_refused(tmp_path, entries, error):
    repo = _repo(tmp_path, *entries)
    with pytest.raises(error):
        resolve_declared_source(
            repo, tmp_path, REF, expected_digest=digest_bytes(BODY), basis="raw_bytes"
        )


def test_symlinked_source_and_unchosen_basis_are_refused(tmp_path):
    repo = _repo(tmp_path, {"path": "fixtures/link.yaml", "coordinate": REF})
    os.symlink(
        tmp_path / "fixtures" / "cases.yaml", tmp_path / "fixtures" / "link.yaml"
    )
    with pytest.raises(UnresolvedReference):
        resolve_declared_source(
            repo, tmp_path, REF, expected_digest=digest_bytes(BODY), basis="raw_bytes"
        )
    repo = {
        "source_surfaces": {
            "authoritative": {"f": [{"path": "fixtures/cases.yaml", "coordinate": REF}]}
        }
    }
    with pytest.raises(UnresolvedReference):
        resolve_declared_source(
            repo, tmp_path, REF, expected_digest=digest_bytes(BODY), basis="unchosen"
        )  # type: ignore[arg-type]

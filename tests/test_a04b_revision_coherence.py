"""A04b revision coherence: a historical replay is never current authority and never mixed.

``_pinned_catalog`` serves every lock-resolution path (product compilation without an authority
root, Stage 14 ``implementation_authority``, the kind and registry lookups). A catalog bound at the
current canonical revision resolves as current authority on its own; a catalog bound at a prior
(historical-replay) revision resolves only when every revision-bound source of the lock names that
same revision. ``implementation_authority`` is labelled with the revision its catalogs are bound at,
so a coherent historical lock is never reported as the current revision.

Every coordinate is read from the compiler's pin tables and every byte from the committed
``authority/admitted`` and ``authority/replay`` trees; nothing is invented.
"""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from l9_semantic_compiler.engine.errors import SemanticCompilerError
from l9_semantic_compiler.product.compiler import (
    _CANONICAL_AUTHORITY_REVISION,
    _CANONICAL_CATALOG_PINS,
    _HISTORICAL_REPLAY_CATALOG_PINS,
    _IMPLEMENTATION_AUTHORITY_CATALOGS,
    _lock_source_revision,
    _pinned_catalog,
    implementation_authority,
)

_ROOT = Path(__file__).resolve().parents[1]
_ADMITTED = _ROOT / "authority/admitted/.github"
_REPLAY = _ROOT / "authority/replay/dcd9d009"
_REPLAY_REV = "dcd9d0092740756c19ac681d399bd438409bdc52"
_UNPINNED_SOURCE = {"path": "canonical_sources.yaml", "blob_sha": "0" * 40}


def _source(tmp_path: Path, name: str, revision: str) -> dict:
    overrides = _HISTORICAL_REPLAY_CATALOG_PINS[_REPLAY_REV]
    if revision == _REPLAY_REV and name in overrides:
        _, blob_sha, semantic_digest = overrides[name]
        origin = _REPLAY / name
    else:
        _, blob_sha, semantic_digest = _CANONICAL_CATALOG_PINS[name]
        origin = _ADMITTED / name
    (tmp_path / name).write_bytes(origin.read_bytes())
    return {
        "blob_sha": blob_sha,
        "semantic_digest": semantic_digest,
        "source_revision": revision,
        "path": name,
    }


def _lock(tmp_path: Path, revisions: dict[str, str]) -> dict:
    sources = {name: _source(tmp_path, name, rev) for name, rev in revisions.items()}
    return {"authority": {"current_global_sources": sources}}


def _write(tmp_path: Path, lock: dict) -> Path:
    path = tmp_path / "semantics.lock.yaml"
    path.write_text(yaml.safe_dump(lock))
    return path


def _all(revision: str) -> dict[str, str]:
    return {name: revision for name in _CANONICAL_CATALOG_PINS}


# ── the lock's one revision ──────────────────────────────────────────────────


def test_coherent_lock_has_one_revision(tmp_path):
    assert _lock_source_revision(_lock(tmp_path, _all(_REPLAY_REV))) == _REPLAY_REV
    lock = _lock(tmp_path, _all(_CANONICAL_AUTHORITY_REVISION))
    assert _lock_source_revision(lock) == _CANONICAL_AUTHORITY_REVISION


def test_sources_without_a_revision_are_not_revision_bound(tmp_path):
    lock = _lock(tmp_path, _all(_REPLAY_REV))
    lock["authority"]["current_global_sources"]["canonical_sources.yaml"] = dict(
        _UNPINNED_SOURCE
    )
    assert _lock_source_revision(lock) == _REPLAY_REV


def test_mixed_lock_has_no_revision(tmp_path):
    revisions = _all(_CANONICAL_AUTHORITY_REVISION)
    revisions["binding_catalog.yaml"] = _REPLAY_REV
    assert _lock_source_revision(_lock(tmp_path, revisions)) is None


@pytest.mark.parametrize("bad", ["", 7, ["x"]])
def test_malformed_revision_leaves_the_lock_without_a_revision(tmp_path, bad):
    lock = _lock(tmp_path, _all(_REPLAY_REV))
    lock["authority"]["current_global_sources"]["binding_catalog.yaml"][
        "source_revision"
    ] = bad
    assert _lock_source_revision(lock) is None


@pytest.mark.parametrize(
    "lock",
    [{}, {"authority": None}, {"authority": {"current_global_sources": []}}],
    ids=["no_authority", "null_authority", "sources_not_a_mapping"],
)
def test_shapeless_lock_has_no_revision(lock):
    assert _lock_source_revision(lock) is None


# ── every resolution path: _pinned_catalog ───────────────────────────────────


def test_coherent_historical_lock_resolves_its_replay_catalogs(tmp_path):
    lock = _lock(tmp_path, _all(_REPLAY_REV))
    for name in _HISTORICAL_REPLAY_CATALOG_PINS[_REPLAY_REV]:
        assert _pinned_catalog(lock, tmp_path, name) is not None, name


@pytest.mark.parametrize(
    "historical", sorted(_HISTORICAL_REPLAY_CATALOG_PINS[_REPLAY_REV])
)
def test_historical_catalog_in_a_current_lock_never_resolves(tmp_path, historical):
    revisions = _all(_CANONICAL_AUTHORITY_REVISION)
    revisions[historical] = _REPLAY_REV
    lock = _lock(tmp_path, revisions)
    assert _pinned_catalog(lock, tmp_path, historical) is None
    # Its current siblings are current authority on their own bytes.
    for name in _CANONICAL_CATALOG_PINS:
        if name != historical:
            assert _pinned_catalog(lock, tmp_path, name) is not None, name


def test_historical_lock_with_one_current_catalog_resolves_no_historical_catalog(
    tmp_path,
):
    revisions = _all(_REPLAY_REV)
    revisions["product_kinds.yaml"] = _CANONICAL_AUTHORITY_REVISION
    lock = _lock(tmp_path, revisions)
    for name in _CANONICAL_CATALOG_PINS:
        if name != "product_kinds.yaml":
            assert _pinned_catalog(lock, tmp_path, name) is None, name


def test_unknown_revision_never_resolves_even_when_coherent(tmp_path):
    lock = _lock(tmp_path, _all(_CANONICAL_AUTHORITY_REVISION))
    for source in lock["authority"]["current_global_sources"].values():
        source["source_revision"] = "f" * 40
    for name in _CANONICAL_CATALOG_PINS:
        assert _pinned_catalog(lock, tmp_path, name) is None, name


# ── Stage 14: implementation_authority is labelled with its own revision ────


def test_current_lock_is_labelled_current(tmp_path):
    lock = _lock(tmp_path, _all(_CANONICAL_AUTHORITY_REVISION))
    authority = implementation_authority(_write(tmp_path, lock))
    assert authority.revision == _CANONICAL_AUTHORITY_REVISION


def test_coherent_historical_lock_is_labelled_with_its_own_revision(tmp_path):
    lock = _lock(tmp_path, _all(_REPLAY_REV))
    authority = implementation_authority(_write(tmp_path, lock))
    assert authority.revision == _REPLAY_REV
    assert authority.revision != _CANONICAL_AUTHORITY_REVISION


@pytest.mark.parametrize("historical", _IMPLEMENTATION_AUTHORITY_CATALOGS)
def test_any_mixed_implementation_catalog_is_refused(tmp_path, historical):
    revisions = _all(_CANONICAL_AUTHORITY_REVISION)
    revisions[historical] = _REPLAY_REV
    with pytest.raises(SemanticCompilerError):
        implementation_authority(_write(tmp_path, _lock(tmp_path, revisions)))


def test_historical_implementation_catalogs_in_a_current_lock_are_refused(tmp_path):
    # The three Stage 14 catalogs at the replay revision, every other catalog current.
    revisions = _all(_CANONICAL_AUTHORITY_REVISION)
    for name in _IMPLEMENTATION_AUTHORITY_CATALOGS:
        revisions[name] = _REPLAY_REV
    with pytest.raises(SemanticCompilerError):
        implementation_authority(_write(tmp_path, _lock(tmp_path, revisions)))

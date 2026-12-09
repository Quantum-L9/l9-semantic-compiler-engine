"""SCE-REL AUTHORITY-REPIN: the canonical Quantum-L9/.github pin moved 95015fcb -> 067fb47b.

067fb47b is .github main after #316, #317, #320, #324, #321, #326 and #327 (releases are cited only
as .github itself records them). Exactly one catalog this compiler consumes changes bytes between
the two revisions: binding_catalog.yaml, which adds l9.binding/python-dependency-package@1. These
tests prove that offline, from the real git objects of both revisions (commit -> root tree ->
semantics/ tree, each verified against its own object id), and prove the replays:

* the new pin: _CANONICAL_AUTHORITY_REVISION is 067fb47b; every pinned catalog's admitted bytes are
  the blob its pin names, that blob is the one 067fb47b's semantics/ tree names, and its semantic
  digest matches; the self-host lock binds every consumed catalog at that one revision; mixed,
  stale and unknown revisions are refused.
* the replays: 95015fcb replays with exactly the binding_catalog.yaml override, whose bytes verify
  from authority/replay/95015fcb/; acbd296b (byte-identical to 95015fcb on every consumed catalog)
  carries the same override; dcd9d009 is unchanged.
"""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml
from test_authority_pin_move_v3_47 import _PIN_GIT_OBJECTS, _semantics_blobs
from test_product import (
    _CANONICAL_GIT_OBJECTS,
    _derived_state,
    _edit_derived_lock,
    _lock_failures,
)

from l9_semantic_compiler.engine.canonical import digest
from l9_semantic_compiler.engine.errors import RevisionMismatch
from l9_semantic_compiler.engine.loader import load_document_bytes
from l9_semantic_compiler.product.compiler import (
    _CANONICAL_AUTHORITY_REVISION,
    _CANONICAL_CATALOG_PINS,
    _HISTORICAL_REPLAY_CATALOG_PINS,
    _catalog_pins_for_revision,
    _git_blob_sha,
    _lock_source_revision,
    _pinned_catalog,
    generate_product_lock,
)

_PIN = "067fb47bf59d70fe17042a6a84574adc3eb94ce1"
_PRIOR = "95015fcb19fa5125073d38b1f706088676853598"
_ACBD = "acbd296b0714d83000e4262c737e4aa34ace32d3"
_DCD9 = "dcd9d0092740756c19ac681d399bd438409bdc52"
_ADMITTED = Path("authority/admitted/.github")
_PRIOR_REPLAY = Path("authority/replay/95015fcb")
_CHANGED = {"binding_catalog.yaml"}


def _historical_lock(revision: str) -> dict:
    """The self-host lock relabelled at a historical *revision*, overridden catalogs at replay bytes."""
    lock = yaml.safe_load(Path("semantics.lock.yaml").read_text())
    overrides = _HISTORICAL_REPLAY_CATALOG_PINS[revision]
    for name, source in lock["authority"]["current_global_sources"].items():
        if "source_revision" not in source:
            continue
        source["source_revision"] = revision
        if name in overrides:
            _, blob_sha, semantic_digest = overrides[name]
            source.update(
                blob_sha=blob_sha,
                semantic_digest=semantic_digest,
                path=str(_PRIOR_REPLAY / name),
            )
    return lock


# ── the new pin, by bytes ─────────────────────────────────────────────────────


def test_067fb47b_is_the_canonical_pin():
    assert _CANONICAL_AUTHORITY_REVISION == _PIN
    assert _PIN in _CANONICAL_GIT_OBJECTS


def test_every_pinned_catalog_is_the_blob_067fb47b_names():
    at_pin = _semantics_blobs(_CANONICAL_GIT_OBJECTS, _PIN)
    for name, (_, blob_sha, semantic_digest) in _CANONICAL_CATALOG_PINS.items():
        raw = (_ADMITTED / name).read_bytes()
        assert _git_blob_sha(raw) == blob_sha, name
        assert at_pin[name] == blob_sha, name
        assert digest(load_document_bytes(name, raw).document) == semantic_digest, name


def test_exactly_binding_catalog_changes_between_95015fcb_and_067fb47b():
    at_pin = _semantics_blobs(_CANONICAL_GIT_OBJECTS, _PIN)
    at_prior = _semantics_blobs(_PIN_GIT_OBJECTS, _PRIOR)
    changed = {
        name for name in _CANONICAL_CATALOG_PINS if at_pin[name] != at_prior[name]
    }
    assert changed == _CHANGED


def test_the_self_host_lock_binds_every_consumed_catalog_at_the_one_new_revision():
    lock = yaml.safe_load(Path("semantics.lock.yaml").read_text())
    sources = lock["authority"]["current_global_sources"]
    for name, (_, blob_sha, semantic_digest) in _CANONICAL_CATALOG_PINS.items():
        assert sources[name]["source_revision"] == _PIN, name
        assert sources[name]["blob_sha"] == blob_sha, name
        assert sources[name]["semantic_digest"] == semantic_digest, name
    assert _lock_source_revision(lock) == _PIN
    for name in _CANONICAL_CATALOG_PINS:
        assert _pinned_catalog(lock, Path("."), name) is not None, name


def test_every_vendored_catalog_with_a_source_revision_is_the_067fb47b_blob():
    at_pin = _semantics_blobs(_CANONICAL_GIT_OBJECTS, _PIN)
    lock = yaml.safe_load(Path("semantics.lock.yaml").read_text())
    for name, source in lock["authority"]["current_global_sources"].items():
        if "source_revision" not in source:
            continue
        assert source["source_revision"] == _PIN, name
        raw = Path(source["path"]).read_bytes()
        assert _git_blob_sha(raw) == source["blob_sha"] == at_pin[name], name


def test_a_derived_lock_is_generated_at_the_new_pin(tmp_path):
    args = _derived_state(tmp_path)
    lock = yaml.safe_load(Path(args["authority_lock_path"]).read_text())
    assert lock["authority"]["baseline_revision"] == _PIN
    assert lock["authority"]["effective_revision"] == f"Quantum-L9/.github@{_PIN}"
    assert _lock_source_revision(lock) == _PIN


# ── known bad: mixed, stale and unknown revisions ────────────────────────────


def test_a_lock_mixing_the_new_pin_and_95015fcb_has_no_revision():
    lock = yaml.safe_load(Path("semantics.lock.yaml").read_text())
    lock["authority"]["current_global_sources"]["product_kinds.yaml"][
        "source_revision"
    ] = _PRIOR
    assert _lock_source_revision(lock) is None


def test_a_derived_lock_with_one_catalog_at_95015fcb_is_refused(tmp_path):
    args = _derived_state(tmp_path)
    _edit_derived_lock(
        args,
        lambda lock: lock["authority"]["current_global_sources"][
            "binding_catalog.yaml"
        ].update(source_revision=_PRIOR),
    )
    assert "source_revision:binding_catalog.yaml" in _lock_failures(args)


def test_the_new_binding_bytes_under_the_95015fcb_label_are_refused():
    lock = _historical_lock(_PRIOR)
    source = lock["authority"]["current_global_sources"]["binding_catalog.yaml"]
    source["path"] = str(_ADMITTED / "binding_catalog.yaml")
    assert _pinned_catalog(lock, Path("."), "binding_catalog.yaml") is None


@pytest.mark.parametrize("stale", [_PRIOR, _ACBD, _DCD9])
def test_a_stale_revision_is_refused_as_the_authority_to_derive_a_lock_at(
    tmp_path, stale
):
    args = _derived_state(tmp_path)
    with pytest.raises(RevisionMismatch):
        generate_product_lock(
            topology_path=args["topology_path"],
            repository_path=args["repository_path"],
            workflow_path=args["workflow_path"],
            authority_root=args["authority_root"],
            authority_revision=stale,
            lock_path=args["authority_lock_path"],
        )


def test_an_unknown_revision_has_no_pins():
    assert _catalog_pins_for_revision("f" * 40) is None


# ── the replays ───────────────────────────────────────────────────────────────


def test_the_95015fcb_replay_holds_exactly_the_changed_catalog():
    at_prior = _semantics_blobs(_PIN_GIT_OBJECTS, _PRIOR)
    overrides = _HISTORICAL_REPLAY_CATALOG_PINS[_PRIOR]
    assert set(overrides) == _CHANGED
    assert {p.name for p in _PRIOR_REPLAY.iterdir() if p.is_file()} == _CHANGED
    for name, (_, blob_sha, semantic_digest) in overrides.items():
        raw = (_PRIOR_REPLAY / name).read_bytes()
        assert _git_blob_sha(raw) == blob_sha == at_prior[name], name
        assert digest(load_document_bytes(name, raw).document) == semantic_digest, name
        assert blob_sha != _CANONICAL_CATALOG_PINS[name][1], name
    assert _catalog_pins_for_revision(_PRIOR) == {
        **_CANONICAL_CATALOG_PINS,
        **overrides,
    }


@pytest.mark.parametrize("revision", [_PRIOR, _ACBD])
def test_a_lock_coherent_at_a_prior_pin_resolves_as_a_historical_replay_not_current(
    revision,
):
    lock = _historical_lock(revision)
    assert _lock_source_revision(lock) == revision != _CANONICAL_AUTHORITY_REVISION
    for name in _CANONICAL_CATALOG_PINS:
        assert _pinned_catalog(lock, Path("."), name) is not None, name


def test_acbd296b_carries_the_same_override_as_95015fcb():
    assert (
        _HISTORICAL_REPLAY_CATALOG_PINS[_ACBD]
        == _HISTORICAL_REPLAY_CATALOG_PINS[_PRIOR]
    )


def test_the_dcd9d009_replay_is_unchanged():
    overrides = _HISTORICAL_REPLAY_CATALOG_PINS[_DCD9]
    assert set(overrides) == {
        "binding_catalog.yaml",
        "product_topology.schema.yaml",
        "repository_registry.yaml",
        "technology_capabilities.yaml",
    }
    for name, (_, blob_sha, semantic_digest) in overrides.items():
        raw = (Path("authority/replay/dcd9d009") / name).read_bytes()
        assert _git_blob_sha(raw) == blob_sha, name
        assert digest(load_document_bytes(name, raw).document) == semantic_digest, name

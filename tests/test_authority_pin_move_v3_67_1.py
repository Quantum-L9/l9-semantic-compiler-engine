"""The canonical Quantum-L9/.github pin moved 4926bd02 (v3.67.0) -> d0078430 (v3.67.1), docs/adr/0033.

d0078430 is .github main at #498, the merge that carries the owner's AdmissionDecisionPacket for Semantic
Foundation v3.67.1 (docs/semantic-foundation/v3.67.1/admission-decision.json: decision ``admit``, candidate
a537a58b, owner record issue comment 8200024933). The move is proven offline, from the real git objects of
both revisions, as the earlier moves are.

* the new pin: every pinned catalog's admitted bytes are the blob its pin names and d0078430 names; the
  self-host lock binds every one of them at that revision; mixed and stale revisions are refused.
* the delta: no pinned catalog changes. The release adds one entry to the ledger of admitted profiles, which
  l9-conformance reads and this compiler does not.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

import pytest
import yaml
from test_authority_pin_move_v3_47 import (
    _object,
    _semantics_blobs,
    _tree,
)
from test_authority_pin_move_v3_67 import _PIN as _PRIOR
from test_authority_pin_move_v3_67 import _PIN_GIT_OBJECTS as _V3_67_GIT_OBJECTS
from test_product import _CANONICAL_GIT_OBJECTS, _derived_state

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

_PIN = "d00784301547a2e3fd97ff2fbb36b22093d7deff"
_SEMANTICS_TREE = "157fdbe7b1499778da233dba745182ac0c471e69"
_ADMITTED = Path("authority/admitted/.github")
_CATALOG = "binding_catalog.yaml"
_WEBSITE_BINDING = "l9.binding/astro-static-website@2"


def _self_host_lock() -> dict:
    return yaml.safe_load(Path("semantics.lock.yaml").read_text())


# ── the new pin, by bytes ─────────────────────────────────────────────────────


def test_d0078430_is_the_canonical_pin():
    assert _CANONICAL_AUTHORITY_REVISION == _PIN
    assert _PIN in _CANONICAL_GIT_OBJECTS
    assert _PIN not in _HISTORICAL_REPLAY_CATALOG_PINS
    assert _catalog_pins_for_revision(_PIN) is _CANONICAL_CATALOG_PINS


def test_the_pin_names_the_semantics_tree():
    kind, body = _object(_CANONICAL_GIT_OBJECTS, _PIN)
    assert kind == "commit"
    root = body.decode().splitlines()[0].removeprefix("tree ")
    assert _tree(_CANONICAL_GIT_OBJECTS, root)["semantics"] == _SEMANTICS_TREE


def test_every_pinned_catalog_is_the_blob_d0078430_names():
    at_pin = _semantics_blobs(_CANONICAL_GIT_OBJECTS, _PIN)
    for name, (artifact, blob_sha, semantic) in _CANONICAL_CATALOG_PINS.items():
        raw = (_ADMITTED / name).read_bytes()
        assert _git_blob_sha(raw) == blob_sha == at_pin[name], name
        document = load_document_bytes(name, raw).document
        assert (digest(document), document["artifact_id"]) == (semantic, artifact), name
        assert document["canonical"] is True, name


def test_the_self_host_lock_binds_every_pinned_catalog_at_the_one_new_revision():
    lock = _self_host_lock()
    sources = lock["authority"]["current_global_sources"]
    bound = {n: s for n, s in sources.items() if "source_revision" in s}
    assert set(bound) == set(_CANONICAL_CATALOG_PINS)
    for name, source in bound.items():
        _, blob_sha, semantic = _CANONICAL_CATALOG_PINS[name]
        assert source["source_revision"] == _PIN, name
        assert (source["blob_sha"], source["semantic_digest"]) == (blob_sha, semantic)
        raw = Path(source["path"]).read_bytes()
        assert _git_blob_sha(raw) == blob_sha, name
        if "sha256" in source:
            assert hashlib.sha256(raw).hexdigest() == source["sha256"], name
        assert _pinned_catalog(lock, Path("."), name) is not None, name
    assert _lock_source_revision(lock) == _PIN


def test_a_derived_lock_is_generated_at_the_new_pin(tmp_path):
    args = _derived_state(tmp_path)
    lock = yaml.safe_load(Path(args["authority_lock_path"]).read_text())
    assert lock["authority"]["baseline_revision"] == _PIN
    assert lock["authority"]["effective_revision"] == f"Quantum-L9/.github@{_PIN}"
    assert _lock_source_revision(lock) == _PIN


def test_the_prior_pin_is_refused_as_the_authority_to_derive_a_lock_at(tmp_path):
    args = _derived_state(tmp_path)
    with pytest.raises(RevisionMismatch):
        generate_product_lock(
            topology_path=args["topology_path"],
            repository_path=args["repository_path"],
            workflow_path=args["workflow_path"],
            authority_root=args["authority_root"],
            authority_revision=_PRIOR,
            lock_path=args["authority_lock_path"],
        )


def test_a_lock_mixing_the_new_pin_and_the_prior_one_has_no_revision():
    lock = _self_host_lock()
    sources = lock["authority"]["current_global_sources"]
    sources["product_kinds.yaml"]["source_revision"] = _PRIOR
    assert _lock_source_revision(lock) is None


# ── the 4926bd02 -> d0078430 delta ───────────────────────────────────────────


def test_d0078430_changes_the_ledger_and_no_pinned_catalog():
    at_pin = _semantics_blobs(_CANONICAL_GIT_OBJECTS, _PIN)
    at_prior = _semantics_blobs(_V3_67_GIT_OBJECTS, _PRIOR)
    changed = {name for name in at_pin if at_pin[name] != at_prior.get(name)}
    assert changed == {"projection_profiles.yaml"}
    assert changed.isdisjoint(_CANONICAL_CATALOG_PINS)

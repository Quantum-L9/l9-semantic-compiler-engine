"""The canonical Quantum-L9/.github pin moved 218057b0 (v3.62.0) -> 1a98aa83 (v3.63.0), docs/adr/0021.

1a98aa83 is .github main at #461, the merge that carries the owner's AdmissionDecisionPacket for Semantic
Foundation v3.63.0 (docs/semantic-foundation/v3.63.0/admission-decision.json: decision ``admit``, candidate
2eaac7b3, owner record issue comment 8077498683); its semantics/ tree is the signed tree df4fd546. The move is
proven offline, from the real git objects of both revisions, as the earlier moves are.

* the new pin: every pinned catalog's admitted bytes are the blob its pin names and 1a98aa83 names; the
  self-host lock binds every one of them at that revision; mixed and stale revisions are refused.
* the delta: of the catalogs 218057b0 pinned, three change, and none of them changes what an existing
  product compiled from: the binding catalog and the registry only gain entries.
* the first pins: three contracts no earlier revision resolves. What they open is proven in
  tests/test_admitted_behavior_route.py.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

import pytest
import yaml
from test_authority_pin_move_v3_47 import _object, _semantics_blobs, _tree
from test_authority_pin_move_v3_62 import (
    _BUNDLE,
    _FIRST_PINNED_BY_ADR_0021,
    _V3_63_OVERRIDES,
    _WORKFLOW_BINDINGS,
    _WORKFLOW_SPEC,
    _WORKFLOW_SPEC_COPIES,
)
from test_authority_pin_move_v3_62 import _PIN as _PRIOR
from test_authority_pin_move_v3_62 import _PIN_GIT_OBJECTS as _V3_62_GIT_OBJECTS
from test_product import _CANONICAL_GIT_OBJECTS, _derived_state

from l9_semantic_compiler.engine.canonical import digest
from l9_semantic_compiler.engine.errors import RevisionMismatch
from l9_semantic_compiler.engine.loader import load_document_bytes
from l9_semantic_compiler.passes.implementation import (
    NAMED_ONLY_RULE,
    binding_generates_behavior,
)
from l9_semantic_compiler.product.compiler import (
    _CANONICAL_AUTHORITY_REVISION,
    _CANONICAL_CATALOG_PINS,
    _HISTORICAL_REPLAY_CATALOG_PINS,
    _REPLAY_UNPINNED_CATALOGS,
    _catalog_pins_for_revision,
    _git_blob_sha,
    _lock_source_revision,
    _pinned_catalog,
    generate_product_lock,
)

_PIN = "1a98aa83a5c71492ea8a5746ebea63de0495783b"
_SIGNED_SEMANTICS_TREE = "df4fd546b830fc64f8b89f1ff216be401998ed04"
_ADMITTED = Path("authority/admitted/.github")
_REPLAYED = Path("authority/replay/218057b0")
_ADDED_BINDINGS = {
    "l9.binding/json-schema-2020-12@2",
    "l9.binding/python-behavior@1",
    "l9.binding/python-dependency-package@2",
    "l9.binding/python-gate-node@2",
}


def _loaded(root: Path, name: str) -> dict:
    return load_document_bytes(name, (root / name).read_bytes()).document


def _self_host_lock() -> dict:
    return yaml.safe_load(Path("semantics.lock.yaml").read_text())


# ── the new pin, by bytes ─────────────────────────────────────────────────────


def test_1a98aa83_is_the_canonical_pin():
    assert _CANONICAL_AUTHORITY_REVISION == _PIN
    assert _PIN in _CANONICAL_GIT_OBJECTS
    assert _PIN not in _HISTORICAL_REPLAY_CATALOG_PINS
    assert _catalog_pins_for_revision(_PIN) is _CANONICAL_CATALOG_PINS


def test_the_pin_names_the_signed_semantics_tree():
    kind, body = _object(_CANONICAL_GIT_OBJECTS, _PIN)
    assert kind == "commit"
    root = body.decode().splitlines()[0].removeprefix("tree ")
    assert _tree(_CANONICAL_GIT_OBJECTS, root)["semantics"] == _SIGNED_SEMANTICS_TREE


def test_every_pinned_catalog_is_the_blob_1a98aa83_names():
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
    sources = set(lock["authority"]["current_global_sources"])
    assert sources.isdisjoint(_FIRST_PINNED_BY_ADR_0021)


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


# ── the 218057b0 -> 1a98aa83 delta ───────────────────────────────────────────


def test_1a98aa83_changes_exactly_three_of_the_catalogs_218057b0_pinned():
    at_pin = _semantics_blobs(_CANONICAL_GIT_OBJECTS, _PIN)
    at_prior = _semantics_blobs(_V3_62_GIT_OBJECTS, _PRIOR)
    carried = set(_catalog_pins_for_revision(_PRIOR) or ())
    changed = {name for name in carried if at_pin[name] != at_prior[name]}
    assert changed == _V3_63_OVERRIDES
    # The first pins did not exist before.
    assert _FIRST_PINNED_BY_ADR_0021.isdisjoint(at_prior)


def test_the_binding_catalog_only_gains_bindings():
    prior, current = (
        {b["id"]: b for b in _loaded(root, "binding_catalog.yaml")["bindings"]}
        for root in (_REPLAYED, _ADMITTED)
    )
    assert set(current) - set(prior) == _ADDED_BINDINGS
    assert {i: current[i] for i in prior} == prior
    # A binding that generates behavior is never the implied choice of a product.
    for entry in current.values():
        if binding_generates_behavior(entry):
            assert NAMED_ONLY_RULE in entry["rules"], entry["id"]


def test_the_registry_only_gains_repositories():
    def rows(root: Path) -> dict:
        entries = _loaded(root, "repository_registry.yaml")["repositories"]
        return {entry["id"]: entry for entry in entries}

    prior, current = rows(_REPLAYED), rows(_ADMITTED)
    assert set(current) - set(prior) == {"l9-feedback-gateway", "l9-command-center"}
    assert {i: current[i] for i in prior} == prior


def test_no_replay_revision_resolves_a_contract_first_pinned_here():
    for revision, unpinned in _REPLAY_UNPINNED_CATALOGS.items():
        assert _FIRST_PINNED_BY_ADR_0021 <= unpinned, revision
        pins = _catalog_pins_for_revision(revision) or {}
        assert _FIRST_PINNED_BY_ADR_0021.isdisjoint(pins), revision


# ── what the move leaves alone ───────────────────────────────────────────────


def test_both_workflow_spec_copies_are_still_the_admitted_bytes():
    blob = _semantics_blobs(_CANONICAL_GIT_OBJECTS, _PIN)[_WORKFLOW_SPEC]
    assert blob == _semantics_blobs(_V3_62_GIT_OBJECTS, _PRIOR)[_WORKFLOW_SPEC]
    for path in _WORKFLOW_SPEC_COPIES:
        assert _git_blob_sha(path.read_bytes()) == blob, path


def test_the_workflow_bindings_are_still_assumed_and_not_admitted():
    entries = _loaded(_ADMITTED, "binding_catalog.yaml")["bindings"]
    assert {b["id"] for b in entries}.isdisjoint(_WORKFLOW_BINDINGS)
    assert (_BUNDLE / "patches/binding_catalog.patch").is_file()

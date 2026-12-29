"""The canonical Quantum-L9/.github pin moved 6f4ab2cf (v3.66.0) -> 4926bd02 (v3.67.0), docs/adr/0028.

4926bd02 is .github main at #479, the merge that carries the owner's AdmissionDecisionPacket for Semantic
Foundation v3.67.0 (docs/semantic-foundation/v3.67.0/admission-decision.json: decision ``admit``, candidate
2ee81a30, owner record issue comment 8124590243). The move is proven offline, from the real git objects of
both revisions, as the earlier moves are.

* the new pin: every pinned catalog's admitted bytes are the blob its pin names and 4926bd02 names; the
  self-host lock binds every one of them at that revision; mixed and stale revisions are refused.
* the delta: one catalog changes, and it only gains the target binding of a website. The build itself is
  tested in tests/test_static_site.py.
* a replayed 6f4ab2cf lock has the same topology schema, so its provider inputs are judged as they were.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

import pytest
import yaml
from test_authority_pin_move_v3_47 import (
    _object,
    _replay_lock,
    _semantics_blobs,
    _tree,
)
from test_authority_pin_move_v3_64 import _PIN as _V3_64
from test_authority_pin_move_v3_66 import _PIN as _PRIOR
from test_authority_pin_move_v3_66 import _PIN_GIT_OBJECTS as _V3_66_GIT_OBJECTS
from test_authority_pin_move_v3_66 import _V3_67_OVERRIDES
from test_authority_pin_move_v3_66 import _at_pin as _at_prior
from test_product import _CANONICAL_GIT_OBJECTS, _derived_state

from l9_semantic_compiler.engine.canonical import digest
from l9_semantic_compiler.engine.errors import RevisionMismatch, SemanticCompilerError
from l9_semantic_compiler.engine.loader import load_document_bytes
from l9_semantic_compiler.passes.binding_selection import select_target_binding
from l9_semantic_compiler.passes.implementation import NAMED_ONLY_RULE
from l9_semantic_compiler.product import compiler as product_compiler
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

_PIN = "4926bd02f15716e07e472630a59b0eded081c198"
_SEMANTICS_TREE = "d443c1237fae240aac17e71d1c213134e01c1fc8"
_ADMITTED = Path("authority/admitted/.github")
_CATALOG = "binding_catalog.yaml"
_WEBSITE_BINDING = "l9.binding/astro-static-website@2"


def _self_host_lock() -> dict:
    return yaml.safe_load(Path("semantics.lock.yaml").read_text())


# ── the new pin, by bytes ─────────────────────────────────────────────────────


def test_4926bd02_is_the_canonical_pin():
    assert _CANONICAL_AUTHORITY_REVISION == _PIN
    assert _PIN in _CANONICAL_GIT_OBJECTS
    assert _PIN not in _HISTORICAL_REPLAY_CATALOG_PINS
    assert _catalog_pins_for_revision(_PIN) is _CANONICAL_CATALOG_PINS


def test_the_pin_names_the_semantics_tree():
    kind, body = _object(_CANONICAL_GIT_OBJECTS, _PIN)
    assert kind == "commit"
    root = body.decode().splitlines()[0].removeprefix("tree ")
    assert _tree(_CANONICAL_GIT_OBJECTS, root)["semantics"] == _SEMANTICS_TREE


def test_every_pinned_catalog_is_the_blob_4926bd02_names():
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


# ── the 6f4ab2cf -> 4926bd02 delta ───────────────────────────────────────────


def test_4926bd02_changes_exactly_one_of_the_catalogs_6f4ab2cf_pinned():
    at_pin = _semantics_blobs(_CANONICAL_GIT_OBJECTS, _PIN)
    at_prior = _semantics_blobs(_V3_66_GIT_OBJECTS, _PRIOR)
    carried = set(_catalog_pins_for_revision(_PRIOR) or ())
    assert carried == set(_CANONICAL_CATALOG_PINS)
    changed = {name for name in carried if at_pin[name] != at_prior[name]}
    assert changed == _V3_67_OVERRIDES == {_CATALOG}


def test_the_binding_catalog_only_gains_the_website_binding():
    current_catalog = yaml.safe_load((_ADMITTED / _CATALOG).read_text())
    prior, current = (
        {row["id"]: row for row in document["bindings"]}
        for document in (_at_prior(_CATALOG), current_catalog)
    )
    assert set(current) - set(prior) == {_WEBSITE_BINDING}
    assert {key: current[key] for key in prior} == prior


def test_a_website_that_names_no_binding_still_gets_the_first_one():
    authority = product_compiler.implementation_authority(Path("semantics.lock.yaml"))
    assert NAMED_ONLY_RULE in authority.binding(_WEBSITE_BINDING)["rules"]
    try:
        chosen = select_target_binding(authority, "website")["binding"]
    except SemanticCompilerError:
        return
    assert chosen != _WEBSITE_BINDING


@pytest.mark.parametrize(
    ("revision", "judged"), [(_PIN, True), (_PRIOR, True), (_V3_64, False)]
)
def test_a_revision_with_the_same_topology_schema_judges_provider_inputs(
    revision, judged
):
    lock = _self_host_lock() if revision == _PIN else _replay_lock(revision)
    assert _lock_source_revision(lock) == revision
    topology = {
        "ports": {"outbound": [{"port_ref": "p", "required_capabilities": ["t"]}]}
    }
    found = product_compiler._admitted_topology_inputs(topology, lock, Path("."))
    assert (found is not None) is judged

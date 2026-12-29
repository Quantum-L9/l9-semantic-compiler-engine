"""The canonical Quantum-L9/.github pin moved bd9cf664 (v3.64.0) -> 6f4ab2cf (v3.66.0), docs/adr/0026.

6f4ab2cf is .github main at #492, the merge that carries the owner's AdmissionDecisionPacket for Semantic
Foundation v3.66.0 (docs/semantic-foundation/v3.66.0/admission-decision.json: decision ``admit``, candidate
1eb7a4f9, owner record issue comment 8196465164); its semantics/ tree is the signed tree 60721523. v3.65.0 is
admitted too and was never pinned: it changes no catalog this compiler consumes. The move is proven offline,
from the real git objects of both revisions, as the earlier moves are.

* the new pin: every pinned catalog's admitted bytes are the blob its pin names and 6f4ab2cf names; the
  self-host lock binds every one of them at that revision; mixed and stale revisions are refused.
* the delta: of the catalogs bd9cf664 pinned, four change; the two that list entries only gain them.
* the first pin: ImplementationIR v4, which no earlier revision resolves and nothing emits yet.
* what the release admits and this compiler does not lower is refused by name: a service's target binding and
  an adapter composition.
"""

from __future__ import annotations

import copy
import hashlib
from pathlib import Path

import pytest
import yaml
from test_authority_pin_move_v3_47 import _object, _semantics_blobs, _tree
from test_authority_pin_move_v3_63 import _FIRST_PINNED_BY_ADR_0026
from test_authority_pin_move_v3_64 import _PIN as _PRIOR
from test_authority_pin_move_v3_64 import _PIN_GIT_OBJECTS as _V3_64_GIT_OBJECTS
from test_authority_pin_move_v3_64 import _V3_66_OVERRIDES
from test_authority_pin_move_v3_64 import _at_pin as _at_prior
from test_product import _CANONICAL_GIT_OBJECTS, _derived_state

from l9_semantic_compiler.engine.canonical import digest
from l9_semantic_compiler.engine.errors import (
    LoweringUnavailable,
    RevisionMismatch,
    SemanticCompilerError,
)
from l9_semantic_compiler.engine.loader import load_document_bytes
from l9_semantic_compiler.passes import topology_inputs
from l9_semantic_compiler.passes.binding_selection import select_target_binding
from l9_semantic_compiler.product import compiler as product_compiler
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

_PIN = "6f4ab2cfd6956353335612ba3ede6789233ff58d"
_SIGNED_SEMANTICS_TREE = "607215233c0b1bd7a8b60eb18af5332ed9edfc14"
_ADMITTED = Path("authority/admitted/.github")
_SERVICE_BINDING = "l9.binding/python-http-service@1"


def _loaded(name: str) -> dict:
    return load_document_bytes(name, (_ADMITTED / name).read_bytes()).document


def _self_host_lock() -> dict:
    return yaml.safe_load(Path("semantics.lock.yaml").read_text())


# ── the new pin, by bytes ─────────────────────────────────────────────────────


def test_6f4ab2cf_is_the_canonical_pin():
    assert _CANONICAL_AUTHORITY_REVISION == _PIN
    assert _PIN in _CANONICAL_GIT_OBJECTS
    assert _PIN not in _HISTORICAL_REPLAY_CATALOG_PINS
    assert _catalog_pins_for_revision(_PIN) is _CANONICAL_CATALOG_PINS


def test_the_pin_names_the_signed_semantics_tree():
    kind, body = _object(_CANONICAL_GIT_OBJECTS, _PIN)
    assert kind == "commit"
    root = body.decode().splitlines()[0].removeprefix("tree ")
    assert _tree(_CANONICAL_GIT_OBJECTS, root)["semantics"] == _SIGNED_SEMANTICS_TREE


def test_every_pinned_catalog_is_the_blob_6f4ab2cf_names():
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


# ── the bd9cf664 -> 6f4ab2cf delta ───────────────────────────────────────────


def test_6f4ab2cf_changes_exactly_four_of_the_catalogs_bd9cf664_pinned():
    at_pin = _semantics_blobs(_CANONICAL_GIT_OBJECTS, _PIN)
    at_prior = _semantics_blobs(_V3_64_GIT_OBJECTS, _PRIOR)
    carried = set(_catalog_pins_for_revision(_PRIOR) or ())
    changed = {name for name in carried if at_pin[name] != at_prior[name]}
    assert changed == _V3_66_OVERRIDES
    # The first pin did not exist before.
    assert _FIRST_PINNED_BY_ADR_0026.isdisjoint(at_prior)


@pytest.mark.parametrize(
    ("name", "section", "added"),
    [
        (
            "binding_catalog.yaml",
            "bindings",
            {_SERVICE_BINDING, "l9.binding/provider/postgresql@1"},
        ),
        ("technology_capabilities.yaml", "technologies", {"asgi"}),
    ],
)
def test_a_catalog_of_entries_only_gains_them(name, section, added):
    prior, current = (
        {row["id"]: row for row in document[section]}
        for document in (_at_prior(name), _loaded(name))
    )
    assert set(current) - set(prior) == added
    assert {key: current[key] for key in prior} == prior


def test_every_stage_keeps_its_solver():
    name = "compilation_profiles.yaml"
    prior, current = (
        {key: row for key, row in document["profiles"].items()}
        if isinstance(document["profiles"], dict)
        else document["profiles"]
        for document in (_at_prior(name), _loaded(name))
    )
    assert current == prior


def test_no_replay_revision_resolves_the_contract_first_pinned_here():
    for revision, unpinned in _REPLAY_UNPINNED_CATALOGS.items():
        assert _FIRST_PINNED_BY_ADR_0026 <= unpinned, revision
        pins = _catalog_pins_for_revision(revision) or {}
        assert _FIRST_PINNED_BY_ADR_0026.isdisjoint(pins), revision


# ── admitted, and not lowered here yet ───────────────────────────────────────


def test_a_service_binding_is_admitted_and_never_the_implied_choice():
    entries = {b["id"]: b for b in _loaded("binding_catalog.yaml")["bindings"]}
    assert _SERVICE_BINDING in entries
    authority = product_compiler.implementation_authority(Path("semantics.lock.yaml"))
    with pytest.raises(SemanticCompilerError) as refused:
        select_target_binding(authority, "service")
    assert refused.value.diagnostics["product_kind"] == "service"


_COMPOSITION = {"product_ref": "l9.example"}


def test_an_adapter_composition_is_refused_and_never_ignored():
    topology = {
        "adapters": {
            "outbound": [{"adapter_ref": "example", "composition": _COMPOSITION}]
        }
    }
    with pytest.raises(LoweringUnavailable) as refused:
        topology_inputs.require_no_composition(topology)
    assert "example" in str(refused.value.diagnostics)
    del topology["adapters"]["outbound"][0]["composition"]
    topology_inputs.require_no_composition(topology)


def test_a_part_whose_use_is_refused_is_bound_by_its_text_too():
    schema = _loaded("product_topology.schema.yaml")
    assert topology_inputs.unimplemented_parts(schema) == []
    for part in topology_inputs.REFUSED_PARTS:
        changed = copy.deepcopy(schema)
        *parents, last = part.split(".")
        holder = changed
        for key in parents:
            holder = holder[key]
        holder[last] = [holder[last], "one more sentence"]
        assert topology_inputs.unimplemented_parts(changed) == [part]

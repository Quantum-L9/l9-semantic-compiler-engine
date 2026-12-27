"""The canonical Quantum-L9/.github pin moved 1a98aa83 (v3.63.0) -> bd9cf664 (v3.64.0), docs/adr/0022.

bd9cf664 is .github main at #469, the merge that carries the owner's AdmissionDecisionPacket for Semantic
Foundation v3.64.0 (docs/semantic-foundation/v3.64.0/admission-decision.json: decision ``admit``, candidate
17df77b2, owner record issue comment 8080461017); its semantics/ tree is the signed tree c9961be4. The move is
proven offline, from the real git objects of both revisions, as the earlier moves are.

* the new pin: every pinned catalog's admitted bytes are the blob its pin names and bd9cf664 names; the
  self-host lock binds every one of them at that revision; mixed and stale revisions are refused.
* the delta: of the catalogs 1a98aa83 pinned, six change, and each only gains entries.
* the first pins: the archetype catalogs of the two new product kinds, which no earlier revision resolves.
* the kind ``service``: what its own ``requires`` asks a topology to declare blocks the product when absent, no
  target binding is chosen for it, and no other kind is touched.
"""

from __future__ import annotations

import copy
import hashlib
from pathlib import Path

import pytest
import yaml
from test_authority_pin_move_v3_47 import _object, _semantics_blobs, _tree
from test_authority_pin_move_v3_63 import (
    _FIRST_PINNED_BY_ADR_0022,
    _V3_64_OVERRIDES,
    _at_pin,
)
from test_authority_pin_move_v3_63 import _PIN as _PRIOR
from test_authority_pin_move_v3_63 import _PIN_GIT_OBJECTS as _V3_63_GIT_OBJECTS
from test_product import _CANONICAL_GIT_OBJECTS, _derived_state

from l9_semantic_compiler.engine.canonical import digest
from l9_semantic_compiler.engine.errors import (
    RevisionMismatch,
    SemanticCompilerError,
)
from l9_semantic_compiler.engine.loader import load_document_bytes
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
    _missing_kind_declarations,
    _pinned_catalog,
    generate_product_lock,
)

_PIN = "bd9cf6641f8cd11837c5abce220381539e862227"
_SIGNED_SEMANTICS_TREE = "c9961be4ea9aadf65636058b4d1e2c57b3e62add"
_ADMITTED = Path("authority/admitted/.github")


def _loaded(root: Path, name: str) -> dict:
    return load_document_bytes(name, (root / name).read_bytes()).document


def _both(name: str) -> tuple[dict, dict]:
    return _at_pin(name), _loaded(_ADMITTED, name)


def _self_host_lock() -> dict:
    return yaml.safe_load(Path("semantics.lock.yaml").read_text())


# ── the new pin, by bytes ─────────────────────────────────────────────────────


def test_bd9cf664_is_the_canonical_pin():
    assert _CANONICAL_AUTHORITY_REVISION == _PIN
    assert _PIN in _CANONICAL_GIT_OBJECTS
    assert _PIN not in _HISTORICAL_REPLAY_CATALOG_PINS
    assert _catalog_pins_for_revision(_PIN) is _CANONICAL_CATALOG_PINS


def test_the_pin_names_the_signed_semantics_tree():
    kind, body = _object(_CANONICAL_GIT_OBJECTS, _PIN)
    assert kind == "commit"
    root = body.decode().splitlines()[0].removeprefix("tree ")
    assert _tree(_CANONICAL_GIT_OBJECTS, root)["semantics"] == _SIGNED_SEMANTICS_TREE


def test_every_pinned_catalog_is_the_blob_bd9cf664_names():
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
    # A Node reads no archetype catalog of another kind.
    sources = set(lock["authority"]["current_global_sources"])
    assert sources.isdisjoint(_FIRST_PINNED_BY_ADR_0022)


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


# ── the 1a98aa83 -> bd9cf664 delta ───────────────────────────────────────────


def test_bd9cf664_changes_exactly_six_of_the_catalogs_1a98aa83_pinned():
    at_pin = _semantics_blobs(_CANONICAL_GIT_OBJECTS, _PIN)
    at_prior = _semantics_blobs(_V3_63_GIT_OBJECTS, _PRIOR)
    carried = set(_catalog_pins_for_revision(_PRIOR) or ())
    changed = {name for name in carried if at_pin[name] != at_prior[name]}
    assert changed == _V3_64_OVERRIDES
    # The first pins did not exist before.
    assert _FIRST_PINNED_BY_ADR_0022.isdisjoint(at_prior)


@pytest.mark.parametrize(
    ("name", "section", "added"),
    [
        ("binding_catalog.yaml", "bindings", {"l9.binding/astro-static-website@1"}),
        ("technology_capabilities.yaml", "technologies", {"astro"}),
        ("product_kinds.yaml", "kinds", {"website", "service"}),
    ],
)
def test_a_changed_catalog_only_gains_entries(name, section, added):
    def rows(document: dict) -> dict:
        held = document[section]
        return held if isinstance(held, dict) else {row["id"]: row for row in held}

    prior, current = (rows(document) for document in _both(name))
    assert set(current) - set(prior) == added
    assert {key: current[key] for key in prior} == prior


def test_no_replay_revision_resolves_a_contract_first_pinned_here():
    for revision, unpinned in _REPLAY_UNPINNED_CATALOGS.items():
        assert _FIRST_PINNED_BY_ADR_0022 <= unpinned, revision
        pins = _catalog_pins_for_revision(revision) or {}
        assert _FIRST_PINNED_BY_ADR_0022.isdisjoint(pins), revision


# ── the kind service ─────────────────────────────────────────────────────────

_CONTRACT = "urn:l9:example:contract:sign-in:1.0"


def _service() -> dict:
    return {
        "consumption": {"public_entry_modes": ["authenticated_https"]},
        "contracts": {"internal": [_CONTRACT]},
        "security": {"authentication_contract_refs": [_CONTRACT]},
    }


def _requires(kind: str) -> set[str]:
    return set(_loaded(_ADMITTED, "product_kinds.yaml")["kinds"][kind]["requires"])


def test_a_service_that_declares_its_endpoint_and_sign_in_lacks_nothing():
    assert _missing_kind_declarations(_requires("service"), _service()) == []


@pytest.mark.parametrize(
    ("section", "field", "value"),
    [
        ("consumption", "public_entry_modes", None),
        ("consumption", "public_entry_modes", []),
        ("consumption", "public_entry_modes", "authenticated_https"),
        ("security", "authentication_contract_refs", None),
        ("security", "authentication_contract_refs", []),
        ("security", "authentication_contract_refs", ["urn:l9:example:undeclared:1.0"]),
        ("security", "authentication_contract_refs", [_CONTRACT, "urn:l9:other:1.0"]),
    ],
)
def test_a_service_without_one_of_them_names_the_field(section, field, value):
    topology = copy.deepcopy(_service())
    topology[section][field] = value
    missing = _missing_kind_declarations(_requires("service"), topology)
    assert missing == [f"{section}.{field}"]


@pytest.mark.parametrize("kind", ["node", "dependency", "website"])
def test_no_other_kind_is_asked_for_them(kind):
    assert _missing_kind_declarations(_requires(kind), {}) == []


def test_no_target_binding_is_chosen_for_a_service():
    lock = Path("semantics.lock.yaml")
    authority = product_compiler.implementation_authority(lock)
    with pytest.raises(SemanticCompilerError) as refused:
        select_target_binding(authority, "service")
    assert refused.value.diagnostics["product_kind"] == "service"

"""SCE-REPIN: the canonical Quantum-L9/.github pin moved 575ed15e (v3.48.0) -> 88f6f96c (v3.55.0).

88f6f96c is .github main at #349, the commit that admits v3.55.0 (ADR-046), the cumulative additive
successor to v3.48.0 covering v3.49.0-v3.55.0; its semantics/ tree is the approved tree 4ab86c40.
These tests prove the move offline, from the real git objects of both revisions (commit -> root
tree -> semantics/ tree, each verified against its own object id), mirroring the v3.47 pin move.

The pin has since moved on to 218057b0 (v3.62.0; tests/test_authority_pin_move_v3_62.py, which now
asserts the current pin, the WorkflowSpec copies and the workflow-binding Unknown). 88f6f96c is a
historical replay: 218057b0 changes binding_catalog.yaml and technology_capabilities.yaml, so
88f6f96c overrides exactly those two catalogs with its own bytes, preserved under
authority/replay/88f6f96c/, and never resolves implementation_ir_v2.schema.yaml, first pinned at
218057b0. The tests that asserted 88f6f96c as the current pin now assert exactly that, against the
real 88f6f96c objects embedded below (moved here from test_product, which carries 218057b0's):

* the revision: its semantics/ tree is 4ab86c40; every catalog it pins is the blob 88f6f96c names,
  found in exactly one vendored copy, with the pinned semantic digest.
* the 575ed15e -> 88f6f96c delta: of the consumed catalogs only binding_catalog.yaml changed, and
  additively.
* the replay: a lock coherent at 88f6f96c resolves every catalog that revision pinned, as a
  historical replay and never as current authority; the current bytes relabelled 88f6f96c are
  refused; 575ed15e, 95015fcb and acbd296b still replay.
"""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml
from test_authority_pin_move_v3_47 import (
    _REPLAY_PINNED,
    _catalog_bytes,
    _replay_lock,
    _semantics_blobs,
)
from test_authority_pin_move_v3_48 import _PIN_GIT_OBJECTS as _V3_48_GIT_OBJECTS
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

_PIN = "88f6f96c2c1d7b61d7be3ede05df603f2174110b"
_APPROVED_SEMANTICS_TREE = "4ab86c409d815ff912b5c2d5ceb8bea290281dd2"
_PRIOR = "575ed15e534530ae9f94af3b50fbdd37a12535dc"
_V3_47 = "95015fcb19fa5125073d38b1f706088676853598"
_ACBD = "acbd296b0714d83000e4262c737e4aa34ace32d3"
_DCD9 = "dcd9d0092740756c19ac681d399bd438409bdc52"
_REPLAY_ROOT = Path("authority/replay")
_88F6_REPLAY = _REPLAY_ROOT / "88f6f96c"
_OWN_BYTES = {"binding_catalog.yaml", "technology_capabilities.yaml"}
# 1a98aa83 (v3.63.0) changes these two; 88f6f96c shares the 218057b0 bytes of them.
_SHARED_BYTES = {"product_topology.schema.yaml", "repository_registry.yaml"}
# v3.64.0 (docs/adr/0022) changes these two for the first time since dcd9d009, which keeps the bytes.
_DCD9_BYTES = {"authority_model.yaml", "product_kinds.yaml"}
_OVERRIDES = _OWN_BYTES | _SHARED_BYTES | _DCD9_BYTES
_V3_62 = "218057b03a76f7af51cf51f5cc647831b1de772e"
_V2_SCHEMA = "implementation_ir_v2.schema.yaml"

# The exact 88f6f96c commit, root tree (e89bfd00) and semantics/ tree (4ab86c40) objects
# test_product carried until the move to 218057b0 (byte-identical, moved here), so these claims
# stay verifiable against the revision they are about.
_PIN_GIT_OBJECTS = {
    "88f6f96c2c1d7b61d7be3ede05df603f2174110b": (
        "eNp9VNmuo0gMnWe+oqR5RPeyVgFSz6iBELaEQHIhy1sBVZCwJSxpwtd3ujXzNho/WJZ1jmVbPs66prmOQBBU9MfYEwKIqqU053lEqIxzHqcE"
        "8RAqlIdEFmSckVyRM16CzB33pB2BkgqylOVUlBFViJIiJMuKjPEbiVRVVkQei5Tg9F98KqkSEtMU5zJM8zdPlWQNUVUloixKSEBqTjSU5wye"
        "xrLrgVu8nUFe9bUF3yRBeVfXIJv1r/vYzXlXfJ8G0g+fbdeTe/36LK5jOaWfWdf8DQRFQ9q7qCaCDx7yPJP9HnYkPbCvozOl4Ns/tO//Syvu"
        "xXAtwMcvMyzbDUBoh+Dg2oH+Fe+t33kGMODHsM4MXTdMXY+MyOvtVyebe1PAkTJNMC5rXddR1EW6S7OY5rhof+wvVHp5u0NyMkOXAUtJv47U"
        "mO7TQ1S2A4b0USUwu9vtwhX1rsy4rvOnTdYH9uFUtPhxvHvXVSqFzfNixnPNgJjvbrpor7a328U3zsdOtWisPdc7Bb0KNoc2hu2ojK6aPJdn"
        "6ebkxpXFHBgW2ti3/YwYsD/W1sawKDaIb5gldTeuWVTZuaOauIaQJrVnc36H4/h8Cl9uVad43x0t605iRU6SjgG72I83jiizrSRw7Ji2Dr2n"
        "0rkend1S9ihzxGxTcq5fJtuTPXvnq9I7T39yPSXfP6ZGYwA7NeLddPRbOO6kENoVVJxV7ZcyDHk9UbgdVqysGZGzrZJsbYXNctj3i+4KmyhM"
        "Mv2LARGZolRdlVv2FVcsvw0qiVh8PMMUc8n5JFXdoSmzdh48SJ8wHUYxR9n2HHqrWBvxS2DA1F/yYGjfdzafKqJjT67lx48w3agHIZ7PQrWd"
        "EI7mdeiHU8xqB6wGt7WZoOdsymQYrgzYtqP+iJ7GJhiOolVx2I99Z8lu+8fFIlqvlg8t9XlYsH1dX7rEZXc7t3PCSXQGVZ2sLQM0eZGOEffV"
        "nbbh7pQcOQT5TJgPZMPn0ct/rLV8Kl2qDEvnstgxvxZfsk1j91zil+bPlAHiqh9uyqq6rffF2syFDR4CTvRYb8Wmzmk5WGJGhdirUi9CXXCq"
        "o8bprDENMgGeVyV8MSB8P4FasrSgVS/z6qEWpOkZ8JeD4LvB37dvBav/VgSzJX1BwH2qa9CTx0SGEfz5ljugfdeAaMLtODUfG43Dxfs1cLTN"
        "P3DecE/pE8JP/ld8fS+yaz/otcX1dSE/AZO0eN0="
    ),
    "e89bfd006ef4ad0abe60557f05e414aced74c035": (
        "eNo9031ME2ccB/AHJ0rEwHzLZAp2zi1EbNdKoUDYFGgpFWi7vgBurOf1+rQeXHvl7go2Jst0yKbEBodMMMXGBjaDGWCQyRxu8pKFbSoiOjGy"
        "EQKiRVDAMZGA29Uee/59Pvk+v+f75GEoCHkiUVwsEAvZxRNgBOowQVAR1VZf3rAprK8b/DYpqJLLf5VXiYTCeLGYJaQJUqjRiDMCJ2olAD/u"
        "88sFZMhFydgdZJXe+XDAWXefS7PgzH6HEQSlC+lF90hFaX9L/sZUvHVajSYtpbEEt9hICoJx8d6cE0HBVsl5jPImy0NCHqCPuBwiEbyNeWZm"
        "jJ3uJ1JnUeP2gguL124NcrvFtH8kILDd19SUjs6eg6OuSWPn7LOMidGlU/yDEriNnZgduOOPm1niD4M7mt/4TG3pNVSOaeVtHEyRy5Q6rcBq"
        "AnTbmZyhygV3UdkPdcskR75+7+/hSg6lqaQyRJWOpKmUUn2azq9375g9lNteSy/0XyE2zEvC1hyRkP9rpU6jSNXrFEq5n1YNRIwO9Fw7LEuI"
        "bBSfthuaMlc8DFwkKxHR5iBatg6UQHIgReOkDZoQrQPDIE2TFKKmSDNOQBopFiM7hTvj+SIRXyQEa/Jaj10Q6E88ITeWfCv8YF3VVeWf3OFZ"
        "ijSZUisDxtRqOvs5eN+dvCd6+OWI7+TMqfUcyUYLoT8VTH11+dFRS1Lw9X/OovbD22HMYMUMZzSyFGm2zD89Xr2l7vXrj+tXHlzxicfpWnm6"
        "OnT5EoJ2UmAtBNMR45HvTOZP7AtP9mYfXRs28DPvHke0sjS9RqHb60+qD5pMVdUeK251nE05/mbssm/ie3uWmF6tVmleFRuhrlmPzxY8/ciw"
        "1fB88/x4d2yKmFM6lVTlJ39Zy++WZfV4vucXemUNotUJMSPeQKEmEqOBp0h/rqu8/cuMZz7sRXTDYrQ6splLIAirgDnAgCmmaSKXmuf3SCP6"
        "5hK7M8vPx08HEkg7DWIUAH33pW1o/y8uX9ic8TZ0re4K7NpJAsdwSANLO2/oYFTeprt9NkfuupqEXR/XJgYIxZZCMTQw1v6o/BQUe24GS7by"
        "+yU7MF+vmRMO9kUhS0qLeJt5V9Nfkwz/u637i/Bqb37UVIDQGIXbWfEW8uC7qtlSvVAVtq26sQm9qL+i4AS0ojYGZ6+7p43YXXsIebG2tfPO"
        "jbafvBXRkbeWDMPgNgsNfK0un1uy7/fM/hlBXLgBJm4xD3GEoVAGWpzAXHa7K6MzKNigztMP7mpZ1SErCw0QBlrtBItosHzMeKkg/dRC89Ok"
        "eyMRpktxaq+RK7aEpArNBFnCZ78cpMwoBvkUtOBsvPPVD2wYi3mskB6QaNo33PDMnQl1twSd/A+G38mW"
    ),
    "4ab86c409d815ff912b5c2d5ceb8bea290281dd2": (
        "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"
    ),
}


def _root_tree(objects: dict, revision: str) -> str:
    from test_authority_pin_move_v3_47 import _object, _tree

    kind, body = _object(objects, revision)
    assert kind == "commit"
    return _tree(objects, body.decode().splitlines()[0].removeprefix("tree "))[
        "semantics"
    ]


# ── 88f6f96c, by bytes ────────────────────────────────────────────────────────


def test_88f6f96c_is_a_historical_replay_of_exactly_these_catalogs():
    assert _CANONICAL_AUTHORITY_REVISION != _PIN
    assert set(_HISTORICAL_REPLAY_CATALOG_PINS[_PIN]) == _OVERRIDES
    assert _PIN in _PIN_GIT_OBJECTS
    assert _PIN not in _CANONICAL_GIT_OBJECTS


def test_the_pin_names_the_approved_semantics_tree():
    assert _root_tree(_PIN_GIT_OBJECTS, _PIN) == _APPROVED_SEMANTICS_TREE


def test_every_catalog_88f6f96c_pinned_is_the_blob_88f6f96c_names():
    at_pin = _semantics_blobs(_PIN_GIT_OBJECTS, _PIN)
    pins = _catalog_pins_for_revision(_PIN)
    assert set(pins) == set(_REPLAY_PINNED)
    for name, (artifact_id, blob_sha, semantic_digest) in pins.items():
        _, raw = _catalog_bytes(name, blob_sha)
        assert at_pin[name] == blob_sha, name
        document = load_document_bytes(name, raw).document
        assert digest(document) == semantic_digest, name
        assert document["artifact_id"] == artifact_id, name


def test_the_replay_bytes_are_exactly_the_overridden_catalogs():
    at_pin = _semantics_blobs(_PIN_GIT_OBJECTS, _PIN)
    assert {p.name for p in _88F6_REPLAY.iterdir()} == _OWN_BYTES
    for name, (_, blob_sha, semantic_digest) in _HISTORICAL_REPLAY_CATALOG_PINS[
        _PIN
    ].items():
        path, raw = _catalog_bytes(name, blob_sha)
        owner = (
            _88F6_REPLAY.name
            if name in _OWN_BYTES
            else (_DCD9 if name in _DCD9_BYTES else _V3_62)[:8]
        )
        assert path.parent.name == owner, name
        assert _git_blob_sha(raw) == blob_sha == at_pin[name], name
        assert blob_sha != _CANONICAL_CATALOG_PINS[name][1], name
        assert digest(load_document_bytes(name, raw).document) == semantic_digest, name


# ── the 575ed15e -> 88f6f96c delta ───────────────────────────────────────────


def test_88f6f96c_changes_exactly_binding_catalog_of_the_consumed_catalogs():
    at_pin = _semantics_blobs(_PIN_GIT_OBJECTS, _PIN)
    at_prior = _semantics_blobs(_V3_48_GIT_OBJECTS, _PRIOR)
    changed = {name for name in _REPLAY_PINNED if at_pin[name] != at_prior[name]}
    assert changed == {"binding_catalog.yaml"}


def test_the_binding_catalog_change_is_additive():
    (_, prior_blob, _) = _HISTORICAL_REPLAY_CATALOG_PINS[_PRIOR]["binding_catalog.yaml"]
    prior_raw = (_REPLAY_ROOT / "575ed15e" / "binding_catalog.yaml").read_bytes()
    assert _git_blob_sha(prior_raw) == prior_blob
    prior = load_document_bytes("binding_catalog.yaml", prior_raw).document
    current = load_document_bytes(
        "binding_catalog.yaml", (_88F6_REPLAY / "binding_catalog.yaml").read_bytes()
    ).document
    prior_ids = {b["id"]: b for b in prior["bindings"]}
    current_ids = {b["id"]: b for b in current["bindings"]}
    assert set(prior_ids) < set(current_ids)
    for binding_id, binding in prior_ids.items():
        assert current_ids[binding_id] == binding, binding_id
    assert "l9.binding/python-dependency-package@1" in set(current_ids) - set(prior_ids)


# ── the replay ────────────────────────────────────────────────────────────────


def test_a_lock_coherent_at_88f6f96c_resolves_as_a_historical_replay_not_current():
    lock = _replay_lock(_PIN)
    assert _lock_source_revision(lock) == _PIN != _CANONICAL_AUTHORITY_REVISION
    sources = lock["authority"]["current_global_sources"]
    for name, (_, blob_sha, semantic_digest) in _catalog_pins_for_revision(
        _PIN
    ).items():
        assert sources[name]["source_revision"] == _PIN, name
        assert sources[name]["blob_sha"] == blob_sha, name
        assert sources[name]["semantic_digest"] == semantic_digest, name
        assert _pinned_catalog(lock, Path("."), name) is not None, name


@pytest.mark.parametrize("name", sorted(_OVERRIDES))
def test_an_88f6f96c_lock_carrying_a_current_overridden_catalog_is_refused(name):
    # Never mixed: the current (218057b0) bytes of a catalog 88f6f96c overrides do not resolve
    # under the historical revision.
    lock = yaml.safe_load(Path("semantics.lock.yaml").read_text())
    for source in lock["authority"]["current_global_sources"].values():
        if "source_revision" in source:
            source["source_revision"] = _PIN
    assert _pinned_catalog(lock, Path("."), name) is None


def test_an_88f6f96c_lock_never_resolves_the_v2_contract():
    # implementation_ir_v2.schema.yaml was first pinned at 218057b0. The current bytes relabelled
    # 88f6f96c resolve nothing, so a replay keeps the v1 output it had when 88f6f96c was current.
    lock = yaml.safe_load(Path("semantics.lock.yaml").read_text())
    for source in lock["authority"]["current_global_sources"].values():
        if "source_revision" in source:
            source["source_revision"] = _PIN
    assert _V2_SCHEMA in lock["authority"]["current_global_sources"]
    assert _V2_SCHEMA not in _catalog_pins_for_revision(_PIN)
    assert _pinned_catalog(lock, Path("."), _V2_SCHEMA) is None


@pytest.mark.parametrize("name", sorted(_OVERRIDES))
def test_the_88f6f96c_bytes_under_the_current_pin_are_refused(name):
    lock = yaml.safe_load(Path("semantics.lock.yaml").read_text())
    _, blob_sha, semantic_digest = _HISTORICAL_REPLAY_CATALOG_PINS[_PIN][name]
    lock["authority"]["current_global_sources"][name].update(
        path=str(_88F6_REPLAY / name),
        blob_sha=blob_sha,
        semantic_digest=semantic_digest,
    )
    assert _pinned_catalog(lock, Path("."), name) is None


# ── known bad: mixed, stale and unknown revisions ────────────────────────────


def test_a_lock_mixing_the_current_pin_and_88f6f96c_has_no_revision():
    lock = yaml.safe_load(Path("semantics.lock.yaml").read_text())
    lock["authority"]["current_global_sources"]["product_kinds.yaml"][
        "source_revision"
    ] = _PIN
    assert _lock_source_revision(lock) is None


def test_a_derived_lock_with_one_catalog_at_88f6f96c_is_refused(tmp_path):
    args = _derived_state(tmp_path)
    _edit_derived_lock(
        args,
        lambda lock: lock["authority"]["current_global_sources"][
            "binding_catalog.yaml"
        ].update(source_revision=_PIN),
    )
    assert "source_revision:binding_catalog.yaml" in _lock_failures(args)


@pytest.mark.parametrize("stale", [_PIN, _PRIOR, _V3_47, _ACBD, _DCD9])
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


def test_the_replay_table_names_exactly_the_prior_pins():
    assert set(_HISTORICAL_REPLAY_CATALOG_PINS) == {
        _DCD9,
        _ACBD,
        _V3_47,
        _PRIOR,
        _PIN,
        _V3_62,
        "1a98aa83a5c71492ea8a5746ebea63de0495783b",
        "bd9cf6641f8cd11837c5abce220381539e862227",
        "6f4ab2cfd6956353335612ba3ede6789233ff58d",
        "4926bd02f15716e07e472630a59b0eded081c198",
    }

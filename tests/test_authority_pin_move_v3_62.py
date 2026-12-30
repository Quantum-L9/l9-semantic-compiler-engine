"""The canonical Quantum-L9/.github pin moved 88f6f96c (v3.55.0) -> 218057b0 (v3.62.0).

Operator ruling, campaign COG-SEMANTIC-REBIRTH-01, 2026-12-22 (docs/adr/0012): the pin moves to an
admitted Foundation revision at or after v3.58.0, overriding the earlier "pin stays" rulings
MC-A252 / MC-A276 for that campaign. 218057b0 is .github main at #434, the merge that carries the
owner's AdmissionDecisionPacket for Semantic Foundation v3.62.0
(docs/semantic-foundation/v3.62.0/admission-decision.json: decision ``admit``, candidate d16b0a6f,
owner record issue comment 7878942677); its semantics/ tree is the approved tree 1643885e. These
tests prove the move offline, from the real git objects of both revisions (commit -> root tree ->
semantics/ tree, each verified against its own object id), mirroring the earlier pin moves:

* the revision: its semantics/ tree is 1643885e; every catalog it pinned is the blob 218057b0 names,
  found in exactly one vendored copy, with the pinned semantic digest; a lock coherent at it resolves as
  a historical replay. The pin has since moved on to 1a98aa83 (v3.63.0,
  tests/test_authority_pin_move_v3_63.py), which changes three catalogs; 218057b0 keeps its bytes of them
  under authority/replay/218057b0/. Mixed, stale and unknown revisions are refused.
* the delta: of the catalogs 88f6f96c pinned, binding_catalog.yaml and technology_capabilities.yaml
  change bytes. The technology id ``gate-sdk`` is renamed ``gate-sdk-transport`` and nothing else in
  that catalog changes; the binding catalog follows the rename in python-gate-node@1 and adds one
  validation binding, with every other binding unchanged.
* the v2 contract: implementation_ir_v2.schema.yaml (l9.schema/implementation-ir@2, carrying the
  v3.58.0 composition-root disposition consumer_owned) is pinned for the first time and is a lock
  source exactly for a product kind whose target binding declares that it consumes
  l9.implementation-ir/v2.
* the replays: 88f6f96c, 575ed15e, 95015fcb and acbd296b override binding_catalog.yaml and
  technology_capabilities.yaml and never resolve the v2 contract (tests/test_authority_pin_move_v3_55,
  _v3_48, _v3_47).
* the WorkflowSpec copies and the two workflow bindings are unchanged by the move: the copies are
  still the admitted blob, and the bindings are still a typed Unknown assumed through the
  admitted_bundle patch (Quantum-L9/.github#323), never claimed admitted.
"""

from __future__ import annotations

import copy
from pathlib import Path

import pytest
import yaml
from test_authority_pin_move_v3_47 import (
    _catalog_bytes,
    _object,
    _replay_lock,
    _semantics_blobs,
    _tree,
)
from test_authority_pin_move_v3_55 import _PIN_GIT_OBJECTS as _V3_55_GIT_OBJECTS
from test_product import (
    _CANONICAL_GIT_OBJECTS,
    _derived_state,
    _edit_derived_lock,
    _lock_failures,
)

from l9_semantic_compiler.engine.canonical import digest
from l9_semantic_compiler.engine.errors import InvalidSpec, RevisionMismatch
from l9_semantic_compiler.engine.loader import load_document_bytes
from l9_semantic_compiler.passes import validate
from l9_semantic_compiler.passes.implementation import (
    CONSUMER_OWNED,
    IMPLEMENTATION_IR_V2_SCHEMA_ARTIFACT,
    ImplementationAuthority,
    binding_consumes_ir_v2,
)
from l9_semantic_compiler.passes.python_node import (
    REPLAY_TRANSPORT_TECHNOLOGIES,
    TRANSPORT_TECHNOLOGY,
)
from l9_semantic_compiler.product.compiler import (
    _CANONICAL_AUTHORITY_REVISION,
    _CANONICAL_CATALOG_PINS,
    _HISTORICAL_REPLAY_CATALOG_PINS,
    _REPLAY_UNPINNED_CATALOGS,
    _applicable_catalogs,
    _catalog_pins_for_revision,
    _git_blob_sha,
    _lock_source_revision,
    _pinned_catalog,
    generate_product_lock,
)

_PIN = "218057b03a76f7af51cf51f5cc647831b1de772e"
_APPROVED_SEMANTICS_TREE = "1643885ea5e6631ed9df2609b305f8ea23a5de87"
_PRIOR = "88f6f96c2c1d7b61d7be3ede05df603f2174110b"
_V3_48 = "575ed15e534530ae9f94af3b50fbdd37a12535dc"
_V3_47 = "95015fcb19fa5125073d38b1f706088676853598"
_ACBD = "acbd296b0714d83000e4262c737e4aa34ace32d3"
_DCD9 = "dcd9d0092740756c19ac681d399bd438409bdc52"
_ADMITTED = Path("authority/admitted/.github")
_REPLAY_ROOT = Path("authority/replay")
_BUNDLE = Path("authority/admitted/semantic-compiler-foundation")
_V2_SCHEMA = "implementation_ir_v2.schema.yaml"
_FIRST_PINNED_BY_ADR_0015 = {
    "compilation_profiles.yaml",
    "solver_catalog.yaml",
    "law_ir.schema.yaml",
    "port_obligation_ir.schema.yaml",
}
# Pinned before, in their own table; lock sources of a product since docs/adr/0017.
_LOCKABLE_SINCE_ADR_0017 = {"architecture_patterns.yaml", "derivation_profiles.yaml"}
_CHANGED = {"binding_catalog.yaml", "technology_capabilities.yaml"}
_V3_63_OVERRIDES = {
    "binding_catalog.yaml",
    "product_topology.schema.yaml",
    "repository_registry.yaml",
}
_FIRST_PINNED_BY_ADR_0021 = {
    "behavior_contract.schema.yaml",
    "implementation_ir_v3.schema.yaml",
    "structural_requirements_ir.schema.yaml",
}
_FIRST_PINNED_BY_ADR_0022 = {"service_archetypes.yaml", "website_archetypes.yaml"}
_FIRST_PINNED_BY_ADR_0026 = {"implementation_ir_v4.schema.yaml"}
_V3_64 = "bd9cf6641f8cd11837c5abce220381539e862227"
_V3_66 = "6f4ab2cfd6956353335612ba3ede6789233ff58d"
_V3_67 = "4926bd02f15716e07e472630a59b0eded081c198"
# What v3.64.0 changed (docs/adr/0022); every older revision keeps its own bytes of them.
_CHANGED_BY_ADR_0022 = {
    "authority_model.yaml",
    "binding_catalog.yaml",
    "compilation_profiles.yaml",
    "product_kinds.yaml",
    "product_topology.schema.yaml",
    "technology_capabilities.yaml",
}
_V3_63 = "1a98aa83a5c71492ea8a5746ebea63de0495783b"
# The exact 218057b0 commit, root tree and semantics/ tree objects test_product carried until the move to
# 1a98aa83 (byte-identical, moved here).
_PIN_GIT_OBJECTS = {
    "218057b03a76f7af51cf51f5cc647831b1de772e": (
        "eNp9U8muq0YQzZqvaCmLJLJ83QzNIL1EAYMZDB6wsX3vDpqmwWZyAzbm6+O8JItIUWpxVKo6JdVwCjdVVfSAF1T0Q88IATzKUlVIBEUSFcRnWg"
        "xxLMoSQWKsCETiMUwSmCHItTEjdQ+QDBNFiDEURJzxiUwkCGOEMUSigrNMVrUkljLM/8MXVA1DRcMoIYkKVQ1hKGeqRvhMTFReU2UhTVAmpVw8"
        "9HnDgEvfYJBXWdTgm8grkqRoaIbZq+2bMW3o70NHWPdRN4y05euDFn0+JB+4qX4DvKIpiihpSAUz+DYOfx+2JwzYRe8MCfj2d9nv/1tGW9oVFM"
        "z/NMOy3Q3Y2TtwcO2NfoxC63ucAxx4dits6Lqx1PW9sfeYB91hGS75eK8MA4ryUn8nqbvXHayST4SFdtKhQ1PjtrusnS3PgTBB9uGorb3ZSquj"
        "lxz06zQuqDYOfkwX9j0/+PLpKbu1yq6J83APHo6m/pPEF01Y49nEAWXFRB9P/qXUvddRsNygaXefiaKrnWSfaIWvdlxdhwn5z+tOZPwavRaTla"
        "sBP4z2cfI5gHNbV9L7VzBeY3rkj9Zk6TQfUXiHl6jQ7OXgPdDlEGVYceCdDzG2mtp3OnEvlAeFeRwYVjQsFCtQ8GBYeJlFbsWf7v0N27IXLFpq"
        "h6kT+f2NV1Ozd8XO0Jh2MM874ep6wnQeOdBlj/IQLqL7A23uYTGFcM9bW4F1XzpPiafDSe/iNs+CJeudmRGWjy3fNtDyh14/U7bhANXFp1wtpZ"
        "V/29qtMeg9u92Y3I9rx1zMiku9OPnkvHhc4e1I0Zb6j7q85kf/gHbnUfzSOFDrhnZfbdu3/spx27Dpsj6uxlSYvmwcw6UGx246efQtbVzaCvxy"
        "cRwNS0mRb1nwsALIgXPT2RG5HXMxbcc81rWXkfW6WOjxtqjtK1Ok1pzl14PvXQN73C3U++tCeyH32k3g3SbMgf1KMtcG2ZuRI9NmOXQSa3Moiv"
        "K4gXwSlgZMV89q0zubRe5T0ey0ndLTGA1XdTjVd/u9SedToNuqdh5J6Inm8muXb0/7tej2l9a0zovphbp1fl4pyluz9cIKPW29PjjyM/Jzfth+"
        "ccDkYel6yPa2ltQ1piIl+/eNf/UCNHB//YS1Mf/7I7iAMEpAO5QlYOQ+kK4HP0qiBDLWVGA/xHU/VHNfW+AyHlIyx80bqiYpSrJoSYxJNpTzit"
        "QpKefag41I5jjH8k0wBw/xQxY+IIjTqui6oqlBSnDx3fm5JiTtQJ8T0Dxrwn7qgG4G7nF+iAzPWh7freCGpeBN7fOi+1d7v3B/AP8/l8Q="
    ),
    "15fd82b2743751f9a0ca364e53a72e41c0bb0f50": (
        "eNorKUpNVTA0NDVmMDEAAgW95JzE0pRUhhrRHX+cZhR//dHd+bp94cuO4y+cVhkaGJiZmACV5KekFiUmJWWW6FUm5uYw6Jo278rK59hi/uxqPF"
        "do5fMblUtuQ01LzyzJKE1imJguYOW6v/7J7uu91T/stvYllGuWw0wDKslMz8svSmV4ZRIZNpGRNdd8dXLRIht3Do6niS+g5uRYMignz//0KenQ"
        "nHculYXrtLI2/j1z6Q5UtqwY5CQGvbzbQTNbnnxdkfqk723Soa+fPd48gdkCcmhOZh7QxUAHH7x2wcckkPXgBvGGgPTzcZOfBbvvgCp0dHf1Cw"
        "nWy01hKN4xL+z+5D9zCtt2LmEyb52m/+XhZKgiZ38X13h/t3hnfz+XUOcQkGoHna+N4XvmFv+5vDdH9Jc5n2CreT5ctV9IkKdTaIinnztI6dQb"
        "kk9unDjT5Gohu85kVkHcem+25xCP+FjGB4fFBwODIzEnPiy1qDgzPy81JT64NDk5tbg4vyg+oCg/LTMntTi+zCTeyMDITNfQUNfQgEEwYmvXRr"
        "3Qie/yJcqXG9gJTz3gdxdquY+ns6tfsCtDEjAyfb8z2M6x8dJ4+O/xyymfpotAlfgmZqeCTGX4MGnXi850K9az3xYmFjRppWrfmfAJqibI1dHF"
        "1xXk+swZ8ksEzr5eyl7NFju/so991gxuFpii1IJ8vdxshgNmynu8c64Itmd9mNR6hmXx5CkpUVAlwa7OoUGeIZEgk5YyvnXyn9tVtrV0oWOvlD"
        "HTMrPzJ2DKQgMC/IPAARsiGMfU6pL/ezXrO30z89xfe/j3LIWqCvF38QcpYRN/zhOu7Kxy7+3LQJ3LC9lfSPuYQwI0JT+5mGF6tSbDY9PWnuCT"
        "ehYK7FGC7/2nH4aakJOTq1dSUcLwoWT9m/CiX7onXCQv/rA84t292uwjxIT8gmKG6vu3z+w6JWUbVf6n/oIVp1aUpTc0XRbk52QmZ6YWM+Q+0N"
        "XerKG5f/au8oIJxVbsD95/3g5RUgQMlKKSYoZtu84aZpjnbVNX4Zt9MPPgxCOWwSVQFaXAGE0FKvkXprT+yhaF8OWFJ8stXiZVv4iPOgNRUpxc"
        "lFkAVHF/z5sdXyv21G4+Z7PS3Gj7mh6O3DCoitTcxLySTKB3xZw74pY+S5a7eV+NczPrj1fKS++1w9SUlGTmpRczBH0Nf3v17/+b2is+yzOmOU"
        "95LD/LEaqkpCixJDW9kiGt7cphj0OMrHEBEaF37DdzHXRt44YoKUnNLcgBKipmYHmWtD3LbfqfDe+tbj6WTNluGrAoCRqw5flF2Wk5+eW6wCyX"
        "WpSWmJyqW5Sangk0vhKcA1c9037t6VJhHrRH9Nz8H/O452xmnAIABhTPbg=="
    ),
    "1643885ea5e6631ed9df2609b305f8ea23a5de87": (
        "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"
    ),
}
_WORKFLOW_SPEC = "workflow_spec.schema.yaml"
_WORKFLOW_SPEC_COPIES = (
    _BUNDLE / "semantics" / _WORKFLOW_SPEC,
    Path("src/l9_semantic_compiler/resources") / _WORKFLOW_SPEC,
)
_WORKFLOW_BINDINGS = (
    "l9.binding/workflow-spec-to-semantic-compiler-plan@1",
    "l9.binding/workflow-stage-context@1",
)


def _admitted(name: str) -> dict:
    """Catalog *name* as 218057b0 pinned it: its replay copy, or the current one when unchanged."""
    _, blob_sha, _ = _catalog_pins_for_revision(_PIN)[name]
    return load_document_bytes(name, _catalog_bytes(name, blob_sha)[1]).document


def _replayed(name: str) -> dict:
    return load_document_bytes(
        name, (_REPLAY_ROOT / "88f6f96c" / name).read_bytes()
    ).document


# ── the new pin, by bytes ─────────────────────────────────────────────────────


def test_218057b0_is_a_historical_replay_of_the_catalogs_changed_since():
    assert _CANONICAL_AUTHORITY_REVISION != _PIN
    assert _PIN in _PIN_GIT_OBJECTS and _PIN not in _CANONICAL_GIT_OBJECTS
    assert (
        set(_HISTORICAL_REPLAY_CATALOG_PINS[_PIN])
        == _V3_63_OVERRIDES | _CHANGED_BY_ADR_0022
    )
    kept = _REPLAY_ROOT / _PIN[:8]
    assert {p.name for p in kept.iterdir()} == _V3_63_OVERRIDES


def test_the_pin_names_the_approved_semantics_tree():
    kind, body = _object(_PIN_GIT_OBJECTS, _PIN)
    assert kind == "commit"
    root = body.decode().splitlines()[0].removeprefix("tree ")
    assert _tree(_PIN_GIT_OBJECTS, root)["semantics"] == _APPROVED_SEMANTICS_TREE


def test_every_catalog_218057b0_pinned_is_the_blob_218057b0_names():
    at_pin = _semantics_blobs(_PIN_GIT_OBJECTS, _PIN)
    pins = _catalog_pins_for_revision(_PIN)
    assert set(pins) == set(_CANONICAL_CATALOG_PINS) - (
        _FIRST_PINNED_BY_ADR_0021
        | _FIRST_PINNED_BY_ADR_0022
        | _FIRST_PINNED_BY_ADR_0026
    )
    for name, (artifact_id, blob_sha, semantic_digest) in pins.items():
        _, raw = _catalog_bytes(name, blob_sha)
        assert at_pin[name] == blob_sha, name
        document = load_document_bytes(name, raw).document
        assert digest(document) == semantic_digest, name
        assert document["artifact_id"] == artifact_id, name


def test_a_lock_coherent_at_218057b0_resolves_as_a_historical_replay_not_current():
    lock = _replay_lock(_PIN)
    assert _lock_source_revision(lock) == _PIN != _CANONICAL_AUTHORITY_REVISION
    for name in _catalog_pins_for_revision(_PIN):
        assert _pinned_catalog(lock, Path("."), name) is not None, name


# ── the 88f6f96c -> 218057b0 delta ───────────────────────────────────────────


def test_218057b0_changes_exactly_two_of_the_catalogs_88f6f96c_pinned():
    at_pin = _semantics_blobs(_PIN_GIT_OBJECTS, _PIN)
    at_prior = _semantics_blobs(_V3_55_GIT_OBJECTS, _PRIOR)
    carried = set(_catalog_pins_for_revision(_PRIOR))
    assert {name for name in carried if at_pin[name] != at_prior[name]} == _CHANGED


def test_the_technology_catalog_change_is_exactly_the_transport_id_rename():
    prior, current = (
        _replayed("technology_capabilities.yaml"),
        _admitted("technology_capabilities.yaml"),
    )
    renamed = copy.deepcopy(prior)
    hits = [t for t in renamed["technologies"] if t["id"] == "gate-sdk"]
    assert len(hits) == 1
    hits[0]["id"] = TRANSPORT_TECHNOLOGY
    assert renamed == current
    assert TRANSPORT_TECHNOLOGY == "gate-sdk-transport"
    assert REPLAY_TRANSPORT_TECHNOLOGIES == {"gate-sdk"}
    assert "gate-sdk" not in {t["id"] for t in current["technologies"]}


def test_the_binding_catalog_change_is_the_rename_plus_one_added_binding():
    prior, current = (
        _replayed("binding_catalog.yaml"),
        _admitted("binding_catalog.yaml"),
    )
    prior_ids = {b["id"]: b for b in prior["bindings"]}
    current_ids = {b["id"]: b for b in current["bindings"]}
    assert set(current_ids) - set(prior_ids) == {
        "l9.binding/validation/local-sat-law-ir@1"
    }
    assert set(prior_ids) < set(current_ids)
    changed = {i for i, b in prior_ids.items() if current_ids[i] != b}
    assert changed == {"l9.binding/python-gate-node@1"}
    renamed = copy.deepcopy(prior_ids["l9.binding/python-gate-node@1"])
    assert renamed["target"]["transport_technology"] == "gate-sdk"
    renamed["target"]["transport_technology"] = TRANSPORT_TECHNOLOGY
    assert renamed == current_ids["l9.binding/python-gate-node@1"]
    # Nothing outside ``bindings`` changes.
    assert {k: v for k, v in prior.items() if k != "bindings"} == {
        k: v for k, v in current.items() if k != "bindings"
    }


def test_every_target_binding_technology_is_registered_at_the_new_pin():
    technologies = {
        t["id"] for t in _admitted("technology_capabilities.yaml")["technologies"]
    }
    for binding in _admitted("binding_catalog.yaml")["bindings"]:
        if binding.get("class") != "target":
            continue
        target = binding.get("target") or {}
        for key in ("technology", "transport_technology"):
            if target.get(key) is not None:
                assert target[key] in technologies, (binding["id"], key)


# ── the v2 contract, first pinned here ───────────────────────────────────────


def test_the_v2_contract_is_pinned_and_admits_a_consumer_owned_root():
    artifact_id, blob_sha, _ = _CANONICAL_CATALOG_PINS[_V2_SCHEMA]
    assert artifact_id == IMPLEMENTATION_IR_V2_SCHEMA_ARTIFACT
    assert _semantics_blobs(_PIN_GIT_OBJECTS, _PIN)[_V2_SCHEMA] == blob_sha
    # 88f6f96c carried a v2 schema too, at different bytes, without the disposition.
    assert _semantics_blobs(_V3_55_GIT_OBJECTS, _PRIOR)[_V2_SCHEMA] != blob_sha
    authority = ImplementationAuthority(
        revision=_PIN,
        schema=_admitted(_V2_SCHEMA),
        binding_catalog={},
        technology_catalog={},
    )
    assert authority.emits_v2 and authority.admits_consumer_owned_root
    root = authority.schema["properties"]["composition"]["properties"]["root"]
    assert CONSUMER_OWNED in root["properties"]["disposition"]["enum"]


def test_no_revision_before_this_pin_resolves_the_v2_contract():
    assert set(_REPLAY_UNPINNED_CATALOGS) == set(_HISTORICAL_REPLAY_CATALOG_PINS)
    assert _REPLAY_UNPINNED_CATALOGS[_PIN] == (
        _FIRST_PINNED_BY_ADR_0021
        | _FIRST_PINNED_BY_ADR_0022
        | _FIRST_PINNED_BY_ADR_0026
    )
    for revision, unpinned in _REPLAY_UNPINNED_CATALOGS.items():
        if revision in (_PIN, _V3_63, _V3_64, _V3_66, _V3_67):
            continue
        # docs/adr/0015 pins four more sources for the first time at 218057b0, and docs/adr/0017
        # makes two already pinned ones lockable.
        assert unpinned == {
            _V2_SCHEMA,
            *_FIRST_PINNED_BY_ADR_0015,
            *_LOCKABLE_SINCE_ADR_0017,
            *_FIRST_PINNED_BY_ADR_0021,
            *_FIRST_PINNED_BY_ADR_0022,
            *_FIRST_PINNED_BY_ADR_0026,
        }, revision
        assert unpinned.isdisjoint(_catalog_pins_for_revision(revision)), revision


def test_the_v2_contract_is_a_lock_source_exactly_where_a_binding_consumes_v2():
    kinds, bindings = _admitted("product_kinds.yaml"), _admitted("binding_catalog.yaml")
    consuming = {
        (b.get("applies_to") or {}).get("product_kind")
        for b in bindings["bindings"]
        if b.get("class") == "target" and binding_consumes_ir_v2(b)
    }
    assert consuming == {"dependency"}
    for kind, archetype in (("node", "node_archetypes.yaml"), ("dependency", None)):
        applicable = set(
            _applicable_catalogs({"product": {"kind": kind}}, kinds, bindings)
        )
        assert (_V2_SCHEMA in applicable) is (kind in consuming), kind
        if archetype:
            assert archetype in applicable
    # Without the binding catalog nothing declares a v2 consumer, so v2 is never applicable.
    assert _V2_SCHEMA not in _applicable_catalogs(
        {"product": {"kind": "dependency"}}, kinds
    )


def test_a_node_derived_lock_carries_no_v2_contract(tmp_path):
    args = _derived_state(tmp_path)
    lock = yaml.safe_load(Path(args["authority_lock_path"]).read_text())
    assert _V2_SCHEMA not in lock["authority"]["current_global_sources"]
    assert _lock_failures(args) == []


def test_a_node_derived_lock_naming_the_v2_contract_is_refused(tmp_path):
    args = _derived_state(tmp_path)
    _, blob_sha, semantic_digest = _CANONICAL_CATALOG_PINS[_V2_SCHEMA]
    lock_dir = Path(args["authority_lock_path"]).parent
    sources = yaml.safe_load(Path(args["authority_lock_path"]).read_text())[
        "authority"
    ]["current_global_sources"]
    relative = str(Path(sources["binding_catalog.yaml"]["path"]).parent / _V2_SCHEMA)
    (lock_dir / relative).write_bytes((_ADMITTED / _V2_SCHEMA).read_bytes())
    _edit_derived_lock(
        args,
        lambda lock: lock["authority"]["current_global_sources"].update(
            {
                _V2_SCHEMA: {
                    "blob_sha": blob_sha,
                    "path": relative,
                    "semantic_digest": semantic_digest,
                    "source_revision": _PIN,
                }
            }
        ),
    )
    assert f"source_not_applicable:{_V2_SCHEMA}" in _lock_failures(args)


# ── known bad: mixed, stale and unknown revisions ────────────────────────────


def test_a_lock_mixing_the_new_pin_and_88f6f96c_has_no_revision():
    lock = yaml.safe_load(Path("semantics.lock.yaml").read_text())
    lock["authority"]["current_global_sources"]["product_kinds.yaml"][
        "source_revision"
    ] = _PRIOR
    assert _lock_source_revision(lock) is None


@pytest.mark.parametrize("stale", [_PRIOR, _V3_48, _V3_47, _ACBD, _DCD9])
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


def test_the_replay_table_names_exactly_the_prior_pins():
    assert set(_HISTORICAL_REPLAY_CATALOG_PINS) == {
        _DCD9,
        _ACBD,
        _V3_47,
        _V3_48,
        _PRIOR,
        _PIN,
        _V3_63,
        _V3_64,
        _V3_66,
        _V3_67,
    }


# ── the WorkflowSpec copies (ADR-046:81) are unchanged by the move ───────────


def test_both_workflow_spec_copies_are_the_admitted_bytes_of_the_current_pin():
    """218057b0 left the schema alone; v3.66.0 adds ``decided_by`` (docs/adr/0029)."""
    blob = _semantics_blobs(_PIN_GIT_OBJECTS, _PIN)[_WORKFLOW_SPEC]
    assert blob == _semantics_blobs(_V3_55_GIT_OBJECTS, _PRIOR)[_WORKFLOW_SPEC]
    current = _semantics_blobs(_CANONICAL_GIT_OBJECTS, _CANONICAL_AUTHORITY_REVISION)
    for path in _WORKFLOW_SPEC_COPIES:
        assert _git_blob_sha(path.read_bytes()) == current[_WORKFLOW_SPEC], path


def test_the_admitted_workflow_spec_requires_calculus_ref():
    validate.workflow_spec_schema.cache_clear()
    schema = validate.workflow_spec_schema()
    assert "calculus_ref" in schema["properties"]["workflow"]["required"]


def test_a_workflow_spec_omitting_calculus_ref_is_refused_at_stage_1():
    validate.workflow_spec_schema.cache_clear()
    document = yaml.safe_load(Path("workflow-spec.yaml").read_text())
    validate._validate_workflow_spec(document)
    del document["workflow"]["calculus_ref"]
    with pytest.raises(InvalidSpec) as refused:
        validate._validate_workflow_spec(document)
    assert refused.value.diagnostics["field"] == "workflow.calculus_ref"


# ── the workflow bindings stay a typed Unknown (ADR-046:73, 82; #323) ────────


def test_the_admitted_binding_catalog_does_not_carry_the_workflow_bindings():
    ids = {b["id"] for b in _admitted("binding_catalog.yaml")["bindings"]}
    assert ids.isdisjoint(_WORKFLOW_BINDINGS)


def test_the_workflow_bindings_remain_assumed_through_the_bundle_patch_not_admitted():
    lock = yaml.safe_load(Path("semantics.lock.yaml").read_text())
    assert lock["authority"]["mode"] == "assumed_admitted_bundle"
    coordinates = lock["resolved_semantic_compiler_coordinates"]
    assert tuple(coordinates["workflow_projection_bindings"]) == _WORKFLOW_BINDINGS
    patch = (_BUNDLE / "patches" / "binding_catalog.patch").read_text()
    for binding_id in _WORKFLOW_BINDINGS:
        assert f"- id: {binding_id}" in patch, binding_id
    note = lock["authority"]["current_global_sources"]["binding_catalog.yaml"][
        "admission_note"
    ]
    assert "Quantum-L9/.github#323" in note

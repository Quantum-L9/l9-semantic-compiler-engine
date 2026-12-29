"""The canonical Quantum-L9/.github pin moved bd9cf664 (v3.64.0) -> 6f4ab2cf (v3.66.0), docs/adr/0026.

6f4ab2cf is .github main at #492, the merge that carries the owner's AdmissionDecisionPacket for Semantic
Foundation v3.66.0 (docs/semantic-foundation/v3.66.0/admission-decision.json: decision ``admit``, candidate
1eb7a4f9, owner record issue comment 8196465164); its semantics/ tree is the signed tree 60721523. v3.65.0 is
admitted too and was never pinned: it changes no catalog this compiler consumes. The move is proven offline,
from the real git objects of both revisions, as the earlier moves are.

* the revision: every catalog it pinned is the blob 6f4ab2cf names; a lock coherent at it resolves as a
  historical replay. The pin has since moved on to 4926bd02 (v3.67.0, tests/test_authority_pin_move_v3_67.py),
  which changes one of them, kept under authority/replay/6f4ab2cf/. Mixed and stale revisions are refused.
* the delta: of the catalogs bd9cf664 pinned, four change; the two that list entries only gain them.
* the first pin: ImplementationIR v4, which no earlier revision resolves.
* a service's target binding is never the implied choice, and an adapter composition, which this compiler does
  not lower, is refused by name.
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
    _lock_source_revision,
    _pinned_catalog,
    generate_product_lock,
)

_PIN = "6f4ab2cfd6956353335612ba3ede6789233ff58d"
_SIGNED_SEMANTICS_TREE = "607215233c0b1bd7a8b60eb18af5332ed9edfc14"
_V3_67_OVERRIDES = {"binding_catalog.yaml"}
_SERVICE_BINDING = "l9.binding/python-http-service@1"

# The exact 6f4ab2cf commit, root tree and semantics/ tree objects test_product carried until the move to
# 4926bd02 (byte-identical, moved here).
_PIN_GIT_OBJECTS = {
    "6f4ab2cfd6956353335612ba3ede6789233ff58d": (
        "eNp9k0mPq1YQhbPmV1wpiyRC3cwXiF6ih23M0DbG2HhgB5cLBjNeJsOvT/dLsotyFlWlUp0j1eJDdVlmPeB4ifupJxiDCCJeUFmFw5wEpRjFYhwJiEMCl8"
        "QRlhVWEthEUBKqCQmueiAiKRZhFLFJFEVJyLJQjrAqchDGIYtEHKIEQSzw/94nKESiGkJOlhQR4USMeAmySQxZNYIqFDgesVICZSoc+kdNgJV+lhWei6wC"
        "3wROFkVZlWhE5qavX3Gdfh86TLr3qia4Keb3NOsfQ/SO6vJPwMmqIsmiAEVAs5+i0I9ne0yAkfXmEIFv/9i+/68tbdIuS8Hbl1a6YTnANVxwsgxHO/ue/m"
        "NPAQpM3RatNG211rTj6mgTZ6WjtbfmwqM8DJL/KDRNi5F+1CwSTwrssloc8Ks4WHdek3zjQIFsxp1g8C/J/bA9S3fCJPwweCNz9FzBpW0y83n32J7l07IE"
        "tSR4TLorTPscjrGSO07hUYAW2QOzlZTRHP3R3/RVdHLTym07ddPs75Zxh4467m2a1lZPuPjlONlPGY/aSOqOvW4fFIgIpN00CYzjIh3uY4hof7SV105inm"
        "SV3hRSDW6WJ6vYYaO96T9XXX2m5dNe8DRZY/ItBRz6YjbHw2xobkBfipDeEWucaqFcs8OhM2/WyWLucYsvo7TzURxZCpvkyUH17paY0KpKAf6arvyr5Rb4"
        "dpb8l9Sqz0ofc6G/0Sd9eXjbvOQsnxuumxwqs9sFR9uyt+X4qBpRT7wrBfz5rihaUKmMfzkMlyClZbc0O8WUyYfqO00UbIQVYwb31TnZOY3iL9fjxr3UQ1"
        "fdVZZrKXBF5XDTme2tQFYhBMzGq8sk9IosHwLekq0psnHRbzf5k7Wjxvswbppwyy+nVm+ratxXFKikDD4PVZnDPG+blmdg77yUy4GkS+Bw53bjd8y6lseX"
        "Ho5We90LrEO/jPTlrDufW5BBAfuh8YpQnYblnGJOqXt5WbD+8dTdJ5FoLW/mbD3p6ZMbtkuA2ma/Pj1JnB7Fljs1s/+igHdu5PWuaMdtUJo7ntjTrIezN+"
        "Jgstfabl/1xnx4eNJ9aV9Tabnn3k4kut9qcDJvFTYpIJjuJbl73YRK4/Vci4dpQyjwRwhvF+pvJnRn899EUHtMUgyaoSgAwe2Aux78LKo8SEhdguMQVv1Q"
        "vu1UBhXhEGOmISHqMxQWb03YfbUFJnFcU1Rco+7XDpefhgy9JfVQxWGf1dVvv3/moprEoH9gUE8VJr90YBTeIXxnQRiXWfdJWQVijLKvgfoLwtWSrQ=="
    ),
    "b6c239081e1565dcd4db3c1c31fdbe780530f38f": (
        "eNorKUpNVTA0tDRgMDEAAgW95JzE0pRUBg/VZV8WVtq9n9O59wa78Rd2WZsFqoYGBmYmJkAl+SmpRYlJSZklepWJuTkMuqbNu7LyObaYP7sazxVa+fxG5Z"
        "LbUNPSM0sySpMYhFXe8my/U3Bru5y/uIXA2Q4F3zctMNOASjLT8/KLUhlemUSGTWRkzTVfnVy0yMadg+Np4guoOTmWDMrJ8z99Sjo0551LZeE6rayNf89c"
        "ugOVLSsGOYlBL+920MyWJ19XpD7pe5t06OtnjzdPYLaAHJqTmQd0MdDBB69d8DEJZD24QbwhIP183ORnwe47oAod3V39QoL1clMY5rMtUpcTdT/065HTMs"
        "UtQg23H/srQxU5+7u4xvu7xTv7+7mEOoeAVDvofG0M3zO3+M/lvTmiv8z5BFvN8+Gq/UKCPJ1CQzz93EFKp96QfHLjxJkmVwvZdSazCuLWe7M9h3jExzI+"
        "OCw+GBgciTnxYalFxZn5eakp8cGlycmpxcX5RfEBRflpmTmpxfFlJvFGBkZmuoaGuoYGDIIRW7s26oVOfJcvUb7cwE546gG/u1DLfTydXf2CXRmSnGYU+3"
        "5nsJ1j46Xx8N/jl1M+TReBKvFNzE4FmcrwYdKuF53pVqxnvy1MLGjSStW+M+ETVE2Qq6OLryvI9VvueIWxW/L/WuV1PNdq822mt1VNDTBFqQX5ernZDAsf"
        "c54U+HdqzvG3SXeX3l95NlBr+xSokmBX59Agz5BIkElLGd86+c/tKttautCxV8qYaZnZ+RMwZaEBAf5B4IANEYxjanXJ/72a9Z2+mXnurz38e5ZCVYX4u/"
        "iDlJTJrl13u/lR5AodpRzfZS/yPuyb2A8J0JT85GKGlLtrLflmH3GSWXZv7r7/jZ+P32//CzUhJydXr6SihGG5iVLcsQTxXa/3X+Re4vBn10WH7mqICfkF"
        "xQwlvZP/ThK75dh3audfQXHj9vcbb2RBZAvyczKTM1OLGXIf6Gpv1tDcP3tXecGEYiv2B+8/b4coKQIGSlFJMUNbEfuXC8YTP/xa09mzY0vr0RCu7kVQVx"
        "SVpqXpleQDE+b9bu0QsdXe4i2Bnmvagh8W8meyRkGNKQVGeyrQnAqWx0wHlrPvlO8Xe37xnF54fXWSH0RJcXJRZgFQBWvzlIypixg+Bk78uCGvjsk3OeQu"
        "E1RFam5iXkkmMEwSikSVbbilr6/Yxrex66ux3s23f0RgakpKMvPSixmCvoa/vfr3/03tFZ/lGdOcpzyWn+UIVVJSlFiSml7JkNZ25bDHIUbWuICI0Dv2m7"
        "kOurZxQ5SUpOYW5AAVFTOwPEvanuU2/c+G91Y3H0umbDcNWJQE9Xd5flF2Wk5+uS4wX6YWpSUmp+oWpaZnAo2vBGfTVc+0X3u6VJgH7RE9N//HPO45mxmn"
        "AADMnd2o"
    ),
    "607215233c0b1bd7a8b60eb18af5332ed9edfc14": (
        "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"
    ),
}


def _at_pin(name: str) -> dict:
    """Catalog *name* as 6f4ab2cf pinned it: its replay copy, or the current one when unchanged."""
    _, blob_sha, _ = _catalog_pins_for_revision(_PIN)[name]
    return load_document_bytes(name, _catalog_bytes(name, blob_sha)[1]).document


def _self_host_lock() -> dict:
    return yaml.safe_load(Path("semantics.lock.yaml").read_text())


# ── the new pin, by bytes ─────────────────────────────────────────────────────


def test_6f4ab2cf_is_a_historical_replay_of_exactly_the_catalog_v3_67_changed():
    assert _CANONICAL_AUTHORITY_REVISION != _PIN
    assert _PIN not in _CANONICAL_GIT_OBJECTS
    assert set(_HISTORICAL_REPLAY_CATALOG_PINS[_PIN]) == _V3_67_OVERRIDES
    kept = Path("authority/replay") / _PIN[:8]
    assert {p.name for p in kept.iterdir()} == _V3_67_OVERRIDES


def test_the_pin_names_the_signed_semantics_tree():
    kind, body = _object(_PIN_GIT_OBJECTS, _PIN)
    assert kind == "commit"
    root = body.decode().splitlines()[0].removeprefix("tree ")
    assert _tree(_PIN_GIT_OBJECTS, root)["semantics"] == _SIGNED_SEMANTICS_TREE


def test_every_catalog_6f4ab2cf_pinned_is_the_blob_6f4ab2cf_names():
    at_pin = _semantics_blobs(_PIN_GIT_OBJECTS, _PIN)
    pins = _catalog_pins_for_revision(_PIN)
    assert set(pins) == set(_CANONICAL_CATALOG_PINS)
    for name, (artifact, blob_sha, semantic) in pins.items():
        document = _at_pin(name)
        assert blob_sha == at_pin[name], name
        assert (digest(document), document["artifact_id"]) == (semantic, artifact), name
        assert document["canonical"] is True, name


def test_a_lock_coherent_at_6f4ab2cf_resolves_as_a_historical_replay_not_current():
    lock = _replay_lock(_PIN)
    assert _lock_source_revision(lock) == _PIN != _CANONICAL_AUTHORITY_REVISION
    for name in _catalog_pins_for_revision(_PIN):
        assert _pinned_catalog(lock, Path("."), name) is not None, name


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
    at_pin = _semantics_blobs(_PIN_GIT_OBJECTS, _PIN)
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
        for document in (_at_prior(name), _at_pin(name))
    )
    assert set(current) - set(prior) == added
    assert {key: current[key] for key in prior} == prior


def test_every_stage_keeps_its_solver():
    name = "compilation_profiles.yaml"
    prior, current = (
        {key: row for key, row in document["profiles"].items()}
        if isinstance(document["profiles"], dict)
        else document["profiles"]
        for document in (_at_prior(name), _at_pin(name))
    )
    assert current == prior


def test_no_replay_revision_resolves_the_contract_first_pinned_here():
    for revision, unpinned in _REPLAY_UNPINNED_CATALOGS.items():
        if revision == _PIN:
            assert unpinned == frozenset()
            continue
        assert _FIRST_PINNED_BY_ADR_0026 <= unpinned, revision
        pins = _catalog_pins_for_revision(revision) or {}
        assert _FIRST_PINNED_BY_ADR_0026.isdisjoint(pins), revision


# ── admitted, and chosen or lowered only on terms ───────────────────────────────────────────────────────────────────


def test_a_service_binding_is_admitted_and_never_the_implied_choice():
    entries = {b["id"]: b for b in _at_pin("binding_catalog.yaml")["bindings"]}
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
    schema = _at_pin("product_topology.schema.yaml")
    assert topology_inputs.unimplemented_parts(schema) == []
    for part in topology_inputs.REFUSED_PARTS:
        changed = copy.deepcopy(schema)
        *parents, last = part.split(".")
        holder = changed
        for key in parents:
            holder = holder[key]
        holder[last] = [holder[last], "one more sentence"]
        assert topology_inputs.unimplemented_parts(changed) == [part]

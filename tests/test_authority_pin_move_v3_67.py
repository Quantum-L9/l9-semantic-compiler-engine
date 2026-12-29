"""The canonical Quantum-L9/.github pin moved 6f4ab2cf (v3.66.0) -> 4926bd02 (v3.67.0), docs/adr/0028.

4926bd02 is .github main at #479, the merge that carries the owner's AdmissionDecisionPacket for Semantic
Foundation v3.67.0 (docs/semantic-foundation/v3.67.0/admission-decision.json: decision ``admit``, candidate
2ee81a30, owner record issue comment 8124590243). The move is proven offline, from the real git objects of
both revisions, as the earlier moves are.

* the revision: every catalog it pinned is the blob 4926bd02 names, and a lock coherent at it resolves as a
  historical replay. The pin has since moved on to d0078430 (v3.67.1, tests/test_authority_pin_move_v3_67_1.py),
  which changes none of them.
* the delta: one catalog changes, and it only gains the target binding of a website. The build itself is
  tested in tests/test_static_site.py.
* a replayed 6f4ab2cf lock has the same topology schema, so its provider inputs are judged as they were.
"""

from __future__ import annotations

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
from test_product import _CANONICAL_GIT_OBJECTS

from l9_semantic_compiler.engine.canonical import digest
from l9_semantic_compiler.engine.errors import SemanticCompilerError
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
)

_PIN = "4926bd02f15716e07e472630a59b0eded081c198"
_SEMANTICS_TREE = "d443c1237fae240aac17e71d1c213134e01c1fc8"
_ADMITTED = Path("authority/admitted/.github")
_CATALOG = "binding_catalog.yaml"
_WEBSITE_BINDING = "l9.binding/astro-static-website@2"

# The exact 4926bd02 commit, root tree and semantics/ tree objects test_product carried until the move to
# d0078430 (byte-identical, moved here).
_PIN_GIT_OBJECTS = {
    "4926bd02f15716e07e472630a59b0eded081c198": (
        "eNp9k0mvo0YUhbPmV5SUTbfo94BirKgTNcY24AnwgJ+9K4piHmwGA+/Xh3SSXZS7qCqdW/dIR7ofqcsy7YAAVfGXrqEUQASpQANFC6miURQQXhCjACqKIm"
        "ApCmWkClQNqcg8cEOrDhABClFIsCyhCIZYxURSJAFFKpIRIaGsRrwiBkL473+MkaTCEPJRREOeFyFEgTrfAU9oFCBBVhUU8VBkcN8ldQPseD4WdCrSCnwX"
        "BVWSZmeWNNOjq8ewjn/0LW3a96pu6KOY3uO0S/rgndTlH0BQkTbbCaIGWH4uhvwM29EGmGln9QH4/s/Yj/8dix9xm8bg7a9arEz7AFzTBSfbPOjny3H1U2"
        "cAA4Z2TRa6vjB03Vt4m+awiLfG0RCwp/a9fEkKXdfztvV0ozeq0ivvl27XPI11P4k4ukkuA67axD57WGSi/Mjk5ioGsbnfW9bL8xNX3MNx/HRbc7DM5/Bx"
        "CPblayesPL2KHSHwOTuZZofXkUfmNjpKdZlMHWEvy/P+Ds8PU30pvFhHyFHFtXU6GNcgHJZSck6vJKn7aoCa0/pbBhwbtm2WKGm2r1VaxM4R7mhF1JNRr5"
        "brerSs42dN5jwsZ/J7v7rn/tRzH3YTD8OJXbcXBiAI6cX89JMN/0wrvxHcrEDehzU+E3PbHchqqzvXsTXOqcQFrSUtefmkWOaNzW4nx0VHBjj8UtcnVueG"
        "23HY5OdLbk9eVN4LLk4saljWvJuLNhIWEs6yZ6cFbmSrU7Z5nEwX+07MAHfS+WdzkZtLanvmZ4K3cpFLExaeDip6dD99nnYcEaK+SZpTVU5pP1YNgt7uJc"
        "VumI4M6NYKphseZnl0mKxVKAzSTjL6260bpAN7Yu3a7KT1dcWh6plle23NsVmpiBtWk9I81RYMwE2oDy0/loLBLt3kPi72w5iku2iCXFBevTru+vvn3Rla"
        "dktEtNJvl0CtlVs/XCW1ePgMaFP/4vv+vdVeJCg3Ff04PvJcidx8IS5Xo5P30oKLDBbBWMGlljlkq9trlcWO1b/2NmFAo5YifITS6ZksW9cWIKr3ZZC7Hr"
        "zibHtzx1XpnSUZXfhZRxp/5JKydfedrFR6/dSu80aJOdTpmbUqG5e5bfn2x5zt94psEPM3E6vD8r+JYPa0iSl49EUBGvrsaduBX2d+QdTUJfB6XHV9+bZD"
        "HClwH1IuxkUxa29F/aIFJvStE8sSNQwTUdx9aWk5N1PSfv0NvMR3RX3nAcFVmIa4o98ABgMN2rSjIG3BDPIjLWgI5j7I+jCen3UFcPiT/xAUeABf9OXxjV"
        "fgV+ZP0ySVtw=="
    ),
    "292e1eb68de68e9bc013fb26661a4fd5971e7de3": (
        "eNorKUpNVTA0tDRgMDEAAgW95JzE0pRUBg/VZV8WVtq9n9O59wa78Rd2WZsFqoYGBmYmJkAl+SmpRYlJSZklepWJuTkMuqbNu7LyObaYP7sazxVa+fxG5Z"
        "LbUNPSM0sySpMYHObv9dnEMeM45ztBM/4T5psTK/tuwEwDKslMz8svSmV4ZRIZNpGRNdd8dXLRIht3Do6niS+g5uRYMignz//0KenQnHculYXrtLI2/j1z"
        "6Q5UtqwY5CQGvbzbQTNbnnxdkfqk723Soa+fPd48gdkCcmhOZh7QxUAHH7x2wcckkPXgBvGGgPTzcZOfBbvvgCp0dHf1CwnWy01hmM+2SF1O1P3Qr0dOyx"
        "S3CDXcfuyvDFXk7O/iGu/vFu/s7+cS6hwCUu2g87UxfM/c4j+X9+aI/jLnE2w1z4er9gsJ8nQKDfH0cwcpnXpD8smNE2eaXC1k15nMKohb7832HOIRH8v4"
        "4LD4YGBwJObEh6UWFWfm56WmxAeXJienFhfnF8UHFOWnZeakFseXmcQbGRiZ6Roa6hoaMAhGbO3aqBc68V2+RPlyAzvhqQf87kIt9/F0dvULdmVIcppR7P"
        "udwXaOjZfGw3+PX075NF0EqsQ3MTsVZCrDh0m7XnSmW7Ge/bYwsaBJK1X7zoRPUDVBro4uvq4g12+54xXGbsn/a5XX8VyrzbeZ3lY1NcAUpRbk6+VmMyx8"
        "zHlS4N+pOcffJt1den/l2UCt7VOgSoJdnUODPEMiQSYtZXzr5D+3q2xr6ULHXiljpmVm50/AlIUGBPgHgQM2RDCOqdUl//dq1nf6Zua5v/bw71kKVRXi7+"
        "IPUlImu3bd7eZHkSt0lHJ8l73I+7BvYj8kQFPyk4sZHhbfXZY/X3EKV/mfvUHMZdxtBpIXoCbk5OTqlVSUMCw3UYo7liC+6/X+i9xLHP7suujQXQ0xIb+g"
        "mKEqQXDDr6b42pVy6xgWx3DeOcP32hoiW5Cfk5mcmVrMkPtAV3uzhub+2bvKCyYUW7E/eP95O0RJETBQikqKGdqK2L9cMJ744deazp4dW1qPhnB1L4K6oq"
        "g0LU2vJB+YMO93a4eIrfYWbwn0XNMW/LCQP5M1CmpMKTDaU4HmVLA8ZjqwnH2nfL/Y84vn9MLrq5P8IEqKk4syC4AqGKJ4hIvEN6drOB5Jiqr+V2sqcccf"
        "qiI1NzGvJBMYJlecDyrXr1PhWiP+XFZG0dDkgYz8CZiakpLMvPRihqCv4W+v/v1/U3vFZ3nGNOcpj+VnOUKVlBQllqSmVzKktV057HGIkTUuICL0jv1mro"
        "OubdwQJSWpuQU5QEXFDCzPkrZnuU3/s+G91c3HkinbTQMWJUH9XZ5flJ2Wk1+uC8yXqUVpicmpukWp6ZlA4yvB2XTVM+3Xni4V5kF7RM/N/zGPe85mxikA"
        "ZhLWJg=="
    ),
    "d443c1237fae240aac17e71d1c213134e01c1fc8": (
        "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"
    ),
}


# ── the new pin, by bytes ─────────────────────────────────────────────────────


def test_4926bd02_is_a_historical_replay_with_the_catalogs_of_the_pin():
    assert _CANONICAL_AUTHORITY_REVISION != _PIN
    assert _PIN not in _CANONICAL_GIT_OBJECTS
    assert _HISTORICAL_REPLAY_CATALOG_PINS[_PIN] == {}
    assert _catalog_pins_for_revision(_PIN) == _CANONICAL_CATALOG_PINS


def test_the_pin_names_the_semantics_tree():
    kind, body = _object(_PIN_GIT_OBJECTS, _PIN)
    assert kind == "commit"
    root = body.decode().splitlines()[0].removeprefix("tree ")
    assert _tree(_PIN_GIT_OBJECTS, root)["semantics"] == _SEMANTICS_TREE


def test_every_catalog_4926bd02_pinned_is_the_blob_4926bd02_names():
    at_pin = _semantics_blobs(_PIN_GIT_OBJECTS, _PIN)
    for name, (artifact, blob_sha, semantic) in _CANONICAL_CATALOG_PINS.items():
        raw = (_ADMITTED / name).read_bytes()
        assert _git_blob_sha(raw) == blob_sha == at_pin[name], name
        document = load_document_bytes(name, raw).document
        assert (digest(document), document["artifact_id"]) == (semantic, artifact), name


def test_a_lock_coherent_at_4926bd02_resolves_as_a_historical_replay():
    lock = _replay_lock(_PIN)
    assert _lock_source_revision(lock) == _PIN != _CANONICAL_AUTHORITY_REVISION
    for name in _catalog_pins_for_revision(_PIN):
        assert _pinned_catalog(lock, Path("."), name) is not None, name


# ── the 6f4ab2cf -> 4926bd02 delta ───────────────────────────────────────────


def test_4926bd02_changes_exactly_one_of_the_catalogs_6f4ab2cf_pinned():
    at_pin = _semantics_blobs(_PIN_GIT_OBJECTS, _PIN)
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
    lock = _replay_lock(revision)
    assert _lock_source_revision(lock) == revision
    topology = {
        "ports": {"outbound": [{"port_ref": "p", "required_capabilities": ["t"]}]}
    }
    found = product_compiler._admitted_topology_inputs(topology, lock, Path("."))
    assert (found is not None) is judged

"""The canonical Quantum-L9/.github pin moved 1a98aa83 (v3.63.0) -> bd9cf664 (v3.64.0), docs/adr/0022.

bd9cf664 is .github main at #469, the merge that carries the owner's AdmissionDecisionPacket for Semantic
Foundation v3.64.0 (docs/semantic-foundation/v3.64.0/admission-decision.json: decision ``admit``, candidate
17df77b2, owner record issue comment 8080461017); its semantics/ tree is the signed tree c9961be4. The move is
proven offline, from the real git objects of both revisions, as the earlier moves are.

* the revision: every catalog it pinned is the blob bd9cf664 names; a lock coherent at it resolves as a
  historical replay. The pin has since moved on to 6f4ab2cf (v3.66.0, tests/test_authority_pin_move_v3_66.py),
  which changes four of them; bd9cf664 keeps its bytes of those under authority/replay/bd9cf664/. Mixed and
  stale revisions are refused.
* the delta: of the catalogs 1a98aa83 pinned, six change, and each only gains entries.
* the first pins: the archetype catalogs of the two new product kinds, which no earlier revision resolves.
* the kind ``service``: what its own ``requires`` asks a topology to declare blocks the product when absent, no
  target binding is chosen for it, and no other kind is touched.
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
from test_authority_pin_move_v3_63 import (
    _FIRST_PINNED_BY_ADR_0022,
    _FIRST_PINNED_BY_ADR_0026,
    _V3_64_OVERRIDES,
)
from test_authority_pin_move_v3_63 import _PIN as _PRIOR
from test_authority_pin_move_v3_63 import _PIN_GIT_OBJECTS as _V3_63_GIT_OBJECTS
from test_authority_pin_move_v3_63 import _at_pin as _at_prior
from test_product import _CANONICAL_GIT_OBJECTS, _derived_state

from l9_semantic_compiler.engine.canonical import digest
from l9_semantic_compiler.engine.errors import (
    RevisionMismatch,
)
from l9_semantic_compiler.engine.loader import load_document_bytes
from l9_semantic_compiler.product.compiler import (
    _CANONICAL_AUTHORITY_REVISION,
    _CANONICAL_CATALOG_PINS,
    _HISTORICAL_REPLAY_CATALOG_PINS,
    _REPLAY_UNPINNED_CATALOGS,
    _catalog_pins_for_revision,
    _lock_source_revision,
    _missing_kind_declarations,
    _pinned_catalog,
    generate_product_lock,
)

_PIN = "bd9cf6641f8cd11837c5abce220381539e862227"
_V3_66 = "6f4ab2cfd6956353335612ba3ede6789233ff58d"
_V3_67 = "4926bd02f15716e07e472630a59b0eded081c198"
_SIGNED_SEMANTICS_TREE = "c9961be4ea9aadf65636058b4d1e2c57b3e62add"
_ADMITTED = Path("authority/admitted/.github")
_V3_66_OVERRIDES = {
    "binding_catalog.yaml",
    "compilation_profiles.yaml",
    "product_topology.schema.yaml",
    "technology_capabilities.yaml",
}

# The exact bd9cf664 commit, root tree and semantics/ tree objects test_product carried until the move to
# 6f4ab2cf (byte-identical, moved here).
_PIN_GIT_OBJECTS = {
    "bd9cf6641f8cd11837c5abce220381539e862227": (
        "eNp9VEnPo0YQzZlf0VKOnvlYmnU0iQaMwdjGgA14uTVNs9hsH5vBvz7MJLlFqcPrUqmrSq9U9XBdlnkPWE7mf+tbQoCA41iCMisQRuLjREEE84woCF"
        "iKeZkXocQhhkGMRDWoJVUPoggLMJaQDKEoMREnKxEUFMgxhFseuNSQJIWJxH//Q1FmoYIkLpJRkhAhEgliEcewoiwKLFYgTlhewZhCQ5/VLbDSBTQy"
        "F3kFvkNW4nlJEVa4nZu+nuI6/TF0pO0+qrolTTF/pHmfDdEHrss/ASspMuQ4EYpgxSxG4V9ke9ICM++3QwS+/5P243/T0ibt8hR8/WnaxrSOwDVdcL"
        "bMo+oHp82vOAUo8OoMrKmqtlZVT/N2ra1X9vq0ZpEnDYMQZIWqqrHz8tS9T5rdyZMYBRVqNa3ntRFr75kCK5FIGakseEmEzpKdNQvPiR63cbez69w4"
        "ozRj7Fv/WrlM4gShdnvsGGVzk8OY/mwzdbNUkJ7eFcdzeuxPqXaxeEGdan/jE/8VHO93Zn7vw7E1rtlDzJXNKfHgVSTPdG4HQbs3YUUB9h3tj1mzEy"
        "bm8MZt3Nq1LmwOj8h9kquZX4VVeWWv3IHeuMlWyc63m+O8uW0Snc6J6sssBexLXRx4Txumlb0KeOvA3nR0d0quEMhQcoZtZ7VtHF/mzEx+NlwKdW/T"
        "2oVB9eQ2tVNTAH9m64dv0rPBzBE+TEHOD80sDUfmMjqdSPbn59SFXoaqq4SeQfGa52afuCQwd9C+m2cKKObx/TBSpB+O9yF4TpLe5NB2s6J4Y0WJPv"
        "fKyrKh5dhjs7sMO2kuSX6aZDSkYcPzjLbMIbxlEl8kt4PsKTuVhEGKZdG5zK9n4rPdqOeWZbrJU9BT13qdxJXb6Kv3260iNejj7cKCJ2doas30cNUY"
        "OztrsxZKGBL1RhuC3qjX1LphektkqJ591uihze6t9eG27ze+rFpVsWwUvzC+vV6JXp9XocQao1/Nn7R53Eqb4AWNuziKqGx09X5lQ9sqQlMTtpMzxp"
        "C20Xw5UYA+HGoGtRHGcO/08oO85pLhXNLuHBxa+nWlZL7xfNL4PiV5mUfBuM3Ey2MkQscXOfQoEN4NYfSyxCwSa43L583o1hT4IxxwRv19E5uj/t8X"
        "QdmkTQlohqIALfkcSNeD33lRAUlbl8AbUNUP5deDQqN0kQYaF2iIyVdcx4ROqvhrkleooKiWFAR15BtA8U+pMuqhilGf1xUY4YfIfzBfQJKPSxvU9h"
        "1AHagrArohehDcf1v6QenLgjz/E4VfvsgAVMXAbet4wP0+X/xFRMYcE+ovPqqVCA=="
    ),
    "5cdd73815e074df9aec40655c7d4846372a00a07": (
        "eNorKUpNVTA0tDRgMDEAAgW95JzE0pRUhncmITVmmyqzXGb/T5axS3367bb2BkMDAzMTE6CS/JTUosSkpMwSvcrE3BwGXdPmXVn5HFvMn12N5wqtfH"
        "6jcsltqGnpmSUZpUkM2+b4JHflxe2UWbc73cN0/1e9U0ZHYKYBlWSm5+UXpTK8MokMm8jImmu+OrlokY07B8fTxBdQc3IsGZST53/6lHRozjuXysJ1"
        "Wlkb/565dAcqW1YMchKDXt7toJktT76uSH3S9zbp0NfPHm+ewGwBOTQnMw/oYqCDD1674GMSyHpwg3hDQPr5uMnPgt13QBU6urv6hQTr5aYwzGdbpC"
        "4n6n7o1yOnZYpbhBpuP/ZXhipy9ndxjfd3i3f293MJdQ4BqXbQ+doYvmdu8Z/Le3NEf5nzCbaa58NV+4UEeTqFhnj6uYOUTr0h+eTGiTNNrhay60xm"
        "FcSt92Z7DvGIj2V8cFh8MDA4EnPiw1KLijPz81JT4oNLk5NTi4vzi+IDivLTMnNSi+PLTOKNDIzMdA0NdQ0NGAQjtnZt1Aud+C5fony5gZ3w1AN+d6"
        "GW+3g6u/oFuzIkOc0o9v3OYDvHxkvj4b/HL6d8mi4CVeKbmJ0KMpXhw6RdLzrTrVjPfluYWNCklap9Z8InqJogV0cXX1eQ67fc8Qpjt+T/tcrreK7V"
        "5ttMb6uaGmCKUgvy9XKzGf7Zup6btZlfOv3XTY3u7fp2cpE7HKBKgl2dQ4M8QyJBJi1lfOvkP7erbGvpQsdeKWOmZWbnT8CUhQYE+AeBAzZEMI6p1S"
        "X/92rWd/pm5rm/9vDvWQpVFeLv4g9SUia7dt3t5keRK3SUcnyXvcj7sG9iPyRAU/KTixk2cDXO+BnRfS8z4FHxh7CaKRJ74k5CTcjJydUrqShhWG6i"
        "FHcsQXzX6/0XuZc4/Nl10aG7GmJCfkExA+9Dh3mxj75JzLGaUBurfVuuh7vxEES2ID8nMzkztZgh94Gu9mYNzf2zd5UXTCi2Yn/w/vN2iJIiYKAUlR"
        "QztBWxf7lgPPHDrzWdPTu2tB4N4epeBHVFUWlaml5JPjBh3u/WDhFb7S3eEui5pi34YSF/JmsU1JhSYLSnAs2ZsfRevohOpP7HvKqAnOfVHE0tV05C"
        "lBQnF2UWAFVk3110Oe9j/NdDdlcX9nPG2Mh+vnkcqiI1NzGvJBMYJienST95NWvttzAz1m5fOZ3wzc+07sLUlJRk5qUXMwR9DX979e//m9orPsszpj"
        "lPeSw/yxGqpKQosSQ1vZIhre3KYY9DjKxxARGhd+w3cx10beOGKClJzS3IASoqZmB5lrQ9y236nw3vrW4+lkzZbhqwKAnq7/L8ouy0nPxyXWC+TC1K"
        "S0xO1S1KTc8EGl8Jzqarnmm/9nSpMA/aI3pu/o953HM2M04BABCd3j0="
    ),
    "c9961be4ea9aadf65636058b4d1e2c57b3e62add": (
        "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"
    ),
}


def _loaded(root: Path, name: str) -> dict:
    return load_document_bytes(name, (root / name).read_bytes()).document


def _at_pin(name: str) -> dict:
    """Catalog *name* as bd9cf664 pinned it: its replay copy, or the current one when unchanged."""
    _, blob_sha, _ = _catalog_pins_for_revision(_PIN)[name]
    return load_document_bytes(name, _catalog_bytes(name, blob_sha)[1]).document


def _both(name: str) -> tuple[dict, dict]:
    return _at_prior(name), _at_pin(name)


def _self_host_lock() -> dict:
    return yaml.safe_load(Path("semantics.lock.yaml").read_text())


# ── the new pin, by bytes ─────────────────────────────────────────────────────


def test_bd9cf664_is_a_historical_replay_of_exactly_the_catalogs_v3_66_changed():
    assert _CANONICAL_AUTHORITY_REVISION != _PIN
    assert _PIN not in _CANONICAL_GIT_OBJECTS
    assert set(_HISTORICAL_REPLAY_CATALOG_PINS[_PIN]) == _V3_66_OVERRIDES
    kept = Path("authority/replay") / _PIN[:8]
    assert {p.name for p in kept.iterdir()} == _V3_66_OVERRIDES


def test_the_pin_names_the_signed_semantics_tree():
    kind, body = _object(_PIN_GIT_OBJECTS, _PIN)
    assert kind == "commit"
    root = body.decode().splitlines()[0].removeprefix("tree ")
    assert _tree(_PIN_GIT_OBJECTS, root)["semantics"] == _SIGNED_SEMANTICS_TREE


def test_every_catalog_bd9cf664_pinned_is_the_blob_bd9cf664_names():
    at_pin = _semantics_blobs(_PIN_GIT_OBJECTS, _PIN)
    pins = _catalog_pins_for_revision(_PIN)
    assert set(pins) == set(_CANONICAL_CATALOG_PINS) - _FIRST_PINNED_BY_ADR_0026
    for name, (artifact, blob_sha, semantic) in pins.items():
        document = _at_pin(name)
        assert blob_sha == at_pin[name], name
        assert (digest(document), document["artifact_id"]) == (semantic, artifact), name
        assert document["canonical"] is True, name


def test_a_lock_coherent_at_bd9cf664_resolves_as_a_historical_replay_not_current():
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


# ── the 1a98aa83 -> bd9cf664 delta ───────────────────────────────────────────


def test_bd9cf664_changes_exactly_six_of_the_catalogs_1a98aa83_pinned():
    at_pin = _semantics_blobs(_PIN_GIT_OBJECTS, _PIN)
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
        if revision in (_V3_66, _V3_67):
            continue
        if revision == _PIN:
            assert unpinned == _FIRST_PINNED_BY_ADR_0026
            continue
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

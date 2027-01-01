"""One entry nobody can read is enough to leave a requirement of a service unproven (audit F294-5).

The sections as a whole are in ``tests/test_service_requirement_proof.py``.
"""

from __future__ import annotations

from typing import Any

import pytest
import synthetic_http_service as shs
from test_service_requirements import Evidence, _topology, judged

NAMELESS = [
    *({}, {"identity_ref": None}, {"identity_ref": " "}, {"identity_ref": 7}, "x"),
    *({"identity_ref": "Unknown"}, {"identity_ref": " unknown "}),
]
COLLAPSED = "identity_dimensions_are_not_collapsed"


def _dimensions(**changed: Any) -> Any:
    def edit(values: Evidence) -> None:
        values["topology"]["identity"]["dimensions"].update(changed)

    return edit


@pytest.mark.parametrize("value", NAMELESS)
def test_a_dimension_without_an_identity_leaves_the_question_open(value):
    entry = judged(_dimensions(actor=value))[COLLAPSED]
    assert entry["verdict"] == "not_decidable"
    assert "actor" in entry["question"] and "release" not in entry["question"]


def test_two_such_dimensions_do_not_share_one():
    entry = judged(_dimensions(actor={}, surface="x"))[COLLAPSED]
    assert entry["verdict"] == "not_decidable"
    assert "actor, surface" in entry["question"]


def test_an_identity_written_as_unknown_is_none_and_is_not_shared():
    """The topologies of real nodes say so of three dimensions at once."""
    unknown = {"identity_ref": "Unknown"}
    found = judged(_dimensions(release=unknown, runtime=unknown))
    for name in ("release_identity", "independent_runtime_identity"):
        assert found[name]["verdict"] == "missing"
        assert "identity too" not in found[name]["detail"]
    assert found[COLLAPSED]["verdict"] == "not_decidable"
    assert "release, runtime" in found[COLLAPSED]["question"]


@pytest.mark.parametrize(
    ("path", "value", "requirement"),
    [
        (
            "security.authentication_contract_refs",
            ["Unknown"],
            "declared_authentication_contract",
        ),
        (
            "consumption.public_entry_modes",
            ["Unknown"],
            "declared_operated_endpoint",
        ),
        (
            "consumption.public_entry_modes",
            ["https", "Unknown"],
            "no_implicit_gate_registration",
        ),
        (
            "capabilities.provides",
            [{"capability_ref": "Unknown"}],
            "bounded_capability",
        ),
    ],
)
def test_an_entry_written_as_unknown_names_nothing(path, value, requirement):
    entry = judged(_topology(path, value))[requirement]
    assert entry["verdict"] == "missing"
    assert entry["field"] == path


def test_a_shared_identity_stays_proven_beside_such_a_dimension():
    shared = {"identity_ref": f" {shs.PRODUCT} "}
    entry = judged(_dimensions(actor={}, runtime=shared))[COLLAPSED]
    assert entry["verdict"] == "missing"
    assert "product, runtime" in entry["detail"] and "actor" not in entry["detail"]


@pytest.mark.parametrize("value", NAMELESS)
def test_without_the_identity_of_the_product_no_other_is_shown_to_be_independent(value):
    found = judged(_dimensions(product=value))
    assert found["product_identity"]["verdict"] == "missing"
    for name in ("release_identity", "independent_runtime_identity"):
        assert found[name]["verdict"] == "not_decidable"
        assert "identity.dimensions.product" in found[name]["question"]


@pytest.mark.parametrize("name", ["actor", "surface"])
def test_a_conditional_dimension_says_what_is_wrong_with_the_declared_one(name):
    requirement = {
        "actor": "actor_identity_when_consequential_authorship_exists",
        "surface": "surface_identity_when_multiple_execution_surfaces_exist",
    }[name]
    shared = judged(_dimensions(**{name: {"identity_ref": shs.PRODUCT}}))[requirement]
    assert shared["verdict"] == "not_decidable"
    assert f"{shs.PRODUCT} is the product identity too" in shared["question"]
    absent = judged(_topology(f"identity.dimensions.{name}"))[requirement]
    assert f"declares no {name} identity" in absent["question"]


@pytest.mark.parametrize("entry", [None, 7, {"ref": shs.ACCESS}, " "])
def test_an_authentication_contract_nobody_can_read_is_not_passed_over(entry):
    path = "security.authentication_contract_refs"
    found = judged(_topology(path, [shs.ACCESS, entry]))
    assert found["declared_authentication_contract"]["verdict"] == "missing"
    assert found["declared_authentication_contract"]["field"] == path


@pytest.mark.parametrize(
    ("path", "value"),
    [
        ("consumption.public_entry_modes", ["https", {"mode": "gate_action"}]),
        ("consumption.public_entry_modes", ["https", None]),
        ("communication.transport_contract_refs", 0),
        ("communication.transport_contract_refs", [None]),
    ],
)
def test_an_entry_nobody_can_read_may_be_gate(path, value):
    entry = judged(_topology(path, value))["no_implicit_gate_registration"]
    assert entry["verdict"] == "missing"
    assert entry["field"] == path


@pytest.mark.parametrize("ref", [7, {"id": "x"}, [], " ", None])
def test_a_capability_is_named_by_a_text(ref):
    found = judged(_topology("capabilities.provides", [{"capability_ref": ref}]))
    assert found["bounded_capability"]["verdict"] == "missing"


@pytest.mark.parametrize("value", [7, True, "core", {"core": 1}, [7], [["core"]]])
def test_conformance_classes_nobody_can_read_end_in_no_traceback(value):
    found = judged(_topology("conformance.required_classes", value))
    assert found["conformance_classes"]["verdict"] == "missing"


def test_a_declared_exception_the_gate_does_not_know_is_not_called_absent():
    name = "product_kind_exception_absent_or_exactly_bound_and_admitted"

    def edit(values: Evidence) -> None:
        values["topology"]["product"]["kind_exception_ref"] = "example.exception/x@1"
        del values["product_manifest"]["resolved_manifest_gate"][name]

    assert judged(edit)[name]["verdict"] == "missing"


def test_two_dimensions_whose_names_read_alike_are_two():
    """YAML keys may be numbers: 1 and "1" are two dimensions, and they can share one identity."""
    shared = {"identity_ref": "l9.runtime/alike@1"}
    entry = judged(_topology("identity.dimensions", {1: shared, "1": shared}))[
        COLLAPSED
    ]
    assert entry["verdict"] == "missing" and "1, 1" in entry["detail"]
    entry = judged(
        _topology(
            "identity.dimensions",
            {1: {"identity_ref": "l9.runtime/one@1"}, "1": shared},
        )
    )[COLLAPSED]
    assert entry["verdict"] == "fulfilled"


def test_an_entry_that_names_nothing_is_not_called_another_type():
    entry = judged(
        _topology("consumption.public_entry_modes", ["authenticated_https", "unknown"])
    )["no_implicit_gate_registration"]
    assert entry["verdict"] == "missing"
    assert (
        "every entry names something" in entry["detail"]
        and "texts" not in entry["detail"]
    )

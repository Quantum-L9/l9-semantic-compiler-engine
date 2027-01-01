"""A requirement of a service is fulfilled only where the input shows it (docs/adr/0044, audit of #294).

Each case here once read, or could read, as fulfilled although nothing showed it, or left a rule out in silence.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
import synthetic_http_service as shs
import yaml
from test_service_closure import Built, built, store
from test_service_requirements import _topology, evidence, judged
from test_service_strict_closure import _service, _strict

from l9_semantic_compiler.product import service_readiness as sr

__all__ = ["built", "store"]
ADMITTED = Path(__file__).resolve().parents[1] / "authority/admitted/.github"


def _packaging(*dependencies: Any) -> dict[str, Any]:
    return {"packaging": {"runtime_dependencies": list(dependencies)}}


# ── the server ───────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    "server",
    ["uvicorn", "uvicorn>=0.30", "Uvicorn[standard]==0.30", " uvicorn @ https://x/y"],
)
def test_a_declared_server_is_known_by_its_distribution_name(server):
    assert sr.no_known_server_in(_packaging("example==1", server)) == []


@pytest.mark.parametrize(
    "other",
    [
        "uvicorn-worker==0.2",
        "example-uvicorn==1",
        "hypercorn==0.17",
        "uvicorn>=0.30; python_version < '3.0'",
    ],
)
def test_no_other_dependency_counts_as_one(other):
    assert sr.no_known_server_in(_packaging(other)) == [other]


@pytest.mark.parametrize("value", [None, [], "uvicorn", {"packaging": "uvicorn"}])
def test_a_repository_that_declares_none_has_none_to_name(value):
    assert sr.no_known_server_in(value) == []


def test_another_dependency_leaves_the_server_an_open_question(built, tmp_path):
    def other(r: dict[str, Any]) -> None:
        r["packaging"]["runtime_dependencies"] = [
            "hypercorn==0.17" if "uvicorn" in d else d
            for d in r["packaging"]["runtime_dependencies"]
        ]

    given: Built = built
    root = _service(given, tmp_path, edit_spec=other)
    _, found = _strict(given, root, tmp_path / "out")
    server = found["asgi_server_is_declared"]
    assert server["verdict"] == "not_decidable"
    assert "hypercorn==0.17" in server["question"]
    assert server["owner"] == "the product"


# ── the identities ───────────────────────────────────────────────────────────


@pytest.mark.parametrize("name", ["release", "runtime", "actor", "surface"])
def test_an_identity_that_another_dimension_has_is_named_as_shared(name):
    found = judged(_topology(f"identity.dimensions.{name}.identity_ref", shs.PRODUCT))
    collapsed = found["identity_dimensions_are_not_collapsed"]
    assert collapsed["verdict"] == "missing"
    assert name in collapsed["detail"] and "product" in collapsed["detail"]
    requirement = {
        "release": "release_identity",
        "runtime": "independent_runtime_identity",
        "actor": "actor_identity_when_consequential_authorship_exists",
        "surface": "surface_identity_when_multiple_execution_surfaces_exist",
    }[name]
    assert found[requirement]["verdict"] != "fulfilled"
    # The product keeps its own.
    assert found["product_identity"]["verdict"] == "fulfilled"


def test_the_release_and_the_runtime_do_not_share_one_either():
    found = judged(_topology("identity.dimensions.release.identity_ref", shs.RUNTIME))
    for name in ("release_identity", "independent_runtime_identity"):
        assert found[name]["verdict"] == "missing"
        assert found[name]["field"].endswith(".identity_ref")


def test_no_dimension_at_all_is_not_a_set_of_distinct_ones():
    found = judged(_topology("identity.dimensions", {}))
    assert found["identity_dimensions_are_not_collapsed"]["verdict"] == "missing"


@pytest.mark.parametrize("value", [{}, {"identity_ref": None}, "example.order-service"])
def test_a_dimension_that_names_no_identity_is_not_said_to_have_one(value):
    """Audit F294-5. The evidence says "actor, ... each with an identity of its own", and the actor names none."""
    found = judged(_topology("identity.dimensions.actor", value))
    entry = found["identity_dimensions_are_not_collapsed"]
    assert entry["verdict"] != "fulfilled" or "actor" not in entry["evidence"]
    if isinstance(value, str):
        # Nobody can read it, and it may well be the product's own.
        assert entry["verdict"] != "fulfilled"


# ── a section nobody can read shows no absence ───────────────────────────────


@pytest.mark.parametrize("value", ["text", ["constellation"], 7])
@pytest.mark.parametrize(
    ("section", "requirement"),
    [
        ("identity", "no_independent_constellation_identity"),
        ("identity.dimensions", "no_independent_constellation_identity"),
        ("identity.dimensions", "identity_dimensions_are_not_collapsed"),
        ("communication", "no_implicit_gate_registration"),
        ("consumption", "no_implicit_gate_registration"),
    ],
)
def test_what_cannot_be_read_does_not_prove_that_something_is_absent(
    section, requirement, value
):
    found = judged(_topology(section, value))[requirement]
    assert found["verdict"] == "missing"
    assert found["field"] == section


def test_entry_modes_that_are_no_list_do_not_show_that_gate_is_not_one():
    found = judged(_topology("consumption.public_entry_modes", "gate_action"))
    gate = found["no_implicit_gate_registration"]
    assert gate["verdict"] == "missing"
    assert gate["field"] == "consumption.public_entry_modes"


# ── the obligations of an effect ─────────────────────────────────────────────


@pytest.mark.parametrize("path", ["effects", "effects.consequential_operations"])
@pytest.mark.parametrize("value", ["text", 7])
def test_effects_that_cannot_be_read_leave_each_obligation_open(path, value):
    found = judged(_topology(path, value))
    for name in sr.EFFECT_OBLIGATIONS:
        assert found[name]["verdict"] == "not_decidable"
        assert "cannot be read" in found[name]["question"]
        assert found[name]["owner"] == "the product"


@pytest.mark.parametrize("value", [None, [], {}])
def test_obligations_that_do_not_apply_are_said_to_have_been_considered(value):
    report = sr.judge_service(evidence(_topology("effects", value or {})))
    (line,) = report["not_applicable"]
    assert line["requirements"] == list(sr.EFFECT_OBLIGATIONS)
    assert "no consequential operation" in line["reason"]


def test_a_service_to_which_all_applies_has_no_such_line():
    assert sr.judge_service(evidence())["not_applicable"] == []


def test_the_rules_of_another_binding_are_said_to_have_been_considered():
    report = sr.judge_service(
        evidence(lambda v: v.update(target_binding="example.binding/other@1"))
    )
    (line,) = report["not_applicable"]
    assert "final_conformance" in line["requirements"]
    assert "example.binding/other@1" in line["reason"]


# ── the rules of the binding ─────────────────────────────────────────────────

GENERATOR_ONLY = {
    "the_routed_surfaces_are_exactly_the_implementation_ir_interfaces_public_programmatic_surfaces",
    "binding_states_no_authentication_scheme_credential_format_role_permission_or_authorization_policy",
    "generated_behavior_is_realized_only_through_l9_binding_python_behavior_at_1",
    "an_outbound_adapter_is_generated_exactly_when_the_implementation_ir_gives_it_a_composition_and_the_disposition_generable",
    "the_generated_adapter_adds_no_condition_default_retry_or_outcome_the_composition_does_not_state",
    "emits_no_schedule_worker_or_trigger",
    "emits_no_gate_sdk_transport_gate_registration_or_constellation_runtime_identity",
    "installable_package_metadata_is_rendered_only_through_l9_binding_repository_operations_pyproject_at_1",
    "selection_is_not_realization_and_no_operational_realization_is_claimed_before_independent_conformance",
    "optional_port_without_a_declared_adapter_is_not_given_an_invented_adapter",
    "behavior_code_is_emitted_only_where_an_admitted_behavior_contract_determines_it",
    "generated_artifacts_are_derived_and_never_semantic_authority",
    "existing_target_bytes_have_no_authority_or_preservation_privilege",
    "rendering_is_deterministic_and_semantically_noncreative",
}


def test_each_rule_of_the_binding_is_in_the_table_or_asks_nothing_of_a_product():
    catalog = yaml.safe_load((ADMITTED / "binding_catalog.yaml").read_text())
    (binding,) = (b for b in catalog["bindings"] if b["id"] == sr.HTTP_SERVICE_BINDING)
    prefix = f"binding_catalog.yaml#{sr.HTTP_SERVICE_BINDING}."
    table = {
        rule.removeprefix(prefix)
        for r in sr.all_requirements()
        for rule in r.rules
        if rule.startswith(prefix)
    }
    assert not table & GENERATOR_ONLY
    assert table | GENERATOR_ONLY == set(binding["rules"])


def test_what_the_binding_refuses_is_shown_by_the_package_alone():
    assert judged()["the_binding_refuses_nothing"]["verdict"] == "fulfilled"
    found = judged(lambda v: v.update(package_manifest=None))
    assert found["the_binding_refuses_nothing"]["field"] == "package-build"

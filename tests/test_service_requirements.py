"""What a strict closure of a service says about each admitted requirement (docs/adr/0044).

Each verdict is judged from hand-made evidence, so every check has an input that turns it. The command itself is
covered by ``tests/test_service_closure.py``.
"""

from __future__ import annotations

import copy
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
import synthetic_http_service as shs
import yaml

from l9_semantic_compiler.passes.birth_ready import REQUIRED_PACKAGE_BIRTH_ARTIFACTS
from l9_semantic_compiler.product import service_readiness as sr

ADMITTED = Path(__file__).resolve().parents[1] / "authority/admitted/.github"
OPEN_ANYWHERE = {
    # What no field states: these stay undecided for the best product there is.
    "provider_does_not_become_semantic_owner",
    "provider_identity_is_not_the_product_identity",
    "every_invoked_l9_product_is_a_declared_relationship",
    "no_direct_invocation_of_a_node_capability",
    "no_gate_admitted_capability_at_a_direct_endpoint",
    "authentication_contract_names_every_public_path",
    "product_release_requirements",
    "product_release_admission",
    "final_conformance",
    *sr.EFFECT_OBLIGATIONS,
}
Evidence = dict[str, Any]


def evidence(edit: Callable[[Evidence], None] | None = None) -> sr.ServiceEvidence:
    """A service for which everything the compiler can judge is fulfilled, then *edit*."""
    topology = shs.topology("example.behavior/order@1", "sha256:0")
    for name in ("actor", "surface"):
        topology["identity"]["dimensions"][name] = {"identity_ref": f"example.{name}"}
    values: Evidence = {
        "topology": topology,
        "target_binding": sr.HTTP_SERVICE_BINDING,
        "gate_exposure": [],
        "product_manifest": {
            "resolved_manifest_gate": dict.fromkeys(sr.GATE_PREDICATES, True),
            "unresolved": [],
        },
        "package_manifest": {
            "emission": {
                "artifacts": [{"path": "pyproject.toml"}],
                "installable_artifact": {"path": "pyproject.toml"},
                "unresolved_realizations": [],
            }
        },
        "closure": {"schema": "l9.conformance-closure/v3"},
        "birth_files": dict.fromkeys(REQUIRED_PACKAGE_BIRTH_ARTIFACTS, b""),
        "birth_unknowns": [],
    }
    if edit is not None:
        edit(values)
    return sr.ServiceEvidence(**values)


def judged(edit: Callable[[Evidence], None] | None = None) -> dict[str, dict[str, Any]]:
    entries = sr.judge_service(evidence(edit))["requirements"]
    named = {e["requirement"]: e for e in entries}
    assert len(named) == len(entries)
    return named


def _topology(path: str, value: Any = None) -> Callable[[Evidence], None]:
    """Set the declaration at *path*, or remove it when *value* is None."""

    def edit(values: Evidence) -> None:
        *above, last = path.split(".")
        node = values["topology"]
        for step in above:
            node = node[step]
        if value is None:
            del node[last]
        else:
            node[last] = value

    return edit


def _realization(**entry: Any) -> Callable[[Evidence], None]:
    return lambda v: v["package_manifest"]["emission"][
        "unresolved_realizations"
    ].append(entry)


def _without(name: str) -> Callable[[Evidence], None]:
    return lambda v: v.__setitem__(name, None)


# ── the table and the admitted rules ─────────────────────────────────────────


def test_every_admitted_rule_of_the_kind_is_in_the_table():
    kinds = yaml.safe_load((ADMITTED / "product_kinds.yaml").read_text())
    stated = sr.admitted_kind_rules(kinds)
    assert len(stated) == 17
    table = {rule for r in sr.all_requirements() for rule in r.rules}
    assert set(stated) <= table


def test_every_admitted_rule_of_the_archetype_and_the_topology_is_in_the_table():
    table = {rule for r in sr.all_requirements() for rule in r.rules}
    archetypes = yaml.safe_load((ADMITTED / "service_archetypes.yaml").read_text())
    (archetype,) = (
        a
        for a in archetypes["archetypes"]
        if a["id"] == "l9.service-archetype/standalone-service@1"
    )
    prefix = f"service_archetypes.yaml#{archetype['id']}"
    wanted = {f"{prefix}.properties.{p}" for p in archetype["properties"]}
    wanted |= {f"{prefix}.forbidden.{p}" for p in archetype["forbidden"]}
    wanted |= {
        f"{prefix}.requires.conformance_classes.{c}"
        for c in archetype["requires"]["conformance_classes"]
    }
    topology = yaml.safe_load((ADMITTED / "product_topology.schema.yaml").read_text())
    wanted |= {
        f"product_topology.schema.yaml#semantic_rules.{rule}"
        for rule in topology["semantic_rules"]
        if "kind_service" in rule
    }
    assert wanted <= table


@pytest.mark.parametrize(
    ("file", "rule"),
    [
        (
            "contracts.yaml",
            "service_means_direct_service_invocation_plus_independent_runtime_outside_the_constellation",
        ),
        (
            "vocabulary.yaml",
            "product_kind_service_declares_this_value_and_never_remote_invocation",
        ),
    ],
)
def test_the_rules_that_name_the_kind_in_other_files_are_in_the_table(file, rule):
    """Audit F294-3. Two more admitted rules name a service at the pin; neither is in the census or the table."""
    table = {r for requirement in sr.all_requirements() for r in requirement.rules}
    assert [r for r in table if r.startswith(f"{file}#") and r.endswith(rule)]


def test_a_rule_is_judged_once_however_many_files_state_it():
    rules = [rule for r in sr.all_requirements() for rule in r.rules]
    assert len(rules) == len(set(rules))
    runtime = judged()["independent_runtime_identity"]["rules"]
    assert {r.split("#")[0] for r in runtime} == {
        "product_kinds.yaml",
        "architecture_rules.yaml",
        "service_archetypes.yaml",
    }


def test_an_admitted_rule_without_a_check_is_listed_as_undecided():
    new = "product_kinds.yaml#kinds.service.requires.something_new"
    entry = judged(lambda v: v.update(admitted_rules=[new]))["something_new"]
    assert entry["verdict"] == "not_decidable"
    assert entry["rules"] == [new]


# ── the verdicts ─────────────────────────────────────────────────────────────


def test_a_service_that_fulfils_all_that_can_be_judged_is_still_not_ready():
    report = sr.judge_service(evidence())
    entries = {e["requirement"]: e for e in report["requirements"]}
    assert {
        n for n, e in entries.items() if e["verdict"] != "fulfilled"
    } == OPEN_ANYWHERE
    assert {entries[n]["verdict"] for n in OPEN_ANYWHERE} == {"not_decidable"}
    assert report["ready"] is False
    assert report["status"] == "refused"
    last = sr.service_refusals(report)[-1]
    assert last["code"] == "birth_ready_not_defined_for_product_kind"
    assert last["detail"] == sr.NO_READINESS_RULE
    assert report["open_request"] in last["detail"]


def test_the_open_request_it_names_is_the_one_on_what_a_repository_is_born_with():
    text = (ADMITTED.parents[2] / sr.OPEN_REQUESTS_FILE).read_text()
    (heading,) = (
        line for line in text.splitlines() if line.startswith(f"## {sr.OPEN_REQUEST}.")
    )
    assert "born with" in heading


@pytest.mark.parametrize(
    ("dimension", "requirement"),
    [
        ("release", "release_identity"),
        ("runtime", "independent_runtime_identity"),
    ],
)
def test_the_identity_of_the_product_is_no_identity_of_its_own(dimension, requirement):
    """Audit F294-4. The admitted rules ask for an independent one and forbid to collapse two dimensions."""
    found = judged(
        _topology(f"identity.dimensions.{dimension}.identity_ref", shs.PRODUCT)
    )
    assert found[requirement]["verdict"] != "fulfilled"


MISSING: list[tuple[str, Callable[[Evidence], None], str]] = [
    (
        "direct_service_invocation",
        _topology("consumption.model", "x"),
        "consumption.model",
    ),
    ("independent_runtime", _topology("deployment.model", "x"), "deployment.model"),
    *(
        (
            requirement,
            _topology(f"identity.dimensions.{name}"),
            f"identity.dimensions.{name}.identity_ref",
        )
        for requirement, name in (
            ("product_identity", "product"),
            ("release_identity", "release"),
            ("independent_runtime_identity", "runtime"),
        )
    ),
    (
        "identity_contract",
        _topology("identity.identity_contract_refs", ["x"]),
        "identity.identity_contract_refs",
    ),
    (
        "declared_operated_endpoint",
        _topology("consumption.public_entry_modes", [" "]),
        "consumption.public_entry_modes",
    ),
    (
        "declared_authentication_contract",
        _topology("security"),
        "security.authentication_contract_refs",
    ),
    (
        "declared_authentication_contract",
        _topology(
            "security.authentication_contract_refs",
            [shs.ACCESS, "example.contract/other@1"],
        ),
        "security.authentication_contract_refs",
    ),
    (
        "explicit_constellation_non_participation",
        _topology("communication.constellation_boundary_required"),
        "communication.constellation_boundary_required",
    ),
    (
        "explicit_constellation_non_participation",
        # Zero equals false in Python; the rule asks for false.
        _topology("communication.constellation_boundary_required", 0),
        "communication.constellation_boundary_required",
    ),
    (
        "no_independent_constellation_identity",
        _topology("identity.dimensions.constellation", {"identity_ref": "x"}),
        "identity.dimensions.constellation",
    ),
    (
        "no_implicit_gate_registration",
        lambda v: v.update(gate_exposure=["consumption.public_entry_modes"]),
        "consumption.public_entry_modes",
    ),
    (
        "no_implicit_gate_registration",
        lambda v: v["birth_files"].update({sr.GATE_REGISTRATION_FILE: b""}),
        sr.GATE_REGISTRATION_FILE,
    ),
    (
        "conformance_classes",
        _topology("conformance.required_classes", ["core"]),
        "conformance.required_classes",
    ),
    (
        "bounded_capability",
        _topology("capabilities.provides", []),
        "capabilities.provides",
    ),
    (
        "provider_does_not_become_semantic_owner",
        _topology("providers.provider_independence_required", 1),
        "providers.provider_independence_required",
    ),
    ("conformance_cases_are_resolved", _without("closure"), "conformance/closure.json"),
    (
        "asgi_server_is_declared",
        _realization(realization="asgi_server"),
        "packaging.runtime_dependencies",
    ),
    (
        "every_public_surface_is_realized",
        _realization(
            realization="public_programmatic_surface", surface="order", reason="open"
        ),
        "interfaces.public_programmatic_surfaces",
    ),
    *(
        (name, _without("package_manifest"), "package-build")
        for name in (
            "independent_health_and_readiness",
            "every_public_surface_is_realized",
            "every_surface_meets_the_authentication_boundary",
            "asgi_server_is_declared",
        )
    ),
    *(
        (
            name,
            lambda v, n=name: v["product_manifest"]["resolved_manifest_gate"].update(
                {n: False}
            ),
            f"resolved_manifest_gate.{name}",
        )
        for name in sr.GATE_PREDICATES
    ),
]


@pytest.mark.parametrize(("name", "edit", "field"), MISSING)
def test_what_is_missing_names_its_field_or_artifact(name, edit, field):
    entry = judged(edit)[name]
    assert entry["verdict"] == "missing"
    assert entry["field"] == field
    assert entry["detail"] and entry["owner"]


UNDECIDED: list[tuple[str, Callable[[Evidence], None], str]] = [
    (
        "actor_identity_when_consequential_authorship_exists",
        _topology("identity.dimensions.actor"),
        "authorship",
    ),
    (
        "surface_identity_when_multiple_execution_surfaces_exist",
        _topology("identity.dimensions.surface"),
        "execution surfaces",
    ),
    (
        "independent_health_and_readiness",
        _realization(
            realization="readiness", contract_refs=["example.contract/ready@1"]
        ),
        "example.contract/ready@1",
    ),
    (
        "every_surface_meets_the_authentication_boundary",
        _realization(realization="authentication_port", port_refs=[shs.ACCESS_PORT]),
        shs.ACCESS_PORT,
    ),
]


@pytest.mark.parametrize(("name", "edit", "words"), UNDECIDED)
def test_what_no_input_settles_names_the_question_and_who_answers(name, edit, words):
    entry = judged(edit)[name]
    assert entry["verdict"] == "not_decidable"
    assert words in entry["question"]
    assert entry["owner"] == "the product"
    assert "field" not in entry


def test_who_answers_what_the_topology_cannot_show():
    owners = {n: judged()[n]["owner"] for n in OPEN_ANYWHERE}
    assert owners["no_direct_invocation_of_a_node_capability"] == "a reviewer"
    assert owners["final_conformance"] == "Quantum-L9/l9-conformance"
    assert owners["receipt_support"] == "Quantum-L9/.github"
    assert owners["authentication_contract_names_every_public_path"] == "the product"


def test_a_product_without_an_exception_to_its_kind_has_no_such_predicate():
    name = "product_kind_exception_absent_or_exactly_bound_and_admitted"

    def absent(values: Evidence) -> None:
        del values["product_manifest"]["resolved_manifest_gate"][name]
        del values["product_manifest"]["resolved_manifest_gate"][
            "hard_requirements_resolved"
        ]

    entries = judged(absent)
    assert entries[name]["verdict"] == "fulfilled"
    assert entries["hard_requirements_resolved"]["verdict"] == "missing"


def test_the_open_gaps_of_the_manifest_are_named():
    def gap(values: Evidence) -> None:
        manifest = values["product_manifest"]
        manifest["unresolved"] = ["a.gap"]
        manifest["resolved_manifest_gate"]["unresolved_hard_semantic_gaps_empty"] = (
            False
        )

    assert judged(gap)["unresolved_hard_semantic_gaps_empty"]["detail"] == "a.gap"


def test_every_unrealized_surface_is_named():
    def two(values: Evidence) -> None:
        for name in ("first", "second"):
            _realization(
                realization="public_programmatic_surface", surface=name, reason="open"
            )(values)

    detail = judged(two)["every_public_surface_is_realized"]["detail"]
    assert "first" in detail and "second" in detail


# ── which ones apply, and none is dropped ────────────────────────────────────


def test_nothing_is_dropped_when_an_earlier_stage_made_nothing():
    def nothing(values: Evidence) -> None:
        for name in ("product_manifest", "package_manifest", "closure", "birth_files"):
            values[name] = None

    assert list(judged(nothing)) == list(judged())


def test_the_obligations_of_a_consequential_effect_apply_only_to_one():
    calm = judged(_topology("effects.consequential_operations", []))
    assert not set(sr.EFFECT_OBLIGATIONS) & set(calm)
    assert set(sr.EFFECT_OBLIGATIONS) <= set(judged())


def test_the_rules_of_one_binding_apply_only_under_it():
    other = judged(lambda v: v.update(target_binding="example.binding/other@1"))
    assert "asgi_server_is_declared" not in other
    assert "asgi_server_is_declared" in judged()


@pytest.mark.parametrize("value", [None, [], "text", 3])
@pytest.mark.parametrize(
    "section",
    ["identity", "contracts", "security", "effects", "capabilities", "conformance"],
)
def test_a_malformed_section_is_judged_and_never_a_traceback(section, value):
    def edit(values: Evidence) -> None:
        values["topology"][section] = value

    report = sr.judge_service(evidence(edit))
    assert report["ready"] is False


# ── this repository's own birth requirements ─────────────────────────────────


def _own(edit: Callable[[Evidence], None] | None = None) -> list[dict[str, Any]]:
    return sr.judge_service(evidence(edit))["birth_requirements_of_this_compiler"]


def test_the_birth_requirements_of_this_compiler_stand_apart():
    assert [e for e in _own() if e["verdict"] == "missing"] == []
    assert not {e["requirement"] for e in _own()} & set(judged())


def test_an_absent_file_an_open_value_and_a_deployment_value_are_each_named():
    def edit(values: Evidence) -> None:
        del values["birth_files"]["Repo.mk"]
        values["birth_unknowns"] = [
            {"field": "commands.validate", "reason": "not declared"},
            {"field": "deployment.owner_team", "reason": "not declared"},
        ]

    missing = {e["field"]: e["owner"] for e in _own(edit) if e["verdict"] == "missing"}
    assert missing == {
        "Repo.mk": "the product",
        "commands.validate": "the product",
        "deployment.owner_team": "Quantum-L9/l9-deploy",
    }


def test_an_open_item_of_the_package_without_a_requirement_is_listed_here():
    edit = _realization(realization="process_entrypoint", reason="none declared")
    assert "process_entrypoint" in {e.get("field") for e in _own(edit)}


def test_a_gate_predicate_is_not_repeated_here():
    def edit(values: Evidence) -> None:
        values["product_manifest"]["unresolved"] = [
            "resolved_manifest_gate:required_ports_resolved",
            "resolved_manifest_gate:some_check_of_this_compiler",
        ]

    fields = {e.get("field") for e in _own(edit)}
    assert "resolved_manifest_gate:some_check_of_this_compiler" in fields
    assert "resolved_manifest_gate:required_ports_resolved" not in fields


# ── the refusals ─────────────────────────────────────────────────────────────


def test_missing_and_undecided_have_their_own_codes_and_none_is_left_out():
    report = sr.judge_service(evidence(_topology("deployment.model", "x")))
    refusals = sr.service_refusals(report)
    codes = [r["code"] for r in refusals]
    assert (
        codes.count("service_requirement_missing") == report["counts"]["missing"] == 1
    )
    assert (
        codes.count("service_requirement_not_decidable")
        == report["counts"]["not_decidable"]
        == len(OPEN_ANYWHERE)
    )
    assert codes.count("service_birth_requirement_not_decidable") == 3
    (undecided,) = (r for r in refusals if r["field"] == "final_conformance")
    assert undecided["detail"].startswith("not decidable here: ")
    assert "Quantum-L9/l9-conformance" in undecided["detail"]


def test_the_judgement_changes_no_input():
    seen = evidence()
    before = copy.deepcopy(seen)
    sr.judge_service(seen)
    assert seen == before

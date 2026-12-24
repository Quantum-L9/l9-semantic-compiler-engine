"""Workflow lowering: an admitted WorkflowSpec -> the compiler-internal pass-pipeline / state IR.

The governing criteria are ``l9.schema/workflow-spec@1`` and ``l9.workflow-calculus/global@1``;
the fixture is a generic three-pass pipeline that names no product. The tests prove what is
lowered from structure (ordered passes, input bindings, the legal transition set, declared
outcomes), what is refused (unknown states, illegal transitions) and what stays a residual
obligation (pass bodies, guards, unrouted signals), and that the result is deterministic and
bound to its source by digest.
"""

from __future__ import annotations

import copy
import datetime
from pathlib import Path
from typing import Any

import pytest
import yaml

from l9_semantic_compiler.engine.canonical import canonical_json, digest
from l9_semantic_compiler.engine.errors import (
    AmbiguousSemantics,
    InvalidSpec,
    SemanticCompilerError,
)
from l9_semantic_compiler.passes import workflow_lowering as wl

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = (
    ROOT / "tests/fixtures/workflow_lowering/three-pass-pipeline.workflow-spec.yaml"
)
# In-repository WorkflowSpecs of other shapes: the compiler's own (a guard pass, a fractional
# ordinal, global selector transitions) and a pipeline whose passes declare no state binding.
OTHER_SPECS = ("workflow-spec.yaml", "tests/specimens/l9-state/workflow-spec.yaml")


def _spec() -> dict[str, Any]:
    return yaml.safe_load(FIXTURE.read_text())


def _lowered() -> dict[str, Any]:
    return wl.lower_workflow(_spec())


def _refusal(document: dict[str, Any]) -> wl.WorkflowLoweringRefused:
    with pytest.raises(wl.WorkflowLoweringRefused) as caught:
        wl.lower_workflow(document)
    assert caught.value.typed_ref == "l9.semantic-compiler.error/INVALID_SPEC"
    assert caught.value.pass_ref == wl.STAGE
    return caught.value


def _refs(lowered: dict[str, Any]) -> set[str]:
    return {o["id"] for o in lowered["residual_obligations"]}


def _put(document: Any, path: tuple, value: Any) -> None:
    for key in path[:-1]:
        document = document[key]
    document[path[-1]] = value


def _bodies(lowered: dict[str, Any], signals: dict[str, str] | None = None) -> dict:
    """Seam bodies that only echo their declared ports; a test double, not pass logic."""
    signals = signals or {}
    seen: dict[str, dict] = {}

    def body_for(entry: dict[str, Any]):
        def body(arguments):
            seen[entry["id"]] = dict(arguments)
            signal = signals.get(entry["id"], wl.SUCCESS)
            outputs = (
                {p["name"]: f"{entry['id']}:{p['name']}" for p in entry["outputs"]}
                if signal == wl.SUCCESS
                else {}
            )
            return signal, outputs

        return body

    bodies = {p["seam_ref"]: body_for(p) for p in lowered["passes"]}
    bodies["seen"] = seen  # type: ignore[assignment]
    return bodies


INPUTS = {"request": "r", "policy": "p"}


# -- ordered lowering -------------------------------------------------------------------------


def test_passes_are_lowered_in_ordinal_order_with_their_ports_and_state_edges():
    lowered = _lowered()
    assert lowered["schema"] == wl.WORKFLOW_LOWERING_SCHEMA
    assert lowered["status"] == "compiler_internal_not_admitted"
    assert [
        (p["ordinal"], p["id"], p["from_state"], p["to_state"])
        for p in lowered["passes"]
    ] == [
        (0, "P0", "received", "accepted"),
        (1, "P1", "accepted", "checked"),
        (2, "P2", "checked", "published"),
    ]
    assert [p["success"] for p in lowered["passes"]] == [
        {"kind": "pass", "ref": "P1"},
        {"kind": "pass", "ref": "P2"},
        {"kind": "state", "ref": "published"},
    ]
    check = lowered["passes"][1]
    assert check["operations"] == ["check_request"]
    assert [o["name"] for o in check["outputs"]] == ["check_result"]
    assert {i["name"]: i["binding"]["kind"] for i in check["inputs"]} == {
        "accepted_request": "pass_output",
        "policy": "workflow_input",
        "prior_record": "workflow_input",
        "reviewer_note": "unbound",
    }
    assert check["inputs"][0]["binding"]["pass_refs"] == ["P0"]
    assert check["inputs"][2]["binding"]["section"] == "optional"


def test_states_carry_initial_and_declared_terminal_class():
    lowered = _lowered()
    assert lowered["initial_state"] == "received"
    assert {s["id"]: s["terminal_class"] for s in lowered["states"]} == {
        "received": None,
        "accepted": None,
        "checked": None,
        "published": "success",
        "rejected": "non_success",
        "held": "non_success",
    }
    assert [s["id"] for s in lowered["states"] if s["initial"]] == ["received"]
    assert lowered["unreachable_states"] == []


@pytest.mark.parametrize(
    ("ordinal", "rule"),
    [
        (0, "ordinal_order"),
        (1, "ordinal_order"),
        ("2", "ordinal_shape"),
        (True, "ordinal_shape"),
        (None, "ordinal_shape"),
        (float("nan"), "ordinal_shape"),
    ],
)
def test_an_ordinal_that_does_not_strictly_increase_or_is_not_a_number_is_refused(
    ordinal, rule
):
    document = _spec()
    document["passes"][2]["ordinal"] = ordinal
    refusal = _refusal(document)
    assert refusal.diagnostics["rule"] == rule
    assert refusal.diagnostics["field"] == "passes[2].ordinal"


def test_a_pass_that_is_not_a_mapping_is_refused():
    document = _spec()
    document["passes"][1] = "check"
    assert _refusal(document).diagnostics["rule"] == "pass_shape"


def test_a_duplicate_pass_id_is_refused():
    document = _spec()
    document["passes"][2]["id"] = "P1"
    assert _refusal(document).diagnostics["rule"] == "duplicate_pass_id"


# -- legal transition graph -------------------------------------------------------------------


def test_the_legal_transition_set_is_exactly_the_declared_edges():
    lowered = _lowered()
    assert wl.legal_transitions(lowered) == {
        ("received", "accepted"),
        ("accepted", "checked"),
        ("checked", "published"),
        # global selector: every non-terminal state, never a terminal one
        ("received", "rejected"),
        ("accepted", "rejected"),
        ("checked", "rejected"),
        ("accepted", "held"),
    }
    origins = {t["origin"]["kind"] for t in lowered["transitions"]}
    assert origins == {"pass_edge", "declared"}
    selector = [
        t
        for t in lowered["transitions"]
        if t["origin"].get("from_selector") == wl.ANY_NONTERMINAL_STATE
    ]
    assert [t["from"] for t in selector] == ["received", "accepted", "checked"]
    assert wl.check_transition(lowered, "accepted", "rejected") == ["T4", "T6"]


def test_a_completion_edge_is_lowered_when_success_names_a_state_other_than_to_state():
    document = _spec()
    document["state_machine"]["states"]["archived"] = {"class": "terminal_success"}
    document["state_machine"]["terminal_states"]["success"] = ["archived"]
    document["passes"][2]["success_transition"] = "archived"
    lowered = wl.lower_workflow(document)
    assert ("published", "archived") in wl.legal_transitions(lowered)
    step = wl.advance(lowered, "checked", "P2")
    assert (step["state"], step["terminal_class"]) == ("archived", "success")
    assert len(step["transition_refs"]) == 2


def test_branch_conditions_lower_to_guarded_targets():
    document = _spec()
    document["passes"][1]["conditions"] = [
        {"when": "nothing_to_publish", "transition": "held"},
        {"when": "fast_path", "transition": "P2"},
    ]
    lowered = wl.lower_workflow(document)
    branches = lowered["passes"][1]["branches"]
    assert [(b["when"], b["target"]) for b in branches] == [
        ("nothing_to_publish", {"kind": "state", "ref": "held"}),
        ("fast_path", {"kind": "pass", "ref": "P2"}),
    ]
    assert ("checked", "held") in wl.legal_transitions(lowered)
    # A branch completes the pass: it takes the state edge, then leaves from ``to_state``, which is
    # where its lowered transition starts and where the pass it names runs from.
    step = wl.advance(lowered, "accepted", "P1", "nothing_to_publish")
    assert step["state"] == "held"
    assert step["transition_refs"] == ["T1", branches[0]["transition_ref"]]
    step = wl.advance(lowered, "accepted", "P1", "fast_path")
    assert (step["state"], step["next_pass"]) == ("checked", "P2")
    with pytest.raises(wl.IllegalWorkflowTransition) as caught:
        wl.advance(lowered, "checked", "P1", "nothing_to_publish")
    assert caught.value.diagnostics["rule"] == "pass_entered_from_wrong_state"


def test_the_driver_takes_a_state_branch_of_a_pass_that_changes_state():
    document = _spec()
    document["passes"][1]["conditions"] = [
        {"when": "nothing_to_publish", "transition": "held"}
    ]
    lowered = wl.lower_workflow(document)
    result = wl.drive(lowered, INPUTS, _bodies(lowered, {"P1": "nothing_to_publish"}))
    assert (result["state"], result["terminal_class"]) == ("held", "non_success")


def test_conditions_of_another_shape_stay_bound_to_the_seam_and_are_not_interpreted():
    document = _spec()
    document["passes"][1]["conditions"] = [{"when": "x", "execute": True}]
    lowered = wl.lower_workflow(document)
    assert lowered["passes"][1]["branches"] == []
    seam = wl.residual_seams(lowered)[1]
    assert seam["unlowered_declarations"]["conditions"] == digest(
        [{"when": "x", "execute": True}]
    )


# -- invalid transition refusal ---------------------------------------------------------------


def test_a_success_transition_into_a_pass_that_runs_from_another_state_is_refused():
    document = _spec()
    document["passes"][0]["success_transition"] = "P2"
    refusal = _refusal(document)
    assert refusal.diagnostics["rule"] == "success_transition_state_mismatch"
    assert refusal.diagnostics["field"] == "passes[0].success_transition"


def test_a_transition_out_of_a_terminal_state_is_refused():
    document = _spec()
    document["transitions"]["ordered"].append(
        {"from": "published", "to": "rejected", "guard": "revoked"}
    )
    assert _refusal(document).diagnostics["rule"] == "transition_from_terminal_state"
    document = _spec()
    document["passes"][2]["from_state"] = "rejected"
    assert _refusal(document).diagnostics["rule"] == "transition_from_terminal_state"


def test_a_success_transition_that_resolves_to_nothing_is_refused():
    document = _spec()
    document["passes"][1]["success_transition"] = "P9"
    assert _refusal(document).diagnostics["rule"] == "unresolved_success_transition"


def test_a_target_that_names_both_a_pass_and_a_state_is_ambiguous():
    document = _spec()
    document["state_machine"]["states"]["P2"] = {"class": "executing"}
    with pytest.raises(AmbiguousSemantics):
        wl.lower_workflow(document)


def test_a_declared_transition_needs_exactly_one_guard():
    document = _spec()
    del document["transitions"]["ordered"][0]["guard"]
    assert _refusal(document).diagnostics["rule"] == "transition_guard"
    document = _spec()
    document["transitions"]["ordered"][0]["when"] = "also"
    assert _refusal(document).diagnostics["rule"] == "transition_guard"


def test_half_a_state_binding_is_refused():
    document = _spec()
    del document["passes"][1]["to_state"]
    assert _refusal(document).diagnostics["rule"] == "incomplete_state_binding"


def test_the_driver_refuses_transitions_the_lowered_workflow_does_not_declare():
    lowered = _lowered()
    with pytest.raises(wl.IllegalWorkflowTransition) as caught:
        wl.check_transition(lowered, "received", "published")
    assert caught.value.diagnostics["rule"] == "undeclared_transition"
    with pytest.raises(wl.IllegalWorkflowTransition) as caught:
        wl.check_transition(lowered, "published", "rejected")
    assert caught.value.diagnostics["rule"] == "transition_from_terminal_state"
    with pytest.raises(wl.IllegalWorkflowTransition) as caught:
        wl.advance(lowered, "received", "P1")
    assert caught.value.diagnostics["rule"] == "pass_entered_from_wrong_state"
    with pytest.raises(wl.IllegalWorkflowTransition) as caught:
        wl.advance(lowered, "accepted", "P1", "malformed_request")
    assert caught.value.diagnostics["rule"] == "undeclared_signal"
    with pytest.raises(wl.IllegalWorkflowTransition) as caught:
        wl.advance(lowered, "accepted", "P7")
    assert caught.value.diagnostics["rule"] == "unknown_pass"


# -- unknown state refusal --------------------------------------------------------------------


@pytest.mark.parametrize(
    ("path", "field"),
    [
        (("passes", 1, "from_state"), "passes[1].from_state"),
        (("passes", 1, "to_state"), "passes[1].to_state"),
        (("state_machine", "initial_state"), "state_machine.initial_state"),
        (("transitions", "ordered", 0, "to"), "transitions.ordered[0].to"),
        (("transitions", "ordered", 0, "from"), "transitions.ordered[0].from"),
        (
            ("state_machine", "terminal_states", "non_success", 0),
            "state_machine.terminal_states.non_success",
        ),
    ],
)
def test_an_undeclared_state_is_refused_wherever_it_is_named(path, field):
    document = _spec()
    node: Any = document
    for key in path[:-1]:
        node = node[key]
    node[path[-1]] = "nowhere"
    refusal = _refusal(document)
    assert refusal.diagnostics["rule"] == "unknown_state"
    assert refusal.diagnostics["field"] == field
    assert refusal.diagnostics["state"] == "nowhere"


def test_the_driver_refuses_an_unknown_state():
    lowered = _lowered()
    for call in (
        lambda: wl.check_transition(lowered, "nowhere", "accepted"),
        lambda: wl.check_transition(lowered, "received", "nowhere"),
        lambda: wl.advance(lowered, "nowhere", "P0"),
        lambda: wl.terminal_class(lowered, "nowhere"),
    ):
        with pytest.raises(wl.IllegalWorkflowTransition) as caught:
            call()
        assert caught.value.diagnostics["rule"] == "unknown_state"


def test_a_state_that_is_terminal_in_two_classes_is_refused():
    document = _spec()
    document["state_machine"]["terminal_states"]["success"].append("held")
    assert _refusal(document).diagnostics["rule"] == "terminal_class_conflict"


# -- outcome propagation ----------------------------------------------------------------------


def test_a_successful_run_sequences_every_pass_and_carries_the_declared_outcome():
    lowered = _lowered()
    bodies = _bodies(lowered)
    result = wl.drive(lowered, INPUTS, bodies, classify=lambda values: "unresolved")
    assert [(s["pass"], s["from"], s["state"]) for s in result["trace"]] == [
        ("P0", "received", "accepted"),
        ("P1", "accepted", "checked"),
        ("P2", "checked", "published"),
    ]
    assert (result["state"], result["terminal_class"]) == ("published", "success")
    assert (result["outcome"], result["outcome_status"]) == ("unresolved", "classified")
    # each body is handed exactly its declared inputs that are available, nothing else
    assert bodies["seen"]["P1"] == {
        "accepted_request": "P0:accepted_request",
        "policy": "p",
    }
    assert bodies["seen"]["P2"] == {
        "accepted_request": "P0:accepted_request",
        "check_result": "P1:check_result",
    }
    assert result["values"]["record"] == "P2:record"


@pytest.mark.parametrize(
    ("failing", "signal", "state", "ran"),
    [
        ("P0", "malformed_request", "rejected", ["P0"]),
        ("P1", "check_failed", "rejected", ["P0", "P1"]),
        ("P1", "evidence_missing", "held", ["P0", "P1"]),
    ],
)
def test_a_declared_non_success_signal_propagates_to_its_declared_terminal_state(
    failing, signal, state, ran
):
    lowered = _lowered()
    result = wl.drive(lowered, INPUTS, _bodies(lowered, {failing: signal}))
    assert [s["pass"] for s in result["trace"]] == ran
    assert (result["state"], result["terminal_class"]) == (state, "non_success")
    assert result["trace"][-1]["signal"] == signal
    assert "record" not in result["values"]
    assert (result["outcome"], result["outcome_status"]) == (None, "unclassified")


def test_an_outcome_outside_the_declared_set_is_refused_not_coerced():
    lowered = _lowered()
    with pytest.raises(wl.IllegalWorkflowTransition) as caught:
        wl.drive(lowered, INPUTS, _bodies(lowered), classify=lambda values: "unsat")
    assert caught.value.diagnostics["rule"] == "undeclared_outcome"


def test_declared_outcomes_are_a_closed_set_checked_against_the_cited_result_domain():
    lowered = _lowered()
    outcomes = lowered["outcomes"]
    assert [o["id"] for o in outcomes["declared"]] == ["resolved", "unresolved"]
    assert outcomes["domain_ref"] == wl.RESOLUTION_MODEL_REF
    assert outcomes["domain_verified"] is True
    assert [(t["state"], t["class"]) for t in outcomes["terminal"]] == [
        ("published", "success"),
        ("rejected", "non_success"),
        ("held", "non_success"),
    ]
    document = _spec()
    document["failure_semantics"]["outcomes"]["mostly_fine"] = "Not in the domain."
    assert _refusal(document).diagnostics["rule"] == "outcome_outside_result_domain"
    del document["failure_semantics"]["resolution_model_ref"]
    uncited = wl.lower_workflow(document)["outcomes"]
    assert uncited["domain_verified"] is False
    assert "mostly_fine" in [o["id"] for o in uncited["declared"]]


def test_a_workflow_without_declared_outcomes_has_no_classifier_seam():
    document = _spec()
    del document["failure_semantics"]["outcomes"]
    lowered = wl.lower_workflow(document)
    assert lowered["outcomes"]["declared"] == []
    assert lowered["outcomes"]["classifier_ref"] is None
    result = wl.drive(lowered, INPUTS, _bodies(lowered))
    assert result["outcome_status"] == "none_declared"


def test_an_unrouted_signal_is_refused_by_the_driver_never_routed_by_convention():
    lowered = _lowered()
    assert lowered["passes"][2]["signal_routing"]["publish_refused"]["kind"] == (
        "unrouted"
    )
    with pytest.raises(wl.IllegalWorkflowTransition) as caught:
        wl.drive(lowered, INPUTS, _bodies(lowered, {"P2": "publish_refused"}))
    assert caught.value.diagnostics["rule"] == "unrouted_signal"


@pytest.mark.parametrize("source", ["received", "accepted", "published_draft"])
def test_a_signal_whose_transition_leaves_a_state_its_pass_does_not_run_in_stays_unrouted(
    source,
):
    document = _spec()
    document["state_machine"]["states"]["published_draft"] = {"class": "executing"}
    document["transitions"]["ordered"].append(
        {"from": source, "to": "rejected", "guard": "publish_refused"}
    )
    lowered = wl.lower_workflow(document)
    # P2 runs from ``checked``; the driver refuses the signal there, so the obligation stays.
    assert "signal_routing:P2#publish_refused" in _refs(lowered)
    document["transitions"]["ordered"][-1]["from"] = "checked"
    assert "signal_routing:P2#publish_refused" not in _refs(wl.lower_workflow(document))


def test_a_signal_two_passes_share_is_routed_only_for_the_pass_its_transition_leaves():
    document = _spec()
    document["passes"][2]["failure_conditions"] = ["check_failed"]
    lowered = wl.lower_workflow(document)
    assert lowered["passes"][1]["signal_routing"]["check_failed"]["kind"] == "declared"
    assert "signal_routing:P1#check_failed" not in _refs(lowered)
    assert "signal_routing:P2#check_failed" in _refs(lowered)


def test_a_pass_without_declared_states_keeps_its_signal_residuals():
    document = _spec()
    for key in ("from_state", "to_state"):
        del document["passes"][0][key]
    assert "signal_routing:P0#malformed_request" in _refs(wl.lower_workflow(document))


# -- nothing is dropped silently --------------------------------------------------------------


def test_transition_keys_that_are_not_lowered_are_bound_to_the_guard_by_digest():
    document = _spec()
    document["transitions"]["ordered"][0].update(requires=["x"], note="prose")
    lowered = wl.lower_workflow(document)
    guards = {
        o["subject_ref"]: o["unlowered_declarations"]
        for o in lowered["residual_obligations"]
        if o["kind"] == "guard_predicate"
    }
    assert guards == {
        "transitions.global[0]": {},
        "transitions.ordered[0]": {"note": digest("prose"), "requires": digest(["x"])},
        "transitions.ordered[1]": {},
    }


def test_a_self_transition_is_lowered_and_carries_its_signal():
    document = _spec()
    document["transitions"]["ordered"].append(
        {"from": "checked", "to": "checked", "guard": "publish_refused"}
    )
    lowered = wl.lower_workflow(document)
    assert ("checked", "checked") in wl.legal_transitions(lowered)
    assert "signal_routing:P2#publish_refused" not in _refs(lowered)
    step = wl.advance(lowered, "checked", "P2", "publish_refused")
    assert (step["state"], step["next_pass"]) == ("checked", None)


def test_every_declaration_that_is_not_read_is_named():
    document = _spec()
    document["failure_semantics"]["rules"] = ["A failed check never publishes."]
    document["state_machine"]["states"]["held"]["rule"] = "prose"
    document["state_machine"]["states"]["checked"] = "prose"
    document["inputs"]["required"]["policy"] = {"rule": "prose"}
    lowered = wl.lower_workflow(document)
    assert lowered["sections_not_covered"] == [
        "authority",
        "failure_semantics.fail_closed",
        "failure_semantics.rules",
        "inputs.required.policy",
        "outputs",
        "preconditions",
        "principles",
        "provenance",
        "purpose",
        "receipts",
        "recovery",
        "state_machine.states.checked",
        "state_machine.states.held.rule",
        "unknowns",
        "validation",
        "workflow.name",
        "workflow.semantic_owner",
        "workflow.status",
    ]


# -- YAML values with no canonical JSON form --------------------------------------------------

_DATE = datetime.date(2026, 1, 1)


@pytest.mark.parametrize(
    ("path", "field"),
    [
        (("passes", 0, "effective_from"), "passes[0].effective_from"),
        (("passes", 0, "guarantees", 0), "passes[0].guarantees[0]"),
        (("transitions", "rules", 0), "transitions.rules[0]"),
        (("transitions", "ordered", 0, "since"), "transitions.ordered[0].since"),
        (
            ("failure_semantics", "outcomes", "resolved"),
            "failure_semantics.outcomes.resolved",
        ),
        (
            ("state_machine", "states", "held", "class"),
            "state_machine.states.held.class",
        ),
        (("state_machine", "initial_state"), "state_machine.initial_state"),
        (("workflow", "version"), "workflow.version"),
    ],
)
@pytest.mark.parametrize("value", [_DATE, {_DATE}], ids=["date", "set"])
def test_a_value_the_lowering_must_bind_is_refused_when_it_has_no_canonical_form(
    path, field, value
):
    document = _spec()
    _put(document, path, value)
    with pytest.raises(InvalidSpec) as caught:
        wl.lower_workflow(document, source_digest="sha256:" + "0" * 64)
    assert caught.value.typed_ref == "l9.semantic-compiler.error/INVALID_SPEC"
    assert caught.value.diagnostics["field"] == field


def test_a_date_in_a_section_that_is_not_covered_still_lowers():
    document = _spec()
    document["provenance"]["accepted_on"] = _DATE
    document["failure_semantics"]["reviewed_on"] = _DATE
    lowered = wl.lower_workflow(document, source_digest="sha256:" + "0" * 64)
    assert "failure_semantics.reviewed_on" in lowered["sections_not_covered"]
    # Only a caller that binds no source digest needs the whole document's canonical form.
    with pytest.raises(InvalidSpec) as caught:
        wl.lower_workflow(document)
    assert caught.value.diagnostics["field"] == "failure_semantics.reviewed_on"


def _paths(node: Any, prefix: tuple = ()):
    if prefix:
        yield prefix
    members = (
        node.items()
        if isinstance(node, dict)
        else enumerate(node)
        if isinstance(node, list)
        else ()
    )
    for key, value in members:
        yield from _paths(value, (*prefix, key))


def _odd_values():
    cyclic: list[Any] = []
    cyclic.append(cyclic)
    return [
        None,
        True,
        7,
        float("nan"),
        "",
        "\ud800",
        _DATE,
        {_DATE},
        b"\x00",
        [],
        ["a", 1],
        {},
        {1: {"x": _DATE}},
        cyclic,
    ]


def test_no_yaml_value_anywhere_escapes_as_an_untyped_error():
    """Each odd value at each path of the document lowers or is a typed refusal, never a crash."""
    source = _spec()
    source["passes"][1]["conditions"] = [{"when": "w", "transition": "held"}]
    escaped = []
    for path in _paths(source):
        for value in _odd_values():
            document = copy.deepcopy(source)
            _put(document, path, value)
            try:
                wl.lower_workflow(document, source_digest="sha256:" + "0" * 64)
            except SemanticCompilerError:
                continue
            except Exception as exc:  # noqa: BLE001 - the untyped error is the finding
                escaped.append((path, type(value).__name__, repr(exc)[:80]))
    assert escaped == []


# -- residual seams ---------------------------------------------------------------------------


def test_every_pass_body_is_a_residual_seam_with_declared_ports_and_signals():
    lowered = _lowered()
    seams = wl.residual_seams(lowered)
    assert [s["id"] for s in seams] == [
        "pass_body:P0",
        "pass_body:P1",
        "pass_body:P2",
    ]
    check = seams[1]
    assert check["kind"] == "pass_body"
    assert check["operations"] == ["check_request"]
    assert check["inputs"] == [
        "accepted_request",
        "policy",
        "prior_record",
        "reviewer_note",
    ]
    assert check["outputs"] == ["check_result"]
    assert check["signals"] == ["success", "check_failed", "evidence_missing"]
    # prose the pass cannot lower is bound to the seam by digest, never read as logic
    spec_pass = _spec()["passes"][1]
    assert check["unlowered_declarations"] == {
        "guarantees": digest(spec_pass["guarantees"])
    }


def test_residual_obligations_enumerate_everything_that_was_not_derivable():
    lowered = _lowered()
    kinds: dict[str, list[str]] = {}
    for obligation in lowered["residual_obligations"]:
        assert obligation["kind"] in wl.RESIDUAL_KINDS
        kinds.setdefault(obligation["kind"], []).append(obligation["subject_ref"])
    assert kinds == {
        "guard_predicate": [
            "transitions.global[0]",
            "transitions.ordered[0]",
            "transitions.ordered[1]",
        ],
        "input_binding": ["P1#reviewer_note"],
        "outcome_classifier": ["l9.workflow/fixture-three-pass-pipeline"],
        "pass_body": ["P0", "P1", "P2"],
        "signal_routing": ["P2#publish_refused"],
        "transition_rule": ["transitions.rules[0]"],
    }
    refs = {o["id"] for o in lowered["residual_obligations"]}
    for entry in lowered["passes"]:
        assert entry["seam_ref"] in refs
    for transition in lowered["transitions"]:
        if transition["guard"]["kind"] == "declared_predicate":
            assert transition["guard"]["obligation_ref"] in refs


def test_the_driver_calls_bodies_only_through_bound_seams_and_checks_their_ports():
    lowered = _lowered()
    bodies = _bodies(lowered)
    del bodies["pass_body:P1"]
    with pytest.raises(wl.ResidualSeamUnsatisfied) as caught:
        wl.drive(lowered, INPUTS, bodies)
    assert caught.value.diagnostics["seam_ref"] == "pass_body:P1"

    bodies = _bodies(lowered)
    bodies["pass_body:P0"] = lambda arguments: (wl.SUCCESS, {"something_else": 1})
    with pytest.raises(wl.IllegalWorkflowTransition) as caught:
        wl.drive(lowered, INPUTS, bodies)
    assert caught.value.diagnostics["rule"] == "seam_output_mismatch"

    with pytest.raises(wl.IllegalWorkflowTransition) as caught:
        wl.drive(lowered, {"policy": "p"}, _bodies(lowered))
    assert caught.value.diagnostics["rule"] == "seam_input_missing"


def test_a_pass_without_a_state_binding_is_lowered_with_a_residual_not_a_guess():
    document = _spec()
    for key in ("from_state", "to_state"):
        del document["passes"][0][key]
    lowered = wl.lower_workflow(document)
    assert lowered["passes"][0]["from_state"] is None
    assert "pass_state_binding:P0" in {o["id"] for o in lowered["residual_obligations"]}
    assert ("received", "accepted") not in wl.legal_transitions(lowered)
    assert lowered["unreachable_states"] == ["accepted", "checked", "published", "held"]


# -- publication ------------------------------------------------------------------------------


def test_publishing_the_internal_form_is_refused_as_an_unlicensed_projection():
    lowered = _lowered()
    with pytest.raises(wl.UnlicensedWorkflowProjection) as caught:
        wl.publish_lowered_workflow(lowered)
    refusal = caught.value
    assert refusal.typed_ref == "l9.semantic-compiler.error/LOWERING_UNAVAILABLE"
    assert refusal.outcome == "blocked"
    assert refusal.diagnostics["refusal"] == "unlicensed_projection"
    assert refusal.diagnostics["schema"] == wl.WORKFLOW_LOWERING_SCHEMA
    assert refusal.diagnostics["foundation_obligation"] == wl.FOUNDATION_OBLIGATION


# -- determinism and digest binding -----------------------------------------------------------


def test_two_runs_produce_identical_bytes():
    first = canonical_json(wl.lower_workflow(_spec()))
    second = canonical_json(wl.lower_workflow(_spec()))
    assert first == second
    reordered = {key: _spec()[key] for key in reversed(list(_spec()))}
    assert wl.lower_workflow(reordered)["digest"] == _lowered()["digest"]


def test_the_lowered_form_is_bound_to_its_source_and_to_its_own_bytes():
    document = _spec()
    lowered = wl.lower_workflow(document)
    assert lowered["source"]["digest"] == digest(document)
    assert lowered["source"]["workflow_id"] == document["workflow"]["id"]
    assert lowered["source"]["calculus_ref"] == "l9.workflow-calculus/global@1"
    body = {key: value for key, value in lowered.items() if key != "digest"}
    assert lowered["digest"] == digest(body)
    wl.verify_lowered_workflow(lowered)

    bound = wl.lower_workflow(document, source_digest="sha256:" + "0" * 64)
    assert bound["source"]["digest"] == "sha256:" + "0" * 64
    assert bound["digest"] != lowered["digest"]

    changed = copy.deepcopy(document)
    changed["passes"][1]["guarantees"] = ["A different promise."]
    assert wl.lower_workflow(changed)["digest"] != lowered["digest"]

    tampered = copy.deepcopy(lowered)
    tampered["passes"][0]["to_state"] = "published"
    with pytest.raises(wl.WorkflowLoweringRefused) as caught:
        wl.verify_lowered_workflow(tampered)
    assert caught.value.diagnostics["rule"] == "lowered_digest_mismatch"
    with pytest.raises(wl.WorkflowLoweringRefused):
        wl.drive(tampered, INPUTS, _bodies(lowered))


def test_lowering_does_not_mutate_its_input():
    document = _spec()
    before = copy.deepcopy(document)
    wl.lower_workflow(document)
    assert document == before


# -- admitted-schema gate and other in-repository specs ---------------------------------------


def test_a_document_that_is_not_an_admitted_workflow_spec_is_refused():
    assert _refusal({"schema": "l9.product-topology/v1"}).diagnostics["rule"] == (
        "not_a_workflow_spec"
    )
    document = _spec()
    del document["workflow"]["calculus_ref"]
    with pytest.raises(InvalidSpec) as caught:
        wl.lower_workflow(document)
    assert caught.value.diagnostics["field"] == "workflow.calculus_ref"


@pytest.mark.parametrize("relative", OTHER_SPECS)
def test_other_in_repository_workflow_specs_lower_deterministically(relative):
    document = yaml.safe_load((ROOT / relative).read_text())
    lowered = wl.lower_workflow(document)
    assert canonical_json(lowered) == canonical_json(
        wl.lower_workflow(yaml.safe_load((ROOT / relative).read_text()))
    )
    assert [p["id"] for p in lowered["passes"]] == [p["id"] for p in document["passes"]]
    assert len(wl.residual_seams(lowered)) == len(document["passes"])
    wl.verify_lowered_workflow(lowered)


def test_the_compilers_own_workflow_lowers_its_guard_pass_and_selector_transitions():
    document = yaml.safe_load((ROOT / "workflow-spec.yaml").read_text())
    lowered = wl.lower_workflow(document)
    guard = next(p for p in lowered["passes"] if p["branches"])
    assert guard["ordinal"] == 10.5
    assert guard["from_state"] is None
    assert {b["target"]["kind"] for b in guard["branches"]} == {"pass", "state"}
    terminal = {s["id"] for s in lowered["states"] if s["terminal_class"]}
    selector_sources = {
        t["from"]
        for t in lowered["transitions"]
        if t["origin"].get("from_selector") == wl.ANY_NONTERMINAL_STATE
    }
    assert selector_sources == {s["id"] for s in lowered["states"]} - terminal

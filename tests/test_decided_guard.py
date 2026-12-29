"""Transition guards a named behavior decides (docs/adr/0029).

``fixtures/workflow-decided-guard/decided-guard.yaml`` is a byte copy of the Foundation's own suite
(``ops/fixtures/compositional-realization/decided-guard.yaml`` at the current pin). Every case of it runs here
through the compiler's lowering: the codes, the guards that stay residual, and where one event moves the state.
The rest is what that suite does not state: selectors, signals and earlier revisions. The document a compiled
package carries is tested in tests/test_decided_guard_packages.py.
"""

from __future__ import annotations

import copy
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import pytest
import yaml
from test_product import _derived_state

from l9_semantic_compiler.engine.canonical import digest
from l9_semantic_compiler.engine.errors import InvalidSpec
from l9_semantic_compiler.passes import decided_guard as dg
from l9_semantic_compiler.passes import workflow_lowering as wl
from l9_semantic_compiler.passes.behavior_contract import behavior_contract_digest
from l9_semantic_compiler.product import compiler as product_compiler
from l9_semantic_compiler.product.compiler import _git_blob_sha, compile_product

ROOT = Path(__file__).resolve().parents[1]
SUITE = ROOT / "tests/fixtures/workflow-decided-guard/decided-guard.yaml"
SPEC = ROOT / "tests/fixtures/workflow_lowering/three-pass-pipeline.workflow-spec.yaml"
DOC = yaml.safe_load(SUITE.read_text())
CASES = [("base", {}), *((c["id"], c) for c in DOC["positive"] + DOC["negative"])]
QUOTE = "example.behavior/quote@1"


def _set(document: Any, path: str, value: Any) -> None:
    *parents, last = path.split("|")
    for key in parents:
        document = document[key]
    if value == "@delete":
        del document[last]
    else:
        document[last] = copy.deepcopy(value)


def _workflow(transitions: Mapping[str, Any]) -> dict[str, Any]:
    """A valid WorkflowSpec with only *transitions*, whose states are the ones they name."""
    document = yaml.safe_load(SPEC.read_text())
    states = dict.fromkeys(
        state for t in transitions.values() for state in (t["from"], t["to"])
    )
    states.pop(wl.ANY_NONTERMINAL_STATE, None)
    document["passes"] = []
    document["state_machine"] = {
        "initial_state": next(iter(states)),
        "terminal_states": {"success": ["done"], "failure": []},
        "states": {state: {"statement": state} for state in {**states, "done": None}},
    }
    document["transitions"] = dict(transitions)
    return document


def _lookup(documents: list[dict[str, Any]], packages: list[dict[str, Any]]):
    attested = dg.behavior_index(
        topology={},
        repository={},
        repo_root=ROOT,
        packages=[(p["product_ref"], p["documents"]) for p in packages],
    )
    own = {d["contract"]["ref"]: dg._behavior(d, None) for d in documents}
    return lambda ref: own.get(ref) or attested(ref)


def _decided(transitions: Mapping[str, Any], documents=None, packages=()):
    document = _workflow(transitions)
    held = DOC["base"]["documents"] if documents is None else documents
    return dg.decide_guards(
        wl.lower_workflow(document), document, _lookup(held, list(packages))
    )


def test_the_suite_is_the_admitted_one():
    assert (
        _git_blob_sha(SUITE.read_bytes()) == "3a2f2ac84b43df268326fe3bdfaa95ee6d97ac1a"
    )
    assert (DOC["suite"], len(CASES)) == ("decided_guard", 20)


@pytest.mark.parametrize(("name", "case"), CASES, ids=[name for name, _ in CASES])
def test_every_case_of_the_foundation_suite(name, case):
    base = copy.deepcopy(DOC["base"])
    for path, value in (case.get("set") or {}).items():
        _set(base, path, value)
    wanted = set(case.get("codes") or ())
    try:
        lowered = _decided(base["transitions"], base["documents"], base["packages"])
    except wl.WorkflowLoweringRefused as refused:
        assert {r["code"] for r in refused.diagnostics["refusals"]} == wanted
        return
    left = {r["subject_ref"]: r for r in lowered["residual_obligations"]}
    guards = {k.removeprefix("transitions."): r for k, r in left.items()}
    assert sorted(k for k in guards if k in base["transitions"]) == sorted(
        case.get("residual") or ()
    )
    found = {
        r[wl.DECIDED_BY]["unresolved"] for r in guards.values() if "decided_by" in r
    }
    assert found == wanted
    wl.verify_lowered_workflow(lowered)
    if "event" in case:
        assert dg.decide(lowered, **case["event"]) == case["to"]


def _move(source: str, to: str, outcome: str | None = "priced", **more: Any) -> dict:
    decided = {"behavior": QUOTE, "outcome": outcome}
    return {
        "from": source,
        "to": to,
        "guard": "sent",
        **({"decided_by": decided} if outcome else {}),
        **more,
    }


def test_a_workflow_without_decided_by_is_lowered_as_before():
    document = yaml.safe_load(SPEC.read_text())
    lowered = wl.lower_workflow(document)
    assert dg.decide_guards(lowered, document, lambda ref: None) == lowered


def test_nothing_is_read_for_a_workflow_that_names_no_behavior():
    lookup = dg.behavior_index(
        topology={"contracts": {"behavior": "malformed"}},
        repository={},
        repo_root=ROOT,
        packages=[],
    )
    document = yaml.safe_load(SPEC.read_text())
    lowered = wl.lower_workflow(document)
    assert dg.decide_guards(lowered, document, lookup) == lowered
    with pytest.raises(InvalidSpec):
        lookup(QUOTE)


def test_a_decided_guard_says_what_decides_it_and_what_nobody_declares():
    lowered = _decided({"a": _move("open", "done", note="kept")})
    (edge,) = lowered["transitions"]
    guard = edge["guard"]
    assert guard["behavior_contract_ref"] == QUOTE
    assert guard["behavior_contract_digest"] == behavior_contract_digest(
        DOC["base"]["documents"][0]
    )
    assert (guard["outcome"], guard["attested_by"]) == ("priced", None)
    assert guard["call"] == dg.CALL_UNDECLARED
    # Another key of the transition is not dropped with the obligation that held it.
    assert guard["unlowered_declarations"] == {"note": digest("kept")}


def test_a_selector_counts_for_every_state_it_stands_for():
    selected = {
        "any": _move(wl.ANY_NONTERMINAL_STATE, "done"),
        "one": _move("open", "held"),
    }
    with pytest.raises(wl.WorkflowLoweringRefused) as refused:
        _decided(selected)
    assert refused.value.diagnostics["refusals"] == [
        {"code": "decided_transition_ambiguous", "at": "open/sent"}
    ]


@pytest.mark.parametrize(
    "value", [None, [], "priced", {"behavior": QUOTE, "outcome": " "}]
)
def test_a_malformed_decision_is_refused_and_not_read_as_absent(value):
    transitions = {"a": {**_move("open", "done"), "decided_by": value}}
    with pytest.raises(wl.WorkflowLoweringRefused) as refused:
        _decided(transitions)
    assert [r["code"] for r in refused.value.diagnostics["refusals"]] == [
        "decided_by_invalid"
    ]


def test_a_signal_alone_does_not_take_a_decided_transition():
    document = yaml.safe_load(SPEC.read_text())
    entry = document["transitions"]["ordered"][0]
    signal = entry["guard"]
    base = wl.lower_workflow(document)
    owner = next(p for p in base["passes"] if signal in p["signal_routing"])
    state, step = owner["from_state"], owner["id"]
    assert wl.advance(base, state, step, signal)["state"] == entry["to"]
    entry["decided_by"] = {"behavior": QUOTE, "outcome": "priced"}
    lowered = dg.decide_guards(
        wl.lower_workflow(document), document, _lookup(DOC["base"]["documents"], [])
    )
    with pytest.raises(wl.IllegalWorkflowTransition) as refused:
        wl.advance(lowered, state, step, signal)
    assert refused.value.diagnostics["rule"] == "decision_required"


def test_a_revision_the_rule_is_not_lowered_for_keeps_the_guard(monkeypatch, tmp_path):
    args = _derived_state(tmp_path)
    assert (
        product_compiler._CANONICAL_AUTHORITY_REVISION
        in product_compiler._DECIDED_GUARD_REVISIONS
    )
    workflow = Path(args["workflow_path"])
    document = yaml.safe_load(workflow.read_text())
    document["transitions"] = {
        "sent": {
            "from": document["state_machine"]["initial_state"],
            "to": document["state_machine"]["initial_state"],
            "guard": "sent",
            "decided_by": "not a decision",
        }
    }
    workflow.write_text(yaml.safe_dump(document, sort_keys=False))
    with pytest.raises(wl.WorkflowLoweringRefused):
        compile_product(**args)
    monkeypatch.setattr(product_compiler, "_DECIDED_GUARD_REVISIONS", frozenset())
    build = compile_product(**args)
    (edge,) = [
        t
        for t in build.workflow_lowering["transitions"]
        if t["origin"].get("field") == "transitions.sent"
    ]
    assert edge["guard"]["kind"] == "declared_predicate"

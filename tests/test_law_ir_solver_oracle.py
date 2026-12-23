"""Solver verdicts of all six query kinds against brute-force enumeration.

``law_ir_oracle`` enumerates every pre-state and input, and every state reachable within ``k``, of
small bounded law IRs; it shares no code with the encoder and uses no solver. Each generated
document must get the enumerated answer, a model the enumeration confirms, and the verdict
``law_ir.schema.yaml#result_mapping`` gives that answer. The last tests break one encoding rule at
a time and require this same comparison to notice.
"""

from __future__ import annotations

import copy
from collections import Counter
from functools import cache

import law_ir_authority as authority
import pytest
from law_ir_oracle import Oracle, door_law, generated, with_digest

from l9_semantic_compiler.engine import local_sat
from l9_semantic_compiler.engine.law_encoding import LawEncoder, Scope
from l9_semantic_compiler.engine.local_sat import judge_law, z3_module
from l9_semantic_compiler.engine.solver_profile import FAIL, PASS, UNKNOWN

SCHEMA = authority.law_ir_schema()
SOLVER = authority.laws_solver()
z3 = z3_module()

# law_ir.schema.yaml#result_mapping.verdicts, written out: (kind, satisfiable) -> verdict for a law
# IR with and without an unbounded_domain entry.
MAPPING = {
    ("consistency", True): (PASS, PASS),
    ("consistency", False): (FAIL, FAIL),
    ("initial_consistency", True): (PASS, PASS),
    ("initial_consistency", False): (FAIL, FAIL),
    ("initial_invariant", True): (FAIL, FAIL),
    ("initial_invariant", False): (UNKNOWN, PASS),
    ("inductive_preservation", True): (FAIL, FAIL),
    ("inductive_preservation", False): (UNKNOWN, PASS),
    ("refinement", True): (FAIL, FAIL),
    ("refinement", False): (UNKNOWN, PASS),
    ("bounded_reachability", True): (FAIL, FAIL),
    ("bounded_reachability", False): (UNKNOWN, UNKNOWN),
}


@cache
def _corpus() -> list[tuple[dict, Oracle]]:
    """Eight laws whose updates stay in bounds, eight whose updates can leave them, and one
    hand-written law whose answers are known."""
    documents = [
        door_law(),
        *generated(SCHEMA, 8, closed=True),
        *generated(SCHEMA, 8, closed=False, seed=1000),
    ]
    return [(d, Oracle(d)) for d in documents]


def _judge(document: dict) -> dict:
    return judge_law(
        document, SCHEMA, SOLVER, authority.unadmitted_qualified_binding(), z3
    )


def _disagreements(document: dict, oracle: Oracle) -> list[tuple[str, str]]:
    """(what, query kind) for each query whose answer, model or verdict enumeration refutes."""
    record = _judge(document)
    queries = {q["id"]: q for q in document["queries"]}
    unbounded = bool(document["unresolved"])
    found = []
    for judged in record["queries"]:
        query = queries[judged["applicable_constraint_refs"][0]]
        evidence, kind = judged["evidence"], query["kind"]
        satisfiable = oracle.satisfiable(query)
        if evidence["raw_answer"] != ("sat" if satisfiable else "unsat"):
            found.append(("answer", kind))
            continue
        if satisfiable and not oracle.witnesses(query, evidence["model"]):
            found.append(("model", kind))
        if judged["result"] != MAPPING[kind, satisfiable][0 if unbounded else 1]:
            found.append(("verdict", kind))
    return found


def test_every_query_agrees_with_enumeration():
    assert z3 is not None
    seen = Counter()
    for document, oracle in _corpus():
        assert _disagreements(document, oracle) == [], document["law_ir_digest"]
        seen.update((q["kind"], oracle.satisfiable(q)) for q in document["queries"])
    # Every kind occurs with both answers, so no agreement above is vacuous.
    assert set(seen) == set(MAPPING)
    assert min(seen.values()) >= 2


def test_the_foundation_specimens_get_their_recorded_answers():
    """The specimens' answers as their author enumerated them (Quantum-L9/.github dcebf7a,
    docs/candidates/mi-activation-lawir/LANE-B.md, "Evidence beyond the schema")."""
    expected = {
        "l9_revision_001": {
            "q_consistency": ("sat", PASS, None),
            "q_initial": ("unsat", UNKNOWN, "within_declared_bounds"),
            "q_preserve": ("unsat", UNKNOWN, "within_declared_bounds"),
            "q_reach": ("unsat", UNKNOWN, "bounded_k"),
        },
        "state_fence_001": {
            "q_consistency_intended": ("sat", PASS, None),
            "q_consistency_weakened": ("sat", PASS, None),
            "q_initial": ("unsat", UNKNOWN, "within_declared_bounds"),
            "q_preserve_intended": ("unsat", UNKNOWN, "within_declared_bounds"),
            "q_preserve_weakened": ("sat", FAIL, None),
            "q_reach_intended": ("unsat", UNKNOWN, "bounded_k"),
            "q_reach_weakened": ("sat", FAIL, None),
            "q_refine_weakened_in_intended": ("sat", FAIL, None),
        },
    }
    for name, answers in expected.items():
        record = _judge(authority.foundation(f"positive/{name}.law_ir.yaml"))
        assert {
            q["applicable_constraint_refs"][0]: (
                q["evidence"]["raw_answer"],
                q["result"],
                q["evidence"].get("qualifier"),
            )
            for q in record["queries"]
        } == answers
        assert record["result"] == (UNKNOWN if name == "l9_revision_001" else FAIL)
        if name == "state_fence_001":
            reach = next(
                q
                for q in record["queries"]
                if q["applicable_constraint_refs"] == ["q_reach_weakened"]
            )
            assert reach["evidence"]["k"] == 4
            assert reach["evidence"]["model"]["length"] >= 2
            assert reach["evidence"]["model"]["violated"] == [
                "stale_claim_never_authorizes_mutation"
            ]


def test_one_digest_gives_one_answer_and_one_model():
    document = door_law()
    shuffled = copy.deepcopy(document)
    for key in ("variables", "invariants", "transitions", "queries"):
        shuffled[key].reverse()
    assert with_digest(shuffled)["law_ir_digest"] == document["law_ir_digest"]
    assert _judge(shuffled) == _judge(document)


# --- the comparison notices a broken encoding rule ------------------------------------------------


class _NoFrame(LawEncoder):
    def framed(self, name, step):
        return self.constant(True)


class _NoBranchOrder(LawEncoder):
    def applies(self, guards):
        return [*guards, self.z3.Not(self.disjunction(guards))]


class _NoIntegerBounds(LawEncoder):
    def in_domain(self, variable, term):
        if variable["sort"] == "int":
            return self.constant(True)
        return super().in_domain(variable, term)


class _SwappedPreAndPost(LawEncoder):
    def variable(self, node, scope):
        other = {"pre": "post", "post": "pre"}
        at = {"at": other[node["at"]]} if "at" in node else {}
        return super().variable({**node, **at}, scope)


class _NoObservations(LawEncoder):
    def effect(self, branch, step):
        return super().effect({**branch, "observations": []}, step)


class _StateTargetNotAssumedAtPre(LawEncoder):
    def assumed_targets(self, query):
        return []


class _PostReadsPre(LawEncoder):
    def targets_hold(self, targets, step):
        return super().targets_hold(
            targets, Scope(step.pre, step.inputs, step.pre, step.observations)
        )


class _OnlyFullLengthTraces(LawEncoder):
    def violating_end(self, targets, states, steps, length):
        if length < len(steps):
            return self.constant(False)
        return super().violating_end(targets, states, steps, length)


@pytest.mark.parametrize(
    "broken",
    [
        _NoFrame,
        _NoBranchOrder,
        _NoIntegerBounds,
        _SwappedPreAndPost,
        _NoObservations,
        _StateTargetNotAssumedAtPre,
        _PostReadsPre,
        _OnlyFullLengthTraces,
    ],
)
def test_a_broken_encoding_rule_is_caught(broken, monkeypatch):
    monkeypatch.setattr(local_sat, "LawEncoder", broken)
    # A wrong answer, not only an unconfirmed model, must show up; stop at the first.
    assert any(
        what == "answer"
        for document, oracle in _corpus()
        for what, _ in _disagreements(document, oracle)
    )

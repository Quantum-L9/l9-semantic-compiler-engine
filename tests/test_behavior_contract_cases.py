"""Verdict parity of the behavior-contract check with the candidate's own (docs/adr/0019).

Each falsifying case of the Foundation candidate breaks exactly one named rule of
``l9.schema/behavior-contract@1``, and the candidate's reference check judges it so. This compiler's
check was written from the schema, not from that reference, and must refuse the same texts for the same
rule. The cases, their bases and the materializer are carried byte for byte
(``tests/fixtures/synthetic_behavior_node/candidate/PROVENANCE.yaml``).
"""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest
import yaml
from synthetic_behavior_node import CANDIDATE, FIXTURE

from l9_semantic_compiler.engine.errors import InvalidSpec
from l9_semantic_compiler.passes import behavior_contract as bc

SCHEMA = yaml.safe_load((CANDIDATE / "behavior_contract.schema.yaml").read_text())
FALSIFYING = FIXTURE / "candidate/falsifying"
BASES = sorted(p.name for p in FALSIFYING.glob("base.*.yaml"))


def _materialized(directory: Path) -> list[tuple[dict, bytes]]:
    """The carried materializer, applied to the carried cases: each as the bytes of its file."""
    source = FIXTURE / "candidate/behavior_contract_cases.py"
    spec = importlib.util.spec_from_file_location("behavior_contract_cases", source)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return [
        (case, module.encoded(case, text))
        for case, text in module.materialized(directory)
    ]


CASES = _materialized(FALSIFYING)
ACCEPTED = _materialized(FIXTURE / "candidate/accepted")


def _judged(raw: bytes, *, generable: bool) -> set[str]:
    """The rules one document text breaks; *generable* also asks what its content may support."""
    try:
        found = bc.load_behavior_document(raw, source="case")
    except InvalidSpec as exc:
        return {exc.diagnostics["rule"]}
    rules = {v.rule for v in bc.behavior_contract_violations(found, SCHEMA)}
    if not rules and generable and not bc.content_supports_generable(found):
        return {bc.R_SUPPORTS}
    return rules


@pytest.mark.parametrize(
    ("case", "raw"), [pytest.param(c, t, id=c["id"]) for c, t in CASES]
)
def test_each_falsifying_case_is_refused_for_exactly_its_rule(case, raw):
    rule = bc.SHAPE if case["rule"] == "structural" else case["rule"]
    assert _judged(raw, generable=bool(case.get("generable"))) == {rule}


@pytest.mark.parametrize("name", BASES)
def test_each_base_of_the_falsifying_cases_is_accepted(name):
    assert _judged((FALSIFYING / name).read_bytes(), generable=True) == set()


@pytest.mark.parametrize("raw", [pytest.param(t, id=c["id"]) for c, t in ACCEPTED])
def test_a_document_at_the_edge_of_the_text_is_accepted(raw):
    """Aliased mapping keys are not counted, and white space alone is a value."""
    assert _judged(raw, generable=True) == set()


def test_the_falsifying_cases_reach_every_rule():
    reached = {case["rule"] for case, _ in CASES}
    assert len(CASES) > 100
    assert bc.IMPLEMENTED_RULES <= reached | {bc.R_AUTHORITY}


def test_the_one_rule_a_falsifying_case_breaks_is_never_called_a_consequence():
    """Each case is one change, so something has to be corrected, and a consequence names a stated cause."""
    judged = 0
    for case, raw in CASES:
        try:
            document = bc.load_behavior_document(raw, source="case")
        except InvalidSpec:
            continue
        found = bc.behavior_contract_violations(document, SCHEMA)
        judged += bool(found)
        assert not found or any(v.follows is None for v in found), case["id"]
        assert all(v.cause in found for v in found), case["id"]
        assert set(bc.source_lines(raw, [v.path for v in found])) == {
            v.path for v in found
        }
    assert judged > 100

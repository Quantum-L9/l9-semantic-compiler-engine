"""Audit #131 (W2-1): the B08 budget clause must not invert the root text it cites.

WorkflowSpec failure_semantics.rule (L312) reads: "Material unresolved semantic or authority coordinate
prevents a resolved result, not safe partial reporting." An unresolved coordinate therefore prevents a
resolved result; it does not prevent safe partial reporting. inputs.optional.budgets (L91) lets a budget
"bound output or cause explicit refusal", and COG-W13 expects an "explicit blocked/partial result".
The W2-1 behavior contract keeps the root's meaning only if no clause or spec row presents L312 as
rejecting partial reporting.
"""

from __future__ import annotations

import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
WS = ROOT / "docs/evidence/cog-rebirth-01/pack-v0.4/semantic-source/workflow-spec.yaml"
CONTRACT = (
    ROOT
    / "docs/evidence/cog-rebirth-01/behavior-contract/mission-demand-behavior.candidate.yaml"
)
SPEC = ROOT / "docs/campaigns/scu-2026-12/W2-1-behavior-contract.spec.md"
INVERSION = re.compile(r"(reject|forbid|disallow)\w*[^.\n]{0,40}partial", re.IGNORECASE)


def _ws_line(number: int) -> str:
    return WS.read_text("utf-8").splitlines()[number - 1]


def test_the_cited_root_lines_permit_partial_output() -> None:
    assert _ws_line(312).strip() == (
        "rule: Material unresolved semantic or authority coordinate prevents a resolved result,"
        " not safe partial reporting."
    )
    assert "bound output or cause explicit refusal" in _ws_line(91)


def test_b08_does_not_present_l312_as_rejecting_partial_reporting() -> None:
    clauses = {
        c["id"]: c for c in yaml.safe_load(CONTRACT.read_text("utf-8"))["clauses"]
    }
    b08 = clauses["B08"]
    text = " ".join(
        str(b08.get(k, "")) for k in ("why_needed", "meaning", "chosen_unit_basis")
    )
    assert not INVERSION.search(text), INVERSION.search(text).group(0)


def test_the_spec_does_not_present_l312_as_rejecting_partial_reporting() -> None:
    hits = [
        line
        for line in SPEC.read_text("utf-8").splitlines()
        if "L312" in line and INVERSION.search(line)
    ]
    assert hits == []

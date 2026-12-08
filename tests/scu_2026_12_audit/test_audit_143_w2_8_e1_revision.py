"""Audit #143 (W2-8): the E1 blocker row binds the #316 predicate to the revision where it holds.

The measurement binds its candidate authority to `Quantum-L9/.github` `refs/pull/316/head` =
`26b0ba5cae3176c6dfb90df15ad9bf1f9596ba33` (the Coordinates table). At that head the
`l9.binding/python-dependency-package@1` selection block declares no `gate_actions` predicate.
`gate_exposure` is a carried unresolved realization (`selection_path: none`), never a selection
predicate. The clause "gate_actions refuses any non-empty interfaces.actions" held only at the
earlier head `77b7b3527787db71c09a9a73d8adc2c28d8e720b`, the revision the W2-0 census cites. A
blocker attributed to #316 must name the revision where it holds; otherwise the report misstates
the candidate it measures against.
"""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
REPORT = ROOT / "docs/campaigns/scu-2026-12/W2-8-measurement.md"
BOUND_CANDIDATE = "26b0ba5cae3176c6dfb90df15ad9bf1f9596ba33"
EARLIER_HEAD = "77b7b35"


def test_the_report_binds_the_candidate_at_26b0ba5c() -> None:
    assert BOUND_CANDIDATE in REPORT.read_text("utf-8")


def test_a_gate_actions_claim_names_the_revision_where_it_holds() -> None:
    offending = [
        line
        for line in REPORT.read_text("utf-8").splitlines()
        if "gate_actions" in line and EARLIER_HEAD not in line
    ]
    assert offending == []

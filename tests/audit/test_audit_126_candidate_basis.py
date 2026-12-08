"""Audit of Quantum-L9/l9-semantic-compiler-engine#126 (SCU P3) at head 25ccce3.

Finding F126-1: the candidate record grounds non-admission on a false fact.

``tests/fixtures/scu_2026_12/p3/F1-provisional.yaml`` records ``release_record.status:
candidate_record_unmerged`` and the comment "#315 is not merged into Quantum-L9/.github main
(62055483)". The spec (``docs/campaigns/scu-2026-12/P3-successor-consumption.spec.md``,
"Admission status") repeats it: "#315 is **not merged** into ``Quantum-L9/.github`` main, which is
at ``62055483``".

At audit time #315 *is* merged: ``Quantum-L9/.github`` merge commit
``86f4581a0267add7c7b3227ab45f30c0bc649f97`` ("Merge pull request #315") is in ``main`` at ``aa10386465ed4945be11b1ce4c37678c8219fd39``,
and ``main``'s ``semantics/generic_compiler_manifest.yaml`` is the pinned ``d07ba550…``. The
coordinates stay candidate for a different reason: the v3.49.0 release record itself says
"Status: **ADDITIVE SUCCESSOR CANDIDATE** (not admitted)"
(``docs/semantic-foundation/v3.49.0/README.md:2``), and SF-PR-AUDIT-2026-12-06 blocks promotion.

A record that rests non-admission on "unmerged" invites the flip once the PR merges, which would be
self-admission (L9-PROMOTION-001), and its provenance statement is false (L9-PROV-001).

Criterion: neither the record nor the spec states that the #315 coordinates are unmerged; the
candidate basis they state is the release record's own not-admitted status.
"""

from __future__ import annotations

from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
RECORD = ROOT / "tests/fixtures/scu_2026_12/p3/F1-provisional.yaml"
SPEC = ROOT / "docs/campaigns/scu-2026-12/P3-successor-consumption.spec.md"


def test_audit_126_the_record_does_not_call_the_merged_candidate_unmerged() -> None:
    record = yaml.safe_load(RECORD.read_text("utf-8"))
    assert "unmerged" not in str(record["release_record"]["status"])
    assert "not merged" not in RECORD.read_text("utf-8")


def test_audit_126_the_spec_does_not_call_the_merged_candidate_unmerged() -> None:
    assert "not merged" not in SPEC.read_text("utf-8")


def test_audit_126_the_record_states_the_not_admitted_basis() -> None:
    text = RECORD.read_text("utf-8")
    assert "not admitted" in text or "not_admitted" in text
    assert "SF-PR-AUDIT-2026-12-06" in text

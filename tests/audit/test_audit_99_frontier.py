"""Audit of Quantum-L9/l9-semantic-compiler-engine#99 (W4-EVO) at head a4f2698.

``EVO/FRONTIER.md`` section 4 is the campaign's escaped-defect record. Its numbers in sections 1-3
trace to merged SHAs and receipts, but the record itself misses or misstates three facts that the
primary record holds:

F99-1  #90's audit finding is recorded as UNKNOWN. The posted verdict is PR comment 7412177266 on
       #90 (AUDIT FAIL at ff8ede3: Finding 1, the two section-4 source-hash rows; Finding 2, nit,
       the installed RECORD digest), fixed on #90 by 157dc7a and bebf946 and merged as 11fb69d.
       The record must cite that comment instead of leaving the defect UNKNOWN.
F99-2  F93-1 is recorded as UNKNOWN. It was an audit finding against #93 that the auditor
       retracted: its premise (that the auditor's own verdict was the only audit of #90 at
       ff8ede3) was false, since comment 7412177266 already existed. The record must carry it as
       a retracted audit finding, class auditor defect / false premise.
F99-3  #92 is recorded as open at b9dca16. It merged as 0a69585cba (head a960694), so the
       evidence-base row, the F92-1 row and next increment 2 are stale.
"""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DOC = ROOT / "docs/evidence/realization-fidelity-w4/EVO/FRONTIER.md"


def _text() -> str:
    return DOC.read_text("utf-8")


def _row(defect_id: str) -> str:
    rows = [
        line for line in _text().splitlines() if line.startswith(f"| {defect_id} |")
    ]
    assert len(rows) == 1, f"FRONTIER has no single escaped-defect row for {defect_id}"
    return rows[0]


def test_f99_1_the_90_audit_finding_cites_its_posted_record() -> None:
    row = _row("F90-1")
    assert "7412177266" in row, (
        "the #90 audit finding does not cite PR comment 7412177266"
    )
    assert "UNKNOWN" not in row, "the #90 audit finding is still recorded as UNKNOWN"


def test_f99_2_f93_1_is_recorded_as_a_retracted_false_premise() -> None:
    row = _row("F93-1").lower()
    assert "retracted" in row, "F93-1 is not recorded as a retracted audit finding"
    assert "false premise" in row, "F93-1's class is not recorded as a false premise"


def test_f99_3_92_is_recorded_as_merged() -> None:
    text = _text()
    assert "0a69585cba" in text, "#92's merge commit 0a69585cba is not cited"
    assert "**open** (head `b9dca16c22`)" not in text, "#92 is still recorded as open"

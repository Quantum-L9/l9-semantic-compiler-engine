"""Audit of Quantum-L9/l9-semantic-compiler-engine#103 (W4-COG) at head 7c39d95.

Finding F103-1 (refusal classification must be stated once, consistently).
The PR classifies the same refusal two ways. ``W2-NATIVE-COMPILE.md`` (unchanged since f9b2957)
gives U03 (PT, RS, WS) the class "binding gap: owner scope" and states "No refusal is classified
as a global meaning gap". ``UNKNOWNS.md`` (added at 7c39d95) files the same three U03 parts under
"Global meaning gap: schema owner not admitted" (items 1, 4, 6). Both cannot hold. Either W2 is
corrected to the UNKNOWNS class, or it records that UNKNOWNS.md supersedes its classification,
or UNKNOWNS.md is brought back to W2's class.
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EVIDENCE = ROOT / "docs/evidence/cog-rebirth-01"


def _w2_u03_class() -> str:
    text = (EVIDENCE / "W2-NATIVE-COMPILE.md").read_text("utf-8")
    match = re.search(r"^\| U03 \(PT, RS, WS\) \| ([^|]+) \|", text, re.MULTILINE)
    assert match, "W2-NATIVE-COMPILE.md no longer classifies U03"
    return match.group(1).strip().lower()


def _unknowns_u03_class() -> str:
    text = (EVIDENCE / "UNKNOWNS.md").read_text("utf-8")
    match = re.search(r"^### ([^:\n]+):[^\n]*\(items 1, 4, 6\)", text, re.MULTILINE)
    assert match, "UNKNOWNS.md no longer groups the U03 items (1, 4, 6)"
    return match.group(1).strip().lower()


def test_f103_1_u03_has_one_class_across_w2_and_unknowns() -> None:
    w2_text = (EVIDENCE / "W2-NATIVE-COMPILE.md").read_text("utf-8")
    if "superseded by UNKNOWNS.md" in w2_text:
        return
    w2, unknowns = _w2_u03_class(), _unknowns_u03_class()
    assert w2.startswith(unknowns), (
        f"U03 is classified '{w2}' in W2-NATIVE-COMPILE.md but '{unknowns}' in UNKNOWNS.md"
    )
    if unknowns == "global meaning gap":
        assert "No refusal is classified as a global meaning gap" not in w2_text

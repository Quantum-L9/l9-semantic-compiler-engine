"""Audit of Quantum-L9/l9-semantic-compiler-engine#112 (SCU A0) at head 62be96e.

Lane spec ``docs/campaigns/scu-2026-12/A0-pattern-realization-census.spec.md``, acceptance
criterion 2 ("Seven stages"): "Every ``PRESENT`` or ``PARTIAL`` cell carries a ``file:line`` or
record-id citation."

Finding F112-1. Four Applicability cells in the census table are ``PARTIAL`` and cite nothing:
``semantic-core-gate-adapter@1``, ``runnable-node@1``, ``authority-candidate-admission@1`` and
``immutable-revisioned-state@1``. Each says only "kind and archetype closure" or "archetype
closure", with no ``file:line``, no record id and no citation key. Rows 1 and 3 show the expected
form: they cite ``SEL``, ``AP:57`` and ``product_kinds.yaml:255-267``.

The criterion reads only the census table and the deliverable's own citation-key table. A cell
counts as cited when it names a declared citation key (``K1``, ``SEL``, ``CR1`` ...), an
``AP:<line>``, a ``path:line`` or an ``l9.<kind>/<name>@<n>`` record id.
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CENSUS = ROOT / "docs/campaigns/scu-2026-12/A0-pattern-realization-census.md"
STAGES = (
    "Selection",
    "Applicability",
    "Composition",
    "Derivation",
    "Realization",
    "Verification",
    "Consumption",
)
VERDICTS = ("PRESENT", "PARTIAL", "MISSING")


def _section(text: str, heading: str) -> str:
    match = re.search(rf"^## {re.escape(heading)}\s*$", text, re.M)
    assert match is not None, heading
    rest = text[match.end() :]
    end = re.search(r"^## ", rest, re.M)
    return rest if end is None else rest[: end.start()]


def _rows(section: str) -> list[list[str]]:
    rows = []
    for line in section.splitlines():
        if line.startswith("|") and not re.match(r"^\|\s*(-|#|Key)", line):
            rows.append([cell.strip() for cell in line.strip().strip("|").split("|")])
    return rows


def _citation_pattern(text: str) -> re.Pattern[str]:
    keys = set()
    for row in _rows(_section(text, "Citation keys")):
        for token in re.split(r"[,\s]+", row[0]):
            span = re.fullmatch(r"([A-Z]+)(\d+)[–-]\1?(\d+)", token)
            if span is not None:  # a declared range such as CR1–CR4
                first, last = int(span.group(2)), int(span.group(3))
                keys.update(f"{span.group(1)}{n}" for n in range(first, last + 1))
            elif re.fullmatch(r"[A-Z]+\d*", token):
                keys.add(token)
    assert keys, "no citation keys declared"
    alternatives = [rf"\b{re.escape(k)}\b" for k in sorted(keys, key=len, reverse=True)]
    alternatives += [
        r"AP:\d+",
        r"[\w./-]+\.(?:py|ya?ml|md):\d+",
        r"\bl9\.[a-z-]+/[\w.-]+@\d+",
    ]
    return re.compile("|".join(alternatives))


def test_audit_112_every_present_or_partial_cell_is_cited() -> None:
    text = CENSUS.read_text("utf-8")
    cited = _citation_pattern(text)
    uncited = []
    for row in _rows(_section(text, "Census")):
        assert len(row) == 3 + len(STAGES), row
        pattern, stages = row[1], row[3:]
        for stage, cell in zip(STAGES, stages, strict=True):
            verdict = cell.split()[0] if cell else ""
            assert verdict in VERDICTS, (pattern, stage, cell)
            if verdict != "MISSING" and not cited.search(cell):
                uncited.append(f"{pattern} {stage}: {cell}")
    assert uncited == [], uncited

"""Audit of Quantum-L9/l9-semantic-compiler-engine#92 (W4-WIT2) at head eb04081.

Independent re-read, at the revisions SELECTION.md section 1 records: none of the seven candidates
declares any birth-closure input, fixture-case catalog or conformance driver, so "no eligible
candidate" (rule 3) stands. The State proxy was checked against Quantum-L9/l9-state at 354a177e;
it matches on every scored dimension.

Finding F92-1 (scoring rule applied inconsistently; it changes the rule-4 outcome).
Rule 2 awards one point per dimension that differs from State. State's runtime shape is one
independent node process (l9-state ``product-topology.yaml`` ``runtime.process_model:
independent_node_process``). Both closest candidates are that same shape plus an auxiliary:

- Enrichment.Inference.Engine @3c58141: one node process; the Alembic migration is a separate
  release step, not part of the running node (``Dockerfile.prod:68-70``, "No migrate-on-start in
  production").
- Cognitive.Engine.Graphs @f33e91e: one node process; the APScheduler GDS scheduler is started
  inside that process at boot (``engine/boot.py:256`` ``scheduler.start()``).

SELECTION.md counts EIE's runtime shape as same-as-State and CEG's as different, with no stated
criterion separating them. Scored alike, EIE's R exceeds CEG's by one either way (5 vs 4 when
both count as same, 6 vs 5 when both count as different), so rule 4 names Enrichment.Inference.
Engine alone, not the EIE/CEG tie of section 5. The test re-reads the committed scoring and
fails while the two are treated differently.
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DOC = ROOT / "docs/evidence/realization-fidelity-w4/WIT2/SELECTION.md"


def _same_as_state() -> dict[str, str]:
    text = DOC.read_text("utf-8")
    match = re.search(r"Same-as-State cells:(?P<body>.*?)\n\n", text, re.DOTALL)
    assert match, "SELECTION.md no longer lists its same-as-State cells"
    body = " ".join(match["body"].split())
    return {
        name: cells
        for name, cells in re.findall(
            r"(Gate_SDK|Gate|EIE|CEG|observability-core) ([^;.]+)", body
        )
    }


def test_f92_1_eie_and_ceg_runtime_shape_are_scored_alike() -> None:
    cells = _same_as_state()
    eie = "runtime shape" in cells.get("EIE", "")
    ceg = "runtime shape" in cells.get("CEG", "")
    assert eie == ceg, (
        "EIE (node + release-step migration) and CEG (node + in-process scheduler) are both one "
        "independent node process; scoring only one as same-as-State manufactures the rule-4 tie "
        f"(EIE runtime same={eie}, CEG runtime same={ceg})"
    )

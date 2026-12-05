"""Audit of Quantum-L9/l9-semantic-compiler-engine#114 (SCU P1) at head b056794.

Lane spec ``docs/campaigns/scu-2026-12/P1-membership-dependency-census.spec.md``: criteria A1
(every consumed projection profile) and A6 (exactly which constraints become derivable under P2,
``I_effective = I_explicit ∪ I_required_by_selected_contracts``).

Finding F114-1. In ``Quantum-L9/.github`` at the census pin
``7ed3ac561c24443b4d687511beab8be940ef527f``, two projection profiles select a contract whose
``source_invariants`` cite an invariant the profile does not select:

* ``l9.projection/strategic-planner-value@1`` lacks ``L9-DERIVED-001``, cited by
  ``l9.contract/projection@1``. The census reports this one.
* ``l9.projection/contracts-conformance@1`` selects the whole catalog (``$.contracts``), which
  includes ``l9.contract/independent-audit@1``. That contract's ``source_invariants`` cite
  ``L9-AUDIT-001``, and none of the profile's 33 exact-id invariant selectors names it. The census
  leaves this profile out of the §7.1 closure table and calls ``strategic-planner-value@1`` "the
  only profile that changes membership under P2". This is the gap lane P0 (#115) witnesses and P2
  must close.

The census's ``C`` counts only exact-id contract selectors, so a whole-catalog contract selection
never enters the arithmetic. P2's ``I_required_by_selected_contracts`` has no such restriction.

The expected set below was computed independently at the pin, from ``semantics/
projection_profiles.yaml``, ``contracts.yaml`` and ``invariants.yaml``. It covers every profile
with a ``contracts`` and an ``invariants`` source class: exact-id, whole-collection and
``scope`` filter selectors were all evaluated, and ``I_req \\ I_explicit`` was taken.
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CENSUS = ROOT / "docs/campaigns/scu-2026-12/P1-membership-dependency-census.md"

#: Profiles whose membership P2 changes at .github 7ed3ac5, with the invariants P2 adds.
EXPECTED_P2_ADDITIONS = {
    "strategic-planner-value@1": {"L9-DERIVED-001"},
    "contracts-conformance@1": {"L9-AUDIT-001"},
}


def _closure_rows(text: str) -> dict[str, str]:
    """Map each profile named in the §7.1 table (``x@1, @2`` expanded) to its "P2 adds" cell."""
    section = text.split("### 7.1 Closure arithmetic", 1)[1].split("### 7.2", 1)[0]
    rows: dict[str, str] = {}
    for line in section.splitlines():
        if not line.startswith("|") or re.match(r"^\|\s*(-|Profile)", line):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        stem = ""
        for name in re.split(r",\s*", cells[0].replace("*", "")):
            if name.startswith("@"):
                name = stem + name
            stem = name.split("@")[0]
            rows[name] = cells[4]
    return rows


def test_audit_114_closure_table_names_every_profile_p2_changes() -> None:
    rows = _closure_rows(CENSUS.read_text("utf-8"))
    missing = [
        (profile, sorted(added), rows.get(profile))
        for profile, added in sorted(EXPECTED_P2_ADDITIONS.items())
        if profile not in rows or not all(i in rows[profile] for i in added)
    ]
    assert missing == [], missing

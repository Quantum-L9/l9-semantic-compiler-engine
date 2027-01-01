"""The list of open requests to the Foundation leaves out none this repository has written down (audit F290-1).

``FOUNDATION-REQUESTS.md`` is to hold every open request, or to say why one is dropped. A record that names
``Quantum-L9/.github`` as the owner of something open is therefore named there, also when all of it is dropped.
"""

from __future__ import annotations

from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
CAMPAIGNS = ROOT / "docs/campaigns"
LISTED = CAMPAIGNS / "SCE-FULL-PRODUCT-REALIZATION-01/FOUNDATION-REQUESTS.md"
BEHAVIORAL = CAMPAIGNS / "SCE-BEHAVIORAL-REALIZATION-01"


def _open_rows(record: Path) -> list[str]:
    """What the tables of *record* leave to the Foundation: the first cell of each row whose last names it."""
    rows = [
        [cell.strip() for cell in line.strip().strip("|").split("|")]
        for line in record.read_text().splitlines()
        if line.startswith("|")
    ]
    return [row[0] for row in rows if "Quantum-L9/.github" in row[-1]]


@pytest.mark.parametrize("name", ["C2.md", "C3.md", "CLOSURE.md"])
def test_a_record_that_leaves_something_to_the_foundation_is_accounted_for(name):
    record = BEHAVIORAL / name
    assert _open_rows(record)
    assert f"{BEHAVIORAL.name}/{name}" in LISTED.read_text(), _open_rows(record)


@pytest.mark.parametrize(
    "asked",
    ["repository role", "birth binding", "law kind", "surface-to-callable link"],
)
def test_each_point_adr_0014_leaves_to_the_foundation_is_accounted_for(asked):
    adr = " ".join(
        (ROOT / "docs/adr/0014-dependency-conformance-closure.md").read_text().split()
    )
    assert asked in adr.replace("*", "")
    assert asked in " ".join(LISTED.read_text().split())


@pytest.mark.parametrize(
    ("record", "row"),
    [
        (
            "CONSTELLATION-ADVANCE/evidence/SCE-A2-workflow-continuation.md",
            "`recovery`",
        ),
        ("scu-2026-12/W2-2-realization-census.md", "**RG-06**"),
        ("scu-2026-12/W2-2-realization-census.md", "**RG-09**"),
    ],
)
def test_a_row_that_names_its_owner_before_its_last_cell_is_accounted_for(record, row):
    """Audit F290-2. Each has the Foundation as owner in a middle column, where the search did not look."""
    (found,) = [
        line
        for line in (CAMPAIGNS / record).read_text().splitlines()
        if line.startswith("|") and row in line and "`.github`" in line
    ]
    name = "-".join(Path(record).name.split("-")[:2])
    listed = LISTED.read_text()
    assert name in listed and row.strip("`*") in listed, found


@pytest.mark.parametrize(
    ("request_id", "rule"),
    [
        # A receipt of a server with another version or deployment profile than the deployed one is ignored.
        ("R38", "D2-EVAL-09"),
        # The binding says which two paths the authentication contract has to name.
        ("R39", "open_paths"),
        # Stage 15 of the compilation says final_conformance_required: true.
        ("R40", "compilation_profiles.yaml"),
    ],
)
def test_a_request_names_the_admitted_rule_nearest_to_its_question(request_id, rule):
    """Audit F299-1. Without it the Foundation is asked as if it had said nothing."""
    (entry,) = [
        part
        for part in LISTED.read_text().split("\n## ")
        if part.startswith(f"{request_id}. ")
    ]
    assert rule in entry


def test_the_profile_of_a_consumed_package_is_not_said_to_cover_every_dependency():
    """Audit F299-2. core@2 covers one of the five admitted archetypes of a dependency."""
    spec = LISTED.parent / "lanes/SERVICE-CONFORMANCE-SPEC.md"
    (row,) = [
        line
        for line in spec.read_text().splitlines()
        if "each consumed package born first" in line
    ]
    assert "semantic-subsystem@1" in row

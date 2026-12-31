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

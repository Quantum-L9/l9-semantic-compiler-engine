"""Audit of Quantum-L9/l9-semantic-compiler-engine#117 (SCU P2) at head 63157e9.

Finding F117-1: the /v2 schemas this lane renders drop NORMATIVE constraints of v1.

Campaign non-goal: "Never weaken a normative constraint" (L9-MONOTONIC-001). The P1 census
(``docs/campaigns/scu-2026-12/P1-membership-dependency-census.md`` §6) classifies the per-record
``scope: const global`` and ``owner: const Quantum-L9/.github`` constraints as NORMATIVE: "It is
not derivable from an exact-id selector and must be kept in any successor". The P2 spec's
"NORMATIVE carry-forward gap" section discloses that the rendered
``strategic_planner_value_{projection,composition}_v2.schema.yaml`` do not carry them. Test C12
(``test_rendered_v2_schemas_are_reproduced_byte_identically``) nevertheless pins those bytes as
the compiler's correct rendering, and ``test_candidate_strategic_planner_value_v2_projects_and_
composes`` registers them and validates against them. So the lane ships, as its expected output,
a successor schema that accepts a payload v1 refuses: a record whose ``scope`` is not ``global``,
or whose ``owner`` is not ``Quantum-L9/.github``.

Criterion: every ``const`` the admitted v1 schema places on an ownership or scope field
(``scope``, ``owner`` or ``*_owner``) is carried, with the same value, by the rendered /v2
schema of the same profile pair. v1 is read from the lane's own pinned fixture archive
(``Quantum-L9/.github@95015fcb``). Undeclared membership consts and enums are not checked:
P1 classes them as SELECTION-MEMBERSHIP, which P2 may derive.
"""

from __future__ import annotations

import tarfile
from pathlib import Path
from typing import Any, Iterator

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
P2 = ROOT / "tests/fixtures/scu_2026_12/p2"
ARCHIVE = P2 / "semantics.tar.gz"
RENDERED = P2 / "rendered"
PAIRS = ("projection", "composition")


def _is_normative_field(name: str) -> bool:
    return name in {"scope", "owner"} or name.endswith("_owner")


def _consts(node: Any) -> Iterator[tuple[str, Any]]:
    """Every (field name, const value) on a normative field, anywhere in a schema document."""
    if isinstance(node, dict):
        for key, value in node.items():
            if (
                isinstance(key, str)
                and _is_normative_field(key)
                and isinstance(value, dict)
                and "const" in value
            ):
                yield key, value["const"]
            yield from _consts(value)
    elif isinstance(node, list):
        for item in node:
            yield from _consts(item)


def _v1(kind: str) -> Any:
    name = f"semantics/strategic_planner_value_{kind}.schema.yaml"
    with tarfile.open(ARCHIVE, "r:gz") as archive:
        member = archive.extractfile(name)
        assert member is not None, name
        return yaml.safe_load(member.read().decode("utf-8"))


@pytest.mark.parametrize("kind", PAIRS)
def test_audit_117_rendered_v2_keeps_v1_normative_consts(kind: str) -> None:
    v1 = sorted(set(_consts(_v1(kind))), key=repr)
    assert v1, "the admitted v1 schema declares no normative const"
    v2_path = RENDERED / f"strategic_planner_value_{kind}_v2.schema.yaml"
    v2 = set(_consts(yaml.safe_load(v2_path.read_text("utf-8"))))
    dropped = [pair for pair in v1 if pair not in v2]
    assert dropped == [], dropped

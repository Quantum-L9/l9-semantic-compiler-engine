"""The synthetic slots node with conformance cases its generated behavior is judged by (docs/adr/0020).

``tests/synthetic_behavior_node.py`` writes the product; this adds the product-owned laws, cases, harness
surface and driver of ``tests/fixtures/synthetic_behavior_node/slots/conformance``. Nothing here is a test.
"""

from __future__ import annotations

import shutil
from collections.abc import Callable
from pathlib import Path
from typing import Any

import synthetic_behavior_node as sbn
import yaml

SOURCE = sbn.FIXTURE / "slots/conformance"
HARNESS = "src/example_slots_conformance"
INVARIANTS_REF = "example.slots/invariants"
CASES_REF = "example.slots/fixture-cases"
SURFACE_REF = "example.slots/harness-surface"


def write_product(
    root: Path,
    *,
    fixture: Callable[[dict[str, Any]], None] | None = None,
    contracts: dict[str, sbn.Edit] | None = None,
) -> dict[str, Path]:
    """The product with everything ``birth-closure`` needs; *fixture* edits the case document."""
    invariants = (SOURCE / "invariants.yaml").read_bytes()
    law = yaml.safe_load(invariants)
    document = yaml.safe_load((SOURCE / "fixture-cases.yaml").read_text())
    document["law_index"] = [
        {
            "law_ref": entry["id"],
            "law_kind": "product_invariant",
            "statement": entry["statement"],
            "verification_class": entry["verification_class"],
            "source": {
                "artifact": INVARIANTS_REF,
                "revision": law["revision"],
                "digest": sbn.sha256(invariants),
            },
        }
        for entry in law["invariants"]
    ]
    if fixture is not None:
        fixture(document)
    cases = yaml.safe_dump(document, sort_keys=False).encode()
    surface = (SOURCE / "harness-surface.yaml").read_bytes()

    def topology(t: dict[str, Any]) -> None:
        t["conformance"] = {
            "profile_refs": [],
            "required_classes": ["core", "capability", "runtime"],
            "final_conformance_required": True,
            "fixture_case_refs": [{"ref": CASES_REF, "digest": sbn.sha256(cases)}],
            "harness_surface_ref": {
                "ref": SURFACE_REF,
                "digest": sbn.sha256(surface),
            },
        }

    def repository(r: dict[str, Any]) -> None:
        r["repository_structure"].update(
            conformance_harness_roots=[f"{HARNESS}/"],
            conformance_driver="example_slots_conformance.driver:create_driver",
        )
        r["source_surfaces"]["authoritative"]["domain"] += [
            {"path": f"conformance/{name}", "semantic_role": role, "coordinate": ref}
            for name, role, ref in (
                ("invariants.yaml", "invariant_catalog", INVARIANTS_REF),
                ("fixture-cases.yaml", "conformance_fixture_cases", CASES_REF),
                ("harness-surface.yaml", "conformance_harness_surface", SURFACE_REF),
            )
        ]

    args = sbn.write_product(
        root, "slots", topology=topology, repository=repository, contracts=contracts
    )
    (root / "conformance").mkdir()
    (root / "conformance/invariants.yaml").write_bytes(invariants)
    (root / "conformance/fixture-cases.yaml").write_bytes(cases)
    (root / "conformance/harness-surface.yaml").write_bytes(surface)
    (root / HARNESS).mkdir()
    (root / HARNESS / "__init__.py").write_text("")
    shutil.copy(SOURCE / "driver.py", root / HARNESS / "driver.py")
    return args

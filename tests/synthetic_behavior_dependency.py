"""Builds a synthetic ``dependency`` whose public surfaces carry behavior contracts (docs/adr/0020).

It is the tally product of ``tests/synthetic_dependency_product.py`` with two more surfaces:
``coverage_judge`` has no port and its contract is the carried specimen; ``bump_counter`` calls an
outbound port and its contract is written by hand in ``tests/fixtures/synthetic_behavior_dependency``.
``tally`` names no contract and stays bound to product code, so the product is a mixed one.

``l9.schema/implementation-ir@3`` is not carried in this repository. The build reads it, with the rest of
the candidate, from a Foundation object store at exactly :data:`REVISION`; :func:`foundation` says where,
or why there is none. Nothing here names a real product, and nothing here is a test.
"""

from __future__ import annotations

import copy
import json
import os
import shutil
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any

import synthetic_dependency_product as sdp
import yaml
from synthetic_behavior_node import FIXTURE as NODE_FIXTURE
from synthetic_behavior_node import GATE, SPECIMENS, sha256

FIXTURE = sdp.ROOT / "tests/fixtures/synthetic_behavior_dependency"
BINDING = "l9.binding/python-dependency-package@2"
ADMITTED_BINDING = sdp.BINDING
OWNER = "example/coverage-owner"
ROOT_VARIABLE = "L9_CANDIDATE_AUTHORITY_ROOT"
# The revision the carried candidate files name: the same candidate, read from its own store.
REVISION = str(
    yaml.safe_load((NODE_FIXTURE / "candidate/PROVENANCE.yaml").read_text())["source"][
        "commit"
    ]
)
INBOUND = "example.port/behavior-surfaces"
STORE_PORT = "example.port/counter-store"
STORE_ADAPTER = "example.adapter/counter-store"
Edit = Callable[[dict[str, Any]], None]
PUBLIC = ("example.contract/coverage-judge@1", "example.contract/counter-bump@1")
IDENTITIES = (
    *PUBLIC,
    "example.contract/coverage-problem@1",
    "example.contract/counter-problem@1",
    f"{STORE_PORT}@1",
)

# surface id -> (contract source, contract_ref)
SURFACES = {
    "coverage_judge": (SPECIMENS / "coverage.judge.yaml", "coverage-judge"),
    "bump_counter": (FIXTURE / "contracts/counter.bump.yaml", "counter-bump"),
}


def foundation() -> tuple[Path | None, str]:
    """The Foundation object store that holds :data:`REVISION`, or None and the reason."""
    configured = os.environ.get(ROOT_VARIABLE)
    if not configured:
        return None, (
            f"{ROOT_VARIABLE} unset: l9.schema/implementation-ir@3 is not carried here and is read "
            f"only from a Quantum-L9/.github checkout holding {REVISION}"
        )
    held = subprocess.run(
        ["git", "-C", configured, "cat-file", "-e", f"{REVISION}^{{commit}}"],
        capture_output=True,
        check=False,
    )
    if held.returncode != 0:
        return None, f"{ROOT_VARIABLE} does not hold commit {REVISION}"
    return Path(configured), ""


def flags(root: Path, gate: str = GATE, revision: str = REVISION) -> tuple[str, ...]:
    return (
        "--pending-admission-gate",
        gate,
        "--candidate-authority-root",
        str(root),
        "--candidate-authority-revision",
        revision,
    )


def document(surface: str) -> dict[str, Any]:
    return copy.deepcopy(yaml.safe_load(SURFACES[surface][0].read_bytes()))


def contract_path(surface: str) -> str:
    return f"contracts/behavior/{surface}.yaml"


# The product's own laws for its generated surfaces, and the cases that cite them.
LAWS = (
    {
        "id": "JUDGE-MISSING-FIRST-001",
        "statement": "A judgment names what is missing before what is wrong.",
        "verification_class": "fixture_replay",
    },
    {
        "id": "BUMP-ONCE-001",
        "statement": "A repeated operation raises the counter once.",
        "verification_class": "fixture_replay",
    },
)
_REQUIREMENT = {"id": "r-1", "revision": "rev-1", "declaration": {"total": 1}}


def _case(
    case_id: str, law: str, steps: list[tuple[str, str, Any]], *checks: tuple
) -> dict[str, Any]:
    """An executable case: its calls in order, and ``(step, path, operand)`` equalities."""
    return {
        "id": case_id,
        "disposition": "executable",
        "source_law_refs": [law],
        "given": {"steps": []},
        "when": {
            "mode": "sequence",
            "steps": [
                {"id": i, "operation": operation, "request": request}
                for i, operation, request in steps
            ],
        },
        "expect": {
            "observations": [],
            "assertions": [
                {
                    "id": f"a{n}",
                    "law_ref": law,
                    "target": {"kind": "step", "ref": step, "path": path},
                    "predicate": "equals",
                    "operand": operand,
                }
                for n, (step, path, operand) in enumerate(checks)
            ],
        },
        "provenance": {"derived_from": "owner_authored_case"},
    }


def conformance_cases(document: dict[str, Any]) -> None:
    """Adds the cases of the generated surfaces to the tally product's fixture document."""
    document["local_call_surfaces"].update(
        coverage_judge=f"{sdp.PACKAGE}.calls:judge",
        bump_counter=f"{sdp.PACKAGE}.calls:bump",
    )
    judged = {"requirement": _REQUIREMENT, "subject": "unit-a"}
    wrong = {
        "subject": "unit-b",
        "revision": "rev-1",
        "verified": True,
        "verdict": "violated",
    }
    first = {"operation_id": "op-1", "counter": "c", "by": 2}
    document["fixture_cases"] += [
        _case(
            "coverage_judge.names_what_is_missing_first",
            LAWS[0]["id"],
            [
                ("none", "coverage_judge", judged),
                ("other", "coverage_judge", {**judged, "record": wrong}),
                ("invalid", "coverage_judge", {"subject": 1}),
            ],
            ("none", "outcome", "no_evidence"),
            ("none", "value.judgment.status", "unresolved"),
            ("none", "value.authorization", False),
            ("other", "outcome", "subject_mismatch"),
            ("invalid", "value.code", "INVALID_REQUEST"),
        ),
        _case(
            "bump_counter.raises_once",
            LAWS[1]["id"],
            [
                ("first", "bump_counter", first),
                ("again", "bump_counter", first),
                ("next", "bump_counter", {**first, "operation_id": "op-2"}),
            ],
            ("first", "value.value", 7),
            ("again", "outcome", "known_before"),
            ("again", "value.value", 7),
            ("next", "value.value", 9),
        ),
    ]


def write_product(
    base: Path,
    authority: Path,
    *,
    topology: Edit | None = None,
    repository: Edit | None = None,
    contracts: dict[str, Edit] | None = None,
    source: Callable[[Path], None] | None = None,
    bind_profile: bool = False,
    **more: Any,
) -> sdp.Product:
    """Write, lock and commit the product under *base*; the edits run before any digest is taken."""
    raw: dict[str, bytes] = {}
    for surface, (path, _) in SURFACES.items():
        raw[surface] = path.read_bytes()
        if contracts and surface in contracts:
            edited = document(surface)
            contracts[surface](edited)
            raw[surface] = yaml.safe_dump(edited, sort_keys=False).encode()
    refs = {s: str(yaml.safe_load(raw[s])["contract"]["ref"]) for s in SURFACES}

    def files(root: Path) -> None:
        shutil.copytree(FIXTURE / "src", root / "src", dirs_exist_ok=True)
        (root / "contracts/behavior").mkdir()
        for surface, content in raw.items():
            (root / contract_path(surface)).write_bytes(content)
        (root / "contracts/schemas").mkdir()
        for identity in IDENTITIES:
            schema = {
                "$schema": "https://json-schema.org/draft/2020-12/schema",
                "$id": identity,
                "type": "object",
            }
            stem = identity.split("/")[1].replace("@", "-")
            (root / f"contracts/schemas/{stem}.schema.json").write_text(
                json.dumps(schema, indent=1)
            )
        if source is not None:
            source(root)

    def declared(t: dict[str, Any]) -> None:
        capability = "l9.capability/semantic-compilation"
        t["identity"]["semantic_owner"] = OWNER
        t["contracts"]["public"] += IDENTITIES[:-1]
        t["contracts"]["behavior"] = [
            {"ref": refs[s], "digest": sha256(raw[s])} for s in SURFACES
        ]
        t["capabilities"]["provides"][0]["contract_refs"] += PUBLIC
        t["interfaces"]["public_programmatic_surfaces"] += [
            {
                "id": surface,
                "capability_ref": capability,
                "contract_ref": f"example.contract/{name}@1",
                "behavior_contract_ref": refs[surface],
            }
            for surface, (_, name) in SURFACES.items()
        ]
        t["ports"]["inbound"].append(
            {
                "port_ref": INBOUND,
                "capability_ref": capability,
                "contract_refs": list(PUBLIC),
            }
        )
        t["ports"]["outbound"] = [
            {
                "port_ref": STORE_PORT,
                "contract_refs": [f"{STORE_PORT}@1"],
                "implementation_ref": f"src/{sdp.PACKAGE}/core/counters.py::CounterStore",
            }
        ]
        t["adapters"]["outbound"] = [
            {
                "adapter_ref": STORE_ADAPTER,
                "realizes_port": STORE_PORT,
                "implementation_ref": f"src/{sdp.PACKAGE}/core/counters.py::MemoryCounterStore",
            }
        ]
        t["build"]["target_binding_refs"] = [BINDING]
        if topology is not None:
            topology(t)

    def located(r: dict[str, Any]) -> None:
        r["source_surfaces"]["authoritative"]["compiler_domain"] += [
            {
                "path": contract_path(surface),
                "semantic_role": "behavior_contract",
                "coordinate": refs[surface],
            }
            for surface in SURFACES
        ] + [{"path": "contracts/schemas/", "semantic_role": "contract_schemas"}]
        if repository is not None:
            repository(r)

    return sdp.write_product(
        base,
        authority,
        topology=declared,
        repository=located,
        source=files,
        bind_profile=bind_profile,
        **more,
    )

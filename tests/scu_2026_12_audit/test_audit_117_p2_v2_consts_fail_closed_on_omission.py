"""Audit of Quantum-L9/l9-semantic-compiler-engine#117 (SCU P2) at head 25488f1.

Finding F117-3: the /v2 record consts can be evaded by omitting the field.

After F117-2, both rendered ``strategic_planner_value_{projection,composition}_v2`` schemas carry
``scope: const global`` and ``owner: const Quantum-L9/.github`` on invariant and contract records.
The record descriptors declare no ``required``, though, so a record that omits ``owner`` (or
``scope``) is accepted. The const binds only when the field is present.

v1 holds the same records to ``required: [id, statement, scope, owner]`` (invariants) and
``required: [id, purpose, scope, owner, …]`` (contracts) and to the consts, so v1 refuses such a
record. A global invariant with no ``owner`` (``INV-VALIDATION-MONOTONICITY`` has none) would
pass /v2. P2's own fail-closed test refuses it only because that record's ``scope`` also
differs. The CTO decision on F117-2 is that /v2 keeps the record scope/owner consts **and fails
closed**. P1 census §6 lists record ``required`` field names among the STRUCTURAL constraints to
keep.

Criterion: in both /v2 files, an invariant or contract record that omits ``scope`` or ``owner``
is refused by the /v2 descriptor, as v1 refuses it. The validator is the compiler's own candidate
descriptor validation (``schema_candidate_v2.validate_descriptor_payload``).
"""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from l9_semantic_compiler.engine.errors import SemanticCompilerError
from l9_semantic_compiler.passes.schema_candidate_v2 import validate_descriptor_payload

ROOT = Path(__file__).resolve().parents[2]
RENDERED = ROOT / "tests/fixtures/scu_2026_12/p2/rendered"
COMPLETE = {
    "id": "L9-AUDIT-PROBE",
    "statement": "probe",
    "purpose": "probe",
    "scope": "global",
    "owner": "Quantum-L9/.github",
}


def _descriptor(kind: str, collection: str) -> dict:
    document = yaml.safe_load(
        (RENDERED / f"strategic_planner_value_{kind}_v2.schema.yaml").read_text("utf-8")
    )
    shapes = {s["source_class"]: s["descriptor"] for s in document["source_shapes"]}
    return shapes[collection]


@pytest.mark.parametrize("omitted", ["scope", "owner"])
@pytest.mark.parametrize("collection", ["invariants", "contracts"])
@pytest.mark.parametrize("kind", ["projection", "composition"])
def test_audit_117_v2_refuses_a_record_omitting_a_normative_field(
    kind: str, collection: str, omitted: str
) -> None:
    record = {k: v for k, v in COMPLETE.items() if k != omitted}
    with pytest.raises(SemanticCompilerError):
        validate_descriptor_payload(
            _descriptor(kind, collection), {collection: [record]}
        )

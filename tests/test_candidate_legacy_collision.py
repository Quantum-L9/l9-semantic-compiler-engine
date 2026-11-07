"""Legacy-marker collision negative controls for the candidate-only v2 dialect.

The recorded compatibility experiment (``docs/evidence/schema-synthesis-2026-11-07``,
``legacy-compatibility-report.md``) found a counterexample: a v2-like descriptor
that also carries the legacy v1 ``properties.schema.const`` marker is located by
the legacy schema resolver, and the legacy interpreter reports no violation for
a payload that lacks a field the v2-like shape requires.

These tests keep that counterexample as a required negative control. They do
not change the legacy interpreter. They pin three facts:

1. the legacy v1 path still locates and under-validates such a document (the
   hazard is characterized, not hidden);
2. the candidate v2 interpreter and ``schema-candidate-check`` never accept such
   a document as a verified v2 candidate, even with a self-consistent digest
   manifest;
3. synthesized candidates never carry the legacy marker, so the legacy resolver
   cannot locate them.

None of this is admission, consumer qualification, or compatibility proof.
"""

from __future__ import annotations

import json
import subprocess
import sys
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace

import pytest

from l9_semantic_compiler.engine.canonical import digest_bytes
from l9_semantic_compiler.engine.errors import (
    StructuralValidationFailed,
    UnknownSemanticOperator,
)
from l9_semantic_compiler.engine.registry import CanonicalAuthority
from l9_semantic_compiler.passes.schema_candidate_synthesis import (
    _synthesize_candidate_pair,
    candidate_bytes,
    verify_candidate_pair,
)
from l9_semantic_compiler.passes.schema_candidate_v2 import (
    validate_candidate_composition,
    validate_candidate_projection,
)
from l9_semantic_compiler.passes.validate import schema_violations
from test_schema_candidate_synthesis import _resolved

SOURCE_DIR = Path(__file__).resolve().parents[1] / "src"
LEGACY_SCHEMA_ID = "l9.projection.architecture-intelligence/v1"
PROBE = "__must_not_exist_for_probe__"


def _collision_document() -> dict:
    """Byte-for-byte shape of the recorded collision fixture (v1-const-collision)."""
    return {
        "schema": "l9.schema-definition/v2",
        "canonical": True,
        "admission": "not_granted",
        "artifact_id": "l9.schema/architecture-intelligence-projection@1",
        "authority": {
            "owner": "Quantum-L9/.github",
            "scope": "isolated_synthetic_compatibility_probe",
        },
        "schema_id": LEGACY_SCHEMA_ID,
        "dialect": {"ref": "l9.schema-definition/v2", "approval_status": "candidate"},
        "type": "object",
        "source_shapes": [
            {
                "source_class": "invariants",
                "source_ref": "l9.source/invariants@1",
                "descriptor": {
                    "type": "object",
                    "required": [PROBE],
                    "fields": {PROBE: {"type": "string"}},
                },
            }
        ],
        "properties": {"schema": {"const": LEGACY_SCHEMA_ID}},
    }


def _legacy_lookup(*documents: dict) -> object:
    """Call the unmodified legacy resolver over in-memory artifact schemas."""
    stub = SimpleNamespace(
        artifact_schemas={
            f"artifact-{index}": SimpleNamespace(document=document)
            for index, document in enumerate(documents)
        }
    )
    return CanonicalAuthority.schema_defining(stub, LEGACY_SCHEMA_ID)


def _redigest(pair: dict) -> dict:
    for name in ("projection_schema", "composition_schema", "provenance"):
        pair["output_digests"][name] = digest_bytes(candidate_bytes(pair[name]))
    return pair


# --- 1. The legacy hazard is characterized, never repaired by changing v1 ----


def test_legacy_resolver_still_locates_the_v2_like_marker_document() -> None:
    document = _collision_document()
    located = _legacy_lookup(document)
    assert located is not None
    assert located.document is document


def test_legacy_interpreter_does_not_enforce_v2_like_required_fields() -> None:
    # Characterization of the recorded counterexample: v1 ignores the v2-like
    # source_shapes vocabulary, so a payload lacking the probe passes v1.
    assert schema_violations({"schema": LEGACY_SCHEMA_ID}, _collision_document()) == []


# --- 2. The candidate interpreter never treats the collision as verified v2 --


def test_candidate_projection_validator_rejects_the_collision_document() -> None:
    with pytest.raises(UnknownSemanticOperator) as caught:
        validate_candidate_projection(
            _collision_document(),
            {"schema": LEGACY_SCHEMA_ID},
            source_class="invariants",
            source_ref="l9.source/invariants@1",
        )
    assert caught.value.diagnostics.get("reason") == "malformed_candidate_keys"


def test_a_well_formed_v2_candidate_enforces_what_the_legacy_path_skipped() -> None:
    pair = _synthesize_candidate_pair(_resolved())
    projection = deepcopy(pair["projection_schema"])
    projection["source_shapes"] = [
        {
            "source_class": "invariants",
            "source_ref": "l9.source/invariants@1",
            "descriptor": {
                "type": "object",
                "additional_properties": False,
                "required": [PROBE],
                "fields": {PROBE: {"type": "string"}},
            },
        }
    ]
    with pytest.raises(StructuralValidationFailed):
        validate_candidate_projection(
            projection,
            {},
            source_class="invariants",
            source_ref="l9.source/invariants@1",
        )


@pytest.mark.parametrize("member", ["projection_schema", "composition_schema"])
def test_marker_injected_into_a_real_pair_fails_check_even_when_redigested(
    member: str,
) -> None:
    pair = _synthesize_candidate_pair(_resolved())
    pair[member]["properties"] = {"schema": {"const": pair[member]["schema_id"]}}
    _redigest(pair)
    with pytest.raises(UnknownSemanticOperator) as caught:
        verify_candidate_pair(pair)
    assert caught.value.diagnostics.get("reason") == "malformed_candidate_keys"
    composition = pair["composition_schema"]
    if member == "composition_schema":
        with pytest.raises(UnknownSemanticOperator):
            validate_candidate_composition(composition, {})


def _environment() -> dict[str, str]:
    import os

    env = os.environ.copy()
    env["PYTHONPATH"] = os.pathsep.join(
        part for part in (str(SOURCE_DIR), env.get("PYTHONPATH", "")) if part
    )
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    return env


@pytest.mark.parametrize("variant", ["recorded-fixture", "redigested-real-pair"])
def test_real_candidate_check_cli_never_reports_the_collision_consistent(
    tmp_path: Path, variant: str
) -> None:
    if variant == "recorded-fixture":
        value: dict = _collision_document()
    else:
        value = _synthesize_candidate_pair(_resolved())
        value["projection_schema"]["properties"] = {
            "schema": {"const": value["projection_schema"]["schema_id"]}
        }
        _redigest(value)
    path = tmp_path / "candidate.json"
    path.write_bytes(candidate_bytes(value))
    completed = subprocess.run(
        [
            sys.executable,
            "-m",
            "l9_semantic_compiler",
            "schema-candidate-check",
            str(path),
        ],
        cwd=tmp_path,
        env=_environment(),
        capture_output=True,
        check=False,
        timeout=60,
    )
    assert completed.returncode == 3, (completed.stdout, completed.stderr)
    assert completed.stderr == b""
    report = json.loads(completed.stdout)
    assert report["status"] == "unknown"
    assert report["error"]["code"] == "UNKNOWN_SEMANTIC_OPERATOR"
    assert report["admission"] == "not_granted"
    assert report["canonical"] is False
    assert report["schemas_emitted"] == []
    assert "candidate_digests_consistent" not in completed.stdout.decode()


# --- 3. Synthesized candidates are never locatable by the legacy resolver ----


def test_synthesized_pair_never_carries_the_legacy_lookup_marker() -> None:
    pair = _synthesize_candidate_pair(_resolved())
    for member in ("projection_schema", "composition_schema"):
        document = pair[member]
        assert "properties" not in document
        stub = SimpleNamespace(
            artifact_schemas={"candidate": SimpleNamespace(document=document)}
        )
        assert CanonicalAuthority.schema_defining(stub, document["schema_id"]) is None

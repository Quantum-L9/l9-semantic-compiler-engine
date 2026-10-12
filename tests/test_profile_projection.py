import json

import pytest
import yaml

from l9_semantic_compiler.cli import main
from l9_semantic_compiler.engine.canonical import digest, digest_bytes
from l9_semantic_compiler.engine.errors import (
    InvalidProfile,
    InvalidSpec,
    UnresolvedReference,
)
from l9_semantic_compiler.engine.profile_projection import project_profile_source
from l9_semantic_compiler.engine.receipts import validate_receipt_document

PROFILE = "l9.projection/example-consumer@1"
VERSION = "0.0.test"

INVARIANTS = {
    "schema": "l9.invariants/v1",
    "artifact_id": "l9.invariants/global@1",
    "canonical": True,
    "invariants": [
        {"id": "INV-A", "statement": "alpha", "scope": "global"},
        {"id": "INV-B", "statement": "beta", "scope": "local"},
        {"id": "INV-C", "statement": "gamma", "scope": "global"},
    ],
}


def _authority(tmp_path, *, invariants=INVARIANTS, projection_allowed=True, selector='$.invariants[?(@.scope=="global")]'):
    sem = tmp_path / "semantics"
    sem.mkdir(parents=True, exist_ok=True)
    docs = {
        "canonical_sources.yaml": {
            "canonical": True,
            "authority": {"owner": "Example/authority"},
            "sources": [
                {"id": "l9.source/projection-profiles@1", "path": "semantics/projection_profiles.yaml", "canonical": True, "projection_allowed": True},
                {"id": "l9.source/invariants@1", "path": "semantics/invariants.yaml", "canonical": True, "projection_allowed": projection_allowed},
            ],
        },
        "projection_profiles.yaml": {
            "canonical": True,
            "source_classes": {"invariants": {"canonical_artifact": "invariants.yaml"}},
            "projection_profiles": [
                {"id": PROFILE, "class": "consumer", "sources": {"invariants": {"selectors": [selector]}}},
            ],
        },
        "invariants.yaml": invariants,
        "projection_artifact.schema.yaml": {
            "artifact_id": "l9.schema/projection-artifact@1",
            "canonical": True,
            "required": ["schema", "source_ref", "source_digest", "projection_profile_ref",
                         "projection_profile_digest", "payload", "projection_digest"],
            "properties": {"schema": {"const": "l9.projection-artifact/v1"}},
        },
        "compiler_receipt.schema.yaml": {
            "artifact_id": "l9.schema/compiler-receipt@1",
            "canonical": True,
            "required": ["schema", "receipt_identity", "receipt_type", "exact_subject_ref", "claim", "operation",
                         "inputs", "profile", "output", "governing_coordinates", "result",
                         "verification_basis", "producer_identity", "receipt_digest"],
            "properties": {"schema": {"const": "l9.compiler-receipt/v1"},
                           "receipt_type": {"const": "l9.receipt/compilation@1"}},
        },
    }
    for name, doc in docs.items():
        (sem / name).write_text(yaml.safe_dump(doc, sort_keys=False))
    return tmp_path


def test_projects_global_invariants_with_bound_artifact_and_receipt(tmp_path):
    root = _authority(tmp_path)
    out = project_profile_source(root, PROFILE, "invariants", compiler_version=VERSION, authority_revision="a" * 40)
    art, rec = out.artifact, out.receipt
    raw = (root / "semantics/invariants.yaml").read_bytes()
    assert art["schema"] == "l9.projection-artifact/v1"
    assert art["source_ref"] == "l9.source/invariants@1"
    assert art["source_digest"] == digest_bytes(raw)
    assert [e["id"] for e in art["payload"]] == ["INV-A", "INV-C"]
    assert art["projection_digest"] == digest(art["payload"])
    assert art["projection_profile_digest"] == rec["profile"]["digest"]
    assert rec["operation"] == "projection" and rec["result"] == "pass"
    assert {"ref": "l9.source/invariants@1", "digest": art["source_digest"]} in rec["inputs"]
    assert rec["output"]["digest"] == art["projection_digest"]
    assert rec["governing_coordinates"]["authority_revision_basis"] == "caller_asserted"
    validate_receipt_document(json.loads(json.dumps(rec)), expected_subject_ref=PROFILE)


def test_projection_is_byte_deterministic(tmp_path):
    root = _authority(tmp_path)
    runs = [project_profile_source(root, PROFILE, "invariants", compiler_version=VERSION) for _ in range(2)]
    assert json.dumps(runs[0].artifact, sort_keys=True) == json.dumps(runs[1].artifact, sort_keys=True)
    assert runs[0].receipt == runs[1].receipt
    assert runs[0].receipt["governing_coordinates"]["authority_revision"] == "Unknown"


def test_source_change_changes_source_and_projection_digests(tmp_path):
    before = project_profile_source(_authority(tmp_path / "a"), PROFILE, "invariants", compiler_version=VERSION)
    amended = {**INVARIANTS, "invariants": [dict(INVARIANTS["invariants"][0], statement="alpha amended"),
                                            *INVARIANTS["invariants"][1:]]}
    after = project_profile_source(_authority(tmp_path / "b", invariants=amended), PROFILE, "invariants",
                                   compiler_version=VERSION)
    assert before.artifact["source_digest"] != after.artifact["source_digest"]
    assert before.artifact["projection_digest"] != after.artifact["projection_digest"]
    assert before.artifact["projection_profile_digest"] == after.artifact["projection_profile_digest"]


def test_unknown_profile_is_blocked(tmp_path):
    with pytest.raises(InvalidProfile):
        project_profile_source(_authority(tmp_path), "l9.projection/missing@1", "invariants", compiler_version=VERSION)


def test_source_class_not_declared_by_profile_is_blocked(tmp_path):
    with pytest.raises(InvalidProfile):
        project_profile_source(_authority(tmp_path), PROFILE, "contracts", compiler_version=VERSION)


def test_source_without_projection_permission_is_blocked(tmp_path):
    with pytest.raises(InvalidSpec):
        project_profile_source(_authority(tmp_path, projection_allowed=False), PROFILE, "invariants",
                               compiler_version=VERSION)


def test_empty_selection_is_blocked_not_projected(tmp_path):
    root = _authority(tmp_path, selector='$.invariants[?(@.scope=="nowhere")]')
    with pytest.raises(InvalidProfile):
        project_profile_source(root, PROFILE, "invariants", compiler_version=VERSION)


def test_artifact_schema_identity_mismatch_is_blocked(tmp_path):
    root = _authority(tmp_path)
    schema = root / "semantics/projection_artifact.schema.yaml"
    doc = yaml.safe_load(schema.read_text())
    doc["artifact_id"] = "l9.schema/something-else@1"
    schema.write_text(yaml.safe_dump(doc))
    with pytest.raises(InvalidSpec):
        project_profile_source(root, PROFILE, "invariants", compiler_version=VERSION)


def test_missing_authority_registry_is_unresolved(tmp_path):
    with pytest.raises(UnresolvedReference):
        project_profile_source(tmp_path, PROFILE, "invariants", compiler_version=VERSION)


def test_cli_project_writes_artifact_and_receipt(tmp_path, capsys):
    root = _authority(tmp_path / "auth")
    out_dir = tmp_path / "out"
    rc = main(["project", "--authority-root", str(root), "--profile", PROFILE,
               "--source-class", "invariants", "--output-dir", str(out_dir)])
    assert rc == 0
    art = json.loads((out_dir / "invariants.projection.json").read_text())
    rec = json.loads((out_dir / "invariants.receipt.json").read_text())
    assert rec["output"]["digest"] == art["projection_digest"]
    assert "status: projected" in capsys.readouterr().out


def test_cli_project_failure_is_typed_and_nonzero(tmp_path, capsys):
    rc = main(["project", "--authority-root", str(_authority(tmp_path / "auth")), "--profile", "l9.projection/missing@1",
               "--source-class", "invariants", "--output-dir", str(tmp_path / "out")])
    assert rc == 2
    assert "INVALID_PROFILE" in capsys.readouterr().out
    assert not (tmp_path / "out").exists()

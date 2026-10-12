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


def _authority(
    tmp_path,
    *,
    invariants=INVARIANTS,
    projection_allowed=True,
    selector='$.invariants[?(@.scope=="global")]',
):
    sem = tmp_path / "semantics"
    sem.mkdir(parents=True, exist_ok=True)
    docs = {
        "canonical_sources.yaml": {
            "artifact_id": "l9.canonical-sources/global@1",
            "canonical": True,
            "authority": {"owner": "Example/authority"},
            "sources": [
                {
                    "id": "l9.source/projection-profiles@1",
                    "path": "semantics/projection_profiles.yaml",
                    "canonical": True,
                    "projection_allowed": True,
                },
                {
                    "id": "l9.source/invariants@1",
                    "path": "semantics/invariants.yaml",
                    "canonical": True,
                    "projection_allowed": projection_allowed,
                },
            ],
        },
        "projection_profiles.yaml": {
            "artifact_id": "l9.projection-profile-catalog/global@1",
            "canonical": True,
            "source_classes": {"invariants": {"canonical_artifact": "invariants.yaml"}},
            "projection_profiles": [
                {
                    "id": PROFILE,
                    "class": "consumer",
                    "sources": {"invariants": {"selectors": [selector]}},
                },
            ],
        },
        "invariants.yaml": invariants,
        "generic_compiler_manifest.yaml": {
            "artifact_id": "l9.generic-compiler/global@1",
            "canonical": True,
            "requires": {
                "artifact_schemas": [
                    "projection_artifact.schema.yaml",
                    "compiler_receipt.schema.yaml",
                ]
            },
        },
        "projection_artifact.schema.yaml": {
            "artifact_id": "l9.schema/projection-artifact@1",
            "canonical": True,
            "required": [
                "schema",
                "source_ref",
                "source_digest",
                "projection_profile_ref",
                "projection_profile_digest",
                "payload",
                "projection_digest",
            ],
            "properties": {"schema": {"const": "l9.projection-artifact/v1"}},
        },
        "compiler_receipt.schema.yaml": {
            "artifact_id": "l9.schema/compiler-receipt@1",
            "canonical": True,
            "required": [
                "schema",
                "receipt_identity",
                "receipt_type",
                "exact_subject_ref",
                "claim",
                "operation",
                "inputs",
                "profile",
                "output",
                "governing_coordinates",
                "result",
                "verification_basis",
                "producer_identity",
                "receipt_digest",
            ],
            "properties": {
                "schema": {"const": "l9.compiler-receipt/v1"},
                "receipt_type": {"const": "l9.receipt/compilation@1"},
            },
        },
    }
    for name, doc in docs.items():
        (sem / name).write_text(yaml.safe_dump(doc, sort_keys=False))
    return tmp_path


def test_projects_global_invariants_with_bound_artifact_and_receipt(tmp_path):
    root = _authority(tmp_path)
    raw = (root / "semantics/invariants.yaml").read_bytes()
    unpinned = project_profile_source(
        root, PROFILE, "invariants", compiler_version=VERSION
    )
    out = project_profile_source(
        root,
        PROFILE,
        "invariants",
        compiler_version=VERSION,
        authority_revision="a" * 40,
        expected_source_digest=digest_bytes(raw),
        expected_profile_digest=unpinned.artifact["projection_profile_digest"],
    )
    art, rec = out.artifact, out.receipt
    assert art["schema"] == "l9.projection-artifact/v1"
    assert art["source_ref"] == "l9.source/invariants@1"
    assert art["source_digest"] == digest_bytes(raw)
    assert [e["id"] for e in art["payload"]] == ["INV-A", "INV-C"]
    assert art["projection_digest"] == digest(art["payload"])
    assert art["projection_profile_digest"] == rec["profile"]["digest"]
    assert rec["operation"] == "projection" and rec["result"] == "pass"
    assert {"ref": "l9.source/invariants@1", "digest": art["source_digest"]} in rec[
        "inputs"
    ]
    assert rec["output"]["digest"] == art["projection_digest"]
    assert rec["governing_coordinates"]["authority_revision_basis"] == "caller_asserted"
    validate_receipt_document(json.loads(json.dumps(rec)), expected_subject_ref=PROFILE)


def test_projection_is_byte_deterministic(tmp_path):
    root = _authority(tmp_path)
    runs = [
        project_profile_source(root, PROFILE, "invariants", compiler_version=VERSION)
        for _ in range(2)
    ]
    assert json.dumps(runs[0].artifact, sort_keys=True) == json.dumps(
        runs[1].artifact, sort_keys=True
    )
    assert runs[0].receipt == runs[1].receipt
    assert runs[0].receipt["governing_coordinates"]["authority_revision"] == "Unknown"


def test_source_change_changes_source_and_projection_digests(tmp_path):
    before = project_profile_source(
        _authority(tmp_path / "a"), PROFILE, "invariants", compiler_version=VERSION
    )
    amended = {
        **INVARIANTS,
        "invariants": [
            dict(INVARIANTS["invariants"][0], statement="alpha amended"),
            *INVARIANTS["invariants"][1:],
        ],
    }
    after = project_profile_source(
        _authority(tmp_path / "b", invariants=amended),
        PROFILE,
        "invariants",
        compiler_version=VERSION,
    )
    assert before.artifact["source_digest"] != after.artifact["source_digest"]
    assert before.artifact["projection_digest"] != after.artifact["projection_digest"]
    assert (
        before.artifact["projection_profile_digest"]
        == after.artifact["projection_profile_digest"]
    )


def test_unknown_profile_is_blocked(tmp_path):
    with pytest.raises(InvalidProfile):
        project_profile_source(
            _authority(tmp_path),
            "l9.projection/missing@1",
            "invariants",
            compiler_version=VERSION,
        )


def test_source_class_not_declared_by_profile_is_blocked(tmp_path):
    with pytest.raises(InvalidProfile):
        project_profile_source(
            _authority(tmp_path), PROFILE, "contracts", compiler_version=VERSION
        )


def test_source_without_projection_permission_is_blocked(tmp_path):
    with pytest.raises(InvalidSpec):
        project_profile_source(
            _authority(tmp_path, projection_allowed=False),
            PROFILE,
            "invariants",
            compiler_version=VERSION,
        )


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
        project_profile_source(
            tmp_path, PROFILE, "invariants", compiler_version=VERSION
        )


def test_cli_project_writes_artifact_and_receipt(tmp_path, capsys):
    root = _authority(tmp_path / "auth")
    out_dir = tmp_path / "out"
    rc = main(
        [
            "project",
            "--authority-root",
            str(root),
            "--profile",
            PROFILE,
            "--source-class",
            "invariants",
            "--output-dir",
            str(out_dir),
        ]
    )
    assert rc == 0
    art = json.loads((out_dir / "invariants.projection.json").read_text())
    rec = json.loads((out_dir / "invariants.receipt.json").read_text())
    assert rec["output"]["digest"] == art["projection_digest"]
    assert "status: projected" in capsys.readouterr().out


def test_cli_project_failure_is_typed_and_nonzero(tmp_path, capsys):
    rc = main(
        [
            "project",
            "--authority-root",
            str(_authority(tmp_path / "auth")),
            "--profile",
            "l9.projection/missing@1",
            "--source-class",
            "invariants",
            "--output-dir",
            str(tmp_path / "out"),
        ]
    )
    assert rc == 2
    assert "INVALID_PROFILE" in capsys.readouterr().out
    assert not (tmp_path / "out").exists()


def test_expected_digests_are_verified_and_recorded(tmp_path):
    root = _authority(tmp_path)
    first = project_profile_source(
        root, PROFILE, "invariants", compiler_version=VERSION
    )
    assert first.receipt["verification_basis"]["digest_verification"] == {
        "source": "computed_unverified",
        "profile": "computed_unverified",
    }
    assert first.receipt["result"] == "unknown"
    steps = {
        s["step"]: s["status"] for s in first.receipt["verification_basis"]["pipeline"]
    }
    assert (
        steps["verify_source_digest"]
        == steps["verify_profile_digest"]
        == "computed_unverified"
    )
    checked = project_profile_source(
        root,
        PROFILE,
        "invariants",
        compiler_version=VERSION,
        expected_source_digest=first.artifact["source_digest"],
        expected_profile_digest=first.artifact["projection_profile_digest"],
    )
    assert checked.receipt["verification_basis"]["digest_verification"] == {
        "source": "verified_against_expected",
        "profile": "verified_against_expected",
    }
    assert checked.receipt["result"] == "pass"
    half = project_profile_source(
        root,
        PROFILE,
        "invariants",
        compiler_version=VERSION,
        expected_source_digest=first.artifact["source_digest"],
    )
    assert half.receipt["result"] == "unknown"


@pytest.mark.parametrize("which", ["source", "profile"])
def test_expected_digest_mismatch_is_blocked(tmp_path, which):
    kwargs = {f"expected_{which}_digest": "sha256:" + "0" * 64}
    with pytest.raises(InvalidSpec):
        project_profile_source(
            _authority(tmp_path),
            PROFILE,
            "invariants",
            compiler_version=VERSION,
            **kwargs,
        )


@pytest.mark.parametrize(
    "entry",
    [
        {"id": "INV-X", "scope": "global", True: "bool key"},
        {"id": "INV-X", "scope": "global", 1: "int key"},
        {
            "id": "INV-X",
            "scope": "global",
            "since": __import__("datetime").date(2026, 1, 1),
        },
        {"id": "INV-X", "scope": "global", "weight": float("nan")},
    ],
)
def test_non_json_content_is_blocked_so_payload_and_digest_cannot_diverge(
    tmp_path, entry
):
    invariants = {**INVARIANTS, "invariants": [*INVARIANTS["invariants"], entry]}
    with pytest.raises(InvalidSpec):
        project_profile_source(
            _authority(tmp_path, invariants=invariants),
            PROFILE,
            "invariants",
            compiler_version=VERSION,
        )


def test_duplicate_yaml_keys_in_authority_are_blocked(tmp_path):
    root = _authority(tmp_path)
    catalog = root / "semantics/projection_profiles.yaml"
    catalog.write_text(catalog.read_text() + "source_classes: {}\n")
    with pytest.raises(InvalidSpec):
        project_profile_source(root, PROFILE, "invariants", compiler_version=VERSION)


@pytest.mark.parametrize("bad_path", ["/etc/hostname", "semantics/../outside.yaml"])
def test_registry_paths_must_stay_inside_the_authority_root(tmp_path, bad_path):
    root = _authority(tmp_path / "auth")
    registry = root / "semantics/canonical_sources.yaml"
    doc = yaml.safe_load(registry.read_text())
    doc["sources"][0]["path"] = bad_path
    registry.write_text(yaml.safe_dump(doc))
    with pytest.raises(InvalidSpec):
        project_profile_source(root, PROFILE, "invariants", compiler_version=VERSION)


def test_symlinked_source_escaping_the_root_is_blocked(tmp_path):
    root = _authority(tmp_path / "auth")
    outside = tmp_path / "outside.yaml"
    outside.write_text((root / "semantics/invariants.yaml").read_text())
    (root / "semantics/invariants.yaml").unlink()
    (root / "semantics/invariants.yaml").symlink_to(outside)
    with pytest.raises(InvalidSpec):
        project_profile_source(root, PROFILE, "invariants", compiler_version=VERSION)


@pytest.mark.parametrize(
    "selectors",
    [
        ['$.invariants[?(@.scope=="global")]', '$.invariants[?(@.scope=="global")]'],
        ['$.invariants[?(@.scope=="global")]', "$.schema"],
        [7],
    ],
)
def test_selector_lists_without_a_declared_payload_shape_are_blocked(
    tmp_path, selectors
):
    root = _authority(tmp_path)
    catalog = root / "semantics/projection_profiles.yaml"
    doc = yaml.safe_load(catalog.read_text())
    doc["projection_profiles"][0]["sources"]["invariants"]["selectors"] = selectors
    catalog.write_text(yaml.safe_dump(doc))
    with pytest.raises(InvalidProfile):
        project_profile_source(root, PROFILE, "invariants", compiler_version=VERSION)


@pytest.mark.parametrize("field", ["sources", "source_classes"])
def test_wrong_typed_authority_structures_fail_typed(tmp_path, field):
    root = _authority(tmp_path)
    catalog = root / "semantics/projection_profiles.yaml"
    doc = yaml.safe_load(catalog.read_text())
    if field == "sources":
        doc["projection_profiles"][0]["sources"] = ["invariants"]
    else:
        doc["source_classes"] = ["invariants"]
    catalog.write_text(yaml.safe_dump(doc))
    with pytest.raises(InvalidProfile):
        project_profile_source(root, PROFILE, "invariants", compiler_version=VERSION)


def test_source_class_name_must_be_a_plain_identifier(tmp_path):
    with pytest.raises(InvalidProfile):
        project_profile_source(
            _authority(tmp_path), PROFILE, "../invariants", compiler_version=VERSION
        )


def test_catalog_identity_is_checked(tmp_path):
    root = _authority(tmp_path)
    catalog = root / "semantics/projection_profiles.yaml"
    doc = yaml.safe_load(catalog.read_text())
    doc["artifact_id"] = "l9.projection-profile-catalog/other@1"
    catalog.write_text(yaml.safe_dump(doc))
    with pytest.raises(InvalidSpec):
        project_profile_source(root, PROFILE, "invariants", compiler_version=VERSION)


def test_cli_wrong_typed_authority_fails_typed_with_exit_2(tmp_path, capsys):
    root = _authority(tmp_path / "auth")
    catalog = root / "semantics/projection_profiles.yaml"
    doc = yaml.safe_load(catalog.read_text())
    doc["source_classes"] = ["invariants"]
    catalog.write_text(yaml.safe_dump(doc))
    rc = main(
        [
            "project",
            "--authority-root",
            str(root),
            "--profile",
            PROFILE,
            "--source-class",
            "invariants",
            "--output-dir",
            str(tmp_path / "out"),
        ]
    )
    assert rc == 2
    assert "INVALID_PROFILE" in capsys.readouterr().out
    assert not (tmp_path / "out").exists()


def test_artifact_schema_must_be_declared_by_the_compiler_manifest(tmp_path):
    root = _authority(tmp_path)
    manifest = root / "semantics/generic_compiler_manifest.yaml"
    doc = yaml.safe_load(manifest.read_text())
    doc["requires"]["artifact_schemas"] = ["compiler_receipt.schema.yaml"]
    manifest.write_text(yaml.safe_dump(doc))
    with pytest.raises(UnresolvedReference):
        project_profile_source(root, PROFILE, "invariants", compiler_version=VERSION)

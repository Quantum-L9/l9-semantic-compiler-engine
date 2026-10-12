import hashlib
import json

import pytest
import yaml

from l9_semantic_compiler.cli import main
from l9_semantic_compiler.engine.canonical import digest, digest_bytes
from l9_semantic_compiler.engine.errors import (
    InternalFailure,
    InvalidProfile,
    InvalidRequest,
    InvalidSpec,
    UnresolvedReference,
)
from l9_semantic_compiler.engine.profile_projection import (
    project_profile_source,
    write_projection_pair,
)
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


_UNPINNABLE = "sha256:" + "0" * 64


def _sha256(data: bytes) -> str:
    return "sha256:" + hashlib.sha256(data).hexdigest()


def _canonical(value) -> bytes:
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")


def _pins(root, profile=PROFILE):
    """Pin digests from the authority files alone, independently of the compiler.

    Source: sha256 of the raw source bytes. Profile: sha256 of the canonical JSON
    of the catalog entry. Neither is taken from a projection run.
    """
    source = root / "semantics/invariants.yaml"
    catalog = root / "semantics/projection_profiles.yaml"
    try:
        source_pin = _sha256(source.read_bytes())
    except OSError:
        source_pin = _UNPINNABLE
    try:
        entries = yaml.safe_load(catalog.read_text())["projection_profiles"]
        entry = next(
            e for e in entries if isinstance(e, dict) and e.get("id") == profile
        )
        profile_pin = _sha256(_canonical(entry))
    except (OSError, KeyError, TypeError, StopIteration):
        profile_pin = _UNPINNABLE
    return {
        "expected_source_digest": source_pin,
        "expected_profile_digest": profile_pin,
    }


def _project(root, profile=PROFILE, source_class="invariants", **kwargs):
    pins = _pins(root, profile)
    pins.update(kwargs.pop("pins", {}))
    return project_profile_source(
        root, profile, source_class, compiler_version=VERSION, **pins, **kwargs
    )


def _cli_pins(root):
    pins = _pins(root)
    return [
        "--expect-source-digest",
        pins["expected_source_digest"],
        "--expect-profile-digest",
        pins["expected_profile_digest"],
    ]


def test_projects_global_invariants_with_bound_artifact_and_receipt(tmp_path):
    root = _authority(tmp_path)
    raw = (root / "semantics/invariants.yaml").read_bytes()
    out = _project(root, authority_revision="a" * 40)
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
    assert rec["verification_basis"]["digest_verification"] == {
        "source": "verified_against_expected",
        "profile": "verified_against_expected",
    }
    validate_receipt_document(json.loads(json.dumps(rec)), expected_subject_ref=PROFILE)


def test_projection_is_byte_deterministic(tmp_path):
    root = _authority(tmp_path)
    runs = [_project(root) for _ in range(2)]
    assert json.dumps(runs[0].artifact, sort_keys=True) == json.dumps(
        runs[1].artifact, sort_keys=True
    )
    assert runs[0].receipt == runs[1].receipt
    assert runs[0].receipt["governing_coordinates"]["authority_revision"] == "Unknown"


def test_source_change_changes_source_and_projection_digests(tmp_path):
    before = _project(_authority(tmp_path / "a"))
    amended = {
        **INVARIANTS,
        "invariants": [
            dict(INVARIANTS["invariants"][0], statement="alpha amended"),
            *INVARIANTS["invariants"][1:],
        ],
    }
    after = _project(_authority(tmp_path / "b", invariants=amended))
    assert before.artifact["source_digest"] != after.artifact["source_digest"]
    assert before.artifact["projection_digest"] != after.artifact["projection_digest"]
    assert (
        before.artifact["projection_profile_digest"]
        == after.artifact["projection_profile_digest"]
    )


def test_unknown_profile_is_blocked(tmp_path):
    with pytest.raises(InvalidProfile):
        _project(_authority(tmp_path), "l9.projection/missing@1")


def test_source_class_not_declared_by_profile_is_blocked(tmp_path):
    with pytest.raises(InvalidProfile):
        _project(_authority(tmp_path), source_class="contracts")


def test_source_without_projection_permission_is_blocked(tmp_path):
    with pytest.raises(InvalidSpec):
        _project(_authority(tmp_path, projection_allowed=False))


def test_empty_selection_is_blocked_not_projected(tmp_path):
    root = _authority(tmp_path, selector='$.invariants[?(@.scope=="nowhere")]')
    with pytest.raises(InvalidProfile):
        _project(root)


def test_artifact_schema_identity_mismatch_is_blocked(tmp_path):
    root = _authority(tmp_path)
    schema = root / "semantics/projection_artifact.schema.yaml"
    doc = yaml.safe_load(schema.read_text())
    doc["artifact_id"] = "l9.schema/something-else@1"
    schema.write_text(yaml.safe_dump(doc))
    with pytest.raises(InvalidSpec):
        _project(root)


def test_missing_authority_registry_is_unresolved(tmp_path):
    with pytest.raises(UnresolvedReference):
        _project(tmp_path)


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
            *_cli_pins(root),
        ]
    )
    assert rc == 0
    (pair,) = (out_dir / "invariants").iterdir()
    art = json.loads((pair / "projection.json").read_text())
    rec = json.loads((pair / "receipt.json").read_text())
    assert pair.name == rec["receipt_digest"].split(":", 1)[1]
    assert rec["output"]["digest"] == art["projection_digest"]
    assert rec["result"] == "pass"
    assert "status: projected" in capsys.readouterr().out


def test_cli_project_failure_is_typed_and_nonzero(tmp_path, capsys):
    root = _authority(tmp_path / "auth")
    rc = main(
        [
            "project",
            "--authority-root",
            str(root),
            "--profile",
            "l9.projection/missing@1",
            "--source-class",
            "invariants",
            "--output-dir",
            str(tmp_path / "out"),
            *_cli_pins(root),
        ]
    )
    assert rc == 2
    assert "INVALID_PROFILE" in capsys.readouterr().out
    assert not (tmp_path / "out").exists()


@pytest.mark.parametrize(
    "pins",
    [
        {"expected_source_digest": None, "expected_profile_digest": None},
        {"expected_source_digest": None},
        {"expected_profile_digest": None},
        {"expected_source_digest": ""},
    ],
)
def test_missing_digest_pins_are_refused_before_projection(tmp_path, pins):
    with pytest.raises(InvalidRequest) as excinfo:
        _project(_authority(tmp_path), pins=pins)
    assert set(excinfo.value.diagnostics["missing"]) == {
        name for name, value in pins.items() if not value
    }


def test_cli_without_pins_fails_closed_and_writes_nothing(tmp_path, capsys):
    rc = main(
        [
            "project",
            "--authority-root",
            str(_authority(tmp_path / "auth")),
            "--profile",
            PROFILE,
            "--source-class",
            "invariants",
            "--output-dir",
            str(tmp_path / "out"),
        ]
    )
    assert rc == 2
    assert "INVALID_REQUEST" in capsys.readouterr().out
    assert not (tmp_path / "out").exists()


def test_stale_pin_after_source_change_is_refused(tmp_path):
    root = _authority(tmp_path)
    pins = _pins(root)
    source = root / "semantics/invariants.yaml"
    source.write_text(source.read_text().replace("alpha", "alpha amended"))
    with pytest.raises(InvalidSpec, match="source digest mismatch"):
        _project(root, pins=pins)


@pytest.mark.parametrize("which", ["source", "profile"])
def test_expected_digest_mismatch_is_blocked(tmp_path, which):
    with pytest.raises(InvalidSpec, match=f"{which} digest mismatch"):
        _project(_authority(tmp_path), pins={f"expected_{which}_digest": _UNPINNABLE})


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
        _project(_authority(tmp_path, invariants=invariants))


def test_duplicate_yaml_keys_in_authority_are_blocked(tmp_path):
    root = _authority(tmp_path)
    catalog = root / "semantics/projection_profiles.yaml"
    catalog.write_text(catalog.read_text() + "source_classes: {}\n")
    with pytest.raises(InvalidSpec):
        _project(root)


@pytest.mark.parametrize("bad_path", ["/etc/hostname", "semantics/../outside.yaml"])
def test_registry_paths_must_stay_inside_the_authority_root(tmp_path, bad_path):
    root = _authority(tmp_path / "auth")
    registry = root / "semantics/canonical_sources.yaml"
    doc = yaml.safe_load(registry.read_text())
    doc["sources"][0]["path"] = bad_path
    registry.write_text(yaml.safe_dump(doc))
    with pytest.raises(InvalidSpec):
        _project(root)


def test_symlinked_source_escaping_the_root_is_blocked(tmp_path):
    root = _authority(tmp_path / "auth")
    outside = tmp_path / "outside.yaml"
    outside.write_text((root / "semantics/invariants.yaml").read_text())
    (root / "semantics/invariants.yaml").unlink()
    (root / "semantics/invariants.yaml").symlink_to(outside)
    with pytest.raises(InvalidSpec):
        _project(root)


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
        _project(root)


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
        _project(root)


def test_source_class_name_must_be_a_plain_identifier(tmp_path):
    with pytest.raises(InvalidProfile):
        _project(_authority(tmp_path), source_class="../invariants")


def test_catalog_identity_is_checked(tmp_path):
    root = _authority(tmp_path)
    catalog = root / "semantics/projection_profiles.yaml"
    doc = yaml.safe_load(catalog.read_text())
    doc["artifact_id"] = "l9.projection-profile-catalog/other@1"
    catalog.write_text(yaml.safe_dump(doc))
    with pytest.raises(InvalidSpec):
        _project(root)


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
            *_cli_pins(root),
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
        _project(root)


# --- immutable pair publication and independent verification ----------------


def _written_pair(tmp_path):
    root = _authority(tmp_path / "auth")
    out = _project(root, authority_revision="b" * 40)
    paths = write_projection_pair(out, tmp_path / "out")
    return root, out, paths


def test_pair_is_content_addressed_and_receipt_is_written_last(tmp_path, monkeypatch):
    root = _authority(tmp_path / "auth")
    out = _project(root)
    order = []
    import l9_semantic_compiler.engine.profile_projection as module

    real = module.atomic_write_immutable_bytes
    monkeypatch.setattr(
        module,
        "atomic_write_immutable_bytes",
        lambda path, data: order.append(path.name) or real(path, data),
    )
    artifact_path, receipt_path = write_projection_pair(out, tmp_path / "out")
    assert order == ["projection.json", "receipt.json"]
    assert artifact_path.parent == receipt_path.parent
    assert artifact_path.parent.name == out.receipt["receipt_digest"].split(":", 1)[1]
    assert artifact_path.parent.parent.name == "invariants"


def test_interrupted_publication_leaves_no_receipt_and_rerun_completes(
    tmp_path, monkeypatch
):
    root = _authority(tmp_path / "auth")
    out = _project(root)
    import l9_semantic_compiler.engine.profile_projection as module

    real = module.atomic_write_immutable_bytes

    def fail_on_receipt(path, data):
        if path.name == "receipt.json":
            raise OSError("simulated storage failure")
        return real(path, data)

    monkeypatch.setattr(module, "atomic_write_immutable_bytes", fail_on_receipt)
    with pytest.raises(OSError):
        write_projection_pair(out, tmp_path / "out")
    (pair,) = (tmp_path / "out" / "invariants").iterdir()
    assert sorted(p.name for p in pair.iterdir()) == ["projection.json"]
    monkeypatch.setattr(module, "atomic_write_immutable_bytes", real)
    artifact_path, receipt_path = write_projection_pair(out, tmp_path / "out")
    assert receipt_path.is_file() and artifact_path.parent == pair


def test_republishing_identical_pair_is_a_no_op(tmp_path):
    _, out, paths = _written_pair(tmp_path)
    before = [p.read_bytes() for p in paths]
    assert write_projection_pair(out, tmp_path / "out") == paths
    assert [p.read_bytes() for p in paths] == before


@pytest.mark.parametrize("target", ["projection.json", "receipt.json"])
def test_tampered_published_pair_is_never_overwritten(tmp_path, target):
    _, out, paths = _written_pair(tmp_path)
    victim = paths[0].parent / target
    tampered = victim.read_bytes().replace(b'"', b"'", 1)
    assert tampered != victim.read_bytes()
    victim.write_bytes(tampered)
    with pytest.raises(InternalFailure, match="immutable projection output collision"):
        write_projection_pair(out, tmp_path / "out")
    assert victim.read_bytes() == tampered


def test_unbound_pair_is_refused_before_writing(tmp_path):
    root = _authority(tmp_path / "auth")
    out = _project(root)
    out.receipt["output"] = {**out.receipt["output"], "digest": _UNPINNABLE}
    with pytest.raises(InternalFailure, match="does not bind"):
        write_projection_pair(out, tmp_path / "out")
    assert not (tmp_path / "out").exists()


def test_written_pair_verifies_without_the_compiler(tmp_path):
    """Recompute every binding from the files with hashlib/json only."""
    root, _, (artifact_path, receipt_path) = _written_pair(tmp_path)
    artifact = json.loads(artifact_path.read_text())
    receipt = json.loads(receipt_path.read_text())
    raw = (root / "semantics/invariants.yaml").read_bytes()
    assert artifact["source_digest"] == _sha256(raw)
    assert artifact["projection_digest"] == _sha256(_canonical(artifact["payload"]))
    assert receipt["output"]["digest"] == artifact["projection_digest"]
    assert receipt["profile"]["digest"] == artifact["projection_profile_digest"]
    assert {
        "ref": artifact["source_ref"],
        "digest": artifact["source_digest"],
    } in receipt["inputs"]
    body = {k: v for k, v in receipt.items() if k != "receipt_digest"}
    assert receipt["receipt_digest"] == _sha256(_canonical(body))
    assert receipt_path.parent.name == receipt["receipt_digest"].split(":", 1)[1]
    assert receipt["result"] == "pass"
    assert (
        receipt["governing_coordinates"]["authority_revision_basis"]
        == "caller_asserted"
    )
    assert receipt["verification_basis"]["authenticity"].startswith("unsigned")

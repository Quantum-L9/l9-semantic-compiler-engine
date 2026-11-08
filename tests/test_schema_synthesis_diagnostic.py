"""Experimental schema-synthesis diagnostic tests.

Purpose: exercise selector-backed observations against a synthetic pinned authority.
Owning component: l9_semantic_compiler.passes.schema_synthesis and its CLI surface.
Status: experimental and non-authoritative; these tests make no admission, schema,
semantic-equivalence, or other authority claims about the synthetic specimen.
"""

import datetime
import hashlib
import json
import os
import re
import subprocess
import sys
import zlib
from pathlib import Path

import pytest
import yaml
from test_projection import GAR, REPOSITORY, Authority

from l9_semantic_compiler.engine.errors import (
    SemanticCompilerError,
    UnknownSemanticOperator,
)
from l9_semantic_compiler.passes.schema_synthesis import inspect_synthesis


PROJECTION = "l9.projection/schema-diagnostic-test@1"
COMPOSITION = "l9.compose/schema-diagnostic-test@1"
PROJECTION_SCHEMA = "l9.projection.schema-diagnostic-test/v1"
COMPOSITION_SCHEMA = "l9.composed-projection.schema-diagnostic-test/v1"
COMPILER_REVISION = "a" * 40
SOURCES = {
    "lifecycle": {
        "ref": "l9.source/lifecycle@1",
        "path": "semantics/lifecycle.yaml",
        "selectors": [
            "$.artifact_id",
            "$.witness.items[*].id",
            "$.witness.items[*].shared",
            "$.witness.items[*].only_lifecycle",
        ],
        "artifact_id": "l9.lifecycle/global@1",
        "items": [
            {"id": "life-a", "shared": 41, "only_lifecycle": "selected"},
            {"id": "life-b", "shared": 42},
        ],
        "missing": [[], [], [], ["life-b"]],
    },
    "invariants": {
        "ref": "l9.source/invariants@1",
        "path": "semantics/invariants.yaml",
        "selectors": [
            "$.artifact_id",
            "$.witness.items[*].id",
            "$.witness.items[*].shared",
            "$.witness.items[*].only_invariants",
        ],
        "artifact_id": "l9.invariants/global@1",
        "items": [
            {"id": "inv-a", "shared": "forty-one", "only_invariants": True},
            {"id": "inv-b", "shared": "forty-two", "only_invariants": False},
        ],
        "missing": [[], [], [], []],
    },
}
REPORT_KEYS = {
    "status",
    "canonical",
    "kind",
    "authority",
    "pin_verification",
    "repository_identity_basis",
    "governing_coordinates",
    "projection_profile",
    "composition_profile",
    "sources",
    "comparison",
    "unresolved",
    "schemas_emitted",
}
SOURCE_KEYS = {
    "source_class",
    "source_ref",
    "path",
    "source_digest",
    "source_digest_basis",
    "selectors",
    "selection_coverage",
    "selected_payload_digest",
    "observed_top_level_keys",
}


def _json_bytes(value):
    # Use the wire-level canonical JSON convention independently of the implementation.
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")


def _digest(value):
    return "sha256:" + hashlib.sha256(_json_bytes(value)).hexdigest()


def _read_yaml(path):
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def _write_yaml(path, value):
    path.write_text(yaml.safe_dump(value, sort_keys=False), encoding="utf-8")


def _workspace_files(root):
    # Include new/untracked files AND Git internals to catch any write or deletion.
    return {
        str(p.relative_to(root)): p.read_bytes() for p in root.rglob("*") if p.is_file()
    }


def _source_map(report):
    assert isinstance(report["sources"], list)
    assert len(report["sources"]) == len(SOURCES)
    sources = {entry["source_class"]: entry for entry in report["sources"]}
    assert set(sources) == set(SOURCES)  # also forbids duplicate or omitted classes
    return sources


def _profile_records():
    projection = {
        "id": PROJECTION,
        "class": "consumer",
        "consumer": "synthetic-test-only",
        "purpose": "test observations, not schema authority",
        "sources": {
            cls: {"selectors": list(spec["selectors"])} for cls, spec in SOURCES.items()
        },
        "output": {"schema": PROJECTION_SCHEMA},
    }
    composition = {
        "id": COMPOSITION,
        "purpose": "test source-class isolation",
        "accepts": ["projection_artifact"],
        "composes": {"projection_profile": PROJECTION},
        "merge_strategy": {
            "placement": "source_class_namespace",
            "source_coverage": "exact",
            "duplicate_source": "conflict",
            "semantic_identity_collision": "require_equivalence",
        },
        "conflict_result": "invalid",
        "output": {"schema": COMPOSITION_SCHEMA},
    }
    return projection, composition


@pytest.fixture
def specimen(tmp_path):
    authority = Authority(tmp_path / "synthetic-authority")
    projection, composition = _profile_records()

    for cls, spec in SOURCES.items():
        path = authority.root / spec["path"]
        source = _read_yaml(path)
        assert source["artifact_id"] == spec["artifact_id"]
        # Deliberately conflicting types for the same-named field, and an unselected
        # field, make accidental global merging or whole-document hashing observable.
        source["witness"] = {
            "items": [
                {**item, "not_selected": f"{cls}-private-{i}"}
                for i, item in enumerate(spec["items"])
            ],
            "unselected_branch": f"{cls}-private-branch",
        }
        _write_yaml(path, source)

    projection_path = authority.root / "semantics/projection_profiles.yaml"
    projection_catalog = _read_yaml(projection_path)
    projection_catalog["projection_profiles"].append(projection)
    _write_yaml(projection_path, projection_catalog)

    composition_path = authority.root / "semantics/composition_profiles.yaml"
    composition_catalog = _read_yaml(composition_path)
    composition_catalog["profiles"].append(composition)
    _write_yaml(composition_path, composition_catalog)
    authority.commit("synthetic non-authoritative schema diagnostic witness")
    return authority


def _inspect(specimen, revision=None, projection=PROJECTION, composition=COMPOSITION):
    return inspect_synthesis(specimen.open(revision), projection, composition)


def _set_lifecycle_selectors(specimen, selectors):
    def change(doc):
        profile = next(p for p in doc["projection_profiles"] if p["id"] == PROJECTION)
        profile["sources"]["lifecycle"]["selectors"] = selectors

    specimen.edit("projection_profiles.yaml", change)


def _register_synthetic_schemas(specimen):
    # ``not: {}`` rejects every value in full JSON Schema, but the existing narrow
    # interpreter does not implement it. Empty violations cannot mean acceptance.
    files = []
    for name, schema in (
        ("projection", PROJECTION_SCHEMA),
        ("composition", COMPOSITION_SCHEMA),
    ):
        filename = f"diagnostic_{name}.schema.yaml"
        _write_yaml(
            specimen.root / "semantics" / filename,
            {
                "schema": "l9.schema-definition/v1",
                "artifact_id": f"l9.schema/diagnostic-{name}@1",
                "canonical": True,
                "type": "object",
                "properties": {"schema": {"const": schema}},
                "not": {},
            },
        )
        files.append(filename)
    specimen.edit(
        "generic_compiler_manifest.yaml",
        lambda doc: doc["requires"]["artifact_schemas"].extend(files),
    )


def _cli(specimen, *extra, revision=None, compiler_revision=COMPILER_REVISION):
    env = os.environ.copy()
    source_dir = str(Path(__file__).resolve().parents[1] / "src")
    env["PYTHONPATH"] = os.pathsep.join(
        part for part in (source_dir, env.get("PYTHONPATH", "")) if part
    )
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    return subprocess.run(
        [
            sys.executable,
            "-c",
            "from l9_semantic_compiler.cli import main; raise SystemExit(main())",
            "schema-synthesis-diagnose",
            "--authority-root",
            str(specimen.root),
            "--authority-revision",
            revision or specimen.revision,
            "--repository",
            REPOSITORY,
            "--profile",
            PROJECTION,
            "--composition-profile",
            COMPOSITION,
            "--compiler-revision",
            compiler_revision,
            *extra,
        ],
        cwd=specimen.root.parent,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )


def _walk_mapping(value):
    if isinstance(value, dict):
        for key, child in value.items():
            yield key, child
            yield from _walk_mapping(child)
    elif isinstance(value, list):
        for child in value:
            yield from _walk_mapping(child)


def _file_coordinate(root, path):
    raw = (root / path).read_bytes()
    return {
        "ref": str(yaml.safe_load(raw)["artifact_id"]),
        "digest": "sha256:" + hashlib.sha256(raw).hexdigest(),
        "path": path,
    }


def test_report_is_exact_pinned_selected_and_non_authoritative(specimen):
    before = _workspace_files(specimen.root)
    report = _inspect(specimen)
    assert isinstance(report, dict)
    assert REPORT_KEYS <= set(report)
    assert "result" not in report and "mode" not in report
    assert report["status"] == "unknown"
    assert report["canonical"] is False
    assert isinstance(report["kind"], str) and "diagnostic" in report["kind"].lower()
    assert report["schemas_emitted"] is False or report["schemas_emitted"] == []
    assert report["pin_verification"] == "not_independently_supplied"
    assert report["repository_identity_basis"] == "caller_asserted_owner_check_only"
    assert report["digest_observation_basis"] == "observed_at_git_revision"
    assert report["authority"]["repository"] == REPOSITORY
    assert report["authority"]["revision"] == specimen.revision

    # This is a real commit object identity, not a claimed or fabricated SHA-256 pin.
    assert re.fullmatch(r"[0-9a-f]{40}", specimen.revision)
    object_path = (
        specimen.root / ".git/objects" / specimen.revision[:2] / specimen.revision[2:]
    )
    raw_object = zlib.decompress(object_path.read_bytes())
    header, content = raw_object.split(b"\0", 1)
    assert header == b"commit " + str(len(content)).encode("ascii")
    assert (
        hashlib.sha1(raw_object, usedforsecurity=False).hexdigest() == specimen.revision
    )

    governing = report["governing_coordinates"]
    authority = specimen.open()
    for name, coordinate in authority.coordinates().items():
        assert governing[name] == coordinate
    # Resolve the catalogs and selector model independently from raw committed files;
    # unlike a profile-record digest, these cover the entire file's Git-blob bytes.
    governing_values = [value for _, value in _walk_mapping(governing)]
    for path in (
        "semantics/projection_profiles.yaml",
        "semantics/composition_profiles.yaml",
        "semantics/selector_model.yaml",
    ):
        assert _file_coordinate(specimen.root, path) in governing_values

    projection, composition = _profile_records()
    for key, ref, record in (
        ("projection_profile", PROJECTION, projection),
        ("composition_profile", COMPOSITION, composition),
    ):
        assert report[key]["ref"] == ref
        assert report[key]["digest"] == _digest(record)
        assert report[key]["digest_basis"] == "canonical_profile_record"

    sources = _source_map(report)
    for cls, spec in SOURCES.items():
        entry = sources[cls]
        assert set(entry) == SOURCE_KEYS
        assert entry["source_ref"] == spec["ref"]
        assert entry["path"] == spec["path"]
        raw = (specimen.root / spec["path"]).read_bytes()
        assert entry["source_digest"] == "sha256:" + hashlib.sha256(raw).hexdigest()
        assert entry["source_digest_basis"] == "raw_git_blob_bytes"
        assert entry["selectors"] == spec["selectors"]
        assert entry["selection_coverage"] == [
            {
                "selector": selector,
                "status": "resolved",
                "records_lacking_selection_count": len(missing),
            }
            for selector, missing in zip(
                spec["selectors"], spec["missing"], strict=True
            )
        ]
        expected_payload = {
            "artifact_id": spec["artifact_id"],
            "witness": {"items": spec["items"]},
        }
        assert entry["selected_payload_digest"] == _digest(expected_payload)
        assert entry["selected_payload_digest"] != entry["source_digest"]
        assert entry["observed_top_level_keys"] == ["artifact_id", "witness"]
    assert _workspace_files(specimen.root) == before


def test_equal_pinned_inputs_are_byte_deterministic(specimen):
    before = _workspace_files(specimen.root)
    first = _inspect(specimen)
    second = _inspect(specimen)

    # Preserve report insertion order rather than sorting it away during this check.
    def render(report):
        return json.dumps(report, ensure_ascii=False, separators=(",", ":")).encode()

    assert render(first) == render(second)
    assert _workspace_files(specimen.root) == before


def test_missing_governance_and_oracle_are_not_misreported_as_equivalence(specimen):
    report = _inspect(specimen)
    assert report["status"] == "unknown"
    assert report["canonical"] is False
    unresolved = json.dumps(report["unresolved"], sort_keys=True).lower()
    assert report["unresolved"]
    assert "grammar" in unresolved
    assert "contract" in unresolved

    comparison = report["comparison"]
    assert comparison["status"] == "unknown"
    for name, schema in (
        ("projection_schema", PROJECTION_SCHEMA),
        ("composition_schema", COMPOSITION_SCHEMA),
    ):
        assert comparison[name]["schema"] == schema
        assert comparison[name]["status"] == "missing"
        assert comparison[name]["coordinate"] is None
    assert comparison["equivalence"]["status"] == "unknown"
    # Neither a nested boolean nor a nested status may silently assert a comparison.
    for key, value in _walk_mapping(comparison):
        if key in {"equivalent", "equal", "matches", "match"}:
            assert value is not True
            assert value not in ("true", "pass", "equivalent", "equal", "match")
        if key in {"status", "result"}:
            assert value not in ("pass", "equivalent", "equal", "match")


def test_registered_unsupported_schema_keywords_do_not_imply_acceptance(specimen):
    _register_synthetic_schemas(specimen)
    before = _workspace_files(specimen.root)
    report = _inspect(specimen)
    comparison = report["comparison"]
    assert report["status"] == "unknown"
    assert report["canonical"] is False
    assert comparison["status"] == "unknown"
    assert comparison["equivalence"]["status"] == "unknown"
    assert comparison["projection_schema"]["status"] == "registered"
    assert comparison["composition_schema"]["status"] == "registered"
    for name, path in (
        ("projection_schema", "semantics/diagnostic_projection.schema.yaml"),
        ("composition_schema", "semantics/diagnostic_composition.schema.yaml"),
    ):
        assert comparison[name]["coordinate"] == _file_coordinate(specimen.root, path)
    checks = comparison["projection_schema"]["instance_checks"]
    assert {entry["source_class"] for entry in checks} == set(SOURCES)
    checks = [*checks, comparison["composition_schema"]["namespace_instance_check"]]
    for check in checks:
        assert check["status"] == "no_violations_reported"
        assert check["violations"] == []
    for key, value in _walk_mapping(comparison):
        if key in {"status", "result"}:
            assert str(value).lower() not in {"accepted", "pass"}
    assert _workspace_files(specimen.root) == before


def test_forbidden_and_composition_identity_checks_are_separately_unresolved(specimen):
    def declare_forbidden(doc):
        profile = next(p for p in doc["projection_profiles"] if p["id"] == PROJECTION)
        profile["forbidden"] = ["synthetic_category_without_a_bound_criterion"]

    specimen.edit("projection_profiles.yaml", declare_forbidden)
    for filename in ("lifecycle.yaml", "invariants.yaml"):
        specimen.edit(
            filename,
            lambda doc: doc["witness"]["items"][0].update(id="same-cross-source-id"),
        )
    # The first records now have the same selected identity but different selected
    # content. This diagnostic neither evaluates a forbidden criterion nor runs a
    # composition verifier, so it must not assert a collision PASS or fail as if it did.
    lifecycle = _read_yaml(specimen.root / SOURCES["lifecycle"]["path"])
    invariants = _read_yaml(specimen.root / SOURCES["invariants"]["path"])
    assert (
        lifecycle["witness"]["items"][0]["id"]
        == invariants["witness"]["items"][0]["id"]
    )
    assert (
        lifecycle["witness"]["items"][0]["shared"]
        != invariants["witness"]["items"][0]["shared"]
    )
    before = _workspace_files(specimen.root)
    report = _inspect(specimen)
    codes = {item["code"]: item for item in report["unresolved"]}
    forbidden = "profile_forbidden_criteria_not_evaluated"
    collision = "composition_identity_conflicts_not_evaluated"
    assert forbidden != collision
    assert forbidden in codes and collision in codes
    assert "not evaluated" in codes[forbidden]["reason"].lower()
    assert "not evaluated" in codes[collision]["reason"].lower()
    assert report["status"] == "unknown"
    assert report["canonical"] is False
    for key, value in _walk_mapping(report["comparison"]):
        if key in {"status", "result"}:
            assert str(value).lower() not in {"pass", "equivalent", "accepted"}
    assert _workspace_files(specimen.root) == before


@pytest.mark.parametrize("selector", ["$", "$.schema"])
def test_output_marker_collision_is_unknown_and_never_changes_selected_data(
    specimen, selector
):
    _register_synthetic_schemas(specimen)
    _set_lifecycle_selectors(specimen, [selector])
    source = _read_yaml(specimen.root / SOURCES["lifecycle"]["path"])
    selected = source if selector == "$" else {"schema": source["schema"]}
    assert selected["schema"] != PROJECTION_SCHEMA
    before = _workspace_files(specimen.root)

    report = _inspect(specimen)
    assert report["status"] == "unknown"
    entry = _source_map(report)["lifecycle"]
    assert entry["selected_payload_digest"] == _digest(selected)
    assert entry["observed_top_level_keys"] == sorted(selected)
    checks = report["comparison"]["projection_schema"]["instance_checks"]
    check = next(item for item in checks if item["source_class"] == "lifecycle")
    assert check["status"] == "unknown"
    assert check["reason"] == "output_schema_marker_collides_with_selected_schema_field"
    assert _workspace_files(specimen.root) == before


def test_wildcard_coverage_does_not_disclose_unselected_record_identifiers(specimen):
    private_ids = (
        "private-record-with-value-8472",
        "private-record-missing-value-6193",
    )

    def privatize(doc):
        for record, identifier in zip(
            doc["witness"]["items"], private_ids, strict=True
        ):
            record["id"] = identifier

    specimen.edit("lifecycle.yaml", privatize)
    selector = "$.witness.items[*].only_lifecycle"
    _set_lifecycle_selectors(specimen, [selector])
    before = _workspace_files(specimen.root)
    report = _inspect(specimen)
    entry = _source_map(report)["lifecycle"]
    assert entry["selection_coverage"] == [
        {
            "selector": selector,
            "status": "resolved",
            "records_lacking_selection_count": 1,
        }
    ]
    assert entry["selected_payload_digest"] == _digest(
        {"witness": {"items": [{"only_lifecycle": "selected"}]}}
    )
    encoded = json.dumps(report, sort_keys=True)
    assert all(identifier not in encoded for identifier in private_ids)
    assert _workspace_files(specimen.root) == before


def test_unresolved_wildcard_error_discloses_only_the_missing_count(specimen):
    selector = "$.witness.items[*].absent_from_every_record"
    _set_lifecycle_selectors(specimen, [selector])
    before = _workspace_files(specimen.root)
    with pytest.raises(SemanticCompilerError) as caught:
        _inspect(specimen)
    assert caught.value.code == "INVALID_PROFILE"
    assert caught.value.diagnostics["selector"] == selector
    assert caught.value.diagnostics["records_lacking_selection_count"] == 2
    assert "records_lacking_selection" not in caught.value.diagnostics
    error_text = str(caught.value) + json.dumps(caught.value.diagnostics)
    assert all(item["id"] not in error_text for item in SOURCES["lifecycle"]["items"])
    assert _workspace_files(specimen.root) == before


@pytest.mark.parametrize(
    "bad_value",
    [
        pytest.param({1: "integer key"}, id="integer-mapping-key"),
        pytest.param(
            {1: "would be lost", "1": "would shadow"}, id="key-normalization-collision"
        ),
        pytest.param(float("nan"), id="nan"),
        pytest.param(float("inf"), id="positive-infinity"),
        pytest.param(float("-inf"), id="negative-infinity"),
        pytest.param(datetime.date(2024, 1, 2), id="yaml-date"),
        pytest.param(b"binary-yaml", id="yaml-binary"),
        pytest.param({"set-member"}, id="yaml-set"),
    ],
)
def test_selected_non_json_yaml_fails_typed_instead_of_normalizing(specimen, bad_value):
    specimen.edit("lifecycle.yaml", lambda doc: doc["witness"].update(bad=bad_value))
    _set_lifecycle_selectors(specimen, ["$.witness.bad"])
    before = _workspace_files(specimen.root)
    with pytest.raises(UnknownSemanticOperator) as caught:
        _inspect(specimen)
    assert caught.value.code == "UNKNOWN_SEMANTIC_OPERATOR"
    assert _workspace_files(specimen.root) == before


def test_source_observations_do_not_leak_between_namespaces(specimen):
    first = _source_map(_inspect(specimen))
    assert (
        first["lifecycle"]["selected_payload_digest"]
        != first["invariants"]["selected_payload_digest"]
    )

    # Alter only an unselected value: source bytes must change, selected data must not.
    specimen.edit(
        "lifecycle.yaml",
        lambda doc: doc["witness"]["items"][0].update(not_selected="different"),
    )
    unselected_change = _source_map(_inspect(specimen))
    assert (
        unselected_change["lifecycle"]["source_digest"]
        != first["lifecycle"]["source_digest"]
    )
    assert (
        unselected_change["lifecycle"]["selected_payload_digest"]
        == first["lifecycle"]["selected_payload_digest"]
    )
    assert unselected_change["invariants"] == first["invariants"]

    # A selected numeric field changes only its own class, never the same-named
    # string field or observations of the other class.
    specimen.edit(
        "lifecycle.yaml", lambda doc: doc["witness"]["items"][0].update(shared=99)
    )
    selected_change = _source_map(_inspect(specimen))
    assert (
        selected_change["lifecycle"]["selected_payload_digest"]
        != first["lifecycle"]["selected_payload_digest"]
    )
    assert selected_change["invariants"] == first["invariants"]
    expected = {
        "artifact_id": SOURCES["lifecycle"]["artifact_id"],
        "witness": {
            "items": [
                {**SOURCES["lifecycle"]["items"][0], "shared": 99},
                SOURCES["lifecycle"]["items"][1],
            ]
        },
    }
    assert selected_change["lifecycle"]["selected_payload_digest"] == _digest(expected)


def test_dirty_and_advanced_workspace_cannot_override_pinned_objects(specimen):
    old_revision = specimen.revision
    before = _inspect(specimen, old_revision)
    specimen.edit(
        "lifecycle.yaml", lambda doc: doc["witness"]["items"][0].update(shared=999)
    )
    new_revision = specimen.revision
    latest = _inspect(specimen, new_revision)
    assert new_revision != old_revision
    assert latest["authority"]["revision"] == new_revision
    assert (
        _source_map(latest)["lifecycle"]["selected_payload_digest"]
        != _source_map(before)["lifecycle"]["selected_payload_digest"]
    )

    for name in (
        "lifecycle.yaml",
        "projection_profiles.yaml",
        "composition_profiles.yaml",
    ):
        (specimen.root / "semantics" / name).write_text(
            "dirty: [not valid yaml\n", encoding="utf-8"
        )
    workspace = _workspace_files(specimen.root)
    assert _inspect(specimen, old_revision) == before
    assert _inspect(specimen, new_revision) == latest
    assert _workspace_files(specimen.root) == workspace


@pytest.mark.parametrize(
    "selector",
    ["$..witness", "$.witness.no_such_field", "$.witness.items[0]"],
)
def test_invalid_or_unresolved_selectors_fail_closed(specimen, selector):
    def break_selector(doc):
        profile = next(p for p in doc["projection_profiles"] if p["id"] == PROJECTION)
        profile["sources"]["lifecycle"]["selectors"].append(selector)

    specimen.edit("projection_profiles.yaml", break_selector)
    before = _workspace_files(specimen.root)
    with pytest.raises(SemanticCompilerError) as caught:
        _inspect(specimen)
    assert caught.value.code == "INVALID_PROFILE"
    assert caught.value.diagnostics.get("selector") == selector
    assert _workspace_files(specimen.root) == before


def test_projection_composition_mismatch_fails_closed(specimen):
    # Both projection references exist; the declared relationship alone is wrong.
    def mismatch(doc):
        profile = next(p for p in doc["profiles"] if p["id"] == COMPOSITION)
        profile["composes"]["projection_profile"] = GAR

    specimen.edit("composition_profiles.yaml", mismatch)
    before = _workspace_files(specimen.root)
    with pytest.raises(SemanticCompilerError):
        _inspect(specimen)
    assert _workspace_files(specimen.root) == before


@pytest.mark.parametrize(
    ("projection", "composition"),
    [
        ("l9.projection/not-admitted@1", COMPOSITION),
        (PROJECTION, "l9.compose/not-admitted@1"),
        (COMPOSITION, PROJECTION),
    ],
)
def test_missing_or_wrong_kind_of_profile_fails_closed(
    specimen, projection, composition
):
    before = _workspace_files(specimen.root)
    with pytest.raises(SemanticCompilerError):
        _inspect(specimen, projection=projection, composition=composition)
    assert _workspace_files(specimen.root) == before


def test_cli_two_independent_runs_are_byte_deterministic_unknown_and_read_only(
    specimen,
):
    before = _workspace_files(specimen.root.parent)
    expected = _inspect(specimen)
    first = _cli(specimen)
    second = _cli(specimen)
    assert first.returncode == second.returncode == 3, (first.stderr, second.stderr)
    for completed in (first, second):
        parsed = yaml.safe_load(completed.stdout)
        assert isinstance(parsed, dict)
        assert set(parsed) == set(expected) | {"compiler"}
        for key in set(expected) - {"unresolved"}:
            assert parsed[key] == expected[key]
        assert all(item in parsed["unresolved"] for item in expected["unresolved"])
        assert parsed["compiler"] == {
            "revision": COMPILER_REVISION,
            "revision_basis": "caller_asserted",
        }
        assert parsed["compiler"]["revision"] != parsed["authority"]["revision"]
        assert any(
            item.get("code") == "compiler_revision_not_independently_verified"
            for item in parsed["unresolved"]
        )
        assert parsed["status"] == "unknown"
        assert parsed["canonical"] is False
    assert first.stdout.encode() == second.stdout.encode()
    assert _workspace_files(specimen.root.parent) == before


@pytest.mark.parametrize(
    "revision", ["", "abc", "a" * 39, "a" * 41, "A" * 40, "g" * 40]
)
def test_cli_rejects_invalid_compiler_revision(specimen, revision):
    before = _workspace_files(specimen.root)
    completed = _cli(specimen, compiler_revision=revision)
    assert completed.returncode == 2, (completed.stdout, completed.stderr)
    assert _workspace_files(specimen.root) == before

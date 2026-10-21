import shutil
from pathlib import Path

import yaml

from l9_semantic_compiler.selfhost.reconcile import reconcile


def _repo_copy(tmp_path):
    for n in (
        "product-topology.yaml",
        "repository-spec.yaml",
        "workflow-spec.yaml",
        "README.md",
        "semantics.lock.yaml",
    ):
        shutil.copy(n, tmp_path / n)
    shutil.copytree("profiles", tmp_path / "profiles")
    shutil.copytree("authority", tmp_path / "authority")
    shutil.copytree("contracts", tmp_path / "contracts")
    shutil.copytree("src", tmp_path / "src")
    shutil.copytree("tests", tmp_path / "tests")


def test_repository_projections_are_generic_compiler_outputs(tmp_path):
    _repo_copy(tmp_path)
    reconcile(tmp_path)
    architecture = yaml.safe_load((tmp_path / ".l9/architecture.yaml").read_text())
    ownership = yaml.safe_load((tmp_path / ".l9/ownership.yaml").read_text())
    assert architecture["schema"] == "l9.generated-architecture-projection/v1"
    assert architecture["product"]["id"] == "l9.semantic-compiler"
    assert (
        architecture["_l9_projection_metadata"]["projection_profile_ref"]
        == "l9.binding/repository-architecture@1"
    )
    assert ownership["semantic_owner"] == "Quantum-L9/l9-semantic-compiler"
    assert (
        ownership["_l9_projection_metadata"]["projection_profile_ref"]
        == "l9.binding/repository-ownership@1"
    )


def test_readme_unowned_bytes_survive_owned_region_recompile(tmp_path):
    _repo_copy(tmp_path)
    reconcile(tmp_path)
    p = tmp_path / "README.md"
    text = p.read_text()
    marker = "## Repository layout"
    assert marker in text
    tail = text[text.index(marker) :]
    p.write_text(text.replace(tail, tail + "\nLOCAL HUMAN NOTE\n"))
    result = reconcile(tmp_path)
    assert "LOCAL HUMAN NOTE" in p.read_text()
    assert "README.md" not in result.changed


# ---------------------------------------------------------------------------------------------
# Canonical projection and composition (l9.compiler/projection-engine@1,
# l9.compiler/composition-engine@1) over exact Quantum-L9/.github bytes.

import hashlib
import json
import subprocess

import pytest

from l9_semantic_compiler.cli import main
from l9_semantic_compiler.engine.canonical import digest
from l9_semantic_compiler.engine.compiler import (
    CompositionRequest,
    ProjectionRequest,
    SemanticCompiler,
    load_artifact_file,
)
from l9_semantic_compiler.engine.errors import SemanticCompilerError
from l9_semantic_compiler.engine.receipts import validate_receipt_document
from l9_semantic_compiler.engine.registry import CanonicalAuthority
from l9_semantic_compiler.engine.selectors import select, select_records
from l9_semantic_compiler.passes import projection as projection_pass
from l9_semantic_compiler.passes.validate import schema_violations

SPECIMEN = Path(__file__).parent / "specimens" / "github-semantics-f9993ed1"
REPOSITORY = "Quantum-L9/.github"
GAR = "l9.projection/gar-architecture-observer@1"
REPO_OPS = "l9.projection/repository-operations-compiler@1"
CONSUMER_VIEW = "l9.compose/consumer-view@1"
GAR_SOURCES = [
    "l9.source/vocabulary@1",
    "l9.source/invariants@1",
    "l9.source/contracts@1",
    "l9.source/capabilities@1",
    "l9.source/architecture-patterns@1",
    "l9.source/authority-model@1",
    "l9.source/lifecycle@1",
]


def _git(root, *args):
    return subprocess.run(
        [
            "git",
            "-C",
            str(root),
            "-c",
            "user.name=specimen",
            "-c",
            "user.email=specimen@invalid",
            *args,
        ],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()


class Authority:
    """A temporary git repository holding the specimen bytes, so revisions are real commits."""

    def __init__(self, root: Path):
        self.root = root
        shutil.copytree(SPECIMEN / "semantics", root / "semantics")
        _git(root, "init", "-q")
        self.commit("specimen of Quantum-L9/.github at f9993ed1")

    def commit(self, message: str) -> str:
        _git(self.root, "add", "-A")
        _git(self.root, "commit", "-q", "--allow-empty", "-m", message)
        self.revision = _git(self.root, "rev-parse", "HEAD")
        return self.revision

    def edit(self, name: str, mutate) -> str:
        path = self.root / "semantics" / name
        document = yaml.safe_load(path.read_text())
        mutate(document)
        path.write_text(yaml.safe_dump(document, sort_keys=False))
        return self.commit(f"edit {name}")

    def spec(self, revision: str | None = None) -> dict:
        return {
            "repository": REPOSITORY,
            "root": str(self.root),
            "revision": revision or self.revision,
        }

    def open(self, revision: str | None = None) -> CanonicalAuthority:
        return CanonicalAuthority(
            self.root, revision or self.revision, repository=REPOSITORY
        )

    def projection_request(
        self, profile: str, out: Path, revision: str | None = None
    ) -> dict:
        pins = projection_pass.projection_coordinates(self.open(revision), profile)
        return {
            "schema": "l9.semantic-projection-request/v1",
            "authority": self.spec(revision),
            "projection_profile": pins["projection_profile"],
            "sources": pins["sources"],
            "output_root": str(out),
        }

    def composition_request(
        self,
        components,
        out: Path,
        revision: str | None = None,
        profile: str = CONSUMER_VIEW,
    ) -> dict:
        resolved = self.open(revision).resolve_profile(profile)
        return {
            "schema": "l9.semantic-composition-request/v1",
            "authority": self.spec(revision),
            "composition_profile": {"ref": resolved.ref, "digest": resolved.digest},
            "components": [str(c) for c in components],
            "output_root": str(out),
        }


@pytest.fixture
def authority(tmp_path):
    return Authority(tmp_path / "authority")


def _project(authority, profile, out, revision=None):
    return SemanticCompiler().project(
        ProjectionRequest.from_dict(
            authority.projection_request(profile, out, revision)
        )
    )


def _compose(authority, components, out, revision=None, profile=CONSUMER_VIEW):
    return SemanticCompiler().compose(
        CompositionRequest.from_dict(
            authority.composition_request(components, out, revision, profile)
        )
    )


def _fails(code, criterion, fn, *args, **kwargs):
    with pytest.raises(SemanticCompilerError) as caught:
        fn(*args, **kwargs)
    assert caught.value.code == code, (
        caught.value.code,
        str(caught.value),
        caught.value.diagnostics,
    )
    if criterion is not None:
        assert caught.value.diagnostics.get("criterion") == criterion, (
            caught.value.diagnostics
        )
    return caught.value


def _rewrite(path: Path, mutate, *, redigest: bool) -> dict:
    document = load_artifact_file(path)
    mutate(document)
    if redigest:
        field = (
            "projection_digest"
            if "projection_digest" in document
            else "composition_digest"
        )
        document[field] = projection_pass.envelope_digest(document, field)
    path.write_text(json.dumps(document))
    return document


def _source(authority, name):
    return yaml.safe_load((authority.root / "semantics" / name).read_text())


# -- positive acceptance ----------------------------------------------------------------------


def test_specimen_bytes_are_the_recorded_canonical_bytes():
    manifest = yaml.safe_load((SPECIMEN / "SPECIMEN.yaml").read_text())
    assert (
        manifest["provenance"]["source_revision"]
        == "f9993ed19a07cc3a2cd3f6b512be7573f1fa897e"
    )
    for rel, expected in manifest["files"].items():
        raw = (SPECIMEN / rel).read_bytes()
        assert "sha256:" + hashlib.sha256(raw).hexdigest() == expected, rel


def test_gar_profile_compiles_one_canonical_artifact_per_declared_source(
    authority, tmp_path
):
    result = _project(authority, GAR, tmp_path / "out")
    assert result.status == "succeeded" and result.operation == "projection"
    assert [
        load_artifact_file(e.path)["source_ref"] for e in result.artifacts
    ] == GAR_SOURCES
    registry = {
        s["id"]: s["path"]
        for s in _source(authority, "canonical_sources.yaml")["sources"]
    }
    schema = yaml.safe_load(
        (authority.root / "semantics/projection_artifact.schema.yaml").read_text()
    )
    for emitted in result.artifacts:
        artifact = load_artifact_file(emitted.path)
        assert set(artifact) == {
            "schema",
            "source_ref",
            "source_digest",
            "projection_profile_ref",
            "projection_profile_digest",
            "payload",
            "projection_digest",
            "generated_by",
        }
        assert schema_violations(artifact, schema) == []
        raw = (authority.root / registry[artifact["source_ref"]]).read_bytes()
        assert artifact["source_digest"] == "sha256:" + hashlib.sha256(raw).hexdigest()
        assert artifact["projection_profile_ref"] == GAR
        assert artifact["projection_digest"] == emitted.digest
        assert "_l9_projection_metadata" not in artifact["payload"]
        assert emitted.ref == f"{GAR}#{artifact['source_ref']}"


def test_selection_preserves_each_source_record_atomically(authority, tmp_path):
    result = _project(authority, GAR, tmp_path / "out")
    by_source = {
        load_artifact_file(e.path)["source_ref"]: load_artifact_file(e.path)["payload"]
        for e in result.artifacts
    }
    selected = [
        "id",
        "class",
        "purpose",
        "preconditions",
        "guarantees",
        "forbidden",
        "compatible_with",
        "common_examples",
    ]
    source_patterns = _source(authority, "architecture_patterns.yaml")["patterns"]
    projected = by_source["l9.source/architecture-patterns@1"]["patterns"]
    assert [p["id"] for p in projected] == [p["id"] for p in source_patterns]
    for record, original in zip(projected, source_patterns, strict=True):
        assert record == {k: original[k] for k in selected if k in original}
    # Heterogeneous records: absent fields are absent, never invented or shifted between records.
    lacking = [p["id"] for p in source_patterns if "preconditions" not in p]
    assert lacking and all(
        "preconditions" not in p for p in projected if p["id"] in lacking
    )
    # The legacy value selector returns parallel arrays that cannot carry that identity.
    assert len(select({"patterns": source_patterns}, "$.patterns[*].id")) == len(
        source_patterns
    )
    with pytest.raises(SemanticCompilerError):
        select({"patterns": source_patterns}, "$.patterns[*].preconditions")
    invariant = [
        i
        for i in by_source["l9.source/invariants@1"]["invariants"]
        if i["id"] == "INV-VALIDATION-MONOTONICITY"
    ]
    assert invariant and "owner" not in invariant[0]
    # The canonical capability catalog admits no entries at this revision; the empty set is projected as such.
    assert by_source["l9.source/capabilities@1"]["capabilities"] == []
    assert by_source["l9.source/vocabulary@1"] == {
        "terms": {
            k: v
            for k, v in _source(authority, "vocabulary.yaml")["terms"].items()
            if k
            in {
                "projection",
                "derivation",
                "synthesis",
                "binding",
                "lowering",
                "rendering",
                "semantic_owner",
                "provider",
                "harvest",
                "globalization_candidate",
                "admission",
                "provenance",
            }
        }
    }


def test_structurally_different_admitted_profile_compiles_through_the_same_engine(
    authority, tmp_path
):
    result = _project(authority, REPO_OPS, tmp_path / "out")
    payloads = {
        load_artifact_file(e.path)["source_ref"]: load_artifact_file(e.path)["payload"]
        for e in result.artifacts
    }
    irs = _source(authority, "ir_catalog.yaml")["irs"]
    wanted = {"l9.repository-operations-ir/v1", "l9.target-ir/v1"}
    assert payloads["l9.source/ir-catalog@1"]["irs"] == [
        ir for ir in irs if ir["id"] in wanted
    ]
    assert set(payloads["l9.source/artifact-model@1"]["artifacts"]) == {
        "compiled_artifact",
        "receipt",
    }
    assert [
        t["id"] for t in payloads["l9.source/technology-capabilities@1"]["technologies"]
    ] == ["python", "toml", "makefile"]


def test_gar_consumer_view_composes_the_verified_projections(authority, tmp_path):
    out = tmp_path / "out"
    projected = _project(authority, GAR, out)
    composed = _compose(authority, [e.path for e in projected.artifacts], out)
    view = composed.artifacts[0]
    document = load_artifact_file(view.path)
    schema = yaml.safe_load(
        (authority.root / "semantics/composed_projection.schema.yaml").read_text()
    )
    assert schema_violations(document, schema) == []
    assert set(document) == {
        "schema",
        "composition_profile",
        "components",
        "payload",
        "composition_digest",
    }
    assert document["composition_profile"]["ref"] == CONSUMER_VIEW
    assert document["components"] == [
        {"projection_ref": e.ref, "projection_digest": e.digest}
        for e in projected.artifacts
    ]
    merged = {}
    for e in projected.artifacts:
        merged.update(load_artifact_file(e.path)["payload"])
    assert document["payload"] == merged
    assert view.ref == f"{CONSUMER_VIEW}#{GAR}"
    receipt = load_artifact_file(view.receipt_path)
    validate_receipt_document(receipt, expected_subject_ref=view.ref)
    assert receipt["operation"] == "composition"
    assert receipt["inputs"] == [
        {"ref": e.ref, "digest": e.digest} for e in projected.artifacts
    ]


def test_receipts_bind_exact_inputs_profile_output_and_governing_revision(
    authority, tmp_path
):
    result = _project(authority, GAR, tmp_path / "out")
    receipt_schema = yaml.safe_load(
        (authority.root / "semantics/compiler_receipt.schema.yaml").read_text()
    )
    for emitted in result.artifacts:
        receipt = load_artifact_file(emitted.receipt_path)
        artifact = load_artifact_file(emitted.path)
        assert schema_violations(receipt, receipt_schema) == []
        validate_receipt_document(receipt, expected_subject_ref=emitted.ref)
        assert receipt["operation"] == "projection"
        assert receipt["inputs"][0]["ref"] == artifact["source_ref"]
        assert receipt["inputs"][0]["digest"] == artifact["source_digest"]
        assert receipt["inputs"][0]["revision"] == authority.revision
        assert receipt["profile"] == {
            "ref": GAR,
            "digest": artifact["projection_profile_digest"],
        }
        assert receipt["output"] == {
            "ref": emitted.ref,
            "digest": artifact["projection_digest"],
        }
        governing = receipt["governing_coordinates"]
        assert (
            governing["repository"] == REPOSITORY
            and governing["revision"] == authority.revision
        )
        assert governing["engine_contract"]["ref"] == "l9.compiler/projection-engine@1"
        criteria = receipt["verification_basis"]["criteria"]
        for name in (
            "envelope_schema",
            "projection_digest",
            "profile_currentness",
            "source_identity",
            "source_currentness",
            "selection_equivalence",
            "delivered_bytes",
        ):
            assert criteria[name]["status"] == "pass", name
        assert criteria["delivered_bytes"]["content_digest"] == emitted.content_digest


def test_unresolved_required_criteria_keep_the_result_out_of_pass(authority, tmp_path):
    # At f9993ed1 no artifact schema defines l9.projection.gar-architecture-observer/v1 and the
    # profile's forbidden categories have no mechanical criterion: the honest result is unknown.
    result = _project(authority, GAR, tmp_path / "out")
    assert result.result == "unknown"
    for emitted in result.artifacts:
        receipt = load_artifact_file(emitted.receipt_path)
        assert receipt["result"] == "unknown"
        basis = receipt["verification_basis"]
        assert basis["coverage"] == "incomplete"
        assert "payload_schema" in basis["unresolved_criteria"]
        assert basis["criteria"]["payload_schema"]["status"] == "unresolved"
        assert {
            c
            for c in basis["unresolved_criteria"]
            if c.startswith("declared_constraint:forbidden:")
        }
    composed = _compose(authority, [e.path for e in result.artifacts], tmp_path / "out")
    assert composed.result == "unknown"
    receipt = load_artifact_file(composed.artifacts[0].receipt_path)
    assert (
        receipt["result"] == "unknown"
        and "payload_schema" in receipt["verification_basis"]["unresolved_criteria"]
    )


def test_result_is_pass_only_when_every_criterion_is_satisfied(authority, tmp_path):
    def add_profile(doc):
        doc["projection_profiles"].append(
            {
                "id": "l9.projection/witness-complete@1",
                "class": "consumer",
                "consumer": "witness",
                "purpose": "complete witness",
                "sources": {
                    "lifecycle": {"selectors": ["$.lifecycles.harvest_packet"]}
                },
                "output": {"schema": "l9.projection.witness-complete/v1"},
            }
        )

    authority.edit("projection_profiles.yaml", add_profile)
    (authority.root / "semantics/witness_payload.schema.yaml").write_text(
        yaml.safe_dump(
            {
                "schema": "l9.schema-definition/v1",
                "artifact_id": "l9.schema/witness-complete@1",
                "canonical": True,
                "type": "object",
                "required": ["lifecycles"],
                "properties": {
                    "schema": {"const": "l9.projection.witness-complete/v1"},
                    "lifecycles": {"type": "object"},
                },
            }
        )
    )
    authority.edit(
        "generic_compiler_manifest.yaml",
        lambda d: d["requires"]["artifact_schemas"].append(
            "witness_payload.schema.yaml"
        ),
    )
    result = _project(authority, "l9.projection/witness-complete@1", tmp_path / "out")
    receipt = load_artifact_file(result.artifacts[0].receipt_path)
    assert result.result == "pass" and receipt["result"] == "pass"
    assert receipt["verification_basis"]["coverage"] == "complete"
    assert (
        receipt["verification_basis"]["criteria"]["payload_schema"]["status"] == "pass"
    )


def test_equal_frozen_inputs_replay_byte_identically(authority, tmp_path):
    first = _project(authority, GAR, tmp_path / "a")
    second = _project(authority, GAR, tmp_path / "b")
    for left, right in zip(first.artifacts, second.artifacts, strict=True):
        assert left.path.read_bytes() == right.path.read_bytes()
        assert left.receipt.receipt_digest == right.receipt.receipt_digest
    again = _project(authority, GAR, tmp_path / "a")
    assert not any(e.rewritten for e in again.artifacts)
    assert [e.receipt.receipt_digest for e in again.artifacts] == [
        e.receipt.receipt_digest for e in first.artifacts
    ]
    # The replay is not a shortcut: every criterion was re-evaluated against the authority.
    assert all(
        load_artifact_file(e.receipt_path)["verification_basis"]["criteria"][
            "selection_equivalence"
        ]["status"]
        == "pass"
        for e in again.artifacts
    )
    view_a = _compose(authority, [e.path for e in first.artifacts], tmp_path / "a")
    view_b = _compose(authority, [e.path for e in second.artifacts], tmp_path / "b")
    assert (
        view_a.artifacts[0].path.read_bytes() == view_b.artifacts[0].path.read_bytes()
    )


def test_projection_reads_the_exact_revision_not_the_working_tree(authority, tmp_path):
    committed = (authority.root / "semantics/lifecycle.yaml").read_bytes()
    loose = _project(authority, GAR, tmp_path / "loose")
    (authority.root / "semantics/lifecycle.yaml").write_text("schema: dirty\n")
    result = _project(authority, GAR, tmp_path / "out")
    lifecycle = next(
        load_artifact_file(e.path)
        for e in result.artifacts
        if e.ref.endswith("lifecycle@1")
    )
    assert (
        lifecycle["source_digest"] == "sha256:" + hashlib.sha256(committed).hexdigest()
    )
    # Packed and delta-compressed objects resolve to the same exact bytes as loose objects.
    (authority.root / "semantics/lifecycle.yaml").write_bytes(committed)
    authority.edit(
        "lifecycle.yaml",
        lambda d: d["lifecycles"]["harvest_packet"].update({"witness": "delta"}),
    )
    _git(authority.root, "repack", "-adq", "--depth=50", "--window=50")
    _git(authority.root, "prune-packed")
    assert not list((authority.root / ".git/objects").glob("[0-9a-f][0-9a-f]/*"))
    packed = _project(
        authority, GAR, tmp_path / "packed", revision=loose_revision(authority)
    )
    assert [e.path.read_bytes() for e in packed.artifacts] == [
        e.path.read_bytes() for e in loose.artifacts
    ]


def loose_revision(authority):
    return _git(authority.root, "rev-list", "--max-parents=0", "HEAD")


def test_authority_object_store_rejects_non_commit_revisions(authority):
    tree = _git(authority.root, "rev-parse", "HEAD^{tree}")
    _fails(
        "UNRESOLVED_REFERENCE",
        None,
        CanonicalAuthority,
        authority.root,
        tree,
        repository=REPOSITORY,
    )
    _fails(
        "UNRESOLVED_REFERENCE",
        None,
        CanonicalAuthority,
        authority.root.parent,
        authority.revision,
        repository=REPOSITORY,
    )


def test_material_source_change_invalidates_affected_projections_only(
    authority, tmp_path
):
    first = _project(authority, GAR, tmp_path / "out")
    authority.edit(
        "lifecycle.yaml",
        lambda d: d["lifecycles"]["harvest_packet"].update({"witness": "changed"}),
    )
    second = _project(authority, GAR, tmp_path / "out")
    changed = {e.ref for e in second.artifacts if e.rewritten}
    assert changed == {f"{GAR}#l9.source/lifecycle@1"}
    assert {e.ref: e.digest for e in first.artifacts} != {
        e.ref: e.digest for e in second.artifacts
    }


def test_cli_projects_composes_and_verifies_through_the_public_interface(
    authority, tmp_path, capsys
):
    out = tmp_path / "out"
    request = tmp_path / "project.yaml"
    request.write_text(yaml.safe_dump(authority.projection_request(GAR, out)))
    assert main(["project", str(request)]) == 3  # produced, but not a complete PASS
    summary = yaml.safe_load(capsys.readouterr().out)
    assert summary["result"] == "unknown" and len(summary["artifacts"]) == 7
    compose = tmp_path / "compose.yaml"
    compose.write_text(
        yaml.safe_dump(
            authority.composition_request(
                [a["path"] for a in summary["artifacts"]], out
            )
        )
    )
    assert main(["compose", str(compose)]) == 3
    view = yaml.safe_load(capsys.readouterr().out)["artifacts"][0]
    assert view["ref"] == f"{CONSUMER_VIEW}#{GAR}"
    args = [
        "--authority-root",
        str(authority.root),
        "--revision",
        authority.revision,
        "--repository",
        REPOSITORY,
    ]
    assert (
        main(
            ["verify-projection", "--artifact", summary["artifacts"][0]["path"], *args]
        )
        == 3
    )
    capsys.readouterr()
    assert main(["projection-coordinates", "--profile", GAR, *args]) == 0
    assert yaml.safe_load(capsys.readouterr().out)["projection_profile"]["ref"] == GAR


# -- negative acceptance ----------------------------------------------------------------------


def test_missing_and_unsupported_selectors_fail_closed(authority, tmp_path):
    def broken(selector):
        def mutate(doc):
            profile = next(p for p in doc["projection_profiles"] if p["id"] == GAR)
            profile["sources"]["vocabulary"]["selectors"].append(selector)

        return mutate

    authority.edit("projection_profiles.yaml", broken("$.terms.no_such_term"))
    error = _fails("INVALID_PROFILE", None, _project, authority, GAR, tmp_path / "out")
    assert error.diagnostics["selector"] == "$.terms.no_such_term"
    assert not (tmp_path / "out").exists()
    for unsupported in (
        "$..terms",
        "$.terms[0]",
        "terms.projection",
        "$.terms.projection | x",
    ):
        assert _fails(
            "INVALID_PROFILE", None, select_records, {"terms": {}}, [unsupported]
        )
    assert _fails(
        "INVALID_PROFILE",
        None,
        select_records,
        {"items": [{"a": 1}]},
        ['$.items[?(@.a=="2")]'],
    )


def test_wrong_source_digest_is_refused(authority, tmp_path):
    request = authority.projection_request(GAR, tmp_path / "out")
    request["sources"][2]["digest"] = "sha256:" + "0" * 64
    error = _fails(
        "REVISION_MISMATCH",
        "source_digest",
        SemanticCompiler().project,
        ProjectionRequest.from_dict(request),
    )
    assert error.diagnostics["ref"] == "l9.source/contracts@1"


def test_wrong_profile_digest_and_inexact_source_pins_are_refused(authority, tmp_path):
    request = authority.projection_request(GAR, tmp_path / "out")
    bad = dict(request, projection_profile={"ref": GAR, "digest": "sha256:" + "1" * 64})
    _fails(
        "REVISION_MISMATCH",
        "profile_digest",
        SemanticCompiler().project,
        ProjectionRequest.from_dict(bad),
    )
    missing = dict(request, sources=request["sources"][:-1])
    _fails(
        "INVALID_REQUEST",
        None,
        SemanticCompiler().project,
        ProjectionRequest.from_dict(missing),
    )
    extra = dict(
        request,
        sources=[
            *request["sources"],
            {"ref": "l9.source/ir-catalog@1", "digest": "sha256:" + "2" * 64},
        ],
    )
    _fails(
        "INVALID_REQUEST",
        None,
        SemanticCompiler().project,
        ProjectionRequest.from_dict(extra),
    )
    unknown = dict(
        request,
        projection_profile={
            "ref": "l9.projection/not-admitted@1",
            "digest": "sha256:" + "3" * 64,
        },
    )
    _fails(
        "UNRESOLVED_REFERENCE",
        None,
        SemanticCompiler().project,
        ProjectionRequest.from_dict(unknown),
    )


def test_unresolvable_ambiguous_or_non_projectable_sources_fail_closed(
    authority, tmp_path
):
    def external_class(doc):
        profile = next(p for p in doc["projection_profiles"] if p["id"] == GAR)
        profile["sources"]["conformance_profiles"] = {"selectors": ["$"]}

    authority.edit("projection_profiles.yaml", external_class)
    _fails(
        "UNRESOLVED_REFERENCE",
        None,
        projection_pass.projection_coordinates,
        authority.open(),
        GAR,
    )
    other = Authority(tmp_path / "ambiguous")
    other.edit(
        "canonical_sources.yaml",
        lambda d: d["sources"].append(
            dict(d["sources"][0], id="l9.source/vocabulary-twin@1")
        ),
    )
    _fails(
        "AMBIGUOUS_SEMANTICS",
        None,
        projection_pass.projection_coordinates,
        other.open(),
        GAR,
    )
    third = Authority(tmp_path / "forbidden")
    third.edit(
        "canonical_sources.yaml",
        lambda d: d["sources"][0].update({"projection_allowed": False}),
    )
    _fails(
        "INVALID_PROFILE",
        None,
        projection_pass.projection_coordinates,
        third.open(),
        GAR,
    )


def test_undeclared_transformations_and_engine_steps_are_unsupported(
    authority, tmp_path
):
    def reshape(doc):
        next(p for p in doc["projection_profiles"] if p["id"] == GAR)["reshape"] = {
            "flatten": True
        }

    authority.edit("projection_profiles.yaml", reshape)
    _fails(
        "UNKNOWN_SEMANTIC_OPERATOR",
        None,
        projection_pass.projection_coordinates,
        authority.open(),
        GAR,
    )
    other = Authority(tmp_path / "engine")
    other.edit(
        "projection_engine_contract.yaml",
        lambda d: d["pipeline"].insert(5, "derive_consequences"),
    )
    request = other.projection_request(GAR, tmp_path / "out")
    _fails(
        "UNKNOWN_SEMANTIC_OPERATOR",
        None,
        SemanticCompiler().project,
        ProjectionRequest.from_dict(request),
    )
    third = Authority(tmp_path / "selector")
    third.edit(
        "selector_model.yaml", lambda d: d["selector_language"].update({"version": 2})
    )
    request = third.projection_request(GAR, tmp_path / "out3")
    _fails(
        "UNKNOWN_SEMANTIC_OPERATOR",
        None,
        SemanticCompiler().project,
        ProjectionRequest.from_dict(request),
    )


def test_authority_must_be_an_exact_commit(authority, tmp_path):
    _fails(
        "INVALID_REQUEST",
        None,
        CanonicalAuthority,
        authority.root,
        authority.revision[:12],
        repository=REPOSITORY,
    )
    _fails(
        "UNRESOLVED_REFERENCE",
        None,
        CanonicalAuthority,
        authority.root,
        "f" * 40,
        repository=REPOSITORY,
    )
    _fails(
        "REVISION_MISMATCH",
        None,
        CanonicalAuthority,
        authority.root,
        authority.revision,
        repository="Quantum-L9/elsewhere",
    )


def test_tampered_output_is_detected(authority, tmp_path):
    out = tmp_path / "out"
    result = _project(authority, GAR, out)
    target = result.artifacts[0].path
    _rewrite(target, lambda d: d["payload"]["terms"].pop("projection"), redigest=False)
    _fails(
        "REVISION_MISMATCH",
        "projection_digest",
        projection_pass.verify_projection_artifact,
        authority.open(),
        load_artifact_file(target),
    )
    args = [
        "--authority-root",
        str(authority.root),
        "--revision",
        authority.revision,
        "--repository",
        REPOSITORY,
    ]
    assert main(["verify-projection", "--artifact", str(target), *args]) == 2
    _fails(
        "REVISION_MISMATCH",
        "projection_digest",
        _compose,
        authority,
        [e.path for e in result.artifacts],
        out,
    )


def test_incomplete_records_are_detected_even_when_redigested(authority, tmp_path):
    result = _project(authority, GAR, tmp_path / "out")
    patterns = next(
        e.path for e in result.artifacts if e.ref.endswith("architecture-patterns@1")
    )
    _rewrite(
        patterns, lambda d: d["payload"]["patterns"][0].pop("guarantees"), redigest=True
    )
    error = _fails(
        "SEMANTIC_DIVERGENCE",
        "selection_equivalence",
        projection_pass.verify_projection_artifact,
        authority.open(),
        load_artifact_file(patterns),
    )
    assert error.first_divergence["kind"] == "missing_key"


def test_lost_semantic_identity_is_detected(authority, tmp_path):
    result = _project(authority, GAR, tmp_path / "out")
    patterns = next(
        e.path for e in result.artifacts if e.ref.endswith("architecture-patterns@1")
    )

    def swap(doc):
        first, second = doc["payload"]["patterns"][0], doc["payload"]["patterns"][1]
        first["guarantees"], second["guarantees"] = (
            second["guarantees"],
            first["guarantees"],
        )

    _rewrite(patterns, swap, redigest=True)
    _fails(
        "SEMANTIC_DIVERGENCE",
        "selection_equivalence",
        projection_pass.verify_projection_artifact,
        authority.open(),
        load_artifact_file(patterns),
    )


def test_invalid_provenance_is_detected(authority, tmp_path):
    result = _project(authority, GAR, tmp_path / "out")
    vocabulary = result.artifacts[0].path
    _rewrite(
        vocabulary,
        lambda d: d.update({"source_ref": "l9.source/ir-catalog@1"}),
        redigest=True,
    )
    _fails(
        "UNRESOLVED_REFERENCE",
        "source_identity",
        projection_pass.verify_projection_artifact,
        authority.open(),
        load_artifact_file(vocabulary),
    )
    second = result.artifacts[1].path
    _rewrite(
        second, lambda d: d.update({"projection_profile_ref": REPO_OPS}), redigest=True
    )
    _fails(
        "REVISION_MISMATCH",
        "profile_currentness",
        projection_pass.verify_projection_artifact,
        authority.open(),
        load_artifact_file(second),
    )
    third = result.artifacts[2].path
    _rewrite(
        third,
        lambda d: d.update({"schema": "l9.projection-artifact/v2"}),
        redigest=True,
    )
    _fails(
        "STRUCTURAL_VALIDATION_FAILED",
        "envelope_schema",
        projection_pass.verify_projection_artifact,
        authority.open(),
        load_artifact_file(third),
    )


def test_stale_components_are_not_composed(authority, tmp_path):
    out = tmp_path / "out"
    stale = _project(authority, GAR, out)
    authority.edit(
        "invariants.yaml",
        lambda d: d["invariants"][0].update({"statement": "materially changed"}),
    )
    _fails(
        "REVISION_MISMATCH",
        "source_currentness",
        _compose,
        authority,
        [e.path for e in stale.artifacts],
        tmp_path / "next",
    )
    fresh = _project(authority, GAR, tmp_path / "fresh")

    def retarget(doc):
        next(p for p in doc["projection_profiles"] if p["id"] == GAR)["purpose"] = (
            "changed purpose"
        )

    authority.edit("projection_profiles.yaml", retarget)
    _fails(
        "REVISION_MISMATCH",
        "profile_currentness",
        _compose,
        authority,
        [e.path for e in fresh.artifacts],
        tmp_path / "next2",
    )


def test_composition_conflicts_fail_closed(authority, tmp_path):
    # Real witness: authority_model and artifact_model both declare authority_classes entries
    # (candidate, canonical, derived, evidence) with different fields; a union would assemble
    # records that neither canonical source asserts.
    result = _project(authority, REPO_OPS, tmp_path / "out")
    error = _fails(
        "AMBIGUOUS_SEMANTICS",
        "semantic_conflict",
        _compose,
        authority,
        [e.path for e in result.artifacts],
        tmp_path / "out",
    )
    assert error.diagnostics["path"].startswith("$.authority_classes.")
    assert error.diagnostics["kind"] == "scalar_collision"
    assert not (tmp_path / "out" / "composed").exists()


def test_composition_requires_equivalence_on_identity_collisions():
    left = {"items": [{"id": "a", "x": 1}, {"id": "b", "x": 2}], "m": {"k": 1}}
    assert projection_pass._merge(left, {"items": [{"id": "a", "x": 1}]}, "$") == left
    assert projection_pass._merge(left, {"items": [{"id": "c"}], "n": 1}, "$") == {
        "items": [{"id": "a", "x": 1}, {"id": "b", "x": 2}, {"id": "c"}],
        "m": {"k": 1},
        "n": 1,
    }
    assert projection_pass._merge(left, {"m": {"j": 2}}, "$")["m"] == {"k": 1, "j": 2}
    for right, kind in (
        ({"items": [{"id": "a", "x": 9}]}, "semantic_identity_collision"),
        ({"items": [{"id": "a", "y": 3}]}, "semantic_identity_collision"),
        ({"m": {"k": 2}}, "scalar_collision"),
        ({"m": {"k": 1}}, "scalar_collision"),
        ({"m": [1]}, "type_collision"),
    ):
        with pytest.raises(projection_pass._Conflict) as caught:
            projection_pass._merge(left, right, "$")
        assert caught.value.kind == kind


def test_composition_profile_digest_and_duplicate_components(authority, tmp_path):
    out = tmp_path / "out"
    result = _project(authority, GAR, out)
    paths = [e.path for e in result.artifacts]
    request = authority.composition_request(paths, out)
    request["composition_profile"]["digest"] = "sha256:" + "4" * 64
    _fails(
        "REVISION_MISMATCH",
        "composition_profile_digest",
        SemanticCompiler().compose,
        CompositionRequest.from_dict(request),
    )
    doubled = _compose(authority, [*paths, paths[0]], out)
    assert len(load_artifact_file(doubled.artifacts[0].path)["components"]) == len(
        paths
    )


def test_tampered_composed_view_is_detected(authority, tmp_path):
    out = tmp_path / "out"
    result = _project(authority, GAR, out)
    components = [load_artifact_file(e.path) for e in result.artifacts]
    view = (
        _compose(authority, [e.path for e in result.artifacts], out).artifacts[0].path
    )
    _rewrite(view, lambda d: d["payload"].pop("lifecycles"), redigest=False)
    _fails(
        "REVISION_MISMATCH",
        "composition_digest",
        projection_pass.verify_composed_projection,
        authority.open(),
        load_artifact_file(view),
        components,
    )
    _rewrite(view, lambda d: None, redigest=True)
    _fails(
        "SEMANTIC_DIVERGENCE",
        "composition_equivalence",
        projection_pass.verify_composed_projection,
        authority.open(),
        load_artifact_file(view),
        components,
    )


def test_checks_are_load_bearing_when_deliberately_disabled(
    authority, tmp_path, monkeypatch
):
    result = _project(authority, GAR, tmp_path / "out")
    patterns = next(
        e.path for e in result.artifacts if e.ref.endswith("architecture-patterns@1")
    )
    _rewrite(
        patterns, lambda d: d["payload"]["patterns"][0].pop("guarantees"), redigest=True
    )
    tampered = load_artifact_file(patterns)
    monkeypatch.setattr(
        projection_pass, "_selection_matches", lambda expected, observed: True
    )
    report = projection_pass.verify_projection_artifact(authority.open(), tampered)
    assert (
        report["criteria"]["selection_equivalence"]["status"] == "pass"
    )  # only the disabled check caught it
    monkeypatch.undo()
    from l9_semantic_compiler.engine import compiler as compiler_module

    monkeypatch.setattr(
        compiler_module, "result_from_criteria", lambda criteria: ("pass", [])
    )
    forced = _project(authority, GAR, tmp_path / "forced")
    assert (
        forced.result == "pass"
    )  # only the criteria accounting keeps unresolved criteria out of PASS


def test_payload_violating_its_declared_schema_is_never_emitted(authority, tmp_path):
    def add_profile(doc):
        doc["projection_profiles"].append(
            {
                "id": "l9.projection/witness-invalid@1",
                "class": "consumer",
                "consumer": "witness",
                "purpose": "invalid witness",
                "sources": {
                    "lifecycle": {"selectors": ["$.lifecycles.harvest_packet"]}
                },
                "output": {"schema": "l9.projection.witness-invalid/v1"},
            }
        )

    authority.edit("projection_profiles.yaml", add_profile)
    (authority.root / "semantics/witness_invalid.schema.yaml").write_text(
        yaml.safe_dump(
            {
                "schema": "l9.schema-definition/v1",
                "artifact_id": "l9.schema/witness-invalid@1",
                "canonical": True,
                "type": "object",
                "required": ["not_selected"],
                "properties": {"schema": {"const": "l9.projection.witness-invalid/v1"}},
            }
        )
    )
    authority.edit(
        "generic_compiler_manifest.yaml",
        lambda d: d["requires"]["artifact_schemas"].append(
            "witness_invalid.schema.yaml"
        ),
    )
    request = authority.projection_request(
        "l9.projection/witness-invalid@1", tmp_path / "out"
    )
    _fails(
        "STRUCTURAL_VALIDATION_FAILED",
        "payload_schema",
        SemanticCompiler().project,
        ProjectionRequest.from_dict(request),
    )
    assert not (tmp_path / "out").exists()


def test_failed_projection_emits_no_artifact_or_receipt(authority, tmp_path):
    request = authority.projection_request(GAR, tmp_path / "out")
    request["sources"][-1]["digest"] = "sha256:" + "5" * 64
    _fails(
        "REVISION_MISMATCH",
        "source_digest",
        SemanticCompiler().project,
        ProjectionRequest.from_dict(request),
    )
    assert not (tmp_path / "out").exists()


def test_profile_digest_is_the_digest_of_its_authoritative_record(authority):
    catalog = _source(authority, "projection_profiles.yaml")
    record = next(p for p in catalog["projection_profiles"] if p["id"] == GAR)
    resolved = authority.open().resolve_profile(GAR).digest
    assert resolved == digest(record)


# -- review regressions (PR #9) ---------------------------------------------------------------


@pytest.mark.parametrize(
    "mutate",
    [
        lambda steps: steps.remove("validate_projected_payload"),
        lambda steps: steps.insert(0, steps.pop(steps.index("execute_selectors"))),
    ],
    ids=["dropped_step", "reordered_steps"],
)
def test_engine_pipeline_must_be_the_exact_ordered_sequence(
    authority, tmp_path, mutate
):
    authority.edit("projection_engine_contract.yaml", lambda d: mutate(d["pipeline"]))
    request = authority.projection_request(GAR, tmp_path / "out")
    _fails(
        "UNKNOWN_SEMANTIC_OPERATOR",
        None,
        SemanticCompiler().project,
        ProjectionRequest.from_dict(request),
    )
    assert not (tmp_path / "out").exists()


def test_verification_reestablishes_the_governing_selector_semantics(
    authority, tmp_path
):
    out = tmp_path / "out"
    produced = _project(authority, GAR, out)
    artifact = load_artifact_file(produced.artifacts[0].path)
    authority.edit(
        "selector_model.yaml", lambda d: d["selector_language"].update({"version": 2})
    )
    _fails(
        "UNKNOWN_SEMANTIC_OPERATOR",
        None,
        projection_pass.verify_projection_artifact,
        authority.open(),
        artifact,
    )
    _fails(
        "UNKNOWN_SEMANTIC_OPERATOR",
        None,
        _compose,
        authority,
        [e.path for e in produced.artifacts],
        out,
    )


def test_failure_on_a_later_source_publishes_no_partial_result(authority, tmp_path):
    def add_profile(doc):
        doc["projection_profiles"].append(
            {
                "id": "l9.projection/witness-partial@1",
                "class": "consumer",
                "consumer": "witness",
                "purpose": "first source satisfies the payload schema, second does not",
                "sources": {
                    "lifecycle": {"selectors": ["$.lifecycles.harvest_packet"]},
                    "invariants": {"selectors": ["$.invariants[*].id"]},
                },
                "output": {"schema": "l9.projection.witness-partial/v1"},
            }
        )

    authority.edit("projection_profiles.yaml", add_profile)
    (authority.root / "semantics/witness_partial.schema.yaml").write_text(
        yaml.safe_dump(
            {
                "schema": "l9.schema-definition/v1",
                "artifact_id": "l9.schema/witness-partial@1",
                "canonical": True,
                "type": "object",
                "required": ["lifecycles"],
                "properties": {"schema": {"const": "l9.projection.witness-partial/v1"}},
            }
        )
    )
    authority.edit(
        "generic_compiler_manifest.yaml",
        lambda d: d["requires"]["artifact_schemas"].append(
            "witness_partial.schema.yaml"
        ),
    )
    request = authority.projection_request(
        "l9.projection/witness-partial@1", tmp_path / "out"
    )
    error = _fails(
        "STRUCTURAL_VALIDATION_FAILED",
        "payload_schema",
        SemanticCompiler().project,
        ProjectionRequest.from_dict(request),
    )
    assert error.diagnostics["violations"] == ["$.lifecycles: required field missing"]
    assert not (tmp_path / "out").exists()


def test_canonical_source_owned_by_another_authority_is_refused(authority):
    authority.edit(
        "lifecycle.yaml",
        lambda d: d["authority"].update({"owner": "Quantum-L9/elsewhere"}),
    )
    error = _fails(
        "REVISION_MISMATCH",
        None,
        projection_pass.projection_coordinates,
        authority.open(),
        GAR,
    )
    assert error.diagnostics["observed_owner"] == "Quantum-L9/elsewhere"


def test_one_manifest_identity_with_two_definitions_is_ambiguous(authority):
    original = yaml.safe_load(
        (authority.root / "semantics/projection_engine_contract.yaml").read_text()
    )
    twin = dict(original, guarantees=[*original["guarantees"], "twin_definition"])
    (authority.root / "semantics/projection_engine_contract_twin.yaml").write_text(
        yaml.safe_dump(twin)
    )
    authority.edit(
        "generic_compiler_manifest.yaml",
        lambda d: d["requires"]["contracts"].append(
            "projection_engine_contract_twin.yaml"
        ),
    )
    error = _fails(
        "AMBIGUOUS_SEMANTICS",
        None,
        CanonicalAuthority,
        authority.root,
        authority.revision,
        repository=REPOSITORY,
    )
    assert error.diagnostics["artifact_id"] == "l9.compiler/projection-engine@1"


# ---------------------------------------------------------------------------------------------
# Source-class-scoped projection. A profile may declare a source class the authority cannot
# resolve at a revision (at f9993ed1 `conformance_profiles` is owned outside `.github` and
# carries no canonical artifact). Every artifact binds exactly one source, so an explicit
# request for the resolvable classes must still produce those artifacts, byte-identical to the
# whole-profile projection, while the whole-profile request keeps failing closed.


def _restricted_request(authority, profile, classes, out, revision=None):
    pins = projection_pass.projection_coordinates(
        authority.open(revision), profile, classes
    )
    # The covered classes come back in profile order, whatever order was requested.
    assert sorted(pins["source_classes"]) == sorted(classes)
    return {
        "schema": "l9.semantic-projection-request/v1",
        "authority": authority.spec(revision),
        "projection_profile": pins["projection_profile"],
        "sources": pins["sources"],
        "source_classes": pins["source_classes"],
        "output_root": str(out),
    }


def test_source_class_restriction_emits_the_same_bytes_as_the_whole_profile(
    authority, tmp_path
):
    whole = _project(authority, GAR, tmp_path / "whole")
    request = _restricted_request(authority, GAR, ["invariants"], tmp_path / "part")
    part = SemanticCompiler().project(ProjectionRequest.from_dict(request))
    assert [e.ref for e in part.artifacts] == [f"{GAR}#l9.source/invariants@1"]
    whole_invariants = next(
        e for e in whole.artifacts if e.ref.endswith("l9.source/invariants@1")
    )
    assert part.artifacts[0].path.read_bytes() == whole_invariants.path.read_bytes()
    assert part.artifacts[0].digest == whole_invariants.digest
    # A restricted request never widens the pin set: the pins are exactly the covered sources.
    assert [p["ref"] for p in request["sources"]] == ["l9.source/invariants@1"]
    # Unrestricted coordinates are unchanged in shape and carry no restriction field.
    assert "source_classes" not in projection_pass.projection_coordinates(
        authority.open(), GAR
    )


def test_source_class_restriction_projects_past_an_unresolvable_sibling_class(
    authority, tmp_path
):
    def external_class(doc):
        profile = next(p for p in doc["projection_profiles"] if p["id"] == GAR)
        profile["sources"]["conformance_profiles"] = {
            "selectors": ["$.published_profiles[*].id"]
        }

    authority.edit("projection_profiles.yaml", external_class)
    # The whole profile is still unprojectable: a declared class resolves to nothing.
    _fails(
        "UNRESOLVED_REFERENCE",
        None,
        projection_pass.projection_coordinates,
        authority.open(),
        GAR,
    )
    request = _restricted_request(
        authority, GAR, ["invariants", "vocabulary"], tmp_path / "out"
    )
    result = SemanticCompiler().project(ProjectionRequest.from_dict(request))
    assert sorted(e.ref.rsplit("#", 1)[1] for e in result.artifacts) == [
        "l9.source/invariants@1",
        "l9.source/vocabulary@1",
    ]
    # Independent re-verification resolves the artifact's own source and reports, rather
    # than fails on, the sibling class it cannot resolve.
    for emitted in result.artifacts:
        report = projection_pass.verify_projection_artifact(
            authority.open(), load_artifact_file(emitted.path)
        )
        identity = report["criteria"]["source_identity"]
        assert identity["status"] == "pass"
        assert identity["unresolved_sibling_classes"] == [
            {"source_class": "conformance_profiles", "error": "UnresolvedReference"}
        ]
    # The restricted artifact is a valid composition component.
    composed = _compose(authority, [e.path for e in result.artifacts], tmp_path / "out")
    assert composed.status == "succeeded"


def test_source_class_restriction_only_narrows_the_profile(authority, tmp_path):
    out = tmp_path / "out"
    _fails(
        "INVALID_REQUEST",
        None,
        projection_pass.projection_coordinates,
        authority.open(),
        GAR,
        ["solver_catalog"],
    )
    for bad in ([], ["invariants", "invariants"], [""], ["invariants", 7]):
        _fails(
            "INVALID_REQUEST",
            None,
            projection_pass.projection_coordinates,
            authority.open(),
            GAR,
            bad,
        )
    request = _restricted_request(authority, GAR, ["invariants"], out)
    # Pins must name exactly the covered sources: a pin for an uncovered class is refused.
    widened = dict(
        request,
        sources=[
            *request["sources"],
            {"ref": "l9.source/vocabulary@1", "digest": request["sources"][0]["digest"]},
        ],
    )
    _fails(
        "INVALID_REQUEST",
        None,
        SemanticCompiler().project,
        ProjectionRequest.from_dict(widened),
    )
    for malformed in ("invariants", [], [1], ["invariants", "invariants"]):
        _fails(
            "INVALID_REQUEST",
            None,
            ProjectionRequest.from_dict,
            dict(request, source_classes=malformed),
        )
    # An artifact whose own source class is unresolvable still fails verification closed.
    result = SemanticCompiler().project(ProjectionRequest.from_dict(request))

    def drop_invariants(doc):
        doc["sources"] = [s for s in doc["sources"] if "invariants" not in s["id"]]

    authority.edit("canonical_sources.yaml", drop_invariants)
    error = _fails(
        "UNRESOLVED_REFERENCE",
        "source_identity",
        projection_pass.verify_projection_artifact,
        authority.open(),
        load_artifact_file(result.artifacts[0].path),
    )
    assert error.diagnostics["unresolved_source_classes"] == [
        {"source_class": "invariants", "error": "UnresolvedReference"}
    ]


def test_projection_coordinates_cli_accepts_source_class_restriction(
    authority, capsys
):
    args = [
        "projection-coordinates",
        "--authority-root",
        str(authority.root),
        "--revision",
        authority.revision,
        "--repository",
        REPOSITORY,
        "--profile",
        GAR,
        "--source-class",
        "invariants",
    ]
    assert main(args) == 0
    printed = yaml.safe_load(capsys.readouterr().out)
    assert printed["source_classes"] == ["invariants"]
    assert [s["ref"] for s in printed["sources"]] == ["l9.source/invariants@1"]

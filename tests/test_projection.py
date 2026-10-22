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
from types import SimpleNamespace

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
from l9_semantic_compiler.engine.selectors import (
    select,
    select_records,
    selects_content,
)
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


# -- declared forbidden categories and profile succession ---------------------------------------

FORBIDDEN_LANGUAGE = {"name": "l9.forbidden-constraint", "version": 1}
WITNESS = "l9.projection/witness-forbidden@1"


def _witness(authority, selectors, *, forbidden, definitions, schema=True):
    """Admit a witness profile with *forbidden* categories and catalog *definitions*."""

    def edit(doc):
        doc["projection_profiles"].append(
            {
                "id": WITNESS,
                "class": "consumer",
                "consumer": "witness",
                "purpose": "forbidden-category witness",
                "sources": {"lifecycle": {"selectors": selectors}},
                "output": {"schema": "l9.projection.witness-forbidden/v1"},
                "forbidden": forbidden,
            }
        )
        if definitions is not None:
            doc["forbidden_constraints"] = definitions

    authority.edit("projection_profiles.yaml", edit)
    if schema:
        (authority.root / "semantics/witness_forbidden.schema.yaml").write_text(
            yaml.safe_dump(
                {
                    "schema": "l9.schema-definition/v1",
                    "artifact_id": "l9.schema/witness-forbidden@1",
                    "canonical": True,
                    "type": "object",
                    "required": ["lifecycles"],
                    "properties": {
                        "schema": {"const": "l9.projection.witness-forbidden/v1"},
                        "lifecycles": {"type": "object"},
                    },
                }
            )
        )
        authority.edit(
            "generic_compiler_manifest.yaml",
            lambda d: d["requires"]["artifact_schemas"].append(
                "witness_forbidden.schema.yaml"
            ),
        )


def _excludes(*pairs):
    return {
        "criterion": "payload_excludes",
        "excluded_selections": [
            {"source_class": cls, "selector": sel} for cls, sel in pairs
        ],
    }


def test_declared_forbidden_criteria_are_evaluated_and_can_reach_pass(
    authority, tmp_path
):
    _witness(
        authority,
        ["$.lifecycles.harvest_packet"],
        forbidden=["pattern_lifecycle", "unrelated_payloads"],
        definitions={
            "criterion_language": FORBIDDEN_LANGUAGE,
            "definitions": {
                "pattern_lifecycle": _excludes(
                    ("lifecycle", "$.lifecycles.architecture_pattern"),
                    ("binding_catalog", '$.bindings[?(@.class=="target")]'),
                ),
                "unrelated_payloads": {"criterion": "source_authority"},
            },
        },
    )
    result = _project(authority, WITNESS, tmp_path / "out")
    receipt = load_artifact_file(result.artifacts[0].receipt_path)
    criteria = receipt["verification_basis"]["criteria"]
    assert criteria["declared_constraint:forbidden:pattern_lifecycle"] == {
        "status": "pass",
        "criterion": "payload_excludes",
        "applicable_selections": 1,
    }
    assert (
        criteria["declared_constraint:forbidden:unrelated_payloads"]["status"] == "pass"
    )
    assert result.result == "pass" and receipt["result"] == "pass"


def test_payload_carrying_a_forbidden_category_is_never_emitted(authority, tmp_path):
    _witness(
        authority,
        ["$.lifecycles.harvest_packet", "$.lifecycles.architecture_pattern.stages"],
        forbidden=["pattern_lifecycle"],
        definitions={
            "criterion_language": FORBIDDEN_LANGUAGE,
            "definitions": {
                "pattern_lifecycle": _excludes(
                    ("lifecycle", "$.lifecycles.architecture_pattern")
                )
            },
        },
    )
    out = tmp_path / "out"
    error = _fails(
        "STRUCTURAL_VALIDATION_FAILED",
        "declared_constraint:forbidden:pattern_lifecycle",
        _project,
        authority,
        WITNESS,
        out,
    )
    assert error.diagnostics["excluded_selector"] == "$.lifecycles.architecture_pattern"
    assert not list(out.rglob("*.json"))


def _records(authority):
    authority.edit(
        "lifecycle.yaml",
        lambda d: d.update(
            records=[
                {"id": "a", "class": "target", "secret": "forbidden"},
                {"id": "b", "class": "provider", "secret": "allowed"},
            ]
        ),
    )


def test_exclusion_is_decided_by_the_source_record_not_the_projected_fields(
    authority, tmp_path
):
    # Codex review (PR #13): a selection that keeps a field of an excluded record but drops the
    # filter discriminator must not pass because the reduced payload no longer matches the filter.
    _records(authority)
    _witness(
        authority,
        ["$.records[*].secret"],
        forbidden=["target_records"],
        definitions={
            "criterion_language": FORBIDDEN_LANGUAGE,
            "definitions": {
                "target_records": _excludes(
                    ("lifecycle", '$.records[?(@.class=="target")]')
                )
            },
        },
        schema=False,
    )
    out = tmp_path / "out"
    error = _fails(
        "STRUCTURAL_VALIDATION_FAILED",
        "declared_constraint:forbidden:target_records",
        _project,
        authority,
        WITNESS,
        out,
    )
    assert error.diagnostics["excluded_selector"] == '$.records[?(@.class=="target")]'
    assert not list(out.rglob("*.json"))


@pytest.mark.parametrize(
    "selectors",
    [['$.records[?(@.class=="provider")]'], ["$.lifecycles.harvest_packet"]],
)
def test_selection_disjoint_from_the_excluded_records_still_passes(
    authority, tmp_path, selectors
):
    _records(authority)
    _witness(
        authority,
        selectors,
        forbidden=["target_records"],
        definitions={
            "criterion_language": FORBIDDEN_LANGUAGE,
            "definitions": {
                "target_records": _excludes(
                    ("lifecycle", '$.records[?(@.class=="target")]')
                )
            },
        },
        schema=False,
    )
    result = _project(authority, WITNESS, tmp_path / "out")
    receipt = load_artifact_file(result.artifacts[0].receipt_path)
    assert (
        receipt["verification_basis"]["criteria"][
            "declared_constraint:forbidden:target_records"
        ]["status"]
        == "pass"
    )


def test_undefined_forbidden_category_stays_unresolved_beside_defined_ones(
    authority, tmp_path
):
    _witness(
        authority,
        ["$.lifecycles.harvest_packet"],
        forbidden=["defined", "undefined"],
        definitions={
            "criterion_language": FORBIDDEN_LANGUAGE,
            "definitions": {"defined": {"criterion": "source_authority"}},
        },
    )
    result = _project(authority, WITNESS, tmp_path / "out")
    assert result.result == "unknown"
    assert result.artifacts[0].unresolved_criteria == (
        "declared_constraint:forbidden:undefined",
    )


@pytest.mark.parametrize(
    ("definitions", "code"),
    [
        (
            {"criterion_language": {"name": "other", "version": 1}, "definitions": {}},
            "UNKNOWN_SEMANTIC_OPERATOR",
        ),
        ({"definitions": {}}, "INVALID_PROFILE"),
        (
            {
                "criterion_language": FORBIDDEN_LANGUAGE,
                "definitions": {"c": {"criterion": "keyword_scan"}},
            },
            "UNKNOWN_SEMANTIC_OPERATOR",
        ),
        (
            {
                "criterion_language": FORBIDDEN_LANGUAGE,
                "definitions": {"c": {"criterion": "payload_excludes"}},
            },
            "INVALID_PROFILE",
        ),
        (
            {
                "criterion_language": FORBIDDEN_LANGUAGE,
                "definitions": {"c": _excludes(("no_such_class", "$.x"))},
            },
            "UNRESOLVED_REFERENCE",
        ),
        (
            {
                "criterion_language": FORBIDDEN_LANGUAGE,
                "definitions": {"c": _excludes(("binding_catalog", "$..bindings"))},
            },
            "INVALID_PROFILE",
        ),
        (
            {
                "criterion_language": FORBIDDEN_LANGUAGE,
                "definitions": {"c": {"criterion": "source_authority", "extra": True}},
            },
            "INVALID_PROFILE",
        ),
    ],
)
def test_malformed_or_unknown_forbidden_declarations_fail_closed(
    authority, tmp_path, definitions, code
):
    _witness(
        authority,
        ["$.lifecycles.harvest_packet"],
        forbidden=["c"],
        definitions=definitions,
        schema=False,
    )
    _fails(code, None, _project, authority, WITNESS, tmp_path / "out")


def test_forbidden_definitions_are_bound_by_the_profile_catalog_coordinate(
    authority, tmp_path
):
    _witness(
        authority,
        ["$.lifecycles.harvest_packet"],
        forbidden=["c"],
        definitions={
            "criterion_language": FORBIDDEN_LANGUAGE,
            "definitions": {"c": {"criterion": "source_authority"}},
        },
    )
    first = _project(authority, WITNESS, tmp_path / "a")
    before = load_artifact_file(first.artifacts[0].receipt_path)
    authority.edit(
        "projection_profiles.yaml",
        lambda d: d["forbidden_constraints"]["definitions"].update(
            {"c": _excludes(("lifecycle", "$.lifecycles.harvest_packet"))}
        ),
    )
    _fails(
        "STRUCTURAL_VALIDATION_FAILED",
        "declared_constraint:forbidden:c",
        projection_pass.verify_projection_artifact,
        authority.open(),
        load_artifact_file(first.artifacts[0].path),
    )
    after = authority.open().resolve_profile(WITNESS).catalog.coordinate()
    assert before["governing_coordinates"]["profile_catalog"] != after


def test_selects_content_ignores_absent_and_empty_selections():
    document = {"a": {"b": [], "c": [{"class": "x"}]}, "d": {}}
    assert not selects_content(document, "$.a.b")
    assert not selects_content(document, "$.d")
    assert not selects_content(document, "$.missing.path")
    assert not selects_content(document, '$.items[?(@.class=="x")]')
    assert selects_content(document, "$.a.c")
    assert selects_content({"items": [{"class": "x"}]}, '$.items[?(@.class=="x")]')
    with pytest.raises(SemanticCompilerError):
        selects_content(document, "$..a")


SUCCESSOR = "l9.projection/gar-architecture-observer@2"


def _successor(authority, mutate):
    def edit(doc):
        predecessor = next(p for p in doc["projection_profiles"] if p["id"] == GAR)
        successor = json.loads(json.dumps(predecessor))
        successor["id"] = SUCCESSOR
        successor["successor_of"] = GAR
        mutate(successor)
        doc["projection_profiles"].append(successor)

    authority.edit("projection_profiles.yaml", edit)


def test_successor_selecting_a_superset_resolves_and_is_receipted(authority, tmp_path):
    def add_selection(p):
        p["sources"]["lifecycle"]["selectors"].append("$.lifecycles.profile")
        p["output"] = {"schema": "l9.projection.gar-architecture-intelligence/v1"}

    _successor(authority, add_selection)
    result = _project(authority, SUCCESSOR, tmp_path / "out")
    receipt = load_artifact_file(result.artifacts[0].receipt_path)
    successor = receipt["verification_basis"]["criteria"]["successor_of"]
    assert successor["status"] == "pass" and successor["predecessor"] == GAR
    # The predecessor stays resolvable by its exact identity.
    assert _project(authority, GAR, tmp_path / "historical").artifacts


@pytest.mark.parametrize(
    ("mutate", "code"),
    [
        (
            lambda p: p["sources"]["lifecycle"]["selectors"].pop(0),
            "INVALID_PROFILE",
        ),
        (lambda p: p["sources"].pop("lifecycle"), "INVALID_PROFILE"),
        (lambda p: p.update(consumer="someone-else"), "INVALID_PROFILE"),
        (lambda p: p.update({"class": "runtime"}), "INVALID_PROFILE"),
        (
            lambda p: p.update(successor_of="l9.projection/absent@1"),
            "UNRESOLVED_REFERENCE",
        ),
        (lambda p: p.update(successor_of=SUCCESSOR), "INVALID_PROFILE"),
    ],
)
def test_successor_that_violates_projection_014_fails_closed(
    authority, tmp_path, mutate, code
):
    _successor(authority, mutate)
    _fails(
        code,
        None,
        projection_pass.projection_coordinates,
        authority.open(),
        SUCCESSOR,
    )


def test_successor_of_a_composition_profile_is_refused(authority):
    # Codex review (PR #13): with class and consumer both omitted, naming a composition profile
    # (no sources) made the class/consumer and superset checks vacuous.
    def name_composition(p):
        p.pop("class", None)
        p.pop("consumer", None)
        p["successor_of"] = CONSUMER_VIEW

    _successor(authority, name_composition)
    error = _fails(
        "INVALID_PROFILE",
        "successor_of",
        projection_pass.projection_coordinates,
        authority.open(),
        SUCCESSOR,
    )
    assert error.diagnostics["successor_of"] == CONSUMER_VIEW


def test_source_authority_duplicates_the_load_time_owner_check(authority, tmp_path):
    # Review finding: source_authority holds a real property (no ledger of another owner), but
    # CanonicalAuthority already refuses such a ledger at load, so through the public path the
    # criterion cannot fail on its own. Both halves are pinned here.
    _witness(
        authority,
        ["$.lifecycles.harvest_packet"],
        forbidden=["domain_payloads"],
        definitions={
            "criterion_language": FORBIDDEN_LANGUAGE,
            "definitions": {"domain_payloads": {"criterion": "source_authority"}},
        },
    )
    passing = _project(authority, WITNESS, tmp_path / "ok")
    receipt = load_artifact_file(passing.artifacts[0].receipt_path)
    assert receipt["verification_basis"]["criteria"][
        "declared_constraint:forbidden:domain_payloads"
    ] == {"status": "pass", "criterion": "source_authority", "owner": REPOSITORY}
    catalog = authority.open().resolve_profile(WITNESS).catalog
    foreign = SimpleNamespace(document={"authority": {"owner": "Quantum-L9/x"}})
    error = _fails(
        "STRUCTURAL_VALIDATION_FAILED",
        "declared_constraint:forbidden:domain_payloads",
        projection_pass._forbidden_criterion,
        catalog,
        "declared_constraint:forbidden:domain_payloads",
        {"criterion": "source_authority"},
        "lifecycle",
        foreign,
        [],
        {},
    )
    assert error.diagnostics["observed_owner"] == "Quantum-L9/x"
    authority.edit(
        "lifecycle.yaml",
        lambda d: d["authority"].update(owner="Quantum-L9/some-domain"),
    )
    _fails("REVISION_MISMATCH", None, _project, authority, WITNESS, tmp_path / "domain")


def test_retired_selection_closure_criterion_is_not_evaluated(authority, tmp_path):
    # selection_closure only restated selection_equivalence, so it could never fail on its own.
    _witness(
        authority,
        ["$.lifecycles.harvest_packet"],
        forbidden=["c"],
        definitions={
            "criterion_language": FORBIDDEN_LANGUAGE,
            "definitions": {"c": {"criterion": "selection_closure"}},
        },
        schema=False,
    )
    _fails(
        "UNKNOWN_SEMANTIC_OPERATOR", None, _project, authority, WITNESS, tmp_path / "o"
    )


NAMESPACED_PROFILE = "l9.projection/witness-namespaced@1"
NAMESPACED = "l9.compose/witness-namespaced@1"
NAMESPACED_MERGE = {
    "placement": "source_class_namespace",
    "source_coverage": "exact",
    "duplicate_source": "conflict",
    "semantic_identity_collision": "require_equivalence",
}
NAMESPACED_SOURCES = {
    "lifecycle": {"selectors": ["$.artifact_id", "$.lifecycles.harvest_packet"]},
    "architecture_patterns": {"selectors": ["$.artifact_id", "$.patterns"]},
    "invariants": {"selectors": ["$.artifact_id", "$.invariants"]},
}


def _namespaced(authority, *, profile=None, composed_schema=None):
    """Admit a three-source projection profile and its source-namespaced composition."""

    def projections(doc):
        doc["projection_profiles"].append(
            {
                "id": NAMESPACED_PROFILE,
                "class": "consumer",
                "consumer": "witness",
                "purpose": "namespaced witness",
                "sources": NAMESPACED_SOURCES,
            }
        )

    def compositions(doc):
        doc["profiles"].append(
            profile
            or {
                "id": NAMESPACED,
                "purpose": "namespaced witness view",
                "accepts": ["projection_artifact"],
                "composes": {"projection_profile": NAMESPACED_PROFILE},
                "merge_strategy": dict(NAMESPACED_MERGE),
                "conflict_result": "invalid",
                "output": {"schema": "l9.composed-projection.witness-namespaced/v1"},
            }
        )

    authority.edit("projection_profiles.yaml", projections)
    authority.edit("composition_profiles.yaml", compositions)
    if composed_schema is not None:
        (authority.root / "semantics/witness_namespaced.schema.yaml").write_text(
            yaml.safe_dump(
                {
                    "schema": "l9.schema-definition/v1",
                    "artifact_id": "l9.schema/witness-namespaced@1",
                    "canonical": True,
                    **composed_schema,
                }
            )
        )
        authority.edit(
            "generic_compiler_manifest.yaml",
            lambda d: d["requires"]["artifact_schemas"].append(
                "witness_namespaced.schema.yaml"
            ),
        )


NAMESPACED_SCHEMA = {
    "type": "object",
    "required": ["lifecycle", "architecture_patterns", "invariants"],
    "properties": {
        "schema": {"const": "l9.composed-projection.witness-namespaced/v1"},
        "lifecycle": {"type": "object", "required": ["artifact_id", "lifecycles"]},
        "architecture_patterns": {
            "type": "object",
            "required": ["artifact_id", "patterns"],
            "properties": {
                "patterns": {
                    "type": "array",
                    "items": {"type": "object", "required": ["id", "class"]},
                }
            },
        },
        "invariants": {"type": "object", "required": ["artifact_id", "invariants"]},
    },
}


def _namespaced_components(authority, out):
    return [e.path for e in _project(authority, NAMESPACED_PROFILE, out).artifacts]


def test_namespaced_composition_is_lossless_exact_and_order_independent(
    authority, tmp_path
):
    _namespaced(authority, composed_schema=NAMESPACED_SCHEMA)
    out = tmp_path / "out"
    paths = _namespaced_components(authority, out)
    components = {
        load_artifact_file(p)["source_ref"]: load_artifact_file(p) for p in paths
    }
    # The deep-merge view cannot hold these sources: they share the scalar $.artifact_id.
    _fails("AMBIGUOUS_SEMANTICS", "semantic_conflict", _compose, authority, paths, out)
    first = _compose(authority, paths, tmp_path / "a", profile=NAMESPACED)
    second = _compose(
        authority, list(reversed(paths)), tmp_path / "b", profile=NAMESPACED
    )
    composed = load_artifact_file(first.artifacts[0].path)
    assert first.result == "pass"
    assert (
        Path(first.artifacts[0].path).read_bytes()
        == Path(second.artifacts[0].path).read_bytes()
    )
    assert list(composed["payload"]) == sorted(NAMESPACED_SOURCES)
    assert [c["source_class"] for c in composed["components"]] == list(
        NAMESPACED_SOURCES
    )
    for entry in composed["components"]:
        component = components[entry["source_ref"]]
        assert entry["projection_digest"] == component["projection_digest"]
        assert entry["source_digest"] == component["source_digest"]
        assert digest(composed["payload"][entry["source_class"]]) == digest(
            component["payload"]
        )
    receipt = load_artifact_file(first.artifacts[0].receipt_path)
    assert (
        receipt["verification_basis"]["criteria"]["payload_schema"]["status"] == "pass"
    )


def test_namespaced_composition_rejects_missing_duplicate_and_foreign_components(
    authority, tmp_path
):
    _namespaced(authority)
    out = tmp_path / "out"
    paths = _namespaced_components(authority, out)
    missing = _fails(
        "INVALID_REQUEST",
        "source_coverage",
        _compose,
        authority,
        paths[1:],
        out,
        profile=NAMESPACED,
    )
    assert len(missing.diagnostics["missing_source_classes"]) == 1
    _fails(
        "AMBIGUOUS_SEMANTICS",
        "duplicate_source",
        _compose,
        authority,
        [*paths, paths[0]],
        out,
        profile=NAMESPACED,
    )
    foreign = _project(authority, GAR, tmp_path / "gar").artifacts[0].path
    _fails(
        "INVALID_REQUEST",
        "source_coverage",
        _compose,
        authority,
        [*paths, foreign],
        out,
        profile=NAMESPACED,
    )


def test_cross_source_identity_must_be_equivalent(authority, tmp_path):
    pattern = _source(authority, "architecture_patterns.yaml")["patterns"][0]
    authority.edit("invariants.yaml", lambda d: d["invariants"].append(dict(pattern)))
    _namespaced(authority)
    equivalent = _compose(
        authority,
        _namespaced_components(authority, tmp_path / "eq"),
        tmp_path / "eq",
        profile=NAMESPACED,
    )
    assert equivalent.artifacts
    authority.edit(
        "invariants.yaml",
        lambda d: d["invariants"][-1].update(purpose="a different meaning"),
    )
    out = tmp_path / "conflict"
    error = _fails(
        "AMBIGUOUS_SEMANTICS",
        "semantic_conflict",
        _compose,
        authority,
        _namespaced_components(authority, out),
        out,
        profile=NAMESPACED,
    )
    assert error.diagnostics["kind"] == "semantic_identity_collision"
    assert error.diagnostics["id"] == pattern["id"]


@pytest.mark.parametrize(
    ("mutate", "code"),
    [
        (lambda p: p.pop("composes"), "UNKNOWN_SEMANTIC_OPERATOR"),
        (
            lambda p: p.update(merge_strategy=dict(_CONSUMER_MERGE)),
            "UNKNOWN_SEMANTIC_OPERATOR",
        ),
        (
            lambda p: p["merge_strategy"].update(duplicate_source="keep_first"),
            "UNKNOWN_SEMANTIC_OPERATOR",
        ),
        (lambda p: p["composes"].update(extra=True), "INVALID_PROFILE"),
        (
            lambda p: p["composes"].update(projection_profile="l9.projection/absent@1"),
            "UNRESOLVED_REFERENCE",
        ),
    ],
)
def test_malformed_namespaced_profiles_fail_closed(authority, tmp_path, mutate, code):
    profile = {
        "id": NAMESPACED,
        "purpose": "namespaced witness view",
        "accepts": ["projection_artifact"],
        "composes": {"projection_profile": NAMESPACED_PROFILE},
        "merge_strategy": dict(NAMESPACED_MERGE),
        "conflict_result": "invalid",
        "output": {"schema": "l9.composed-projection.witness-namespaced/v1"},
    }
    mutate(profile)
    _namespaced(authority, profile=profile)
    _fails(
        code,
        None,
        projection_pass.resolve_composition_profile,
        authority.open(),
        NAMESPACED,
    )


_CONSUMER_MERGE = {
    "mappings": "deep_merge_if_disjoint",
    "sequences": "preserve_source_order",
    "scalar_collision": "conflict",
    "semantic_identity_collision": "require_equivalence",
}


def test_tampered_namespace_and_schema_violation_are_detected(authority, tmp_path):
    schema = json.loads(json.dumps(NAMESPACED_SCHEMA))
    _namespaced(authority, composed_schema=schema)
    out = tmp_path / "out"
    paths = _namespaced_components(authority, out)
    composed_path = (
        _compose(authority, paths, out, profile=NAMESPACED).artifacts[0].path
    )
    _rewrite(
        Path(composed_path),
        lambda d: d["payload"]["lifecycle"].update(artifact_id="rewritten"),
        redigest=True,
    )
    _fails(
        "SEMANTIC_DIVERGENCE",
        "composition_equivalence",
        projection_pass.verify_composed_projection,
        authority.open(),
        load_artifact_file(composed_path),
        [load_artifact_file(p) for p in paths],
    )
    authority.edit(
        "witness_namespaced.schema.yaml",
        lambda d: d["properties"]["lifecycle"]["required"].append("not_selected"),
    )
    _fails(
        "STRUCTURAL_VALIDATION_FAILED",
        "payload_schema",
        _compose,
        authority,
        _namespaced_components(authority, tmp_path / "re"),
        tmp_path / "re",
        profile=NAMESPACED,
    )


def test_major_version_successor_with_exact_breaking_declaration_is_receipted(
    authority, tmp_path
):
    def remove_one_selection(profile):
        selector = profile["sources"]["lifecycle"]["selectors"].pop(0)
        profile["breaking_changes"] = {
            "removed_selections": [{"source_class": "lifecycle", "selector": selector}],
            "rationale": "Major successor no longer selects this predecessor lifecycle.",
            "consumer_migration": "explicit",
        }

    _successor(authority, remove_one_selection)
    result = _project(authority, SUCCESSOR, tmp_path / "major-version")
    receipt = load_artifact_file(result.artifacts[0].receipt_path)
    criterion = receipt["verification_basis"]["criteria"]["successor_of"]
    assert criterion["status"] == "pass"
    assert criterion["breaking_major"] is True
    assert len(criterion["removed_selections"]) == 1
    assert _project(authority, GAR, tmp_path / "historical-predecessor").artifacts


@pytest.mark.parametrize(
    "bad_change",
    [
        "no_declaration",
        "missing_selector",
        "extra_selector",
        "no_reason",
        "auto_migration",
    ],
)
def test_major_version_break_must_be_exact_and_explicit(authority, bad_change):
    def invalid(profile):
        selector = profile["sources"]["lifecycle"]["selectors"].pop(0)
        profile["breaking_changes"] = {
            "removed_selections": [{"source_class": "lifecycle", "selector": selector}],
            "rationale": "Remove this selection from the major version.",
            "consumer_migration": "explicit",
        }
        if bad_change == "no_declaration":
            profile.pop("breaking_changes")
        elif bad_change == "missing_selector":
            profile["breaking_changes"]["removed_selections"] = []
        elif bad_change == "extra_selector":
            profile["breaking_changes"]["removed_selections"].append(
                {"source_class": "lifecycle", "selector": "$.lifecycles.nonexistent"}
            )
        elif bad_change == "no_reason":
            profile["breaking_changes"]["rationale"] = ""
        elif bad_change == "auto_migration":
            profile["breaking_changes"]["consumer_migration"] = "automatic"

    _successor(authority, invalid)
    _fails(
        "INVALID_PROFILE",
        None,
        projection_pass.projection_coordinates,
        authority.open(),
        SUCCESSOR,
    )


@pytest.mark.parametrize("declaration", [None, {}])
def test_breaking_declaration_without_removed_selection_is_rejected(
    authority, declaration
):
    # Codex review (PR #15): `breaking_changes: null` on an additive successor must not be
    # read as absent; the key's presence is the malformed declaration.
    def keep_all_and_declare(profile):
        profile["breaking_changes"] = declaration

    _successor(authority, keep_all_and_declare)
    _fails(
        "INVALID_PROFILE",
        None,
        projection_pass.projection_coordinates,
        authority.open(),
        SUCCESSOR,
    )

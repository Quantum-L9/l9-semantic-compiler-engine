# Source-class-scoped projection. A profile may declare a source class the authority cannot
# resolve at a revision (at f9993ed1 `conformance_profiles` is owned outside `.github` and
# carries no canonical artifact). Every artifact binds exactly one source, so an explicit
# request for the resolvable classes must still produce those artifacts, byte-identical to the
# whole-profile projection, while the whole-profile request keeps failing closed.
#
# Kept in its own module so the shared projection suite stays append-safe for parallel work.

import pytest
import yaml
from test_projection import GAR, REPOSITORY, Authority, _compose, _fails, _project

from l9_semantic_compiler.cli import main
from l9_semantic_compiler.engine.compiler import (
    ProjectionRequest,
    SemanticCompiler,
    load_artifact_file,
)
from l9_semantic_compiler.passes import projection as projection_pass


@pytest.fixture
def authority(tmp_path):
    return Authority(tmp_path / "authority")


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
    unrestricted = projection_pass.projection_coordinates(authority.open(), GAR)
    assert "source_classes" not in unrestricted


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
    for bad in (
        [],
        ["invariants", "invariants"],
        [""],
        ["invariants", 7],
        "invariants",
    ):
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
            {
                "ref": "l9.source/vocabulary@1",
                "digest": request["sources"][0]["digest"],
            },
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


def test_projection_coordinates_cli_accepts_source_class_restriction(authority, capsys):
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


def test_ambiguous_or_non_projectable_sibling_class_still_fails_verification(
    authority, tmp_path
):
    # Only a sibling class with no canonical source is reportable. A class whose
    # canonical path is registered more than once, or whose source forbids
    # projection, could still name the artifact's source, so verification of an
    # artifact from any class of that profile stays fail-closed.
    request = _restricted_request(authority, GAR, ["invariants"], tmp_path / "out")
    result = SemanticCompiler().project(ProjectionRequest.from_dict(request))
    artifact = load_artifact_file(result.artifacts[0].path)
    vocabulary = next(
        s
        for s in yaml.safe_load(
            (authority.root / "semantics/canonical_sources.yaml").read_text()
        )["sources"]
        if s["id"] == "l9.source/vocabulary@1"
    )
    authority.edit(
        "canonical_sources.yaml",
        lambda d: d["sources"].append(
            dict(vocabulary, id="l9.source/vocabulary-twin@1")
        ),
    )
    _fails(
        "AMBIGUOUS_SEMANTICS",
        None,
        projection_pass.verify_projection_artifact,
        authority.open(),
        artifact,
    )
    second = Authority(tmp_path / "forbidden")
    other = _restricted_request(second, GAR, ["invariants"], tmp_path / "out2")
    forbidden = SemanticCompiler().project(ProjectionRequest.from_dict(other))
    second.edit(
        "canonical_sources.yaml",
        lambda d: next(
            s for s in d["sources"] if s["id"] == "l9.source/vocabulary@1"
        ).update({"projection_allowed": False}),
    )
    _fails(
        "INVALID_PROFILE",
        None,
        projection_pass.verify_projection_artifact,
        second.open(),
        load_artifact_file(forbidden.artifacts[0].path),
    )

"""required_provenance is evaluated only through catalog-declared provenance criteria.

The authority for each token lives in the canonical composition catalog
(``provenance_constraints``), exactly as ``forbidden_constraints`` does for projections. The
compiler implements four criterion kinds; it never satisfies a token the catalog leaves
undefined, and every criterion re-derives its fact from the verified inputs.
"""

import copy
import json
from pathlib import Path

import pytest
from test_projection import (
    GAR,
    NAMESPACED,
    NAMESPACED_SCHEMA,
    Authority,
    _compose,
    _fails,
    _namespaced,
    _namespaced_components,
    _project,
    _rewrite,
)

from l9_semantic_compiler.engine.canonical import digest
from l9_semantic_compiler.engine.errors import RevisionMismatch
from l9_semantic_compiler.passes import projection as projection_pass

STAGE_CONTEXT = "l9.compose/stage-context@1"
TAMPERED_CODE, TAMPERED_CRITERION = "SEMANTIC_DIVERGENCE", "selection_equivalence"
STALE_CODE, STALE_CRITERION = "REVISION_MISMATCH", "source_currentness"
TOKENS = (
    "source_projection_refs",
    "source_projection_digests",
    "composition_profile_ref",
    "composition_profile_digest",
)
DEFINITIONS = {
    "source_projection_refs": {"criterion": "component_projection_refs"},
    "source_projection_digests": {"criterion": "component_projection_digests"},
    "composition_profile_ref": {"criterion": "composition_profile_ref"},
    "composition_profile_digest": {"criterion": "composition_profile_digest"},
}


def _declare(authority, definitions=None, language=None):
    def mutate(doc):
        doc["provenance_constraints"] = {
            "criterion_language": language
            or dict(projection_pass.PROVENANCE_CRITERION_LANGUAGE),
            "definitions": copy.deepcopy(definitions or DEFINITIONS),
        }

    authority.edit("composition_profiles.yaml", mutate)


def _criteria(result):
    receipt = json.loads(Path(result.artifacts[0].receipt_path).read_text())
    return receipt["verification_basis"]["criteria"]


def _provenance(criteria):
    return {
        k.removeprefix("declared_constraint:required_provenance:"): v
        for k, v in criteria.items()
        if k.startswith("declared_constraint:required_provenance:")
    }


@pytest.fixture
def authority(tmp_path):
    return Authority(tmp_path / "authority")


@pytest.fixture
def gar(authority, tmp_path):
    return [e.path for e in _project(authority, GAR, tmp_path / "gar").artifacts]


# -- stage-context regression: the canonical profile that declares the same four tokens ---------


def test_stage_context_tokens_stay_unresolved_without_catalog_criteria(
    authority, gar, tmp_path
):
    criteria = _criteria(
        _compose(authority, gar, tmp_path / "c", profile=STAGE_CONTEXT)
    )
    provenance = _provenance(criteria)
    assert sorted(provenance) == sorted(TOKENS)
    for criterion in provenance.values():
        assert criterion == {
            "status": "unresolved",
            "reason": "no_admitted_mechanical_criterion_for_declared_constraint",
        }


def test_stage_context_tokens_pass_through_declared_catalog_criteria(
    authority, tmp_path
):
    _declare(authority)
    paths = [e.path for e in _project(authority, GAR, tmp_path / "gar").artifacts]
    result = _compose(authority, paths, tmp_path / "c", profile=STAGE_CONTEXT)
    provenance = _provenance(_criteria(result))
    assert {k: v["status"] for k, v in provenance.items()} == dict.fromkeys(
        TOKENS, "pass"
    )
    profile = authority.open().resolve_profile(STAGE_CONTEXT)
    assert provenance["composition_profile_ref"]["ref"] == STAGE_CONTEXT
    assert provenance["composition_profile_digest"]["digest"] == profile.digest
    assert provenance["composition_profile_digest"]["revision"] == authority.revision
    composed = json.loads(Path(result.artifacts[0].path).read_text())
    assert provenance["source_projection_refs"]["refs"] == sorted(
        c["projection_ref"] for c in composed["components"]
    )
    assert provenance["source_projection_digests"]["digests"] == {
        c["projection_ref"]: c["projection_digest"] for c in composed["components"]
    }


def test_a_token_without_a_definition_stays_unresolved(authority, tmp_path):
    partial = {k: v for k, v in DEFINITIONS.items() if k != "source_projection_digests"}
    _declare(authority, partial)
    paths = [e.path for e in _project(authority, GAR, tmp_path / "gar").artifacts]
    provenance = _provenance(
        _criteria(_compose(authority, paths, tmp_path / "c", profile=STAGE_CONTEXT))
    )
    assert provenance["source_projection_digests"]["status"] == "unresolved"
    assert provenance["source_projection_refs"]["status"] == "pass"


# -- the catalog declaration itself fails closed -----------------------------------------------


@pytest.mark.parametrize(
    ("definitions", "language", "code"),
    [
        (
            {**DEFINITIONS, "source_projection_refs": {"criterion": "trust_me"}},
            None,
            "UNKNOWN_SEMANTIC_OPERATOR",
        ),
        (
            {
                **DEFINITIONS,
                "source_projection_refs": {
                    "criterion": "component_projection_refs",
                    "x": 1,
                },
            },
            None,
            "UNKNOWN_SEMANTIC_OPERATOR",
        ),
        (
            DEFINITIONS,
            {"name": "l9.provenance-constraint", "version": 2},
            "UNKNOWN_SEMANTIC_OPERATOR",
        ),
        (
            DEFINITIONS,
            {"name": "l9.other-constraint", "version": 1},
            "UNKNOWN_SEMANTIC_OPERATOR",
        ),
    ],
)
def test_unsupported_declarations_fail_closed(
    authority, tmp_path, definitions, language, code
):
    _declare(authority, definitions, language)
    paths = [e.path for e in _project(authority, GAR, tmp_path / "gar").artifacts]
    _fails(
        code, None, _compose, authority, paths, tmp_path / "c", profile=STAGE_CONTEXT
    )


def test_malformed_catalog_block_is_an_invalid_profile(authority, tmp_path):
    authority.edit(
        "composition_profiles.yaml",
        lambda d: d.update(provenance_constraints={"definitions": DEFINITIONS}),
    )
    paths = [e.path for e in _project(authority, GAR, tmp_path / "gar").artifacts]
    _fails(
        "INVALID_PROFILE",
        None,
        _compose,
        authority,
        paths,
        tmp_path / "c",
        profile=STAGE_CONTEXT,
    )


# -- the source-namespaced shape (exact coverage), as the Strategic Value profile uses ----------


def _namespaced_with_provenance(authority):
    profile = {
        "id": NAMESPACED,
        "purpose": "namespaced witness view",
        "accepts": ["projection_artifact"],
        "composes": {"projection_profile": "l9.projection/witness-namespaced@1"},
        "merge_strategy": {
            "placement": "source_class_namespace",
            "source_coverage": "exact",
            "duplicate_source": "conflict",
            "semantic_identity_collision": "require_equivalence",
        },
        "conflict_result": "invalid",
        "output": {"schema": "l9.composed-projection.witness-namespaced/v1"},
        "required_provenance": list(TOKENS),
    }
    _namespaced(authority, profile=profile, composed_schema=NAMESPACED_SCHEMA)
    _declare(authority)


def test_namespaced_pass_means_all_four_tokens_were_verified(authority, tmp_path):
    _namespaced_with_provenance(authority)
    paths = _namespaced_components(authority, tmp_path / "out")
    result = _compose(authority, paths, tmp_path / "c", profile=NAMESPACED)
    criteria = _criteria(result)
    assert result.result == "pass"
    assert {k: v["status"] for k, v in _provenance(criteria).items()} == dict.fromkeys(
        TOKENS, "pass"
    )
    assert all(c["status"] in {"pass", "not_applicable"} for c in criteria.values())


def test_namespaced_tampered_and_mismatched_inputs_fail_closed(authority, tmp_path):
    _namespaced_with_provenance(authority)
    paths = _namespaced_components(authority, tmp_path / "out")
    # Corrupted component (content changed and resealed): no longer the projection of its source.
    _rewrite(
        Path(paths[0]), lambda d: d["payload"].update(tampered=True), redigest=True
    )
    _fails(
        TAMPERED_CODE,
        TAMPERED_CRITERION,
        _compose,
        authority,
        paths,
        tmp_path / "a",
        profile=NAMESPACED,
    )
    # Missing component.
    fresh = _namespaced_components(authority, tmp_path / "fresh")
    _fails(
        "INVALID_REQUEST", "source_coverage", _compose, authority, fresh[1:], tmp_path / "b",
        profile=NAMESPACED,
    )  # fmt: skip
    # Mismatched authority coordinates: components projected before the authority moved.
    authority.edit(
        "invariants.yaml", lambda d: d["invariants"][0].update(statement="moved")
    )
    _fails(
        STALE_CODE,
        STALE_CRITERION,
        _compose,
        authority,
        fresh,
        tmp_path / "c",
        profile=NAMESPACED,
    )


# -- each criterion kind detects its own fact directly ------------------------------------------


@pytest.fixture
def verified(authority, tmp_path):
    _namespaced_with_provenance(authority)
    paths = _namespaced_components(authority, tmp_path / "out")
    result = _compose(authority, paths, tmp_path / "c", profile=NAMESPACED)
    composed = json.loads(Path(result.artifacts[0].path).read_text())
    components = [json.loads(Path(p).read_text()) for p in paths]
    canonical = authority.open()
    profile = canonical.resolve_profile(NAMESPACED)
    _, reports = projection_pass.compose_projections(
        canonical,
        profile_ref=profile.ref,
        profile_digest=profile.digest,
        components=components,
    )
    return canonical, profile, composed, components, reports


def _check(kind, canonical, profile, composed, components, reports):
    return projection_pass._provenance_criterion(
        f"declared_constraint:required_provenance:{kind}",
        kind,
        canonical,
        profile,
        composed,
        components,
        reports,
    )


@pytest.mark.parametrize("kind", sorted(projection_pass._PROVENANCE_CRITERIA))
def test_each_kind_passes_on_verified_inputs(verified, kind):
    assert _check(kind, *verified)["status"] == "pass"


def test_corrupted_component_digest_is_detected(verified):
    canonical, profile, composed, components, reports = verified
    bad = copy.deepcopy(composed)
    bad["components"][0]["projection_digest"] = "sha256:" + "0" * 64
    with pytest.raises(RevisionMismatch) as caught:
        _check(
            "component_projection_digests", canonical, profile, bad, components, reports
        )
    assert caught.value.diagnostics["criterion"].endswith(
        "component_projection_digests"
    )


def test_resealed_artifact_with_changed_payload_is_detected(verified):
    canonical, profile, composed, components, reports = verified
    forged = copy.deepcopy(components)
    forged[0]["payload"] = {"forged": True}
    forged[0]["projection_digest"] = projection_pass.envelope_digest(
        forged[0], "projection_digest"
    )
    with pytest.raises(RevisionMismatch):
        _check(
            "component_projection_digests",
            canonical,
            profile,
            composed,
            forged,
            reports,
        )


def test_stale_source_digest_is_detected(verified):
    canonical, profile, composed, components, reports = verified
    stale = copy.deepcopy(reports)
    first = next(iter(stale))
    stale[first]["source_digest"] = "sha256:" + "1" * 64
    with pytest.raises(RevisionMismatch):
        _check(
            "component_projection_digests",
            canonical,
            profile,
            composed,
            components,
            stale,
        )


def test_swapped_duplicated_or_missing_reference_is_detected(verified):
    canonical, profile, composed, components, reports = verified
    swapped = copy.deepcopy(composed)
    a, b = swapped["components"][0], swapped["components"][1]
    a["source_ref"], b["source_ref"] = b["source_ref"], a["source_ref"]
    duplicated = copy.deepcopy(composed)
    duplicated["components"][1] = copy.deepcopy(duplicated["components"][0])
    missing = copy.deepcopy(composed)
    missing["components"].pop()
    for bad in (swapped, duplicated, missing):
        with pytest.raises(RevisionMismatch):
            _check(
                "component_projection_refs",
                canonical,
                profile,
                bad,
                components,
                reports,
            )


def test_foreign_projection_profile_is_detected(verified):
    canonical, profile, composed, components, reports = verified
    foreign = copy.deepcopy(reports)
    first = next(iter(foreign))
    foreign[first]["projection_profile_ref"] = GAR
    with pytest.raises(RevisionMismatch):
        _check(
            "component_projection_refs",
            canonical,
            profile,
            composed,
            components,
            foreign,
        )


def test_changed_composition_profile_ref_or_digest_is_detected(verified):
    canonical, profile, composed, components, reports = verified
    other_ref = copy.deepcopy(composed)
    other_ref["composition_profile"]["ref"] = STAGE_CONTEXT
    other_digest = copy.deepcopy(composed)
    other_digest["composition_profile"]["digest"] = digest({"another": "profile"})
    with pytest.raises(RevisionMismatch):
        _check(
            "composition_profile_ref",
            canonical,
            profile,
            other_ref,
            components,
            reports,
        )
    with pytest.raises(RevisionMismatch):
        _check(
            "composition_profile_digest",
            canonical,
            profile,
            other_digest,
            components,
            reports,
        )

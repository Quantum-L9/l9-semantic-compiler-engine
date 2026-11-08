"""Dispatch projection artifacts to candidate schemas by envelope identity.

A projection payload is source data. Its own fields, including a top-level
``schema`` field that a whole-document ``$`` selection carries, never select
the schema that validates it (DEFECT S3). Two sources with the same field name
and different meanings are validated against their own source-specific shapes,
never a merged union (DEFECT S4).

Dispatch is decided by the artifact envelope only, after binding it to the
candidate pair's pinned provenance:

1. the candidate pair is structurally valid and digest-consistent;
2. the envelope schema is exactly the v1 projection-artifact (or composed
   projection) envelope, and the envelope digest recomputes;
3. the envelope's profile ref and digest equal the pair's pinned profile;
4. the envelope's source ref and raw-blob digest equal exactly one pinned
   source, which yields the source class;
5. the payload is validated against that source class's shape only.

These checks bind an artifact to the coordinates the pair was synthesized
from. They are not an external signature: the pair's provenance is itself only
as trustworthy as the pins verified when it was generated.
"""

from __future__ import annotations

import re
from typing import Any, NoReturn

from ..engine.errors import (
    RevisionMismatch,
    StructuralValidationFailed,
    UnknownSemanticOperator,
)
from .projection import (
    COMPOSED_ARTIFACT_SCHEMA,
    PROJECTION_ARTIFACT_SCHEMA,
    envelope_digest,
    projection_ref,
)
from .schema_candidate_synthesis import verify_candidate_pair
from .schema_candidate_v2 import (
    validate_candidate_composition,
    validate_candidate_projection,
)

_PROJECTION_ENVELOPE = {
    "schema",
    "source_ref",
    "source_digest",
    "projection_profile_ref",
    "projection_profile_digest",
    "payload",
    "projection_digest",
}
_DIGEST = re.compile(r"sha256:[0-9a-f]{64}\Z")
_COMPONENT_KEYS = {"projection_ref", "projection_digest"}
_COMPOSED_ENVELOPE = {
    "schema",
    "composition_profile",
    "components",
    "payload",
    "composition_digest",
}


def _unknown(reason: str, **details: Any) -> NoReturn:
    raise UnknownSemanticOperator(
        "artifact envelope cannot be dispatched to a candidate schema",
        diagnostics={"reason": reason, **details},
    )


def _mismatch(reason: str, **details: Any) -> NoReturn:
    raise RevisionMismatch(
        "artifact envelope does not match the candidate pair's pinned coordinates",
        diagnostics={"reason": reason, **details},
    )


def _envelope(artifact: Any, keys: set[str], schema: str, digest_field: str) -> dict:
    if type(artifact) is not dict:
        _unknown("envelope_not_mapping")
    present = set(artifact) - {"generated_by"}
    if present != keys:
        _unknown(
            "envelope_fields_unsupported",
            missing=sorted(keys - present),
            unexpected=sorted(present - keys),
        )
    if artifact["schema"] != schema:
        _unknown("envelope_schema_unsupported", envelope_schema=artifact["schema"])
    if artifact[digest_field] != envelope_digest(artifact, digest_field):
        _mismatch("envelope_digest_mismatch", field=digest_field)
    return artifact


def _text(value: Any) -> bool:
    return type(value) is str and bool(value.strip())


def _coordinate(value: Any, context: str) -> dict:
    if (
        type(value) is not dict
        or not _text(value.get("ref"))
        or type(value.get("digest")) is not str
        or not _DIGEST.fullmatch(value["digest"])
    ):
        _unknown("pinned_coordinate_malformed", context=context)
    return value


def _provenance(pair: dict) -> dict:
    """Check the provenance fields dispatch reads; the pair is not authenticated.

    ``verify_candidate_pair`` checks structure and the digest manifest, which a
    tampered pair can recompute, so malformed provenance must fail closed here
    instead of raising an untyped error.
    """
    provenance = pair["provenance"]
    _coordinate(provenance.get("projection_profile"), "projection_profile")
    _coordinate(provenance.get("composition_profile"), "composition_profile")
    sources = provenance.get("sources")
    if type(sources) is not list or not sources:
        _unknown("pinned_sources_malformed", context="sources")
    for index, source in enumerate(sources):
        if (
            type(source) is not dict
            or not all(
                _text(source.get(key))
                for key in ("source_class", "source_ref", "source_digest")
            )
            or not _DIGEST.fullmatch(source["source_digest"])
        ):
            _unknown("pinned_source_malformed", context=f"sources[{index}]")
    return provenance


def _pinned_source(pair: dict, source_ref: Any, source_digest: Any) -> dict:
    matches = [s for s in _provenance(pair)["sources"] if s["source_ref"] == source_ref]
    if len(matches) != 1:
        _unknown("source_ref_not_pinned_once", source_ref=source_ref)
    if matches[0]["source_digest"] != source_digest:
        _mismatch("source_digest_mismatch", source_ref=source_ref)
    return matches[0]


def validate_projection_artifact(pair: dict, artifact: Any) -> dict[str, Any]:
    """Validate one projection artifact against its source-specific candidate shape.

    Raises ``UnknownSemanticOperator`` for an unsupported envelope or unpinned
    identity, ``RevisionMismatch`` for a coordinate or digest mismatch, and
    ``StructuralValidationFailed`` when the payload violates its shape.
    """
    verify_candidate_pair(pair)
    _provenance(pair)
    envelope = _envelope(
        artifact, _PROJECTION_ENVELOPE, PROJECTION_ARTIFACT_SCHEMA, "projection_digest"
    )
    profile = pair["provenance"]["projection_profile"]
    if (
        envelope["projection_profile_ref"] != profile["ref"]
        or envelope["projection_profile_digest"] != profile["digest"]
    ):
        _mismatch("projection_profile_mismatch")
    source = _pinned_source(pair, envelope["source_ref"], envelope["source_digest"])
    validate_candidate_projection(
        pair["projection_schema"],
        envelope["payload"],
        source_class=source["source_class"],
        source_ref=source["source_ref"],
    )
    return {
        "status": "conforms",
        "schema_id": pair["projection_schema"]["schema_id"],
        "source_class": source["source_class"],
        "source_ref": source["source_ref"],
        "projection_schema_digest": pair["output_digests"]["projection_schema"],
        "dispatch_basis": "pinned_envelope_identity_not_payload_fields",
    }


def validate_composed_artifact(pair: dict, composed: Any) -> dict[str, Any]:
    """Validate a composed artifact: exact components, then exact namespaces."""
    verify_candidate_pair(pair)
    _provenance(pair)
    envelope = _envelope(
        composed, _COMPOSED_ENVELOPE, COMPOSED_ARTIFACT_SCHEMA, "composition_digest"
    )
    profile = pair["provenance"]["composition_profile"]
    if envelope["composition_profile"] != {
        "ref": profile["ref"],
        "digest": profile["digest"],
    }:
        _mismatch("composition_profile_mismatch")
    components = envelope["components"]
    # Every component binds an exact projection: both fields, the digest in
    # semantic-digest form (the l9.composed-projection/v1 component shape).
    if type(components) is not list or any(
        type(c) is not dict
        or set(c) != _COMPONENT_KEYS
        or not _text(c["projection_ref"])
        or type(c["projection_digest"]) is not str
        or not _DIGEST.fullmatch(c["projection_digest"])
        for c in components
    ):
        _unknown("components_malformed")
    observed = [c["projection_ref"] for c in components]
    projection = pair["provenance"]["projection_profile"]["ref"]
    expected = [
        projection_ref(projection, source["source_ref"])
        for source in pair["provenance"]["sources"]
    ]
    if len(observed) != len(set(observed)):
        raise StructuralValidationFailed(
            "composed artifact names a component more than once",
            diagnostics={"reason": "duplicate_component"},
        )
    if set(observed) != set(expected):
        raise StructuralValidationFailed(
            "composed artifact components do not cover the pinned sources exactly",
            diagnostics={
                "reason": "component_coverage_mismatch",
                "missing": sorted(set(expected) - set(observed)),
                "unexpected": sorted(set(observed) - set(expected)),
            },
        )
    validate_candidate_composition(pair["composition_schema"], envelope["payload"])
    return {
        "status": "conforms",
        "schema_id": pair["composition_schema"]["schema_id"],
        "namespaces": list(pair["composition_schema"]["required_namespaces"]),
        "composition_schema_digest": pair["output_digests"]["composition_schema"],
        "dispatch_basis": "pinned_envelope_identity_not_payload_fields",
    }

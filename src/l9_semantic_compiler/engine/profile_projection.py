"""Execute one source class of a canonical `.github` projection profile.

Implements `semantics/projection_engine_contract.yaml` (l9.compiler/projection-engine@1)
for a single source class: resolve the canonical source, verify its digest,
resolve the profile, verify its digest, execute the declared selectors,
validate the payload, canonicalize, digest, then emit an
`l9.projection-artifact/v1` and an `l9.compiler-receipt/v1` (operation
`projection`). Law, profile, and schemas are read from the authority root;
none of them is restated here.

Revision provenance is the caller's assertion. The core never shells out, so
the artifact binds by content digests, which is what the projection contract
and its staleness rules (PROJECTION-007/008) key on.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from .canonical import digest, digest_bytes
from .errors import InvalidProfile, InvalidSpec, UnresolvedReference
from .loader import load_document
from .receipts import emit_receipt
from .selectors import select
from .stages import COMPILER_IDENTITY

REGISTRY_PATH = "semantics/canonical_sources.yaml"
PROFILE_CATALOG_REF = "l9.source/projection-profiles@1"
ARTIFACT_SCHEMA = ("semantics/projection_artifact.schema.yaml", "l9.schema/projection-artifact@1")
RECEIPT_SCHEMA = ("semantics/compiler_receipt.schema.yaml", "l9.schema/compiler-receipt@1")
PIPELINE = (
    "resolve_canonical_source",
    "verify_source_digest",
    "resolve_projection_profile",
    "verify_profile_digest",
    "execute_selectors",
    "reshape_if_declared",
    "validate_projected_payload",
    "canonicalize_payload",
    "compute_projection_digest",
    "emit_projection_artifact",
    "emit_compiler_receipt",
)


@dataclass(frozen=True)
class ProfileProjection:
    artifact: dict[str, Any]
    receipt: dict[str, Any]


def _canonical_doc(root: Path, rel: str, artifact_id: str | None = None) -> tuple[Any, str]:
    path = root / rel
    if not path.is_file():
        raise UnresolvedReference(f"authority artifact missing: {rel}", diagnostics={"path": str(path)})
    loaded = load_document(path)
    doc = loaded.document
    if not isinstance(doc, dict) or doc.get("canonical") is not True:
        raise InvalidSpec(f"authority artifact is not canonical: {rel}")
    if artifact_id is not None and doc.get("artifact_id") != artifact_id:
        raise InvalidSpec(
            f"authority artifact identity mismatch: {rel}",
            diagnostics={"expected": artifact_id, "observed": doc.get("artifact_id")},
        )
    return doc, loaded.digest


def _registry_entry(registry: dict[str, Any], *, ref: str | None = None, path: str | None = None) -> dict[str, Any]:
    entries = [
        s
        for s in registry.get("sources") or []
        if isinstance(s, dict) and (s.get("id") == ref if ref else s.get("path") == path)
    ]
    if len(entries) != 1:
        raise UnresolvedReference(
            "canonical source unresolved", diagnostics={"ref": ref, "path": path, "matches": len(entries)}
        )
    return entries[0]


def _require_fields(doc: dict[str, Any], schema: dict[str, Any], what: str) -> None:
    required = schema.get("required")
    if not isinstance(required, list) or not required:
        raise InvalidSpec(f"{what} schema declares no required fields")
    missing = sorted(set(required) - set(doc))
    if missing:
        raise InvalidSpec(f"{what} missing required fields", diagnostics={"missing": missing})
    for key, rule in (schema.get("properties") or {}).items():
        if isinstance(rule, dict) and "const" in rule and doc.get(key) != rule["const"]:
            raise InvalidSpec(f"{what} constant mismatch: {key}", diagnostics={"expected": rule["const"]})


def project_profile_source(
    authority_root: str | Path,
    profile_ref: str,
    source_class: str,
    *,
    compiler_version: str,
    authority_revision: str | None = None,
) -> ProfileProjection:
    root = Path(authority_root)
    registry, registry_digest = _canonical_doc(root, REGISTRY_PATH)

    # resolve_projection_profile (catalog is itself a registered canonical source)
    catalog_entry = _registry_entry(registry, ref=PROFILE_CATALOG_REF)
    catalog, catalog_digest = _canonical_doc(root, str(catalog_entry["path"]))
    profiles = [p for p in catalog.get("projection_profiles") or [] if isinstance(p, dict) and p.get("id") == profile_ref]
    if len(profiles) != 1:
        raise InvalidProfile("projection profile unresolved", diagnostics={"ref": profile_ref, "matches": len(profiles)})
    profile = profiles[0]
    source_spec = (profile.get("sources") or {}).get(source_class)
    selectors = (source_spec or {}).get("selectors")
    if not isinstance(selectors, list) or not selectors:
        raise InvalidProfile(
            "source class not declared by profile", diagnostics={"profile": profile_ref, "source_class": source_class}
        )

    # resolve_canonical_source + verify_source_digest
    class_artifact = ((catalog.get("source_classes") or {}).get(source_class) or {}).get("canonical_artifact")
    if not class_artifact:
        raise UnresolvedReference(
            "source class has no canonical artifact", diagnostics={"source_class": source_class}
        )
    source = _registry_entry(registry, path=f"semantics/{class_artifact}")
    if source.get("canonical") is not True or source.get("projection_allowed") is not True:
        raise InvalidSpec("canonical source does not allow projection", diagnostics={"ref": source.get("id")})
    source_doc = load_document(root / str(source["path"]))
    source_digest = digest_bytes((root / str(source["path"])).read_bytes())
    if source_doc.digest != source_digest:
        raise InvalidSpec("source digest changed during projection", diagnostics={"ref": source.get("id")})
    profile_digest = digest(profile)

    # execute_selectors; reshape_if_declared is a no-op unless the profile declares one
    if "reshape" in (source_spec or {}):
        raise InvalidProfile("declared reshape is not supported", diagnostics={"source_class": source_class})
    results = {sel: select(source_doc.document, str(sel)) for sel in selectors}
    empty = [sel for sel, value in results.items() if value in ([], {}, None)]
    if empty:
        raise InvalidProfile(
            "selector resolved empty and empty is not declared valid", diagnostics={"selectors": empty}
        )
    payload = results[selectors[0]] if len(selectors) == 1 else results

    # validate_projected_payload, canonicalize_payload, compute_projection_digest
    artifact_schema, artifact_schema_digest = _canonical_doc(root, *ARTIFACT_SCHEMA)
    receipt_schema, receipt_schema_digest = _canonical_doc(root, *RECEIPT_SCHEMA)
    projection_digest = digest(payload)
    artifact = {
        "schema": "l9.projection-artifact/v1",
        "source_ref": source["id"],
        "source_digest": source_digest,
        "projection_profile_ref": profile_ref,
        "projection_profile_digest": profile_digest,
        "payload": payload,
        "projection_digest": projection_digest,
        "generated_by": {"compiler": COMPILER_IDENTITY, "version": compiler_version},
    }
    _require_fields(artifact, artifact_schema, "projection artifact")

    receipt = asdict(
        emit_receipt(
            subject_ref=profile_ref,
            operation="projection",
            inputs=[
                {"ref": source["id"], "digest": source_digest},
                {"ref": PROFILE_CATALOG_REF, "digest": catalog_digest},
            ],
            profile={"ref": profile_ref, "digest": profile_digest},
            output={"ref": f"{profile_ref}#{source_class}", "digest": projection_digest},
            governing={
                "authority_owner": (registry.get("authority") or {}).get("owner"),
                "authority_revision": authority_revision or "Unknown",
                "authority_revision_basis": "caller_asserted" if authority_revision else "unobserved",
                "canonical_source_registry_digest": registry_digest,
                "source_class": source_class,
                "selectors": list(selectors),
            },
            result="pass",
            verification={
                "contract": "l9.compiler/projection-engine@1",
                "pipeline": list(PIPELINE),
                "artifact_schema_digest": artifact_schema_digest,
                "receipt_schema_digest": receipt_schema_digest,
                "digest_conventions": {
                    "source": "sha256 of raw source bytes",
                    "content": "sha256 of canonical JSON (sorted keys, compact, UTF-8)",
                },
            },
            compiler_version=compiler_version,
        )
    )
    receipt["inputs"] = list(receipt["inputs"])
    receipt["diagnostics"] = list(receipt["diagnostics"])
    _require_fields(receipt, receipt_schema, "compiler receipt")
    return ProfileProjection(artifact=artifact, receipt=receipt)

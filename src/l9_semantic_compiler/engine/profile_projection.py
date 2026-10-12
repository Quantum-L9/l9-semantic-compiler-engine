"""Execute one source class of a canonical `.github` projection profile.

Implements `semantics/projection_engine_contract.yaml` (l9.compiler/projection-engine@1)
for a single source class: resolve the canonical source, verify its digest,
resolve the profile, verify its digest, execute the declared selector,
validate the payload, canonicalize, digest, then emit an
`l9.projection-artifact/v1` and an `l9.compiler-receipt/v1` (operation
`projection`). Law, profile, and schemas are read from the authority root;
none of them is restated here.

The contract lists the canonical source digest and the projection profile
digest as required inputs, so both must be pinned by the caller and must match;
a run without both pins is refused before anything is read or written. Revision
provenance is the caller's assertion. The core never shells out, so the artifact
binds by content digests, which is what the projection contract and its
staleness rules (PROJECTION-007/008) key on. The digests are unkeyed: they bind
content, not producer authenticity.

`write_projection_pair` publishes the artifact and receipt immutably into a
content-addressed directory, writing the receipt last. A receipt therefore
exists only next to the exact artifact it binds; an interrupted write leaves no
receipt, and an existing pair is never overwritten.
"""

from __future__ import annotations

import json
import math
import re
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import yaml

from .canonical import atomic_write_immutable_bytes, digest, digest_bytes
from .errors import (
    InternalFailure,
    InvalidProfile,
    InvalidRequest,
    InvalidSpec,
    UnresolvedReference,
)
from .receipts import emit_receipt
from .selectors import select
from .stages import COMPILER_IDENTITY

REGISTRY = ("semantics/canonical_sources.yaml", "l9.canonical-sources/global@1")
PROFILE_CATALOG_REF = "l9.source/projection-profiles@1"
PROFILE_CATALOG_ID = "l9.projection-profile-catalog/global@1"
COMPILER_MANIFEST = (
    "semantics/generic_compiler_manifest.yaml",
    "l9.generic-compiler/global@1",
)
ARTIFACT_SCHEMA = ("projection_artifact.schema.yaml", "l9.schema/projection-artifact@1")
RECEIPT_SCHEMA = ("compiler_receipt.schema.yaml", "l9.schema/compiler-receipt@1")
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
_SOURCE_CLASS = re.compile(r"[a-z0-9_]+")


@dataclass(frozen=True)
class ProfileProjection:
    artifact: dict[str, Any]
    receipt: dict[str, Any]


class _UniqueKeyLoader(yaml.SafeLoader):
    """SafeLoader that rejects duplicate mapping keys instead of keeping the last."""


def _unique_mapping(
    loader: _UniqueKeyLoader, node: yaml.MappingNode, deep: bool = False
) -> dict[Any, Any]:
    keys = [loader.construct_object(k, deep=deep) for k, _ in node.value]
    dupes = sorted({str(k) for k in keys if keys.count(k) > 1})
    if dupes:
        raise InvalidSpec(
            "duplicate mapping keys in authority document", diagnostics={"keys": dupes}
        )
    return loader.construct_mapping(node, deep=deep)


_UniqueKeyLoader.add_constructor(
    yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _unique_mapping
)


def _strict_json(value: Any, at: str = "$") -> Any:
    """Return `value` if it is exactly representable as JSON; raise otherwise.

    The canonical digest stringifies keys and the JSON writer renders values, so
    any non-JSON type (non-str key, date, NaN) would let the written payload and
    its digest disagree.
    """
    if value is None or isinstance(value, (bool, str)):
        return value
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        if not math.isfinite(value):
            raise InvalidSpec(
                "non-finite number in projected content", diagnostics={"at": at}
            )
        return value
    if isinstance(value, list):
        return [_strict_json(v, f"{at}[{i}]") for i, v in enumerate(value)]
    if isinstance(value, dict):
        bad = [repr(k) for k in value if not isinstance(k, str)]
        if bad:
            raise InvalidSpec(
                "non-string mapping key in projected content",
                diagnostics={"at": at, "keys": bad},
            )
        return {k: _strict_json(v, f"{at}.{k}") for k, v in value.items()}
    raise InvalidSpec(
        "non-JSON value in projected content",
        diagnostics={"at": at, "type": type(value).__name__},
    )


def _confined(root: Path, rel: Any) -> Path:
    if (
        not isinstance(rel, str)
        or not rel
        or Path(rel).is_absolute()
        or ".." in Path(rel).parts
    ):
        raise InvalidSpec(
            "authority path is not a confined relative path",
            diagnostics={"path": repr(rel)},
        )
    path = root / rel
    if not path.resolve().is_relative_to(root.resolve()):
        raise InvalidSpec(
            "authority path escapes the authority root", diagnostics={"path": rel}
        )
    return path


def _read(root: Path, rel: Any) -> tuple[Any, bytes]:
    path = _confined(root, rel)
    if not path.is_file():
        raise UnresolvedReference(
            f"authority artifact missing: {rel}", diagnostics={"path": str(path)}
        )
    raw = path.read_bytes()
    try:
        doc = yaml.load(raw.decode("utf-8"), Loader=_UniqueKeyLoader)
    except yaml.YAMLError as exc:
        raise InvalidSpec(f"malformed authority document {rel}: {exc}") from exc
    if not isinstance(doc, dict):
        raise InvalidSpec(f"authority document is not a mapping: {rel}")
    return doc, raw


def _canonical_doc(
    root: Path, rel: str, artifact_id: str
) -> tuple[dict[str, Any], str]:
    doc, raw = _read(root, rel)
    if doc.get("canonical") is not True:
        raise InvalidSpec(f"authority artifact is not canonical: {rel}")
    if doc.get("artifact_id") != artifact_id:
        raise InvalidSpec(
            f"authority artifact identity mismatch: {rel}",
            diagnostics={"expected": artifact_id, "observed": doc.get("artifact_id")},
        )
    return doc, digest_bytes(raw)


def _declared_schema(
    root: Path, manifest: dict[str, Any], name: str, artifact_id: str
) -> tuple[dict[str, Any], str]:
    """Resolve an artifact schema only through the compiler manifest that declares it."""
    declared = (manifest.get("requires") or {}).get("artifact_schemas")
    if not isinstance(declared, list) or name not in declared:
        raise UnresolvedReference(
            "artifact schema not declared by the compiler manifest",
            diagnostics={"schema": name},
        )
    return _canonical_doc(root, f"semantics/{name}", artifact_id)


def _mapping(value: Any, what: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise InvalidProfile(
            f"{what} is not a mapping", diagnostics={"type": type(value).__name__}
        )
    return value


def _registry_entry(
    registry: dict[str, Any], *, ref: str | None = None, path: str | None = None
) -> dict[str, Any]:
    sources = registry.get("sources")
    if not isinstance(sources, list):
        raise InvalidSpec("canonical source registry has no source list")
    entries = [
        s
        for s in sources
        if isinstance(s, dict)
        and (s.get("id") == ref if ref else s.get("path") == path)
    ]
    if len(entries) != 1:
        raise UnresolvedReference(
            "canonical source unresolved",
            diagnostics={"ref": ref, "path": path, "matches": len(entries)},
        )
    return entries[0]


def _verify_digest(name: str, actual: str, expected: str) -> str:
    if actual != expected:
        raise InvalidSpec(
            f"{name} digest mismatch",
            diagnostics={"expected": expected, "observed": actual},
        )
    return "verified_against_expected"


def _require_fields(doc: dict[str, Any], schema: dict[str, Any], what: str) -> None:
    required = schema.get("required")
    if not isinstance(required, list) or not required:
        raise InvalidSpec(f"{what} schema declares no required fields")
    missing = sorted(set(required) - set(doc))
    if missing:
        raise InvalidSpec(
            f"{what} missing required fields", diagnostics={"missing": missing}
        )
    for key, rule in (schema.get("properties") or {}).items():
        if isinstance(rule, dict) and "const" in rule and doc.get(key) != rule["const"]:
            raise InvalidSpec(
                f"{what} constant mismatch: {key}",
                diagnostics={"expected": rule["const"]},
            )


def project_profile_source(
    authority_root: str | Path,
    profile_ref: str,
    source_class: str,
    *,
    compiler_version: str,
    authority_revision: str | None = None,
    expected_source_digest: str | None = None,
    expected_profile_digest: str | None = None,
) -> ProfileProjection:
    root = Path(authority_root)
    missing = [
        name
        for name, pin in (
            ("expected_source_digest", expected_source_digest),
            ("expected_profile_digest", expected_profile_digest),
        )
        if not pin
    ]
    if missing:
        raise InvalidRequest(
            "projection requires pinned source and profile digests",
            diagnostics={"missing": missing},
        )
    if not _SOURCE_CLASS.fullmatch(source_class or ""):
        raise InvalidProfile(
            "source class name is not a plain identifier",
            diagnostics={"source_class": source_class},
        )
    registry, registry_digest = _canonical_doc(root, *REGISTRY)

    # resolve_projection_profile (the catalog is itself a registered canonical source)
    catalog_entry = _registry_entry(registry, ref=PROFILE_CATALOG_REF)
    catalog, catalog_digest = _canonical_doc(
        root, catalog_entry.get("path"), PROFILE_CATALOG_ID
    )
    profiles = catalog.get("projection_profiles")
    if not isinstance(profiles, list):
        raise InvalidProfile("profile catalog has no profile list")
    matches = [
        p for p in profiles if isinstance(p, dict) and p.get("id") == profile_ref
    ]
    if len(matches) != 1:
        raise InvalidProfile(
            "projection profile unresolved",
            diagnostics={"ref": profile_ref, "matches": len(matches)},
        )
    profile = _strict_json(matches[0], "$.profile")
    source_spec = _mapping(
        _mapping(profile.get("sources"), "profile sources").get(source_class),
        "source class spec",
    )
    selectors = source_spec.get("selectors")
    if (
        not isinstance(selectors, list)
        or not selectors
        or not all(isinstance(s, str) for s in selectors)
    ):
        raise InvalidProfile(
            "source class declares no string selectors",
            diagnostics={"source_class": source_class},
        )
    if len(selectors) != 1:
        # A multi-selector class needs a declared reshape to define its payload shape.
        raise InvalidProfile(
            "multi-selector source class has no declared payload shape",
            diagnostics={"selectors": selectors},
        )
    if "reshape" in source_spec:
        raise InvalidProfile(
            "declared reshape is not supported",
            diagnostics={"source_class": source_class},
        )

    # verify_profile_digest
    profile_digest = digest(profile)
    profile_verification = _verify_digest(
        "profile", profile_digest, expected_profile_digest
    )

    # resolve_canonical_source + verify_source_digest
    source_classes = _mapping(
        catalog.get("source_classes"), "profile catalog source_classes"
    )
    class_artifact = _mapping(
        source_classes.get(source_class), "source class entry"
    ).get("canonical_artifact")
    if not isinstance(class_artifact, str) or not class_artifact:
        raise UnresolvedReference(
            "source class has no canonical artifact",
            diagnostics={"source_class": source_class},
        )
    source = _registry_entry(registry, path=f"semantics/{class_artifact}")
    if (
        source.get("canonical") is not True
        or source.get("projection_allowed") is not True
    ):
        raise InvalidSpec(
            "canonical source does not allow projection",
            diagnostics={"ref": source.get("id")},
        )
    source_doc, source_raw = _read(root, source.get("path"))
    if source_doc.get("canonical") is not True:
        raise InvalidSpec(
            "source document is not canonical", diagnostics={"ref": source.get("id")}
        )
    source_digest = digest_bytes(source_raw)
    source_verification = _verify_digest(
        "source", source_digest, expected_source_digest
    )

    # execute_selectors -> validate_projected_payload -> canonicalize_payload
    selected = select(source_doc, selectors[0])
    if selected in ([], {}, None):
        raise InvalidProfile(
            "selector resolved empty and empty is not declared valid",
            diagnostics={"selectors": selectors},
        )
    payload = json.loads(
        json.dumps(_strict_json(selected, "$.payload"), allow_nan=False)
    )
    projection_digest = digest(payload)

    manifest, manifest_digest = _canonical_doc(root, *COMPILER_MANIFEST)
    artifact_schema, artifact_schema_digest = _declared_schema(
        root, manifest, *ARTIFACT_SCHEMA
    )
    receipt_schema, receipt_schema_digest = _declared_schema(
        root, manifest, *RECEIPT_SCHEMA
    )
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
            output={
                "ref": f"{profile_ref}#{source_class}",
                "digest": projection_digest,
            },
            governing={
                "authority_owner": (registry.get("authority") or {}).get("owner"),
                "authority_revision": authority_revision or "Unknown",
                "authority_revision_basis": "caller_asserted"
                if authority_revision
                else "unobserved",
                "canonical_source_registry_digest": registry_digest,
                "source_class": source_class,
                "selectors": list(selectors),
            },
            # Both required digest inputs were pinned and matched above; any other
            # outcome raised before this point.
            result="pass",
            verification={
                "contract": "l9.compiler/projection-engine@1",
                "pipeline": [
                    {
                        "step": step,
                        "status": {
                            "verify_source_digest": source_verification,
                            "verify_profile_digest": profile_verification,
                            "reshape_if_declared": "none_declared",
                        }.get(step, "performed"),
                    }
                    for step in PIPELINE
                ],
                "digest_verification": {
                    "source": source_verification,
                    "profile": profile_verification,
                },
                "reshape": "none_declared",
                "payload_validation": "artifact_envelope_only; profile output schema not resolvable upstream",
                "authenticity": "unsigned; content digests are unkeyed and do not authenticate the producer",
                "compiler_manifest_digest": manifest_digest,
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


def _json_bytes(value: dict[str, Any]) -> bytes:
    text = json.dumps(
        value, indent=2, sort_keys=True, ensure_ascii=False, allow_nan=False
    )
    return (text + "\n").encode("utf-8")


def write_projection_pair(
    projection: ProfileProjection, output_dir: str | Path
) -> list[Path]:
    """Publish one artifact/receipt pair immutably; return the two paths.

    The pair lands in `<output_dir>/<source_class>/<receipt digest hex>/`. Both
    documents are serialized first, the artifact is published, and the receipt
    is published last, so a receipt is present only beside the artifact it
    binds. Re-publishing identical bytes is a no-op; any different existing
    content at either path is refused rather than replaced.
    """
    artifact, receipt = projection.artifact, projection.receipt
    if receipt["output"]["digest"] != artifact["projection_digest"]:
        raise InternalFailure(
            "receipt output does not bind the projection artifact",
            diagnostics={
                "receipt_output": receipt["output"]["digest"],
                "projection_digest": artifact["projection_digest"],
            },
        )
    source_class = receipt["governing_coordinates"]["source_class"]
    pair_dir = (
        Path(output_dir) / source_class / receipt["receipt_digest"].split(":", 1)[1]
    )
    files = [
        (pair_dir / "projection.json", _json_bytes(artifact)),
        (pair_dir / "receipt.json", _json_bytes(receipt)),
    ]
    for path, data in files:
        try:
            atomic_write_immutable_bytes(path, data)
        except FileExistsError as exc:
            raise InternalFailure(
                "immutable projection output collision",
                diagnostics={"path": str(path)},
            ) from exc
    return [path for path, _ in files]

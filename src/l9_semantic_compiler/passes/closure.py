"""ProductManifest closure digest (product_manifest.schema.yaml#closure_digest_definition, F1 candidate).

Stage 8 fixture IRs and Stage 12 conformance IRs bind the closure digest: the semantic digest of the
ProductManifest without ``manifest_digest``, ``closure_digest`` and ``conformance.compilation``. It
exists before Stage 13 writes ``manifest_digest``; a manifest that records ``conformance.compilation``
also records ``closure_digest`` and both compiled IR digests.
"""

from __future__ import annotations

import copy
from collections.abc import Mapping
from typing import Any

from ..engine.canonical import digest
from ..engine.errors import StructuralValidationFailed
from .conformance import COMPILED

CLOSURE_RULE = "manifest_closure_digest_is_the_semantic_digest_of_the_manifest_without_manifest_digest_closure_digest_and_conformance_compilation"
RECORDING_RULE = "a_manifest_that_records_conformance_compilation_records_closure_digest_and_the_compiled_fixture_and_conformance_ir_digests"
_COMPILED_DIGESTS = ("fixture_ir_digest", "conformance_ir_digest")


def closure_digest(manifest: Mapping[str, Any]) -> str:
    """The semantic digest of *manifest* without its two digests and conformance.compilation."""
    body = copy.deepcopy(dict(manifest))
    body.pop("manifest_digest", None)
    body.pop("closure_digest", None)
    conformance = body.get("conformance")
    if isinstance(conformance, dict):
        conformance.pop("compilation", None)
    return digest(body)


def record_compilation(
    manifest: dict[str, Any], stages: Mapping[str, Mapping[str, Any]]
) -> None:
    """Write ``conformance.compilation`` and ``closure_digest`` into *manifest* when both stages are compiled.

    Nothing is written otherwise: the schema asks for both digests wherever a compilation is recorded, and a
    stage that did not run has none. What it says instead is in the record beside the manifest.
    """
    stage_of = {"fixture_ir_digest": "fixtures", "conformance_ir_digest": "conformance"}
    if any(stages[stage].get("status") != COMPILED for stage in stage_of.values()):
        return
    missing = [k for k, stage in stage_of.items() if not stages[stage].get(k)]
    if missing:
        raise StructuralValidationFailed(
            "a compiled conformance stage names no digest",
            diagnostics={"missing": missing},
        )
    manifest["closure_digest"] = closure_digest(manifest)
    manifest["conformance"]["compilation"] = {
        k: stages[stage][k] for k, stage in stage_of.items()
    }


def manifest_closure_violations(manifest: Mapping[str, Any]) -> list[dict[str, str]]:
    """The closure and recording rules over one ProductManifest."""
    violations: list[dict[str, str]] = []
    recorded = manifest.get("closure_digest")
    if recorded is not None and recorded != closure_digest(manifest):
        violations.append(
            {
                "rule": CLOSURE_RULE,
                "detail": "$.closure_digest: is not the closure digest of the manifest",
            }
        )
    conformance = manifest.get("conformance")
    compilation = (
        conformance.get("compilation") if isinstance(conformance, Mapping) else None
    )
    if compilation is not None:
        if recorded is None:
            violations.append(
                {
                    "rule": RECORDING_RULE,
                    "detail": "$.closure_digest: absent although conformance.compilation is recorded",
                }
            )
        missing = [
            k
            for k in _COMPILED_DIGESTS
            if not isinstance(compilation, Mapping) or not compilation.get(k)
        ]
        if missing:
            violations.append(
                {
                    "rule": RECORDING_RULE,
                    "detail": f"$.conformance.compilation: records no {', '.join(missing)}",
                }
            )
    return violations

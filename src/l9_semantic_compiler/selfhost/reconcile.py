from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import yaml

from ..engine.canonical import atomic_write_if_changed_bytes, digest_bytes
from ..engine.compiler import CompilationRequest, SemanticCompiler
from ..engine.errors import RevisionMismatch, UnsatisfiedPrecondition
from ..engine.loader import load_document
from ..engine.registry import SemanticRegistry
from ..passes.conformance import REPOSITORY_STRUCTURE_REALIZED
from ..product.compiler import ProductBuild, compile_product

# The repository projection lowers the product into implementation artifacts (README, AGENTS.md,
# CLAUDE.md, .l9 ledgers). Under l9.compiler/generic@1
# (`implementation_lowering_requires_resolved_product_manifest`) and ADR-008 that lowering may
# consume only a ProductManifest satisfying the resolved-manifest gate, and the manifest is derived
# proof-carrying evidence, never semantic authority. So the manifest enters the compilation as one
# exact P2 dependency coordinate under this ref: its identity and content digest bind the receipt
# and the incremental snapshot, no binding selects from it, and a changed manifest invalidates the
# projection through the existing dependency-currentness machinery.
_PRODUCT_MANIFEST_REF_PREFIX = "l9.product-manifest/"
_MANIFEST_PROVENANCE_DIGESTS = {
    "product-topology.yaml": "product_topology_digest",
    "repository-spec.yaml": "repository_spec_digest",
    "workflow-spec.yaml": "workflow_spec_digest",
}


@dataclass(frozen=True)
class ReconcileResult:
    changed: tuple[str, ...]
    unchanged: tuple[str, ...]
    compiler_statuses: dict[str, str]
    digest: str


def _write_if_changed(path: Path, data: bytes) -> bool:
    return atomic_write_if_changed_bytes(path, data)


def _seed_identity(doc: dict[str, Any], name: str) -> tuple[str, str, str]:
    provenance = doc.get("provenance", {}) if isinstance(doc, dict) else {}
    current_revision = provenance.get("current_revision")
    if not isinstance(current_revision, str) or not current_revision.strip():
        raise ValueError(f"{name} requires non-empty provenance.current_revision")
    if name == "product-topology.yaml":
        return (
            str(doc["product"]["id"]),
            current_revision,
            str(
                doc.get("identity", {}).get("semantic_owner")
                or "Quantum-L9/l9-semantic-compiler"
            ),
        )
    if name == "repository-spec.yaml":
        return (
            str(doc["repository"]["id"]),
            current_revision,
            str(
                doc.get("identity", {}).get("semantic_owner")
                or "Quantum-L9/l9-semantic-compiler"
            ),
        )
    return (
        str(doc["workflow"]["id"]),
        current_revision,
        str(
            doc.get("workflow", {}).get("semantic_owner")
            or "Quantum-L9/l9-semantic-compiler"
        ),
    )


def _receipt_bytes(receipt) -> bytes:
    return yaml.safe_dump(asdict(receipt), sort_keys=True, allow_unicode=True).encode()


def _record_receipt(
    path: Path, result, changed: list[str], unchanged: list[str], root: Path
) -> None:
    if result.status != "succeeded":
        unchanged.append(str(path.relative_to(root)))
        return
    data = _receipt_bytes(result.receipt)
    (changed if _write_if_changed(path, data) else unchanged).append(
        str(path.relative_to(root))
    )


def _compile_seed(root: Path, compiler: SemanticCompiler, name: str):
    loaded = load_document(root / name)
    ref, revision, _ = _seed_identity(loaded.document, name)
    out_root = root / ".l9/compiler/selfhost/seeds"
    receipt_path = root / ".l9/compiler/receipts/selfhost" / f"{name}.receipt.yaml"
    request = CompilationRequest(
        str(root / name),
        ref,
        revision,
        loaded.digest,
        {
            "ref": "l9.compilation/repository-self-host-seed@1",
            "revision": "version:1",
            "digest": digest_bytes(b"l9.compilation/repository-self-host-seed@1"),
        },
        [
            {
                "id": name,
                "path": name,
                "target_ir_contract": "l9.target-ir/yaml@1",
                "binding_chain": ["yaml/v1"],
            }
        ],
        True,
        [],
        "STRUCTURAL",
        str(out_root),
        str(receipt_path) if receipt_path.exists() else None,
    )
    return compiler.compile(request, registry=SemanticRegistry()), receipt_path


def _load_projection_profile(root: Path) -> tuple[dict[str, Any], str]:
    loaded = load_document(root / "profiles/repository-self-host.yaml")
    if (
        loaded.document.get("schema")
        != "l9.semantic-compiler-repository-self-host-profile/v1"
    ):
        raise ValueError("invalid repository self-host profile schema")
    return loaded.document, loaded.digest


def _resolved_product_build(root: Path) -> ProductBuild:
    """The ProductManifest an implementation-bound lowering may consume: the current one, gate-resolved.

    Fails closed with the typed precondition failure before any binding is composed or any
    implementation artifact or receipt is published. A manifest's existence is not resolution.
    """
    product = compile_product(
        topology_path=root / "product-topology.yaml",
        repository_path=root / "repository-spec.yaml",
        workflow_path=root / "workflow-spec.yaml",
        authority_lock_path=root / "semantics.lock.yaml",
        contract_catalog_path=root / "contracts/compiler-core.yaml",
    )
    # W2-3: the realization gate is post-build evidence (POST_BUILD_GATES); the self-host
    # projection is lowered from the manifest and does not wait on it. Only that gate's own
    # entry is set aside; any other unresolved entry refuses exactly as before.
    realization = f"resolved_manifest_gate:{REPOSITORY_STRUCTURE_REALIZED}"
    if not product.resolved and set(product.unresolved) != {realization}:
        manifest = product.product_manifest
        raise UnsatisfiedPrecondition(
            "implementation lowering requires a resolved ProductManifest",
            diagnostics={
                "precondition": "resolved_product_manifest",
                "product": manifest["product"]["id"],
                "manifest_digest": manifest["manifest_digest"],
                "unresolved": list(product.unresolved),
            },
        )
    return product


def _manifest_input(product: ProductBuild, lowered: dict[str, str]) -> dict[str, Any]:
    """Exact coordinate of the manifest the lowering is realized under.

    *lowered* maps each root document name to the digest of the bytes the projection actually
    loads. The manifest must be the realization of exactly those bytes; a manifest of other inputs,
    however resolved, is contradictory and fails closed.
    """
    manifest = product.product_manifest
    provenance = manifest["provenance"]
    expected = {
        name: provenance[key] for name, key in _MANIFEST_PROVENANCE_DIGESTS.items()
    }
    observed = {name: lowered.get(name) for name in _MANIFEST_PROVENANCE_DIGESTS}
    if observed != expected:
        raise RevisionMismatch(
            "ProductManifest does not realize the exact inputs being lowered",
            diagnostics={
                "manifest_digest": manifest["manifest_digest"],
                "manifest_input_digests": expected,
                "lowered_input_digests": observed,
            },
        )
    return {
        "ref": _PRODUCT_MANIFEST_REF_PREFIX + str(manifest["product"]["id"]),
        "revision": str(
            product.product_topology_ir["payload"]["provenance"]["current_revision"]
        ),
        "digest": manifest["manifest_digest"],
        "semantic_owner": str(manifest["authority"]["semantic_owner"]),
    }


def _compile_repository_projection(
    root: Path, compiler: SemanticCompiler, product: ProductBuild
):
    profile_doc, profile_digest = _load_projection_profile(root)
    root_name = str(profile_doc["semantic_spec"])
    root_loaded = load_document(root / root_name)
    root_ref, root_revision, _ = _seed_identity(root_loaded.document, root_name)

    registry = SemanticRegistry()
    semantic_inputs = []
    lowered = {root_name: root_loaded.digest}
    for name in profile_doc.get("semantic_inputs", []):
        loaded = load_document(root / name)
        ref, revision, owner = _seed_identity(loaded.document, name)
        registry.add(
            ref,
            root / name,
            revision=revision,
            semantic_owner=owner,
            expected_digest=loaded.digest,
        )
        semantic_inputs.append(
            {
                "ref": ref,
                "path": str(root / name),
                "revision": revision,
                "digest": loaded.digest,
                "semantic_owner": owner,
            }
        )
        lowered[name] = loaded.digest
    manifest_input = _manifest_input(product, lowered)
    registry.add_document(
        manifest_input["ref"],
        product.product_manifest,
        manifest_input["digest"],
        revision=manifest_input["revision"],
        semantic_owner=manifest_input["semantic_owner"],
    )
    semantic_inputs.append(manifest_input)

    receipt_path = (
        root / ".l9/compiler/receipts/selfhost/repository-projection.receipt.yaml"
    )
    request = CompilationRequest(
        str(root / root_name),
        root_ref,
        root_revision,
        root_loaded.digest,
        {
            "ref": profile_doc["id"],
            "revision": str(profile_doc["revision"]),
            "digest": profile_digest,
        },
        list(profile_doc["outputs"]),
        True,
        semantic_inputs,
        "STRUCTURAL",
        str(root),
        str(receipt_path) if receipt_path.exists() else None,
        profile_doc.get("target_observation_profile"),
    )
    return compiler.compile(request, registry=registry), receipt_path


def reconcile(root: str | Path = ".") -> ReconcileResult:
    root = Path(root)
    compiler = SemanticCompiler()
    changed: list[str] = []
    unchanged: list[str] = []
    statuses: dict[str, str] = {}

    seed_receipts: dict[str, Path] = {}
    for name in ("product-topology.yaml", "repository-spec.yaml", "workflow-spec.yaml"):
        result, receipt_path = _compile_seed(root, compiler, name)
        statuses[name] = result.status
        seed_receipts[name] = receipt_path
        for rel in result.provenance.get("incremental", {}).get(
            "rewritten_outputs", []
        ):
            changed.append(str(Path(".l9/compiler/selfhost/seeds") / rel))
        if not result.provenance.get("incremental", {}).get("rewritten_outputs"):
            unchanged.append(str(Path(".l9/compiler/selfhost/seeds") / name))
        _record_receipt(receipt_path, result, changed, unchanged, root)

    # Seeds above are generic serialization and carry no product-realization claim. The repository
    # projection below is implementation lowering: it starts only from a resolved, current manifest.
    product = _resolved_product_build(root)
    projection, projection_receipt_path = _compile_repository_projection(
        root, compiler, product
    )
    statuses["repository_projection"] = projection.status
    projection_incremental = projection.provenance.get("incremental", {})
    changed.extend(
        str(rel) for rel in projection_incremental.get("rewritten_outputs", [])
    )
    unchanged.extend(
        str(rel) for rel in projection_incremental.get("reused_outputs", [])
    )
    _record_receipt(projection_receipt_path, projection, changed, unchanged, root)

    proof = {
        "schema": "l9.semantic-compiler-self-host-proof/v3",
        "mode": "generic_compiler_repository_projection",
        "compiler_version": compiler.version,
        "seed_receipt_digests": {
            name: digest_bytes(path.read_bytes())
            for name, path in seed_receipts.items()
            if path.exists()
        },
        "repository_projection_receipt_digest": digest_bytes(
            projection_receipt_path.read_bytes()
        ),
        "target_observation_profile": _load_projection_profile(root)[0].get(
            "target_observation_profile"
        ),
        "product_manifest_digest": product.product_manifest["manifest_digest"],
        "resolved_manifest_gate": product.resolved,
        "generated": {
            rel: digest_bytes((root / rel).read_bytes())
            for rel in (
                "README.md",
                "AGENTS.md",
                "CLAUDE.md",
                ".l9/architecture.yaml",
                ".l9/ownership.yaml",
            )
            if (root / rel).exists()
        },
    }
    proof_bytes = yaml.safe_dump(proof, sort_keys=True, allow_unicode=True).encode()
    (
        changed
        if _write_if_changed(root / "SELF_HOST_PROOF.yaml", proof_bytes)
        else unchanged
    ).append("SELF_HOST_PROOF.yaml")
    return ReconcileResult(
        tuple(sorted(set(changed))),
        tuple(sorted(set(unchanged))),
        statuses,
        digest_bytes(proof_bytes),
    )

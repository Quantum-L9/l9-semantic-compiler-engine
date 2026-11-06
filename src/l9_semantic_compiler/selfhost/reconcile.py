from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import yaml

from ..engine.canonical import digest_bytes, atomic_write_if_changed_bytes
from ..engine.compiler import CompilationRequest, SemanticCompiler
from ..engine.loader import load_document
from ..engine.registry import SemanticRegistry
from ..product.compiler import compile_product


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


def _compile_repository_projection(root: Path, compiler: SemanticCompiler):
    profile_doc, profile_digest = _load_projection_profile(root)
    root_name = str(profile_doc["semantic_spec"])
    root_loaded = load_document(root / root_name)
    root_ref, root_revision, _ = _seed_identity(root_loaded.document, root_name)

    registry = SemanticRegistry()
    semantic_inputs = []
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

    projection, projection_receipt_path = _compile_repository_projection(root, compiler)
    statuses["repository_projection"] = projection.status
    projection_incremental = projection.provenance.get("incremental", {})
    changed.extend(
        str(rel) for rel in projection_incremental.get("rewritten_outputs", [])
    )
    unchanged.extend(
        str(rel) for rel in projection_incremental.get("reused_outputs", [])
    )
    _record_receipt(projection_receipt_path, projection, changed, unchanged, root)

    product = compile_product(
        topology_path=root / "product-topology.yaml",
        repository_path=root / "repository-spec.yaml",
        workflow_path=root / "workflow-spec.yaml",
        authority_lock_path=root / "semantics.lock.yaml",
        contract_catalog_path=root / "contracts/compiler-core.yaml",
    )
    if not product.resolved:
        raise ValueError(
            f"self-host requires resolved ProductManifest: {product.unresolved}"
        )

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

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path

import yaml

from .engine.canonical import atomic_write_if_changed_text
from .engine.compiler import CompilationRequest, SemanticCompiler
from .engine.errors import SemanticCompilerError
from .engine.failures import build_failure
from .engine.loader import load_document
from .engine.models import CompilationFailure
from .engine.profile_projection import project_profile_source
from .engine.registry import SemanticRegistry
from .passes.validate import validate_seed
from .product.compiler import compile_product, write_product_build
from .selfhost.reconcile import reconcile


def main(argv=None):
    p = argparse.ArgumentParser(prog="l9-semantic-compiler")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("validate-seeds")
    c = sub.add_parser("compile")
    c.add_argument("request")
    pb = sub.add_parser("product-build")
    pb.add_argument("--output-dir", default="build/product")
    pb.add_argument("--topology", default="product-topology.yaml")
    pb.add_argument("--repository-spec", default="repository-spec.yaml")
    pb.add_argument("--workflow-spec", default="workflow-spec.yaml")
    pb.add_argument("--authority-lock", default="semantics.lock.yaml")
    pb.add_argument("--contract-catalog", default="contracts/compiler-core.yaml")
    sh = sub.add_parser("self-host")
    sh.add_argument("--root", default=".")
    pj = sub.add_parser("project")
    pj.add_argument("--authority-root", required=True)
    pj.add_argument("--profile", required=True)
    pj.add_argument("--source-class", required=True)
    pj.add_argument("--output-dir", required=True)
    pj.add_argument("--authority-revision", default=None)
    pj.add_argument("--expect-source-digest", default=None)
    pj.add_argument("--expect-profile-digest", default=None)
    args = p.parse_args(argv)
    if args.cmd == "validate-seeds":
        for name in (
            "product-topology.yaml",
            "repository-spec.yaml",
            "workflow-spec.yaml",
        ):
            validate_seed(load_document(name).document)
        print("PASS: seed contracts structurally valid")
        return 0
    if args.cmd == "compile":
        reqdoc = None
        try:
            reqdoc = load_document(args.request).document
            req = CompilationRequest.from_dict(reqdoc)
        except SemanticCompilerError as exc:
            spec = (
                reqdoc.get("semantic_spec")
                if isinstance(reqdoc, dict)
                and isinstance(reqdoc.get("semantic_spec"), dict)
                else {}
            )
            failure = build_failure(
                error=exc,
                pass_ref="P0.parsing",
                subject_ref=str(spec.get("ref") or "Unknown"),
                subject_revision=str(spec.get("revision") or "Unknown"),
                subject_digest=str(spec.get("digest") or "Unknown"),
                passes=(),
            )
            print(yaml.safe_dump(asdict(failure), sort_keys=True))
            return 2
        registry = SemanticRegistry()
        try:
            for item in req.semantic_dependencies():
                registry.add(
                    item["ref"],
                    item["path"],
                    revision=item.get("revision"),
                    semantic_owner=item.get("semantic_owner"),
                    expected_digest=item.get("digest"),
                )
        except SemanticCompilerError as exc:
            exc.bind_pass("P2.exact_dependency_resolution")
            failure = build_failure(
                error=exc,
                pass_ref="P2.exact_dependency_resolution",
                subject_ref=req.semantic_spec_ref,
                subject_revision=req.semantic_spec_revision,
                subject_digest=req.semantic_spec_digest,
                passes=(),
            )
            print(yaml.safe_dump(asdict(failure), sort_keys=True))
            return 2
        compiler = SemanticCompiler()
        result = compiler.compile_outcome(req, registry=registry)
        if isinstance(result, CompilationFailure):
            print(yaml.safe_dump(asdict(result), sort_keys=True))
            return 2
        print(
            yaml.safe_dump(
                {
                    "status": result.status,
                    "receipt": asdict(result.receipt),
                    "provenance": result.provenance,
                },
                sort_keys=True,
            )
        )
        return 0
    if args.cmd == "product-build":
        b = compile_product(
            topology_path=args.topology,
            repository_path=args.repository_spec,
            workflow_path=args.workflow_spec,
            authority_lock_path=args.authority_lock,
            contract_catalog_path=args.contract_catalog,
        )
        paths = write_product_build(b, args.output_dir)
        print(
            yaml.safe_dump(
                {
                    "resolved": b.resolved,
                    "unresolved": list(b.unresolved),
                    "files": [str(x) for x in paths],
                },
                sort_keys=True,
            )
        )
        return 0 if b.resolved else 2
    if args.cmd == "project":
        try:
            out = project_profile_source(
                args.authority_root,
                args.profile,
                args.source_class,
                compiler_version=SemanticCompiler.version,
                authority_revision=args.authority_revision,
                expected_source_digest=args.expect_source_digest,
                expected_profile_digest=args.expect_profile_digest,
            )
        except SemanticCompilerError as exc:
            exc.bind_pass("P.projection")
            failure = build_failure(
                error=exc,
                pass_ref="P.projection",
                subject_ref=args.profile,
                subject_revision=args.authority_revision or "Unknown",
                subject_digest="Unknown",
                passes=(),
            )
            print(yaml.safe_dump(asdict(failure), sort_keys=True))
            return 2
        out_dir = Path(args.output_dir)
        stem = args.source_class
        # Serialize both before writing either, so a failure cannot leave a mismatched pair.
        files = {
            f"{stem}.projection.json": json.dumps(
                out.artifact,
                indent=2,
                sort_keys=True,
                ensure_ascii=False,
                allow_nan=False,
            )
            + "\n",
            f"{stem}.receipt.json": json.dumps(
                out.receipt,
                indent=2,
                sort_keys=True,
                ensure_ascii=False,
                allow_nan=False,
            )
            + "\n",
        }
        for name, text in files.items():
            atomic_write_if_changed_text(out_dir / name, text)
        print(
            yaml.safe_dump(
                {
                    "status": "projected"
                    if out.receipt["result"] == "pass"
                    else "projected_unpinned",
                    "receipt_result": out.receipt["result"],
                    "projection_digest": out.artifact["projection_digest"],
                    "receipt_digest": out.receipt["receipt_digest"],
                    "files": [str(out_dir / name) for name in files],
                },
                sort_keys=True,
            )
        )
        return 0
    if args.cmd == "self-host":
        first = reconcile(args.root)
        second = reconcile(args.root)
        if second.changed:
            print("FAIL: fixed point not reached", second.changed, file=sys.stderr)
            return 2
        print(
            yaml.safe_dump(
                {
                    "first_changed": list(first.changed),
                    "fixed_point": "PASS",
                    "proof_digest": second.digest,
                },
                sort_keys=True,
            )
        )
        return 0
    return 1

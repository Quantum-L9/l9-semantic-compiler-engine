from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from collections.abc import Callable, Mapping
from dataclasses import asdict
from pathlib import Path
from typing import Any

import yaml

from .engine.compiler import (
    CompilationRequest,
    CompositionRequest,
    ProjectionRequest,
    SemanticCompiler,
    load_artifact_file,
)
from .engine.errors import (
    InvalidRequest,
    InvalidSpec,
    OutputPathForbidden,
    RevisionMismatch,
    SemanticCompilerError,
    UnsatisfiedPrecondition,
)
from .engine.failures import build_failure
from .engine.loader import load_document
from .engine.models import CompilationFailure
from .engine.partial_output import (
    PARTIAL_DIRECTORY,
    PartialOutputObstructed,
    clear_partial_output,
    partial_obstacle,
)
from .engine.registry import CanonicalAuthority, SemanticRegistry
from .engine.source_identity import compiler_source_digest
from .engine.source_reads import SourceReads, recording
from .engine.structural_candidate import (
    JSON_SCHEMA_2_PENDING_ADMISSION_GATE,
    StructuralCandidate,
    admitted_structural_authority,
    structural_candidate,
)
from .passes.behavior_contract import BEHAVIOR_CONTRACT_PENDING_ADMISSION_GATE
from .passes.binding_selection import product_target_binding
from .passes.birth_ready import verify_birth_ready
from .passes.declared_shapes import require_declared_shapes
from .passes.implementation import (
    IMPLEMENTATION_IR_V2_PENDING_ADMISSION_GATE,
    ImplementationAuthority,
    manifest_gate_failures,
)
from .passes.local_call_module import (
    compile_local_call_module,
    difference,
    write_local_call_module,
)
from .passes.local_call_module import report as local_call_module_report
from .passes.packaging import INCLUDE_VERIFIED_BOUND_SOURCE
from .passes.port_realization import (
    compile_port_realizations,
    stale_files,
    verified_port_realizations,
    write_port_realizations,
)
from .passes.projection import (
    MEMBERSHIP_CLOSURE_OPERATION,
    MEMBERSHIP_CLOSURE_PENDING_ADMISSION,
    MEMBERSHIP_CLOSURE_PENDING_ADMISSION_GATE,
    membership_closure_gate,
    projection_coordinates,
    result_from_criteria,
    verify_projection_artifact,
)
from .passes.repository_projection import (
    REPOSITORY_PROJECTION_PENDING_ADMISSION_GATE,
    declared_without_output,
    repository_projection_gate,
)
from .passes.store_upgrade import compile_upgrades, write_upgrades
from .passes.topology_inputs import (
    TOPOLOGY_INPUTS_PENDING_ADMISSION_GATE,
    TopologyInputsCandidate,
)
from .passes.unrealized import unrealized_declarations
from .passes.validate import validate_seed
from .product.behavior_candidate import (
    behavior_candidate_from_flags,
    behavior_contract_gate,
    candidate_behavior_authority,
)
from .product.birth_closure import (
    birth_closure_outputs,
    clear_birth_closure,
    compile_birth_closure,
    list_service_requirements,
    service_evidence,
    write_birth_closure,
)
from .product.compiler import (
    _BINDING_CATALOG,
    _CANONICAL_AUTHORITY_REVISION,
    _CANONICAL_CATALOG_PINS,
    _CANONICAL_CATALOG_ROOT,
    _STRUCTURAL_REQUIREMENTS_SCHEMA_CATALOG,
    NODE_STAGE,
    PACKAGE_STAGE,
    PACKAGE_STAGE_KINDS,
    ImplementationBuild,
    ImplementationV2Candidate,
    ProductBuild,
    _load_authority_lock,
    candidate_implementation_authority,
    check_repo_contracts,
    clear_implementation_build,
    clear_node_build,
    clear_package_build,
    compile_implementation,
    compile_node,
    compile_package,
    compile_product,
    compile_repo_contracts,
    declared_root_failures,
    generate_product_lock,
    implementation_authority,
    implementation_v2_gate,
    record_node_stage,
    record_package_stage,
    require_public_surface_capabilities,
    residuals_summary,
    verify_node_build,
    write_implementation_build,
    write_node_build,
    write_package_build,
    write_pattern_obligations,
    write_product_build,
    write_repo_contracts,
)
from .product.consumed_packages import consumed_products, required_capabilities
from .product.partial_build import write_partial_build
from .product.service_lock import PRODUCT_SUPPLIED, generated_artifacts
from .product.topology_inputs_candidate import candidate_topology_inputs
from .selfhost.reconcile import reconcile

NODE_INPUT_FILES = {
    "topology": "product-topology.yaml",
    "repository_spec": "repository-spec.yaml",
    "workflow_spec": "workflow-spec.yaml",
    "authority_lock": "semantics.lock.yaml",
    "contract_catalog": "contracts/compiler-core.yaml",
}
# Inputs a product may omit: absent unless its RepositorySpec declares the matching source surface.
OPTIONAL_NODE_INPUTS = frozenset({"contract_catalog"})


def _node_inputs(args) -> dict:
    """Resolve the five source inputs, rebased on ``--source-root`` when it is supplied.

    Without ``--source-root`` every default stays the bare filename it always was, so the existing
    invocation (and its cwd-relative meaning) is unchanged. With it, the same command works from any
    directory against one bounded, version-controlled source root.

    ``--source-root`` is a *boundary*, not a default: an explicit path is resolved under the root,
    and one that escapes it is refused. Otherwise one build could silently mix product or authority
    inputs from outside the tree it advertises, which is exactly the drift the flag exists to stop.
    """
    root = Path(args.source_root).resolve() if args.source_root else None
    resolved: dict[str, Path] = {}
    for name, default in NODE_INPUT_FILES.items():
        explicit = getattr(args, name, None)
        if not explicit:
            resolved[name] = (root / default) if root else Path(default)
            continue
        candidate = Path(explicit)
        if root is None:
            resolved[name] = candidate
            continue
        rebased = (candidate if candidate.is_absolute() else root / candidate).resolve()
        if not rebased.is_relative_to(root):
            raise InvalidSpec(
                f"--{name.replace('_', '-')} escapes --source-root",
                diagnostics={
                    "field": f"--{name.replace('_', '-')}",
                    "declared": str(candidate),
                    "source_root": str(root),
                },
            )
        resolved[name] = rebased
    return resolved


def _rebase_on_source_root(args) -> None:
    """Rebase the five declaration inputs of a stage command on ``--source-root`` (ADR-0010).

    For the stage commands whose inputs carry bare-filename defaults (``product-build``,
    ``implementation-build``, ``repo-contracts``). Without ``--source-root`` nothing changes; with
    it, every input resolves under that one bounded root exactly as ``node-build`` and
    ``birth-closure`` resolve theirs, and an input that escapes it is refused (``InvalidSpec``).
    """
    if not getattr(args, "source_root", None):
        return
    for name, path in _node_inputs(args).items():
        setattr(args, name, str(path))


def _unresolved_detail(build: Any, repository_path: str) -> dict[str, Any]:
    """Why each actionable resolved-manifest gate check failed, for the command's report only.

    The manifest records each check as a bare boolean, so a failed check names no file to fix. Where
    the compiler can name the cause without new semantics, the report adds it; the manifest and its
    digest are unchanged. ``repository_structure_realized`` gets its named per-root failures
    (:func:`declared_root_failures`), e.g. ``unprovenanced_root:src/``.
    """
    detail: dict[str, Any] = {}
    if "resolved_manifest_gate:repository_structure_realized" in build.unresolved:
        repository = load_document(repository_path).document
        detail["repository_structure_realized"] = declared_root_failures(
            repository if isinstance(repository, dict) else {},
            Path(repository_path).resolve().parent,
        )
    return detail


def _topology_inputs(args: argparse.Namespace) -> TopologyInputsCandidate | None:
    """The gated topology-input candidate the arguments name, or None without the gate."""
    root = args.candidate_authority_root
    revision = args.candidate_authority_revision
    if args.pending_admission_gate is None:
        if root is not None or revision is not None:
            raise InvalidRequest(
                "a candidate authority is read only under the pending-admission gate",
                diagnostics={
                    "candidate_authority_revision": revision,
                    "candidate_authority_root": root,
                    "gate": TOPOLOGY_INPUTS_PENDING_ADMISSION_GATE,
                },
            )
        return None
    return candidate_topology_inputs(
        gate=args.pending_admission_gate,
        authority_root=root,
        candidate_revision=revision,
    )


def _stage_receipt(build: Any, stage_id: str) -> dict[str, Any] | None:
    """The validation-receipt fields of one canonical stage's verdict."""
    for verdict in build.stage_verdicts:
        if verdict.stage_id == stage_id:
            return verdict.receipt_fields()
    return None


_SOURCE_ROOT_HELP = (
    "bounded version-controlled product source root; the five declaration inputs "
    "default to their names under it (ADR-0010)"
)


def _port_realize_command(args: argparse.Namespace) -> int:
    root = Path(args.source_root)
    try:
        topology, repository = (
            load_document(root / f"{name}.yaml").document
            for name in ("product-topology", "repository-spec")
        )
        built = compile_port_realizations(topology, repository, root)
        stale = (
            stale_files(built, root)
            if args.check
            else write_port_realizations(built, root)
        )
    except SemanticCompilerError as exc:
        refused = {
            "status": "refused",
            "typed_failure": exc.typed_ref,
            "message": str(exc),
            "diagnostics": exc.diagnostics,
        }
        print(yaml.safe_dump(refused, sort_keys=True))
        return 2
    report: dict[str, Any] = {
        "status": "stale" if args.check and stale else "current",
        "files": stale,
        "port_realizations": [dict(b.record) for b in built],
    }
    print(yaml.safe_dump(report, sort_keys=False))
    return 1 if args.check and stale else 0


def _store_upgrade_command(args: argparse.Namespace) -> int:
    def read(root: Path) -> tuple[Any, Any, Path]:
        topology, repository = (
            load_document(root / f"{name}.yaml").document
            for name in ("product-topology", "repository-spec")
        )
        return topology, repository, root

    try:
        upgrades = compile_upgrades(
            read(Path(args.deployed_root)), read(Path(args.source_root)), args.retired
        )
        files = write_upgrades(upgrades, Path(args.output_dir))
    except SemanticCompilerError as exc:
        refused = {
            "status": "refused",
            "typed_failure": exc.typed_ref,
            "message": str(exc),
            "diagnostics": exc.diagnostics,
        }
        print(yaml.safe_dump(refused, sort_keys=True))
        return 2
    report = {
        "status": "written" if files else "nothing_to_run",
        "files": files,
        "stores": [u.record() for u in upgrades if u.needed],
    }
    print(yaml.safe_dump(report, sort_keys=False))
    return 0


def _local_call_module_command(args: argparse.Namespace) -> int:
    root = Path(args.source_root)
    inputs = {
        "topology": root / "product-topology.yaml",
        "repository_spec": root / "repository-spec.yaml",
    }
    try:
        _require_node_inputs(inputs, args.source_root)
        topology, repository = (load_document(p).document for p in inputs.values())
        built = compile_local_call_module(topology, repository, root)
        wrote = (
            built is not None
            and not args.check
            and write_local_call_module(built, root)
        )
        stale = difference(built, root) if built is not None else None
    except SemanticCompilerError as exc:
        refused = {
            "status": "refused",
            "typed_failure": exc.typed_ref,
            "message": str(exc),
            "diagnostics": exc.diagnostics,
        }
        print(yaml.safe_dump(refused, sort_keys=True))
        return 2
    said = local_call_module_report(built, stale, wrote=wrote)
    print(yaml.safe_dump(said, sort_keys=False))
    return 1 if stale is not None else 0


def _require_node_inputs(inputs: dict, source_root: str | None) -> None:
    """Refuse, naming every absent file, when a required declaration input is missing.

    Never a traceback from whichever reader happens to open it first. Callers run this only after
    clearing earlier evidence in the output directory, so a refusal never sits beside a stale build.
    The contract catalog is optional: the compiler consumes it only when the RepositorySpec declares
    a compiler_core_contract_catalog surface.
    """
    root = Path(source_root).resolve() if source_root else None
    missing = {
        name: path
        for name, path in inputs.items()
        if name not in OPTIONAL_NODE_INPUTS and not path.is_file()
    }
    if missing:
        labels = {name: _input_label(path, root) for name, path in missing.items()}
        raise UnsatisfiedPrecondition(
            "required declaration inputs are missing: " + ", ".join(labels.values()),
            diagnostics={
                "missing": list(labels.values()),
                "inputs": labels,
                "source_root": str(root) if root else None,
            },
        )


def _claim_output(
    args, out: Path, stages: Mapping[str, Callable[[], None] | None]
) -> dict | None:
    """Clear every earlier run's evidence under *out*; the refusal when *out* meets the source tree.

    *stages* maps each entry the command writes to the call that clears it, if it has any; a call
    removes nothing outside its own entry. An entry that is the product source root, lies in it or
    contains it is refused: generated files could shadow or overwrite product source. So is one that
    holds an input the caller names. Such an entry is never cleared either, but every other one is,
    so no refusal leaves a passing receipt behind. Callers run this before they resolve an input,
    because resolving one can already refuse.
    """
    root = Path(args.source_root or "")
    spec = root / (args.repository_spec or NODE_INPUT_FILES["repository_spec"])
    sources = {spec.resolve().parent}
    if args.source_root:
        sources.add(root.resolve())
    inputs = {
        (root / value).resolve()
        for value in (getattr(args, name) for name in NODE_INPUT_FILES)
        if value
    }
    if args.authority_root:
        inputs.add(Path(args.authority_root).resolve())
    # A consumed package is read whole: output must neither hold it nor be written into it.
    packages = {
        Path(package).resolve() for package in getattr(args, "consumed_package", ())
    }
    inputs |= packages
    if getattr(args, "stage_store", None):
        inputs.add(Path(args.stage_store).resolve())
    met = []
    for name, clear in stages.items():
        # A partial output is never written through a link, so where one leads does not matter.
        stage = (
            out.resolve() / name
            if name == PARTIAL_DIRECTORY
            else (out / name).resolve()
        )
        if any(
            stage == source or source in stage.parents or stage in source.parents
            for source in sources | packages
        ) or any(stage == held or stage in held.parents for held in inputs):
            met.append(name)
        elif clear is not None:
            clear()
    if not met:
        return None
    return {
        "status": "refused",
        "typed_failure": OutputPathForbidden.code,
        "message": f"{args.cmd} output must not be, contain or lie in the product source tree "
        "or hold an input",
        "diagnostics": {
            "output_dir": str(out),
            "meets_source_root": met,
            "source_root": sorted(str(source) for source in sources),
        },
    }


def _stage_store(args, repo_root: Path) -> Path | None:
    """The stage store the caller named; never in the product source, whose files are its coordinates."""
    if args.stage_store is None:
        return None
    store = Path(args.stage_store).resolve()
    if store == repo_root or repo_root in store.parents or store in repo_root.parents:
        raise OutputPathForbidden(
            "a stage store must not be, contain or lie in the product source tree",
            diagnostics={"stage_store": str(store)},
        )
    return store


def _input_label(path: Path, root: Path | None) -> str:
    """The input as the caller can find it: relative to ``--source-root`` when it lies under it."""
    resolved = path.resolve()
    if root is not None and resolved.is_relative_to(root):
        return resolved.relative_to(root).as_posix()
    return str(path)


def _refusal(exc: SemanticCompilerError) -> dict:
    """The one refusal document shape every command prints before exiting 2."""
    return {
        "status": "refused",
        "typed_failure": exc.typed_ref,
        "message": str(exc),
        "diagnostics": exc.diagnostics,
    }


def _projection_refusal(projection: Mapping[str, Any], documents: str) -> dict:
    """The head of a ``repo-contracts`` report whose projection is declared without an output.

    *documents* is what became of the documents that do not depend on the projection.
    """
    return {
        "status": "refused",
        "typed_failure": InvalidSpec(projection["message"]).typed_ref,
        "message": projection["message"],
        "diagnostics": dict(projection["diagnostics"]),
        "documents": documents,
    }


def _section(document: Any, name: str) -> dict[str, Any]:
    """One mapping of an input document that may not have been validated yet."""
    section = document.get(name) if isinstance(document, dict) else None
    return section if isinstance(section, dict) else {}


def _target_binding(
    explicit: str | None,
    declared: Any,
    authority: Callable[[], ImplementationAuthority],
) -> tuple[str, dict[str, Any]]:
    """The target binding of one build and why, by the one rule of :func:`product_target_binding`.

    *declared* is a ProductManifest or ProductTopology; both state ``product.kind`` and
    ``build.target_binding_refs``. *authority* is read only when there is something to judge: an explicit
    binding of a product that names none is the caller's alone.
    """
    named = _section(declared, "build").get("target_binding_refs")
    if explicit and not named:
        return explicit, {"selection": "explicit"}
    kind = _section(declared, "product").get("kind")
    selection = product_target_binding(authority(), kind, named, explicit or None)
    if explicit:
        return explicit, {"selection": "explicit"}
    return selection["binding"], selection


def _require_command_kind(command: str, kind: Any) -> None:
    """Refuse a product whose kind *command* does not build, naming that kind and the command that does.

    ``node-build`` builds only a Gate node and ``package-build`` everything but one. Without this the later
    stage refuses the ImplementationIR, which is sound, for a reason that is not the one (RC-8).
    """
    if (kind == "node") == (command == "node-build"):
        return
    raise UnsatisfiedPrecondition(
        f"{command} does not apply to product kind {kind!r}",
        diagnostics={
            "field": "product.kind",
            "product_kind": kind,
            "command": command,
            "use": "node-build" if kind == "node" else "package-build",
        },
    )


def _binding_authority(
    authority_lock: Path, candidate: ImplementationV2Candidate | None
) -> Callable[[], ImplementationAuthority]:
    """The authority whose catalog the target binding is chosen from, read when it is asked for."""
    if candidate is not None:
        return lambda: candidate.authority
    return lambda: implementation_authority(authority_lock)


def _behavior_gate_arguments(
    parser: argparse.ArgumentParser, *, implementation_ir_v2: bool = False
) -> None:
    """The behavior-contract gate of a command that builds a product (docs/adr/0019, 0020).

    *implementation_ir_v2*: the command also takes the ImplementationIR v2 gate (docs/adr/0024).
    """
    also = (
        f", or {IMPLEMENTATION_IR_V2_PENDING_ADMISSION_GATE} to read only the ImplementationIR v2 "
        "schema and the target binding from it"
        if implementation_ir_v2
        else ""
    )
    parser.add_argument(
        "--pending-admission-gate",
        default=None,
        help=(
            "read behavior contracts and the bindings that generate behavior from an unadmitted "
            f"revision; the value must be {BEHAVIOR_CONTRACT_PENDING_ADMISSION_GATE}{also}. "
            "Output is labelled pending admission and claims no operational realization"
        ),
    )
    parser.add_argument(
        "--candidate-authority-root",
        default=None,
        help="Quantum-L9/.github object store holding the candidate (requires the gate)",
    )
    parser.add_argument(
        "--candidate-authority-revision",
        default=None,
        help="exact Quantum-L9/.github commit of the candidate (requires the gate)",
    )


def _strict_birth_ready(
    node,
    *,
    product_manifest: dict,
    out: Path,
    inputs: dict,
    repo_root: Path,
    target_binding: str,
    source_revision: str | None,
    authority_root: str | None,
) -> dict:
    """Birth-ready acceptance: verify the written package, then bind the same artifact closure.

    The closure recompiles the node through the shared birth path; the two manifests must be the
    same bytes, so the artifact conformance will examine is the artifact this command wrote.
    """
    verify_node_build(out / "node")
    topology = yaml.safe_load(inputs["topology"].read_text()) or {}
    verdict = verify_birth_ready(
        node, topology=topology, product_manifest=product_manifest
    )
    report: dict[str, Any] = {
        "birth_ready": verdict,
        "status": "birth_ready" if verdict["ready"] else "refused",
    }
    if not verdict["ready"]:
        report["typed_failure"] = "l9.semantic-compiler.error/BIRTH_NOT_READY"
        return report
    closure = compile_birth_closure(
        topology_path=inputs["topology"],
        repository_path=inputs["repository_spec"],
        workflow_path=inputs["workflow_spec"],
        authority_lock_path=inputs["authority_lock"],
        target_binding=target_binding,
        source_revision=source_revision,
        contract_catalog_path=inputs["contract_catalog"],
        authority_root=Path(authority_root) if authority_root else None,
        strict=True,
    )
    # Two digests, two meanings: the receipt's output digest is the digest of the manifest
    # document the closure binds, while ``manifest_digest`` is the field inside it. Both must
    # agree with what this command wrote, or the closure describes another artifact.
    bound = {
        "artifact_manifest_digest": closure.node.receipt["output"]["digest"],
        "node_manifest_digest": closure.node.manifest["manifest_digest"],
    }
    written_ = {
        "artifact_manifest_digest": node.receipt["output"]["digest"],
        "node_manifest_digest": node.manifest["manifest_digest"],
    }
    # Compare *before* persisting anything: a mismatch is a refusal, and a refusal must not leave
    # a closure on disk that reads as evidence for an artifact this command did not produce.
    if bound != written_:
        clear_birth_closure(out, product_root=repo_root)
        raise RevisionMismatch(
            "the closure bound a different node artifact than this command wrote",
            diagnostics={"written": written_, "closure": bound},
        )
    written = write_birth_closure(closure, out, product_root=repo_root)
    report.update(
        conformance={"status": "closure_compiled", **bound},
        closure_files=written,
        closure_artifact_dir="conformance/node",
    )
    return report


def _structural_candidate(args) -> StructuralCandidate | None:
    """The json-schema-2 authority of a ``compile`` call: the pinned one, or one under the gate."""
    root, revision = args.candidate_authority_root, args.candidate_authority_revision
    if args.pending_admission_gate is None:
        if root is not None or revision is not None:
            raise InvalidRequest(
                "a candidate authority is read only under the pending-admission gate",
                diagnostics={
                    "candidate_authority_revision": revision,
                    "candidate_authority_root": root,
                },
            )
        if args.authority_root is None:
            return None
        return admitted_structural_authority(
            authority_root=args.authority_root,
            revision=_CANONICAL_AUTHORITY_REVISION,
            pinned={
                f"{_CANONICAL_CATALOG_ROOT}/{name}": _CANONICAL_CATALOG_PINS[name][2]
                for name in (_STRUCTURAL_REQUIREMENTS_SCHEMA_CATALOG, _BINDING_CATALOG)
            },
        )
    if args.authority_root is not None:
        raise InvalidRequest(
            "the pinned authority and a candidate are not read in one compile",
            diagnostics={"gate": args.pending_admission_gate},
        )
    return structural_candidate(
        gate=args.pending_admission_gate,
        authority_root=root,
        candidate_revision=revision,
    )


def main(argv=None):
    with recording() as reads:
        return _main(argv, reads)


class _Version(argparse.Action):
    """``--version``: the version and the digest that tells two working copies of it apart (docs/adr/0045)."""

    def __call__(self, parser, namespace, values, option_string=None):
        try:
            source = compiler_source_digest()
        except SemanticCompilerError as exc:
            parser.exit(2, f"{exc}: {exc.diagnostics['file']}\n")
        print(f"{parser.prog} {SemanticCompiler.version} source {source}")
        parser.exit()


# The commands that name the compiler in what they print.
_NAMES_ITS_SOURCE = (
    "product-build",
    "implementation-build",
    "node-build",
    "package-build",
    "birth-closure",
)


def _main(argv, reads):
    p = argparse.ArgumentParser(prog="l9-semantic-compiler")
    p.add_argument(
        "--version",
        action=_Version,
        nargs=0,
        help="print the version and the digest of the installed compiler source",
    )
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("validate-seeds")
    c = sub.add_parser("compile")
    c.add_argument("request")
    c.add_argument(
        "--authority-root",
        default=None,
        help=(
            "Quantum-L9/.github object store: compile an l9.structural-requirements-ir/v1 document "
            "to an enforcing JSON Schema through the admitted l9.binding/json-schema-2020-12@2"
        ),
    )
    c.add_argument(
        "--pending-admission-gate",
        default=None,
        help=(
            "compile an l9.structural-requirements-ir/v1 document to an enforcing JSON Schema "
            "through the candidate (unadmitted) l9.binding/json-schema-2020-12@2 at "
            "--candidate-authority-revision; the value must be "
            f"{JSON_SCHEMA_2_PENDING_ADMISSION_GATE}. The receipt is labelled pending admission. "
            "Without it that document is refused."
        ),
    )
    c.add_argument(
        "--candidate-authority-root",
        default=None,
        help="Quantum-L9/.github object store holding the candidate (requires the gate)",
    )
    c.add_argument(
        "--candidate-authority-revision",
        default=None,
        help="exact Quantum-L9/.github commit of the candidate (requires the gate)",
    )
    pb = sub.add_parser("product-build")
    pb.add_argument("--output-dir", default="build/product")
    pb.add_argument("--source-root", default=None, help=_SOURCE_ROOT_HELP)
    pb.add_argument("--topology", default="product-topology.yaml")
    pb.add_argument("--repository-spec", default="repository-spec.yaml")
    pb.add_argument("--workflow-spec", default="workflow-spec.yaml")
    pb.add_argument("--authority-lock", default="semantics.lock.yaml")
    pb.add_argument("--contract-catalog", default="contracts/compiler-core.yaml")
    pb.add_argument(
        "--authority-root",
        default=None,
        help="Quantum-L9/.github object store: verify the lock as a derived target lock first",
    )
    pb.add_argument(
        "--pending-admission-gate",
        default=None,
        help=(
            "read the topology's provider inputs and pattern role refs from the unadmitted "
            "candidate schema at --candidate-authority-revision; the value must be "
            f"{TOPOLOGY_INPUTS_PENDING_ADMISSION_GATE}. Without it they are read from the "
            "schema the lock pins, which has them since v3.63.0."
        ),
    )
    pb.add_argument(
        "--candidate-authority-root",
        default=None,
        help="Quantum-L9/.github object store holding the candidate (requires the gate)",
    )
    pb.add_argument(
        "--candidate-authority-revision",
        default=None,
        help="exact Quantum-L9/.github commit of the candidate (requires the gate)",
    )
    pb.add_argument(
        "--pattern-obligations-out",
        default=None,
        help=(
            "also write the selected patterns' obligations to this file: the admitted "
            "l9.port-obligation-ir/v1, what is placed on a port or adapter, and every residual"
        ),
    )
    _consumed_package_argument(pb)
    ib = sub.add_parser(
        "implementation-build",
        help="Stage 14: lower the resolved ProductManifest to a validated ImplementationIR",
    )
    ib.add_argument("--output-dir", default="build/implementation")
    ib.add_argument("--source-root", default=None, help=_SOURCE_ROOT_HELP)
    ib.add_argument("--topology", default="product-topology.yaml")
    ib.add_argument("--repository-spec", default="repository-spec.yaml")
    ib.add_argument("--workflow-spec", default="workflow-spec.yaml")
    ib.add_argument("--authority-lock", default="semantics.lock.yaml")
    ib.add_argument("--contract-catalog", default="contracts/compiler-core.yaml")
    ib.add_argument("--authority-root", default=None)
    ib.add_argument(
        "--target-binding",
        default=None,
        help=(
            "admitted target binding coordinate, e.g. l9.binding/python-gate-node@1; optional "
            "only when the pinned catalog declares exactly one binding for the product kind"
        ),
    )
    ib.add_argument(
        "--pending-admission-gate",
        default=None,
        help=(
            "emit l9.implementation-ir/v2 from a candidate (unadmitted) schema and binding "
            "catalog at --candidate-authority-revision; the value must be "
            f"{IMPLEMENTATION_IR_V2_PENDING_ADMISSION_GATE}, or "
            f"{BEHAVIOR_CONTRACT_PENDING_ADMISSION_GATE} to resolve behavior contracts and the "
            "bindings that generate behavior instead. Output is labelled pending "
            "admission, claims no operational realization, and no admitted consumer reads it. "
            "Without it the admitted output is produced from the pinned authority: v2 for a "
            "target binding whose rules declare that it consumes l9.implementation-ir/v2, "
            "v1 for every other binding. The value "
            f"{TOPOLOGY_INPUTS_PENDING_ADMISSION_GATE} instead reads the topology's candidate "
            "provider inputs and pattern role refs, as product-build does."
        ),
    )
    ib.add_argument(
        "--candidate-authority-root",
        default=None,
        help=(
            "Quantum-L9/.github object store holding the v2 candidate (requires the gate); "
            "separate from --authority-root, which keeps verifying the admitted lock"
        ),
    )
    ib.add_argument(
        "--candidate-authority-revision",
        default=None,
        help="exact Quantum-L9/.github commit of the v2 candidate (requires the gate and --authority-root)",
    )
    _consumed_package_argument(ib)
    nb = sub.add_parser(
        "node-build",
        help="Stages 13-15: ProductManifest -> ImplementationIR -> Python Gate Node package",
        description=(
            "Compile one product from its authoritative sources into <output-dir>/product, "
            "<output-dir>/implementation and <output-dir>/node (generated Python package plus "
            "evidence/artifact-manifest.yaml and evidence/compilation-receipt.yaml). Product "
            "source is read, never written. Exit 0 when the Node is built; it is never reported realized without a final conformance receipt from l9-conformance."
        ),
    )
    nb.add_argument("--output-dir", default="build")
    nb.add_argument(
        "--source-root",
        default=None,
        help=(
            "bounded version-controlled product source root; the five declaration inputs "
            "default to their names under it (ADR-0010)"
        ),
    )
    nb.add_argument("--topology", default=None)
    nb.add_argument("--repository-spec", default=None)
    nb.add_argument("--workflow-spec", default=None)
    nb.add_argument("--authority-lock", default=None)
    nb.add_argument("--contract-catalog", default=None)
    nb.add_argument("--authority-root", default=None)
    nb.add_argument(
        "--target-binding",
        default=None,
        help=(
            "admitted target binding coordinate, e.g. l9.binding/python-gate-node@1; optional "
            "only when the pinned catalog declares exactly one binding for the product kind"
        ),
    )
    nb.add_argument(
        "--birth-ready",
        action="store_true",
        help=(
            "strict acceptance: refuse any artifact missing a canonically applicable runtime, "
            "packaging, registration, contract or conformance obligation, and bind the closure "
            "of the same artifact (ADR-0010)"
        ),
    )
    nb.add_argument(
        "--source-revision",
        default=None,
        help="exact product source revision the birth-ready closure binds",
    )
    _behavior_gate_arguments(nb)
    _consumed_package_argument(nb)
    nb.add_argument(
        "--stage-store",
        default=None,
        metavar="DIR",
        help=(
            "also record this node build, with everything it was made from, for a later "
            "birth-closure --stage-store of the same product"
        ),
    )
    kb = sub.add_parser(
        "package-build",
        help="Stages 13-15: ProductManifest -> ImplementationIR v2 -> installable package",
        description=(
            "Compile one product from its authoritative sources into <output-dir>/product, "
            "<output-dir>/implementation and <output-dir>/package: the generated installable "
            "package surface (pyproject.toml and the import package's __init__ module) plus "
            "evidence/artifact-manifest.yaml and evidence/compilation-receipt.yaml. For a target "
            "binding that declares a consumer-composed installable package; every other binding "
            "is refused. Product source is read and verified, never written or copied: the "
            "manifest names the residual source the product supplies. Exit 0 when the package "
            "surface is built; it is never reported realized (ADR-0013)."
        ),
    )
    kb.add_argument("--output-dir", default="build")
    kb.add_argument("--source-root", default=None, help=_SOURCE_ROOT_HELP)
    kb.add_argument("--topology", default=None)
    kb.add_argument("--repository-spec", default=None)
    kb.add_argument("--workflow-spec", default=None)
    kb.add_argument("--authority-lock", default=None)
    kb.add_argument("--contract-catalog", default=None)
    kb.add_argument("--authority-root", default=None)
    kb.add_argument(
        "--target-binding",
        default=None,
        help=(
            "admitted target binding coordinate, e.g. l9.binding/python-dependency-package@1; "
            "optional only when the pinned catalog declares exactly one binding for the "
            "product kind"
        ),
    )
    _behavior_gate_arguments(kb, implementation_ir_v2=True)
    _consumed_package_argument(kb)
    kb.add_argument(
        "--stage-store",
        default=None,
        metavar="DIR",
        help=(
            "also record this package build, with everything it was made from, for a later "
            "birth-closure --stage-store of the same product (dependency and service)"
        ),
    )
    rc = sub.add_parser(
        "repo-contracts",
        help="Born-repository contracts from declared product inputs (no implementation stage)",
        description=(
            "Compile the product from its authoritative sources and write only "
            "<output-dir>/.l9/architecture.yaml, <output-dir>/.l9/ownership.yaml, "
            "<output-dir>/.l9/repo-contracts.json and the compiled root documents "
            "<output-dir>/{README.md,AGENTS.md,llm.txt,ARCHITECTURE.md} (ADR-0005). With --check, "
            "write nothing: recompile and report every file whose bytes differ (exit 1 on drift). "
            "A projection_compilation that is declared without an output is refused (exit 2); the "
            "documents do not depend on it and are still written or compared. "
            "Product source is read, never written (ADR-0004)."
        ),
    )
    rc.add_argument("--output-dir", required=True)
    rc.add_argument("--source-root", default=None, help=_SOURCE_ROOT_HELP)
    rc.add_argument("--topology", default="product-topology.yaml")
    rc.add_argument("--repository-spec", default="repository-spec.yaml")
    rc.add_argument("--workflow-spec", default="workflow-spec.yaml")
    rc.add_argument("--authority-lock", default="semantics.lock.yaml")
    rc.add_argument("--contract-catalog", default="contracts/compiler-core.yaml")
    rc.add_argument("--authority-root", default=None)
    rc.add_argument(
        "--check",
        action="store_true",
        help="docs-check: recompile and diff against --output-dir; write nothing",
    )
    rc.add_argument(
        "--agents-md",
        default=None,
        help="retired in 0.14.0 (ADR-0005): AGENTS.md is compiled; declare product prose instead",
    )
    rc.add_argument(
        "--pending-admission-gate",
        default=None,
        help=(
            "W2-RG06: plan the RepositorySpec /projection_compilation outputs as candidates "
            f"under {REPOSITORY_PROJECTION_PENDING_ADMISSION_GATE}; the calculus "
            "l9.repository-projection/v1 is not admitted, so without this every output is "
            "reported unresolved. Writes nothing extra; never claims admission."
        ),
    )
    _consumed_package_argument(
        rc,
        help="refused: the repository contracts and documents record nothing of a consumed package",
    )
    bc = sub.add_parser(
        "birth-closure",
        help="Birth requirements and, when required, the conformance closure (ADR-0007)",
        description=(
            "Write <output-dir>/birth-requirements.json (birth class, conformance requirement, "
            "profile admission candidates) and, when the product declares "
            "conformance.final_conformance_required: true, the conformance closure under "
            "<output-dir>/conformance/ (closure.json, conformance IR, fixture IR, suite, and the node "
            "artifact or the compiled package with the packages it consumes). Exit 2 when a required closure cannot be built: it never omits one."
        ),
    )
    bc.add_argument("--output-dir", required=True)
    bc.add_argument(
        "--source-root",
        default=None,
        help="bounded product source root the five declaration inputs default under",
    )
    bc.add_argument("--topology", default=None)
    bc.add_argument("--repository-spec", default=None)
    bc.add_argument("--workflow-spec", default=None)
    bc.add_argument("--authority-lock", default=None)
    bc.add_argument("--contract-catalog", default=None)
    bc.add_argument("--authority-root", default=None)
    bc.add_argument(
        "--target-binding",
        default=None,
        help=(
            "admitted target binding coordinate; optional only when the pinned catalog declares "
            "exactly one binding for the product kind"
        ),
    )
    bc.add_argument(
        "--source-revision",
        default=None,
        help="exact product source revision the closure binds (required when conformance is)",
    )
    bc.add_argument(
        "--birth-ready",
        action="store_true",
        help=(
            "strict acceptance: refuse a closure that binds a node artifact missing any "
            "canonically applicable runtime, packaging, registration or contract obligation. A "
            "service is always refused, with every requirement the admitted rules state for it"
        ),
    )
    _behavior_gate_arguments(bc)
    _consumed_package_argument(bc)
    bc.add_argument(
        "--stage-store",
        default=None,
        metavar="DIR",
        help=(
            "take the package or node build of this product from the directory package-build or "
            "node-build --stage-store recorded it in, instead of making it again. Refused by name unless "
            "it was made from exactly "
            "these inputs, this authority, this compiler version and these consumed packages"
        ),
    )
    pl = sub.add_parser("product-lock")
    pl.add_argument("--topology", required=True)
    pl.add_argument("--repository-spec", required=True)
    pl.add_argument("--workflow-spec", required=True)
    pl.add_argument("--authority-root", required=True)
    pl.add_argument("--authority-revision", required=True)
    pl.add_argument("--output", required=True, help="lock path inside the target root")
    pl.add_argument(
        "--conformance-root",
        default=None,
        help="conformance owner git checkout; binds one profile per declared class (ADR-0008)",
    )
    pl.add_argument(
        "--conformance-revision",
        default=None,
        help="exact conformance owner commit the profile bindings are read at",
    )
    sh = sub.add_parser("self-host")
    sh.add_argument("--root", default=".")
    pj = sub.add_parser("project")
    pj.add_argument("request")
    cm = sub.add_parser("compose")
    cm.add_argument("request")
    gated = [pj, cm]
    synthesize = sub.add_parser(
        "schema-synthesize",
        help="generate non-authoritative schema candidates from explicitly pinned inputs",
        description=(
            "Candidate-only operation: output is not admission, registration, "
            "producer qualification, or consumer acceptance. It does not alter a repository."
        ),
    )
    synthesize.add_argument(
        "request", help="strict candidate request YAML or JSON file"
    )
    candidate_check = sub.add_parser(
        "schema-candidate-check",
        help="check candidate-pair structure and self-consistency, not authenticity",
    )
    candidate_check.add_argument("candidate", help="candidate pair JSON or YAML file")
    synthesis = sub.add_parser(
        "schema-synthesis-diagnose",
        help=(
            "experimental diagnostic only; no schema emission or registration, "
            "independent pin verification, or admission"
        ),
        description=(
            "Experimental diagnostic only: governed synthesis contracts and field "
            "grammars are unresolved. This command does not emit or register schemas, "
            "independently verify pins, or make admission decisions. The compiler "
            "revision is caller-asserted and not independently verified."
        ),
    )
    synthesis.add_argument("--authority-root", required=True)
    synthesis.add_argument("--authority-revision", required=True)
    synthesis.add_argument("--repository", required=True)
    synthesis.add_argument("--profile", required=True)
    synthesis.add_argument("--composition-profile", required=True)
    synthesis.add_argument("--compiler-revision", required=True)
    for name in ("projection-coordinates", "verify-projection"):
        ap = sub.add_parser(name)
        ap.add_argument("--authority-root", required=True)
        ap.add_argument("--revision", required=True)
        ap.add_argument("--repository", required=True)
        if name == "projection-coordinates":
            ap.add_argument("--profile", required=True)
            ap.add_argument(
                "--source-class",
                action="append",
                default=None,
                help="restrict the pins to this declared source class (repeatable); "
                "the printed request carries the same restriction",
            )
        else:
            ap.add_argument("--artifact", required=True)
        gated.append(ap)
    for gp in gated:
        gp.add_argument(
            "--pending-admission-gate",
            default=None,
            help=(
                "compile a candidate profile that uses the pending-admission "
                f"{MEMBERSHIP_CLOSURE_OPERATION} selector operation; the value must be "
                f"{MEMBERSHIP_CLOSURE_PENDING_ADMISSION_GATE}. Output is labelled pending "
                "admission and never claims admitted status. Without it the operation is refused."
            ),
        )
    derive = sub.add_parser(
        "schema-derive",
        help="observe a profile pair's selected payloads; never emits a schema",
        description=(
            "Report non-normative structural observations of the payloads a profile "
            "pair selects at an exact authority revision, and list the source-field "
            "grammars that would be needed to generate schemas. Observations never "
            "become constraints; governed generation is schema-synthesize. Exits 3 "
            "(unknown) with the unresolved source classes and field paths."
        ),
    )
    derive.add_argument("--authority-root", required=True)
    derive.add_argument("--revision", required=True)
    derive.add_argument("--repository", required=True)
    derive.add_argument("--profile", required=True, help="projection profile ref")
    derive.add_argument(
        "--composition-profile", required=True, help="composition profile ref"
    )
    derive.add_argument(
        "--observations-out",
        help="optional new file for the non-normative observation report (JSON)",
    )
    pr = sub.add_parser(
        "port-realize",
        help="write the adapters a RepositorySpec declares under port_realizations",
        description=(
            "Generate the source of every outbound adapter that <source-root>/repository-spec.yaml "
            "declares under port_realizations (docs/adr/0036), at the path the topology binds as its "
            "implementation_ref. With --check, write nothing and exit 1 when a file is not current. "
            "A file that was not generated is never replaced."
        ),
    )
    pr.add_argument("--source-root", default=".", help=_SOURCE_ROOT_HELP)
    pr.add_argument("--check", action="store_true")
    su = sub.add_parser(
        "store-upgrade",
        help="write what a database that holds data needs when the declaration of its store adds something",
        description=(
            "Compare the stores that <deployed-root> declares with those of <source-root> (docs/adr/0052), and write two "
            "scripts for each whose schema changes: one that adds, for the owner of the database to run while the old "
            "program goes on, and one that lets the old program start no more. It runs nothing itself. A change that does "
            "not only add is refused by name, above all one that would make a used identity usable again."
        ),
    )
    su.add_argument("--source-root", default=".", help=_SOURCE_ROOT_HELP)
    su.add_argument(
        "--deployed-root",
        required=True,
        help="the source root of what runs now, such as a checkout of the released commit",
    )
    su.add_argument("--output-dir", required=True)
    su.add_argument(
        "--retired",
        action="append",
        default=[],
        metavar="COMMIT",
        help="an operation that commits and is gone for good, by its exact name. Repeat it for each",
    )
    lm = sub.add_parser(
        "local-call-module",
        help="write the module a product's conformance cases call",
        description=(
            "Write the module <source-root>/repository-spec.yaml declares under local_call_module "
            "(docs/adr/0041): one function for each public surface whose behavior reads the request only. "
            "Every other surface is named with the reason. With --check, write nothing and exit 1 when the "
            "file is not current. A file that was not generated is never replaced."
        ),
    )
    lm.add_argument("--source-root", default=".", help=_SOURCE_ROOT_HELP)
    lm.add_argument("--check", action="store_true")
    ppo = sub.add_parser(
        "pattern-port-obligations",
        help="derive l9.port-obligation-ir/v1 from explicitly selected patterns",
        description=(
            "Lower explicitly selected, admitted architecture patterns through "
            "l9.derivation/pattern-to-port-obligations@1 using the lock's pinned catalogs. "
            "The output is the admitted l9.schema/port-obligation-ir@1 document. A selection is "
            "never inferred: it is --selection, else the topology's "
            "architecture.required_pattern_refs, else refused. The product is --product-ref, "
            "else the topology's product.id, else refused."
        ),
    )
    ppo.add_argument("--authority-lock", default="semantics.lock.yaml")
    ppo.add_argument(
        "--topology", help="ProductTopology whose declared selection is used"
    )
    ppo.add_argument(
        "--selection",
        action="append",
        default=None,
        help="selected pattern id (repeatable)",
    )
    ppo.add_argument(
        "--product-ref", default=None, help="the product the obligations belong to"
    )
    ppo.add_argument(
        "--pending-admission-gate",
        default=None,
        help="accepted for earlier callers and without effect: the IR is admitted",
    )
    ppo.add_argument("--out", help="optional new file for the IR (JSON)")
    ppo.add_argument(
        "--with-binding-satisfaction",
        action="store_true",
        help="also report where each obligation's token appears in the pinned binding catalog "
        "and the --topology (a diagnostic, never a placement); output is "
        "{port_obligation_ir, binding_satisfaction}",
    )
    args = p.parse_args(argv)
    if args.cmd in _NAMES_ITS_SOURCE:
        try:
            # Taken once. Here, so that a damaged installation is refused before a file is written.
            compiler_source_digest()
        except SemanticCompilerError as exc:
            print(yaml.safe_dump(_refusal(exc), sort_keys=True))
            return 2
    if args.cmd == "schema-synthesize":
        from .candidate_synthesis_cli import schema_synthesize_command

        return schema_synthesize_command(args.request)
    if args.cmd == "schema-candidate-check":
        from .candidate_synthesis_cli import schema_candidate_check_command

        return schema_candidate_check_command(args.candidate)
    if args.cmd == "schema-synthesis-diagnose":
        return _schema_synthesis_diagnose_command(args)
    if args.cmd == "schema-derive":
        return _schema_derive_command(args)
    if args.cmd == "store-upgrade":
        return _store_upgrade_command(args)
    if args.cmd == "port-realize":
        return _port_realize_command(args)
    if args.cmd == "local-call-module":
        return _local_call_module_command(args)
    if args.cmd == "pattern-port-obligations":
        return _pattern_port_obligations_command(args)
    if args.cmd in (
        "project",
        "compose",
        "projection-coordinates",
        "verify-projection",
    ):
        return _projection_command(args)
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
        try:
            compiler = SemanticCompiler(
                structural_candidate=_structural_candidate(args)
            )
        except SemanticCompilerError as exc:
            failure = build_failure(
                error=exc,
                pass_ref="P0.parsing",
                subject_ref=req.semantic_spec_ref,
                subject_revision=req.semantic_spec_revision,
                subject_digest=req.semantic_spec_digest,
                passes=(),
            )
            print(yaml.safe_dump(asdict(failure), sort_keys=True))
            return 2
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
        clear_partial_output(Path(args.output_dir))
        partial_inputs: dict | None = None
        b = None
        try:
            topology_inputs = _topology_inputs(args)
            _rebase_on_source_root(args)
            partial_inputs = {
                "topology_path": args.topology,
                "repository_path": args.repository_spec,
                "workflow_path": args.workflow_spec,
                "authority_lock_path": args.authority_lock,
                "contract_catalog_path": args.contract_catalog,
                "authority_root": args.authority_root,
                "topology_inputs": topology_inputs,
                "consumed_packages": args.consumed_package,
            }
            b = compile_product(**partial_inputs)
            paths = write_product_build(b, args.output_dir)
            if args.pattern_obligations_out is not None:
                write_pattern_obligations(b, args.pattern_obligations_out)
        except SemanticCompilerError as exc:
            refused = _refusal(exc)
            refused |= _left_open(
                args, Path(args.output_dir), refused, partial_inputs, b
            )
            print(yaml.safe_dump(refused, sort_keys=True))
            return 2
        report = {
            "compiler_source": compiler_source_digest(),
            "resolved": b.resolved,
            "unresolved": list(b.unresolved),
            "files": [str(x) for x in paths],
            # Resolved is not qualified: the mandatory stages that did not pass, and whether the lock
            # gave a stage profile at all (docs/adr/0015).
            "stage_qualification": dict(b.stage_qualification),
            "conformance_stages": dict(b.conformance_stages),
            **_composition(
                b.product_manifest["provenance"],
                b.product_topology_ir["payload"],
                args.consumed_package,
                args.authority_lock,
            ),
        }
        detail = _unresolved_detail(b, args.repository_spec)
        if detail:
            report["unresolved_detail"] = detail
        if topology_inputs is not None:
            # Only under the gate, so default output is unchanged.
            report["provider_compatibility"] = dict(b.provider_compatibility)
            report["stage_11"] = _stage_receipt(b, "provider_bindings")
            report["pattern_obligations"] = {
                "derivation": b.pattern_obligations["derivation"]["status"],
                "placements": list(b.pattern_obligations["placements"]),
                **b.pattern_obligations["summary"],
            }
            if "pending_admission" in b.pattern_obligations:
                report["pattern_obligations"]["pending_admission"] = dict(
                    b.pattern_obligations["pending_admission"]
                )
        if args.pattern_obligations_out is not None:
            report["pattern_obligations_file"] = args.pattern_obligations_out
        report |= _obstacle(Path(args.output_dir))
        print(yaml.safe_dump(report, sort_keys=True))
        return 0 if b.resolved else 2
    if args.cmd == "implementation-build":
        # A refusal must never leave an earlier run's receipt claiming this directory passed.
        if args.consumed_package:
            out = Path(args.output_dir)
            forbidden = _claim_output(
                args,
                out,
                {
                    ".": lambda: clear_implementation_build(out),
                    "partial": lambda: clear_partial_output(out),
                },
            )
            if forbidden is not None:
                print(yaml.safe_dump(forbidden, sort_keys=True))
                return 2
        else:
            clear_implementation_build(args.output_dir)
            clear_partial_output(Path(args.output_dir))
        candidate = None
        topology_inputs = None
        partial_inputs = None
        product = None
        try:
            if args.pending_admission_gate == TOPOLOGY_INPUTS_PENDING_ADMISSION_GATE:
                topology_inputs = _topology_inputs(args)
            elif args.pending_admission_gate is not None:
                # Refused before any input is read when the gate value is unknown.
                if args.pending_admission_gate != (
                    BEHAVIOR_CONTRACT_PENDING_ADMISSION_GATE
                ):
                    implementation_v2_gate(args.pending_admission_gate)
            elif (
                args.candidate_authority_revision is not None
                or args.candidate_authority_root is not None
            ):
                raise InvalidRequest(
                    "a candidate authority is read only under the pending-admission gate",
                    diagnostics={
                        "candidate_authority_revision": args.candidate_authority_revision,
                        "candidate_authority_root": args.candidate_authority_root,
                        "gate": IMPLEMENTATION_IR_V2_PENDING_ADMISSION_GATE,
                    },
                )
            _rebase_on_source_root(args)
            partial_inputs = {
                "topology_path": args.topology,
                "repository_path": args.repository_spec,
                "workflow_path": args.workflow_spec,
                "authority_lock_path": args.authority_lock,
                "contract_catalog_path": args.contract_catalog,
                "authority_root": args.authority_root,
                "topology_inputs": topology_inputs,
                "consumed_packages": args.consumed_package,
            }
            product = compile_product(**partial_inputs)
            behavior = {
                "gate": args.pending_admission_gate,
                "authority_root": args.candidate_authority_root,
                "candidate_revision": args.candidate_authority_revision,
            }
            gated_behavior = (
                args.pending_admission_gate == BEHAVIOR_CONTRACT_PENDING_ADMISSION_GATE
            )
            if gated_behavior:
                candidate = candidate_behavior_authority(
                    args.authority_lock, **behavior
                )
            explicit = args.target_binding
            args.target_binding, target_selection = _target_binding(
                explicit,
                product.product_manifest,
                _binding_authority(args.authority_lock, candidate),
            )
            if gated_behavior:
                # The ImplementationIR contract the selected binding's own rules declare.
                candidate = candidate_behavior_authority(
                    args.authority_lock, **behavior, target_binding=args.target_binding
                )
            elif args.pending_admission_gate is not None and topology_inputs is None:
                candidate = candidate_implementation_authority(
                    args.authority_lock, **behavior
                )
            built = compile_implementation(
                product,
                authority_lock_path=args.authority_lock,
                repository_path=args.repository_spec,
                target_binding=args.target_binding,
                candidate=candidate,
                # The admitted route lowers from the contract the binding's own rules declare.
                binding_declared_ir=candidate is None,
                # An analysis: an unknown that blocks only a later stage does not hide it.
                stages=frozenset({"implementation_build"}),
            )
            paths = write_implementation_build(built, args.output_dir)
        except SemanticCompilerError as exc:
            refused = _refusal(exc)
            refused |= _left_open(
                args, Path(args.output_dir), refused, partial_inputs, product
            )
            print(yaml.safe_dump(refused, sort_keys=True))
            return 2
        report = {
            "compiler_source": compiler_source_digest(),
            "status": "realizable" if built.realizable else "unresolved",
            "realization_blockers": [b["obligation_ref"] for b in built.blockers],
            "files": [str(p) for p in paths],
            "conformance_stages": dict(product.conformance_stages),
        }
        if args.consumed_package:
            # Only with a package, so every other report is unchanged.
            report |= _composition(
                product.product_manifest["provenance"],
                product.product_topology_ir["payload"],
                args.consumed_package,
                args.authority_lock,
            )
        report["unrealized_declarations"] = _unrealized(
            args, product, built, reads, args.repository_spec
        )
        report |= _obstacle(Path(args.output_dir))
        later = manifest_gate_failures(product.product_manifest, product.resolved)
        if later:
            # Only what blocks a later stage is left here: node-build and package-build refuse it.
            report["later_stages_refused_by"] = later
        if built.blockers:
            report["blocker_diagnostics"] = list(built.diagnostics)
        if explicit is None:
            # Only when the binding was selected, so an explicit invocation's output is unchanged.
            report["target_binding"] = args.target_binding
            report["target_binding_selection"] = target_selection
        residuals = residuals_summary(built.residuals)
        if residuals is not None and residuals["total"]:
            # ADR-0013: what the WorkflowSpec leaves to the product. Reported beside the status,
            # never folded into it: `realizable` speaks only for the ImplementationIR's own
            # obligations, and no residual obligation is realized by this compiler.
            report["residual_obligations"] = residuals
            report["files"].append(
                str(Path(args.output_dir) / "implementation-residuals.yaml")
            )
        selection = built.receipt["verification_basis"].get("binding_selection")
        if candidate is None and selection is not None:
            # "realizable" never reads as "this binding was found compatible" (ADR-0012).
            report["binding_selection"] = selection
        label = candidate.label if candidate else product.topology_inputs_label
        if label is not None:
            # Only under a gate, so default output is unchanged. Never "realizable": a candidate
            # IR claims no admission and no operational realization.
            report["status"] = (
                "pending_admission"
                if built.realizable
                else "pending_admission_unresolved"
            )
            report["pending_admission"] = {
                "gate": label["gate"],
                "status": label["status"],
                "admitted": False,
                "operational_realization": "not_claimed",
                "candidate_authority_revision": label["candidate_authority_revision"],
                "admitted_authority_revision": label["admitted_authority_revision"],
            }
        print(yaml.safe_dump(report, sort_keys=True))
        return 0 if built.realizable else 2
    if args.cmd == "node-build":
        out = Path(args.output_dir)
        forbidden = _claim_output(
            args,
            out,
            {
                "product": None,
                "implementation": lambda: clear_implementation_build(
                    out / "implementation"
                ),
                "node": lambda: clear_node_build(out / "node"),
                "partial": lambda: clear_partial_output(out),
                **birth_closure_outputs(out),
            },
        )
        if forbidden is not None:
            print(yaml.safe_dump(forbidden, sort_keys=True))
            return 2
        try:
            inputs = _node_inputs(args)
            repo_root = inputs["repository_spec"].resolve().parent
            _require_node_inputs(inputs, args.source_root)
            store = _stage_store(args, repo_root)
        except SemanticCompilerError as exc:
            print(yaml.safe_dump(_refusal(exc), sort_keys=True))
            return 2
        report: dict = {}
        partial_inputs = None
        product = built = None
        try:
            if args.birth_ready:
                _refuse_consumed_packages(
                    args, "the conformance closure of a node has no field for one"
                )
            if args.pending_admission_gate is not None:
                # Refused before any input is read when the gate value is unknown.
                behavior_contract_gate(args.pending_admission_gate)
                if args.birth_ready:
                    raise InvalidRequest(
                        "a candidate authority never makes a birth-ready claim",
                        diagnostics={"gate": args.pending_admission_gate},
                    )
            candidate = behavior_candidate_from_flags(
                inputs["authority_lock"],
                gate=args.pending_admission_gate,
                authority_root=args.candidate_authority_root,
                candidate_revision=args.candidate_authority_revision,
            )
            partial_inputs = _product_inputs(inputs, args) | {
                "consumed_packages": args.consumed_package
            }
            product = compile_product(**partial_inputs)
            report["conformance_stages"] = dict(product.conformance_stages)
            if args.consumed_package:
                # Only with a package, so every other report is unchanged.
                report |= _composition(
                    product.product_manifest["provenance"],
                    product.product_topology_ir["payload"],
                    args.consumed_package,
                    inputs["authority_lock"],
                )
            write_product_build(product, out / "product")
            target_binding, binding_selection = _target_binding(
                args.target_binding,
                product.product_manifest,
                _binding_authority(inputs["authority_lock"], candidate),
            )
            kind = _section(product.product_manifest, "product").get("kind")
            if store is not None and candidate is not None:
                raise InvalidRequest(
                    "a stage store records only a build from admitted inputs",
                    diagnostics={"field": "--stage-store"},
                )
            try:
                with recording() as lowering:
                    built = compile_implementation(
                        product,
                        authority_lock_path=inputs["authority_lock"],
                        repository_path=inputs["repository_spec"],
                        target_binding=target_binding,
                        candidate=candidate,
                    )
            except SemanticCompilerError:
                # The kind explains a refusal better than the stage does. It is judged only here, because
                # what a refused node-build reads is recorded (tests/test_sce_gdr_01_baseline.py).
                _require_command_kind(args.cmd, kind)
                raise
            _require_command_kind(args.cmd, kind)
            write_implementation_build(built, out / "implementation")
            report["unresolved"] = [
                {"obligation_ref": u["obligation_ref"], "result": u["result"]}
                for u in built.implementation_ir["unresolved"]
            ]
            residuals = residuals_summary(built.residuals)
            if residuals is not None:
                # As package-build reports them: what the semantics leave to the product (ADR-0013).
                report["residual_obligations"] = residuals
            if not built.realizable:
                report.update(
                    status="unresolved",
                    realization_blockers=[b["obligation_ref"] for b in built.blockers],
                    blocker_diagnostics=list(built.diagnostics),
                    unrealized_declarations=_unrealized(
                        args, product, built, None, inputs["repository_spec"]
                    ),
                )
                if not args.birth_ready:
                    report["compiler_source"] = compiler_source_digest()
                report |= _partial(args, out, report, partial_inputs, product, built)
                print(yaml.safe_dump(report, sort_keys=True))
                return 2
            with recording() as emission_reads:
                node = compile_node(
                    product,
                    built,
                    authority_lock_path=inputs["authority_lock"],
                    repository_path=inputs["repository_spec"],
                    # Operator decision D-PKG (R5 campaign): include verified bound source.
                    packaging_mode=INCLUDE_VERIFIED_BOUND_SOURCE,
                    topology_path=inputs["topology"],
                    workflow_path=inputs["workflow_spec"],
                    candidate=candidate,
                )
            if store is not None:
                report["recorded_stages"] = {
                    NODE_STAGE: record_node_stage(
                        product,
                        node,
                        (lowering, emission_reads),
                        stage_store=store,
                        authority_lock_path=inputs["authority_lock"],
                        repository_path=inputs["repository_spec"],
                        topology_path=inputs["topology"],
                        workflow_path=inputs["workflow_spec"],
                    )
                }
            rewritten = write_node_build(node, out / "node")
            report["unrealized_declarations"] = _unrealized(
                args, product, built, reads, inputs["repository_spec"]
            )
            report |= _obstacle(out)
            if candidate is not None:
                # Only under the gate, so default output is unchanged. A label, never admission.
                report["pending_admission"] = candidate.label
            report["target_binding"] = target_binding
            report["target_binding_selection"] = binding_selection
            if args.birth_ready:
                report.update(
                    _strict_birth_ready(
                        node,
                        product_manifest=product.product_manifest,
                        out=out,
                        inputs=inputs,
                        repo_root=repo_root,
                        target_binding=target_binding,
                        source_revision=args.source_revision,
                        authority_root=args.authority_root,
                    )
                )
        except SemanticCompilerError as exc:
            report.update(
                status="refused",
                typed_failure=exc.typed_ref,
                message=str(exc),
                diagnostics=exc.diagnostics,
            )
            report |= _left_open(args, out, report, partial_inputs, product, built)
            print(yaml.safe_dump(report, sort_keys=True))
            return 2
        if args.birth_ready:
            print(yaml.safe_dump(report, sort_keys=True))
            return 0 if report.get("status") == "birth_ready" else 2
        report.update(
            # node-build never reports `realized` from its own run (operator decision, R5):
            # `realized` requires a final conformance receipt issued by l9-conformance and
            # verified here as an external input, which this compiler does not yet model. Its
            # own execution of compiled conformance is rehearsal only. Exit code unchanged.
            status="built_unrealized",
            compiler_source=compiler_source_digest(),
            conformance={"status": node.manifest["conformance"]["status"]},
            package=node.manifest["package"],
            generated=[g["path"] for g in node.manifest["generated"]],
            # Generated files are composition; only these actions carry generated behavior.
            generated_behavior=node.manifest["obligations"]["generated_behavior"],
            behavior_contracts=node.manifest["behavior_contracts"],
            bound=[b["implementation"] for b in node.manifest["bound"]]
            + [b["registration"] for b in node.manifest["bound"]],
            included_bound_sources=[
                e["path"] for e in node.manifest["packaging"]["included_bound_sources"]
            ],
            rewritten=rewritten,
            authority_status=node.manifest["authority_status"],
            birth={
                "artifacts": [e["path"] for e in node.manifest["birth"]["artifacts"]],
                "unknowns": [
                    {"field": u["field"], "blocks": u["blocks"]}
                    for u in node.manifest["birth"]["unknowns"]
                ],
            },
        )
        print(yaml.safe_dump(report, sort_keys=True))
        return 0
    if args.cmd == "package-build":
        return _package_build_command(args, reads)
    if args.cmd == "birth-closure":
        out = Path(args.output_dir)
        # A refusal must never leave an earlier run's closure claiming this product has one.
        forbidden = _claim_output(args, out, birth_closure_outputs(out))
        if forbidden is not None:
            print(yaml.safe_dump(forbidden, sort_keys=True))
            return 2
        topology, target_binding = None, None
        try:
            inputs = _node_inputs(args)
            repo_root = inputs["repository_spec"].resolve().parent
            _require_node_inputs(inputs, args.source_root)
            gate = {
                "gate": args.pending_admission_gate,
                "authority_root": args.candidate_authority_root,
                "candidate_revision": args.candidate_authority_revision,
            }
            candidate = behavior_candidate_from_flags(inputs["authority_lock"], **gate)
            topology = yaml.safe_load(Path(inputs["topology"]).read_text())
            require_declared_shapes(topology, None)
            target_binding, _ = _target_binding(
                args.target_binding,
                topology,
                _binding_authority(inputs["authority_lock"], candidate),
            )
            closure = compile_birth_closure(
                # The ImplementationIR contract the selected binding's own rules declare.
                candidate=behavior_candidate_from_flags(
                    inputs["authority_lock"], **gate, target_binding=target_binding
                ),
                topology_path=inputs["topology"],
                repository_path=inputs["repository_spec"],
                workflow_path=inputs["workflow_spec"],
                authority_lock_path=inputs["authority_lock"],
                target_binding=target_binding,
                source_revision=args.source_revision,
                contract_catalog_path=inputs["contract_catalog"],
                authority_root=args.authority_root,
                strict=args.birth_ready,
                consumed_packages=args.consumed_package,
                stage_store=_stage_store(args, repo_root),
            )
            written = write_birth_closure(closure, out, product_root=repo_root)
        except SemanticCompilerError as exc:
            if args.birth_ready and "birth_ready" not in exc.diagnostics:
                # Refused before the closure: the declarations still show which requirements are met.
                seen = service_evidence(topology, target_binding)
                if seen is not None:
                    list_service_requirements(exc, seen)
            for reason in getattr(exc, "__notes__", ()):
                # Beside the refusal: its document has a frozen shape for the birth factory.
                print(reason, file=sys.stderr)
            print(
                yaml.safe_dump(
                    {
                        "status": "refused",
                        "typed_failure": exc.typed_ref,
                        "message": str(exc),
                        "diagnostics": exc.diagnostics,
                    },
                    sort_keys=True,
                    allow_unicode=True,
                )
            )
            return 2
        requirements = closure.requirements
        print(
            yaml.safe_dump(
                {
                    "status": "closure_compiled"
                    if requirements["conformance"]["required"]
                    else "conformance_not_required",
                    "compiler_source": compiler_source_digest(),
                    "birth_class": requirements["birth_class"],
                    "admission_candidates": [
                        c["profile_ref"] or f"<undeclared:{c['conformance_class']}>"
                        for c in requirements["conformance"]["admission_candidates"]
                    ],
                    "birth_ready": requirements.get("birth_ready"),
                    "files": written,
                    # A capability no given package provides is reported, never assumed (docs/adr/0023).
                    **(
                        _composition(
                            closure.package.manifest,
                            topology,
                            args.consumed_package,
                            inputs["authority_lock"],
                        )
                        if closure.package is not None
                        else {}
                    ),
                    **(
                        {"reused_stages": dict(closure.reused_stages)}
                        if closure.reused_stages
                        else {}
                    ),
                },
                sort_keys=True,
            )
        )
        return 0
    if args.cmd == "repo-contracts":
        out = Path(args.output_dir)
        try:
            _rebase_on_source_root(args)
            repo_root = Path(args.repository_spec).resolve().parent
            if out.resolve() == repo_root or repo_root in out.resolve().parents:
                raise OutputPathForbidden(
                    "repo-contracts output must not be inside the product source tree",
                    diagnostics={"output_dir": str(out)},
                )
            _refuse_consumed_packages(
                args,
                "the repository contracts and documents record nothing of one and are the same "
                "bytes with and without it",
            )
            if args.pending_admission_gate is not None:
                # Refused before any input is read when the gate value is unknown.
                repository_projection_gate(args.pending_admission_gate)
            if args.agents_md is not None:
                # ADR-0005: AGENTS.md is compiled; hand-written AGENTS.md text is no input.
                raise InvalidRequest(
                    "--agents-md is retired: AGENTS.md is compiled from the node's semantic "
                    "inputs; declare product prose as a RepositorySpec source_surfaces "
                    "entry with semantic_role compiled_document_prose",
                    diagnostics={"field": "agents_md", "adr": "ADR-0005"},
                )
            product = compile_product(
                topology_path=args.topology,
                repository_path=args.repository_spec,
                workflow_path=args.workflow_spec,
                authority_lock_path=args.authority_lock,
                contract_catalog_path=args.contract_catalog,
                authority_root=args.authority_root,
            )
            contracts = compile_repo_contracts(
                product,
                topology_path=args.topology,
                repository_path=args.repository_spec,
                workflow_path=args.workflow_spec,
                authority_lock_path=args.authority_lock,
                pending_admission_gate=args.pending_admission_gate,
            )
            if args.check:
                drift = check_repo_contracts(contracts, out)
            else:
                rewritten = write_repo_contracts(contracts, out)
        except SemanticCompilerError as exc:
            print(
                yaml.safe_dump(
                    {
                        "status": "refused",
                        "typed_failure": exc.typed_ref,
                        "message": str(exc),
                        "diagnostics": exc.diagnostics,
                    },
                    sort_keys=True,
                )
            )
            return 2
        # RC-7: the documents do not depend on the projection, so they are compared or written;
        # the command still refuses, because the RepositorySpec contradicts itself.
        refused = declared_without_output(contracts.projection)
        if args.check:
            compared = "drift" if drift else "current"
            report = {
                "status": compared,
                "files": sorted(a.relative_path for a in contracts.plan.artifacts),
                "drift": drift,
            }
            if refused:
                report |= _projection_refusal(contracts.projection, compared)
            print(yaml.safe_dump(report, sort_keys=True))
            return 2 if refused else 1 if drift else 0
        report = {
            "status": "emitted",
            "product_resolved": product.resolved,
            "files": sorted(a.relative_path for a in contracts.plan.artifacts),
            "rewritten": rewritten,
            "unknowns": [
                {"field": u["field"], "blocks": u["blocks"]} for u in contracts.unknowns
            ],
            "projection": contracts.projection,
        }
        if refused:
            report |= _projection_refusal(contracts.projection, "emitted")
        print(yaml.safe_dump(report, sort_keys=True))
        return 2 if refused else 0
    if args.cmd == "product-lock":
        try:
            lock = generate_product_lock(
                topology_path=args.topology,
                repository_path=args.repository_spec,
                workflow_path=args.workflow_spec,
                authority_root=args.authority_root,
                authority_revision=args.authority_revision,
                lock_path=args.output,
                conformance_root=args.conformance_root,
                conformance_revision=args.conformance_revision,
            )
        except SemanticCompilerError as exc:
            print(
                yaml.safe_dump(
                    {
                        "status": "refused",
                        "typed_failure": exc.typed_ref,
                        "message": str(exc),
                        "diagnostics": exc.diagnostics,
                    },
                    sort_keys=True,
                )
            )
            return 2
        print(
            yaml.safe_dump(
                {"status": "generated", "lock": args.output, "content": lock},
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


def _refuse_consumed_packages(args: argparse.Namespace, reason: str) -> None:
    """Refuse the argument, before the path is read, where the output could not name the package."""
    if args.consumed_package:
        raise InvalidRequest(
            f"{args.cmd} cannot use a consumed package here: {reason}",
            diagnostics={
                "code": "consumed_package_not_expressible",
                "field": "--consumed-package",
                "detail": reason,
            },
        )


def _consumed_package_argument(
    parser: argparse.ArgumentParser, *, help: str | None = None
) -> None:
    parser.add_argument(
        "--consumed-package",
        action="append",
        default=[],
        metavar="DIR",
        help=help
        or (
            "a package-build <output-dir>/package of a product this one composes with (repeatable). "
            "Every byte is checked against the package's own evidence, which shows that it is whole and not "
            "who made it: its origin is not checked. It is resolved against relationships.products, "
            "capabilities.requires and packaging.runtime_dependencies, or refused; the manifest and receipt "
            "record its digest"
        ),
    )


def _composition(
    manifest: Mapping[str, Any],
    topology: Mapping[str, Any],
    packages: list[Any],
    authority_lock: Any,
) -> dict:
    """What the product requires of others and which compiled package provides it; {} for nothing.

    *manifest* records the consumed packages: a ProductManifest's provenance, or a package manifest. *packages* are
    their directories. What each consumed product is to this one stands only here and in no file. Its kind is read
    from the binding catalog *authority_lock* pins. A lock that does not resolve refuses every consumed package before
    this is asked, so the catalog is not readable here only when it changed since. The exception is node-build, which
    asks this first and refuses such a catalog afterwards: its refusal stands beside ``not_readable``.
    """
    consumed = manifest.get("consumed_packages") or []

    def binding(ref: Any) -> dict | None:
        return _binding_authority(authority_lock, None)().binding(ref)

    needs = required_capabilities(topology, consumed, packages)
    return {
        **({"required_capabilities": needs} if needs else {}),
        **(
            {
                "consumed_packages": consumed,
                "consumed_products": consumed_products(
                    topology, consumed, packages, binding
                ),
            }
            if consumed
            else {}
        ),
    }


def _product_inputs(inputs: Mapping[str, Path], args) -> dict:
    """The arguments of ``compile_product`` for resolved stage inputs."""
    return {
        "topology_path": inputs["topology"],
        "repository_path": inputs["repository_spec"],
        "workflow_path": inputs["workflow_spec"],
        "authority_lock_path": inputs["authority_lock"],
        "contract_catalog_path": inputs["contract_catalog"],
        "authority_root": args.authority_root,
    }


def _realizations(
    topology: Mapping[str, Any], repository: Mapping[str, Any], root: Path
) -> list[dict] | None:
    """The record of every declared port realization, or None when one is refused, stale or not readable.

    That is the refusal of package-build; in a report it only leaves a list open. A build that was refused
    early judged no realization yet, so their shape can still be anything.
    """
    try:
        return verified_port_realizations(topology, repository, root)
    except (SemanticCompilerError, AttributeError, KeyError, TypeError, ValueError):
        return None


def _unrealized(
    args,
    product: ProductBuild,
    built: ImplementationBuild | None,
    reads: SourceReads | None,
    repository_spec: str | Path,
) -> dict:
    """Everything declared that this command does not realize (docs/adr/0040).

    *reads* is None when the command stopped early: a source nobody read yet is then not an unread one.
    *built* is None when it stopped before the ImplementationIR, which names what is open.
    """
    topology = product.product_topology_ir["payload"]
    repository = product.repository_ir["payload"]
    root = Path(repository_spec).resolve().parent
    provenance = product.product_manifest["provenance"]
    return unrealized_declarations(
        command=args.cmd,
        topology=topology,
        repository=repository,
        repo_root=root,
        reads=reads,
        digest_bound=product.target_contract_index,
        workflow_lowering=product.workflow_lowering,
        ir=built.implementation_ir if built else None,
        residuals=built.residuals if built else None,
        realizations=_realizations(topology, repository, root),
        capabilities=required_capabilities(
            topology,
            provenance.get("consumed_packages") or [],
            # A command without the argument consumes none.
            getattr(args, "consumed_package", ()),
        ),
    )


def _obstacle(out: Path) -> dict:
    """What a sound build found in the place of a partial output and left there; {} for nothing."""
    found = partial_obstacle(out)
    return {} if found is None else {"partial_obstacle": found}


def _nothing_computed(command: str, inputs: Mapping[str, Any]) -> dict:
    """The report of a command that stopped before it had a product model: no list, and so no count.

    The port realizations need no model, so the operations they leave unavailable are named.
    """
    repository = Path(inputs["repository_path"])
    realizations = _realizations(
        yaml.safe_load(Path(inputs["topology_path"]).read_text()),
        yaml.safe_load(repository.read_text()),
        repository.resolve().parent,
    )
    return unrealized_declarations(
        command=command,
        topology={},
        repository={},
        repo_root=Path(),
        reads=None,
        digest_bound=None,
        workflow_lowering=None,
        ir=None,
        residuals=None,
        realizations=realizations,
        capabilities=(),
    )


def _left_open(
    args,
    out: Path,
    refusal: Mapping[str, Any],
    inputs: Mapping[str, Any] | None,
    product: ProductBuild | None,
    built: ImplementationBuild | None = None,
) -> dict:
    """What a refused build command says beside its refusal: its unrealized declarations and partial output.

    The declarations need a product model. A refused behavior contract ends the build before there is one; it
    is then made over the refused contracts, as the partial output needs it too. A composition that is refused
    itself, or a second refusal, leaves no model: then every list says that it was not computed. A refusal from
    before the compositions says nothing here, because no declaration was judged yet; that includes a missing
    input file, which implementation-build only notices beside the empty model it got without the file.

    Beside the declarations stands which compiler refused, as in the report of a build that succeeds.

    Whenever there is a model, both conformance stages are named. Two commands say nothing else of it:
    product-build never reported the declarations, and what a refused claim of birth readiness prints is
    judged by its own reader.
    """
    stages_only = args.cmd == "product-build" or getattr(args, "birth_ready", False)
    model = product
    diagnostics = refusal["diagnostics"]
    if (
        model is None
        and inputs is not None
        and args.pending_admission_gate is None
        and ("behavior_contracts" in diagnostics or "adapters" in diagnostics)
    ):
        try:
            model = compile_product(**inputs, over_refused_behavior=True)
        except SemanticCompilerError:
            if stages_only:
                return {}
            return {
                "compiler_source": compiler_source_digest(),
                "unrealized_declarations": _nothing_computed(args.cmd, inputs),
            }
    left: dict[str, Any] = {}
    if (
        model is not None
        and inputs is not None
        and not {"missing", "inputs"} <= diagnostics.keys()
    ):
        left["conformance_stages"] = dict(model.conformance_stages)
        if not stages_only:
            left["compiler_source"] = compiler_source_digest()
        if not stages_only and "unrealized_declarations" not in refusal:
            left["unrealized_declarations"] = _unrealized(
                args, model, built, None, inputs["repository_path"]
            )
    if args.cmd == "implementation-build" and "behavior_contracts" not in diagnostics:
        # Only a refused contract gives this command a partial output (ADR-0040, point 1).
        return left
    return left | _partial(args, out, refusal, inputs, model, built)


def _partial(
    args,
    out: Path,
    refusal: Mapping[str, Any],
    inputs: Mapping[str, Any] | None,
    product: ProductBuild | None = None,
    built: ImplementationBuild | None = None,
) -> dict:
    """The partial output of a refused command, reported under ``partial``; {} when there is none.

    Stages 8 and 12 stand beside it, as in every other report, because its manifest does not hold them.

    It never replaces the refusal: whatever keeps it from being written leaves the refusal as it is, and what
    stands in its way is named beside it, under ``partial_obstacle``.
    A candidate authority has none, because its contracts are judged under a schema the lock does not bind.
    """
    if inputs is None or args.pending_admission_gate is not None:
        return {}
    if product is None and "behavior_contracts" not in refusal["diagnostics"]:
        # Another reason ended the product build, and it would end it again.
        return {}
    try:
        written = write_partial_build(
            out,
            command=args.cmd,
            refusal={
                key: refusal[key]
                for key in ("typed_failure", "message", "realization_blockers")
                if key in refusal
            },
            inputs=inputs,
            product=product,
            implementation=built,
        )
    except PartialOutputObstructed as exc:
        return {"partial_obstacle": exc.diagnostics}
    except SemanticCompilerError:
        return {}
    if written is None:
        return {}
    return {"conformance_stages": written.pop("conformance_stages"), "partial": written}


def _package_build_command(args, reads: SourceReads) -> int:
    """Stages 13-15 for a binding that declares an installable package or a site (ADR-0013, 0024)."""
    out = Path(args.output_dir)
    forbidden = _claim_output(
        args,
        out,
        {
            "product": None,
            "implementation": lambda: clear_implementation_build(
                out / "implementation"
            ),
            "package": lambda: clear_package_build(out / "package"),
            "partial": lambda: clear_partial_output(out),
        },
    )
    if forbidden is not None:
        print(yaml.safe_dump(forbidden, sort_keys=True))
        return 2
    report: dict = {}
    partial_inputs: dict | None = None
    product = built = None
    try:
        inputs = _node_inputs(args)
        _require_node_inputs(inputs, args.source_root)
        store = _stage_store(args, inputs["repository_spec"].resolve().parent)
        gate = {
            "gate": args.pending_admission_gate,
            "authority_root": args.candidate_authority_root,
            "candidate_revision": args.candidate_authority_revision,
        }
        # The ImplementationIR v2 gate reads a binding catalog that is not admitted, as
        # implementation-build does. It names no per-binding contract, so it is read once.
        v2_gate = (
            args.pending_admission_gate == IMPLEMENTATION_IR_V2_PENDING_ADMISSION_GATE
        )
        candidate = (
            candidate_implementation_authority(inputs["authority_lock"], **gate)
            if v2_gate
            else behavior_candidate_from_flags(inputs["authority_lock"], **gate)
        )
        partial_inputs = _product_inputs(inputs, args) | {
            "consumed_packages": args.consumed_package
        }
        product = compile_product(**partial_inputs)
        report["conformance_stages"] = dict(product.conformance_stages)
        report.update(
            _composition(
                product.product_manifest["provenance"],
                product.product_topology_ir["payload"],
                args.consumed_package,
                inputs["authority_lock"],
            )
        )
        require_public_surface_capabilities(product)
        target_binding, binding_selection = _target_binding(
            args.target_binding,
            product.product_manifest,
            _binding_authority(inputs["authority_lock"], candidate),
        )
        _require_command_kind(
            args.cmd, _section(product.product_manifest, "product").get("kind")
        )
        kind = _section(product.product_manifest, "product").get("kind")
        if store is not None and (candidate or kind not in PACKAGE_STAGE_KINDS):
            raise InvalidRequest(
                "a stage store records the package build of a dependency or a service, compiled from "
                "admitted inputs",
                diagnostics={"field": "--stage-store", "product_kind": kind},
            )
        if candidate is not None:
            # The ImplementationIR contract the selected binding's own rules declare.
            if not v2_gate:
                candidate = behavior_candidate_from_flags(
                    inputs["authority_lock"], **gate, target_binding=target_binding
                )
            report["pending_admission"] = candidate.label if candidate else None
        with recording() as lowering:
            built = compile_implementation(
                product,
                authority_lock_path=inputs["authority_lock"],
                repository_path=inputs["repository_spec"],
                target_binding=target_binding,
                candidate=candidate,
                # The contract the binding's own rules declare (ADR-0012).
                binding_declared_ir=candidate is None,
            )
        # Written only now: Stage 14 refuses a public surface it cannot admit before any file is.
        write_product_build(product, out / "product")
        write_implementation_build(built, out / "implementation")
        report["target_binding"] = target_binding
        report["target_binding_selection"] = binding_selection
        report["unresolved"] = [
            {"obligation_ref": u["obligation_ref"], "result": u["result"]}
            for u in built.implementation_ir["unresolved"]
        ]
        if built.blockers:
            report["realization_blockers"] = [
                b["obligation_ref"] for b in built.blockers
            ]
            report["blocker_diagnostics"] = list(built.diagnostics)
        residuals = residuals_summary(built.residuals)
        if residuals is not None:
            # The document itself is <output-dir>/implementation/implementation-residuals.yaml.
            report["residual_obligations"] = residuals
        # Not gated on `realizable` here: the emitter itself refuses an ImplementationIR that is
        # not v2, not consumer-composed or not realizable, with its own typed refusal.
        with recording() as emission_reads:
            package = compile_package(
                product,
                built,
                authority_lock_path=inputs["authority_lock"],
                repository_path=inputs["repository_spec"],
                candidate=candidate,
            )
        if store is not None:
            report["recorded_stages"] = {
                PACKAGE_STAGE: record_package_stage(
                    product,
                    package,
                    (lowering, emission_reads),
                    stage_store=store,
                    authority_lock_path=inputs["authority_lock"],
                    repository_path=inputs["repository_spec"],
                )
            }
        rewritten = write_package_build(package, out / "package")
    except SemanticCompilerError as exc:
        report.update(
            status="refused",
            typed_failure=exc.typed_ref,
            message=str(exc),
            diagnostics=exc.diagnostics,
        )
        report |= _left_open(args, out, report, partial_inputs, product, built)
        print(yaml.safe_dump(report, sort_keys=True))
        return 2
    report["unrealized_declarations"] = _unrealized(
        args, product, built, reads, inputs["repository_spec"]
    )
    report |= _obstacle(out)
    emission = package.manifest["emission"]
    if "generated_behavior" in emission:
        # Only for a package with generated behavior, so every other report is unchanged.
        report["generated_behavior"] = [
            b["surface"] for b in emission["generated_behavior"]
        ]
    if "import_package" in emission:
        report["package"] = emission["import_package"]
    else:
        # A static site (ADR-0024) is no import package: what it exports is its routes.
        report["routes"] = [r["path"] for r in emission["routes"]]
        report["site_realization_contract"] = emission["site_realization_contract"]
    report.update(
        # Never `realized`: the binding reserves realization for final conformance, and the
        # residual and unresolved entries below are still owed.
        status="built_unrealized",
        compiler_source=compiler_source_digest(),
        generated=[a["path"] for a in generated_artifacts(emission)],
        residual=[{"kind": r["kind"], "path": r["path"]} for r in emission["residual"]],
        optional_ports_unrealized=emission["optional_ports_unrealized"],
        unresolved_realizations=emission["unresolved_realizations"],
        binding_admission=package.manifest["binding_admission"],
        rewritten=rewritten,
    )
    supplied = [
        a["path"]
        for a in emission["artifacts"]
        if a.get("classification") == PRODUCT_SUPPLIED
    ]
    if supplied:
        # Only when the package holds one, so every other report is unchanged.
        report["product_supplied"] = supplied
    print(yaml.safe_dump(report, sort_keys=True))
    return 0


def _emit_failure(
    exc: SemanticCompilerError, command: str, document: object = None
) -> int:
    subject: dict = {}
    if isinstance(document, dict):
        subject = (
            document.get("projection_profile")
            or document.get("composition_profile")
            or {}
        )
        subject = subject if isinstance(subject, dict) else {}
    authority = document.get("authority") if isinstance(document, dict) else None
    failure = build_failure(
        error=exc,
        pass_ref=exc.pass_ref or f"projection.{command}",
        subject_ref=str(subject.get("ref") or "Unknown"),
        subject_revision=str((authority or {}).get("revision") or "Unknown")
        if isinstance(authority, dict)
        else "Unknown",
        subject_digest=str(subject.get("digest") or "Unknown"),
        passes=(),
    )
    print(yaml.safe_dump(asdict(failure), sort_keys=True))
    return 2


def _pattern_port_obligations_command(args) -> int:
    """Derive l9.port-obligation-ir/v1; refuse without an explicit selection and product."""
    from .passes.pattern_port_obligations import (
        derive_from_lock,
        selection_from_topology,
    )

    try:
        lock_path = Path(args.authority_lock)
        lock = _load_authority_lock(lock_path)
        loaded = load_document(args.topology) if args.topology is not None else None
        topology = loaded.document if loaded is not None else None
        selection = (
            args.selection
            if args.selection is not None
            else selection_from_topology(topology)
        )
        subject: dict = {"product_ref": args.product_ref}
        if isinstance(topology, dict) and isinstance(topology.get("product"), dict):
            subject = {
                "product_ref": args.product_ref or topology["product"].get("id"),
                "topology_digest": loaded.digest if loaded is not None else None,
            }
        ir = derive_from_lock(
            lock=lock,
            lock_root=lock_path.resolve().parent,
            selection=selection,
            subject=subject,
            pending_admission_gate=args.pending_admission_gate,
        )
        output: dict = ir
        if args.with_binding_satisfaction:
            from .passes.obligation_binding_satisfaction import resolve_from_lock

            output = {
                "port_obligation_ir": ir,
                "binding_satisfaction": resolve_from_lock(
                    lock=lock,
                    lock_root=lock_path.resolve().parent,
                    port_obligation_ir=ir,
                    topology=topology if isinstance(topology, dict) else None,
                    pending_admission_gate=args.pending_admission_gate,
                ),
            }
    except SemanticCompilerError as exc:
        return _emit_failure(exc, "pattern-port-obligations")
    raw = json.dumps(output, sort_keys=True, indent=1) + "\n"
    if args.out:
        Path(args.out).write_text(raw, encoding="utf-8")
    else:
        sys.stdout.write(raw)
    return 0


def _schema_synthesis_diagnose_command(args) -> int:
    """Inspect prerequisites only; never emit, register, or admit a schema."""
    try:
        if not re.fullmatch(r"[0-9a-f]{40}", args.compiler_revision):
            raise InvalidRequest(
                "compiler revision must be exactly 40 lowercase hexadecimal characters",
                diagnostics={"revision": args.compiler_revision},
            )
        authority = CanonicalAuthority(
            args.authority_root, args.authority_revision, repository=args.repository
        )
        # Keep the experimental pass isolated from all existing CLI subcommands.
        from .passes.schema_synthesis import inspect_synthesis

        report = inspect_synthesis(authority, args.profile, args.composition_profile)
        report["compiler"] = {
            "revision": args.compiler_revision,
            "revision_basis": "caller_asserted",
        }
        unresolved = report.setdefault("unresolved", [])
        unresolved.append(
            {
                "code": "compiler_revision_not_independently_verified",
                "reason": "The compiler revision is caller-asserted, not independently verified.",
            }
        )
        if report.get("status") != "unknown":
            raise SemanticCompilerError(
                "schema synthesis diagnostic must remain unknown",
            )
    except SemanticCompilerError as exc:
        return _emit_failure(exc, args.cmd)
    print(yaml.safe_dump(report, sort_keys=True))
    return 3


def _schema_derive_command(args) -> int:
    """Observe a profile pair: 3 unresolved (never a schema), 2 typed failure.

    Never overwrites a file.
    """
    from .passes.schema_derivation import observe_profile_pair

    try:
        authority = CanonicalAuthority(
            args.authority_root, args.revision, repository=args.repository
        )
        result = observe_profile_pair(authority, args.profile, args.composition_profile)
        written = None
        if args.observations_out:
            target = Path(args.observations_out)
            raw = (json.dumps(result, sort_keys=True, indent=1) + "\n").encode("utf-8")
            # Exclusive creation: an existing file or any symlink (dangling
            # included) is refused atomically, never truncated or followed.
            try:
                with target.open("xb") as handle:
                    handle.write(raw)
            except FileExistsError:
                raise OutputPathForbidden(
                    "refusing to overwrite an existing observation report",
                    diagnostics={"path": str(target)},
                ) from None
            except OSError as exc:
                raise OutputPathForbidden(
                    "observation report cannot be written",
                    diagnostics={"path": str(target), "reason": type(exc).__name__},
                ) from None
            written = {
                "path": str(target),
                "sha256": "sha256:" + hashlib.sha256(raw).hexdigest(),
            }
    except SemanticCompilerError as exc:
        return _emit_failure(exc, args.cmd)
    report = {
        "status": "unknown",
        "normative": False,
        "schemas_emitted": [],
        "reason": "normative constraints need a governing source-field grammar; "
        "use schema-synthesize with pinned grammars",
        "unresolved": result["unresolved"],
        "observations": written,
    }
    print(json.dumps(report, sort_keys=True))
    return 3


def _projection_command(args) -> int:
    """Canonical projection/composition surface: 0 complete PASS, 3 produced but not PASS, 2 failed."""
    try:
        with membership_closure_gate(args.pending_admission_gate):
            return _gated_projection_command(args)
    except SemanticCompilerError as exc:
        # An unknown gate value, refused before any request is read.
        return _emit_failure(exc, args.cmd)


def _gated_projection_command(args) -> int:
    """The projection commands, inside the caller's membership-closure gate (default: none)."""
    document = None
    try:
        if args.cmd in ("projection-coordinates", "verify-projection"):
            authority = CanonicalAuthority(
                args.authority_root, args.revision, repository=args.repository
            )
            if args.cmd == "projection-coordinates":
                print(
                    yaml.safe_dump(
                        projection_coordinates(
                            authority, args.profile, args.source_class
                        ),
                        sort_keys=True,
                    )
                )
                return 0
            report = verify_projection_artifact(
                authority, load_artifact_file(args.artifact)
            )
            result, unresolved = result_from_criteria(report["criteria"])
            print(
                yaml.safe_dump(
                    {
                        "result": result,
                        "unresolved_criteria": unresolved,
                        "criteria": report["criteria"],
                    },
                    sort_keys=True,
                )
            )
            return 0 if result == "pass" else 3
        document = load_document(args.request).document
        compiler = SemanticCompiler()
        if args.cmd == "project":
            outcome = compiler.project(ProjectionRequest.from_dict(document))
        else:
            outcome = compiler.compose(CompositionRequest.from_dict(document))
    except SemanticCompilerError as exc:
        return _emit_failure(exc, args.cmd, document)
    report = {
        "status": outcome.status,
        "operation": outcome.operation,
        "result": outcome.result,
        "governing_coordinates": outcome.governing_coordinates,
    }
    if args.pending_admission_gate is not None:
        # Only under the opt-in, so default output is unchanged. A label, never admission.
        report["pending_admission"] = {
            "gate": args.pending_admission_gate,
            "operation": MEMBERSHIP_CLOSURE_OPERATION,
            "status": MEMBERSHIP_CLOSURE_PENDING_ADMISSION,
        }
    print(
        yaml.safe_dump(
            {
                **report,
                "artifacts": [
                    {
                        "ref": e.ref,
                        "digest": e.digest,
                        "path": str(e.path),
                        "content_digest": e.content_digest,
                        "rewritten": e.rewritten,
                        "result": e.result,
                        "unresolved_criteria": list(e.unresolved_criteria),
                        "receipt_path": str(e.receipt_path),
                        "receipt_digest": e.receipt.receipt_digest,
                    }
                    for e in outcome.artifacts
                ],
            },
            sort_keys=True,
        )
    )
    return 0 if outcome.result == "pass" else 3

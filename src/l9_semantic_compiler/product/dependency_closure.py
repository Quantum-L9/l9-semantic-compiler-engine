"""The ``l9.conformance-closure/v3`` of a ``dependency`` or a ``service`` (docs/adr/0014, 0025, 0032).

Contract: l9-conformance ADR-002, "Contract for the compiler (normative)", and ADR-003 section 2, which
adds the compiled package, the packages it consumes and the archetype. Both are Proposed, so
everything their form decides is here and in the three passes this module drives:
:mod:`..passes.local_call_table` (the case table), :mod:`..passes.dependency_subject` (the bound
source) and :mod:`..passes.profile_obligations` (what the bound profiles require).
:mod:`.birth_closure` decides only when to call it.

What it does not do: import or run product code, require a conformance driver or a harness surface,
read a node artifact, or decide an expected value.

One Foundation gap is stated, not hidden. ``l9.schema/fixture-ir`` (@1 and @2) describes a Gate
product: ``interface_surface.actions`` has at least one entry and every case operation is one of
them. A dependency's operations are its public programmatic surfaces, and the conformance contract
refuses a Gate action in its fixture IR. The emitted document therefore has ``actions: []`` and case
operations that are surface ids, which is the one respect in which it departs from that schema.
:func:`_interface_view` lets every rule of the schema still be checked, with the surfaces standing
where the schema has actions, and :data:`FIXTURE_IR_GAP` is recorded in the birth requirements.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from ..engine.canonical import digest, digest_bytes
from ..engine.errors import (
    RevisionMismatch,
    SemanticCompilerError,
    TargetBindingMissing,
)
from ..passes.birth_ready import verify_package_birth_ready
from ..passes.closure import closure_digest
from ..passes.conformance_ir import conformance_ir_violations, derive_conformance_ir
from ..passes.declared_shapes import says_nothing
from ..passes.dependency_subject import (
    PRODUCT_AUTHORED,
    DependencySubject,
    compose_subject,
    evidence,
)
from ..passes.fixture_ir import FixtureEvidence, fixture_ir_violations
from ..passes.fixture_lowering import (
    FIXTURE_IR_SCHEMA_V2,
    FIXTURE_IR_V2_KEY,
    Refusal,
    lower_declared_witnesses,
    lower_fixture_ir,
    lower_interface_surface,
)
from ..passes.harness_surface import (
    HARNESS_SURFACE_SCHEMA_V2,
    harness_surface_violations,
)
from ..passes.implementation import verify_source_coordinate
from ..passes.local_call_table import (
    CASES_FILE,
    SUITE_BINDING,
    SURFACES_BLOCK,
    case_table,
    mark_inexpressible,
    split_target,
    surface_bindings,
)
from ..passes.node_birth import (
    ASGI_FACTORY,
    CI_FILE,
    REPO_MK_FILE,
    REPO_TARGET,
    ci_consumer,
    repo_mk,
    repository_coordinate,
)
from ..passes.node_deploy import (
    DEPENDENCY_LOCK,
    DEPLOYMENT_FILE,
    DOCKERFILE,
    DOCKERFILE_TARGET,
    HTTP_SERVICE,
    deployment_profile,
    image_build,
)
from ..passes.product_authored_source import (
    product_authored_active,
    product_authored_records,
)
from ..passes.profile_obligations import profile_laws
from ..passes.python_dependency import package_directory
from ..passes.python_http_service import ENTRYPOINT_MODULE
from ..passes.source_revision import (
    CommittedSource,
    committed_source,
    revision_differences,
)
from ..passes.witness_suite import (
    INDEX_FILE,
    WITNESS_BINDING,
    WITNESS_FIELD,
    WITNESS_IR_GAP,
    WitnessSuite,
    bind_fixture_ir,
    cited_witnesses,
    is_registry_witness,
    mark_table_cases,
    resolve_witness_suite,
    shadowed_packages,
    without_minimum,
    witness_index,
    witness_view,
)
from .compiler import (
    ImplementationBuild,
    ImplementationV2Candidate,
    PackageBuild,
    ProductBuild,
    RepoContractsBuild,
    SemanticCompiler,
    _attested_paths,
    _declared_root_files,
    compile_package,
    compile_repo_contracts,
    implementation_authority,
    package_files,
)
from .consumed_packages import needs_another_package
from .rehearsal import (
    HARNESS_SURFACE_V2_KEY,
    _refusal,
    _target_contracts,
    bound_fixture_sets,
    product_gate_refusals,
    profile_bindings,
    resolve_conformance_files,
)
from .service_lock import (
    LOCK_FIELD,
    generated_artifacts,
    generated_emission,
    lock_refusals,
)

DEPENDENCY_KIND = "dependency"
SERVICE_KIND = "service"
CLOSURE_SCHEMA_V2 = "l9.conformance-closure/v2"
CLOSURE_SCHEMA_V3 = "l9.conformance-closure/v3"
IR_FILE = "conformance-ir.json"
FIXTURE_IR_FILE = "fixture-ir.json"
SUITE_DIR = "suite"
SUBJECT_DIR = "subject"
SUBJECT_MANIFEST_FILE = "subject-manifest.yaml"
SUBJECT_EVIDENCE_FILE = "subject-evidence.json"
PACKAGE_DIR = "package"
CONSUMED_DIR = "consumed"
_COMMIT = re.compile(r"[0-9a-f]{40}")
_REPOSITORY = re.compile(r"[\w.-]+/[\w.-]+")
_WITNESSES_FIELD = "workflow-spec: validation.witnesses"
_NO_LOCK = (
    f"the service has no {DEPENDENCY_LOCK} beside its RepositorySpec. The product supplies it: `uv lock`, then commit "
    "it. The compiler writes none. Without it the image is not written, and nobody can install the service as it "
    "would run"
)

FIXTURE_IR_GAP: dict[str, str] = {
    "code": "fixture_ir_states_no_programmatic_surface",
    "field": "fixture_ir.interface_surface.actions",
    "owner": "Quantum-L9/.github",
    "detail": "l9.schema/fixture-ir requires at least one interface action and admits no other "
    "case operation; this fixture IR carries none and its case operations are the product's "
    "public programmatic surface ids",
}


@dataclass
class DependencyConformance:
    """What one dependency closure is made of, or the typed refusals that leave it unbuilt."""

    refusals: list[dict[str, str]] = field(default_factory=list)
    # path under conformance/ -> bytes; closure.json excluded
    files: dict[str, bytes] = field(default_factory=dict)
    closure: dict[str, Any] = field(default_factory=dict)
    package: PackageBuild | None = None
    birth_package: RepoContractsBuild | None = None
    # merged into birth-requirements.json
    conformance_requirements: dict[str, Any] = field(default_factory=dict)
    birth_ready: dict[str, Any] | None = None


def _json_bytes(document: Any) -> bytes:
    return (
        json.dumps(document, sort_keys=True, indent=1, ensure_ascii=False) + "\n"
    ).encode()


def workflow_witnesses(workflow: Any) -> list[Any]:
    """The WorkflowSpec's declared ``validation.witnesses``; empty when it declares none."""
    validation = workflow.get("validation") if isinstance(workflow, Mapping) else None
    witnesses = validation.get("witnesses") if isinstance(validation, Mapping) else None
    return list(witnesses) if isinstance(witnesses, list) else []


def declared_witness_suite(repository: Mapping[str, Any]) -> Any:
    """``repository_structure.conformance_witnesses``, or None when the product declares none."""
    structure = repository.get("repository_structure")
    return (
        structure.get("conformance_witnesses")
        if isinstance(structure, Mapping)
        else None
    )


def declares_cases(topology: Mapping[str, Any], workflow: Any) -> bool:
    """Whether the product declares any conformance case this closure could be lowered from.

    A dependency that declares none keeps the refusal shape frozen for the factory (CTO DIRECTIVE
    DEP-C; ``tests/test_dependency_realization_seam.py``), which names a driver and a harness
    surface. Removing that fork needs an operator ruling (docs/adr/0014).
    """
    conformance = topology.get("conformance")
    refs = (
        conformance.get("fixture_case_refs")
        if isinstance(conformance, Mapping)
        else None
    )
    return bool(refs) or bool(workflow_witnesses(workflow))


def source_coordinate(
    source_revision: str | None, repository: Mapping[str, Any], repo_root: Path
) -> tuple[str | None, CommittedSource | None, list[dict[str, str]]]:
    """``<repository>@<40-hex commit>`` of the supplied revision with the source that commit holds.

    A bare commit states that it is the RepositorySpec's own repository's, which holds the product
    at its top. A caller whose commit is another repository's names that one. When the commit holds
    the product in a subfolder it is certainly the enclosing repository's, so an unnamed one is
    refused: the closure would state it under an id it does not belong to. An absent revision is
    refused by the caller.
    """
    supplied = (source_revision or "").strip()
    if not supplied:
        return None, None, []
    identity = (repository.get("repository") or {}).get("id")
    named, separator, commit = supplied.rpartition("@")

    def refuse(code: str, detail: str) -> tuple[None, None, list[dict[str, str]]]:
        return (
            None,
            None,
            [_refusal("inputs", code, "--source-revision", detail)],
        )

    if (
        not isinstance(identity, str)
        or not identity
        or not _COMMIT.fullmatch(commit)
        or (separator and named != identity and not _REPOSITORY.fullmatch(named))
    ):
        return refuse(
            "source_revision_not_a_source_coordinate",
            f"{supplied!r} is neither a 40-hex commit nor <repository>@<40-hex commit>",
        )
    committed = committed_source(repo_root, commit)
    if committed is None:
        return refuse(
            "source_revision_commit_unknown",
            f"the source checkout does not hold commit {commit}, so the subject cannot be shown "
            "to be its source",
        )
    if committed.subtree and named in ("", identity):
        return refuse(
            "source_revision_repository_not_named",
            f"commit {commit} holds the product in {committed.subtree}, so it is a commit of the "
            f"enclosing repository and not of {identity}; pass "
            f"<enclosing repository>@{commit}",
        )
    return f"{named or identity}@{commit}", committed, []


def _staged(stage: str, refusals: Sequence[Refusal]) -> list[dict[str, str]]:
    return [_refusal(stage, r.code, r.field, r.detail) for r in refusals]


# ─────────────────────────────────────────────────────────────────────────────
# Cases: the product's fixture documents and the witnesses they declare
# ─────────────────────────────────────────────────────────────────────────────


@dataclass
class _Cases:
    """Lowers the ``witnesses`` block of the fixture documents to ordinary fixture cases."""

    operations: list[str]
    # The names of the declared witness registry, or None when the product declares no suite of its own.
    registry: tuple[str, ...] | None = None
    law_refs: list[str] = field(default_factory=list)
    cited: list[dict[str, Any]] = field(default_factory=list)

    def prepare(self, documents: list[Any]) -> tuple[list[Any], list[dict[str, str]]]:
        # A case may cite a law of any set (ADR-0008), so the laws of every document are known
        # before any witness is lowered.
        self.law_refs = []
        for document in documents:
            laws = document.get("law_index") if isinstance(document, Mapping) else None
            for law in laws if isinstance(laws, list) else []:
                ref = law.get("law_ref") if isinstance(law, Mapping) else None
                if isinstance(ref, str):
                    self.law_refs.append(ref)
        prepared: list[Any] = []
        refusals: list[dict[str, str]] = []
        by_registry: list[Mapping[str, Any]] = []
        for document in documents:
            if not isinstance(document, Mapping):
                refusals.append(
                    _refusal(
                        "fixtures",
                        "fixture_document_malformed",
                        "conformance.fixture_case_refs",
                        "a fixture-case document is not a mapping",
                    )
                )
                prepared.append({})
                continue
            rest = {k: v for k, v in document.items() if k != "witnesses"}
            if "witnesses" in document:
                declared = document["witnesses"]
                if self.registry is not None and isinstance(declared, list):
                    by_registry += [w for w in declared if is_registry_witness(w)]
                    declared = [w for w in declared if not is_registry_witness(w)]
                    rest.setdefault("fixture_cases", [])
                lowered = lower_declared_witnesses(
                    declared,
                    law_refs=self.law_refs,
                    operations=self.operations,
                )
                refusals.extend(_staged("fixtures", lowered.refusals))
                # An under-declared witness cannot be a fixture case: the fixture IR has no way to
                # state one without an assertion, and none is invented. Dropping it would let its
                # law pass on the remaining cases, so the document is refused.
                refusals.extend(
                    _refusal(
                        "fixtures",
                        "declared_witness_unresolved",
                        f"witnesses({entry['witness_ref']})",
                        ", ".join(entry["reasons"]),
                    )
                    for entry in lowered.unresolved
                )
                cases = rest.get("fixture_cases", [])
                if isinstance(cases, list):
                    rest["fixture_cases"] = [*cases, *lowered.cases]
                rest.setdefault("unresolved", [])
            prepared.append(rest)
        if self.registry:
            self.cited, problems = cited_witnesses(
                by_registry, self.registry, self.law_refs
            )
            refusals.extend(_staged("fixtures", problems))
        return prepared, refusals


def _states(case: Mapping[str, Any], witness: Mapping[str, Any]) -> bool:
    """Whether *case* has every structured part *witness* declares: its input and its expectations.

    A witness written in prose declares neither, so only its identity can be compared.
    """
    if "input" in witness:
        when = case["when"]
        declared = witness["input"]
        if (
            case["given"]["steps"]
            or when["mode"] != "single"
            or declared != {"operation": when["operation"], "request": when["request"]}
        ):
            return False
    if "expected" not in witness:
        return True
    expected = witness["expected"]
    if not isinstance(expected, list) or not all(
        isinstance(e, Mapping) for e in expected
    ):
        return False

    def rows(entries: list[Any], path: Callable[[Any], Any]) -> list[str]:
        return sorted(
            digest(
                {
                    "path": path(e),
                    "predicate": e.get("predicate"),
                    **({"operand": e["operand"]} if "operand" in e else {}),
                }
            )
            for e in entries
        )

    return rows(expected, lambda e: e.get("path", "")) == rows(
        case["expect"]["assertions"], lambda a: a["target"].get("path", "")
    )


def witness_coverage(
    witnesses: list[Any],
    cases: Sequence[Mapping[str, Any]],
    *,
    law_refs: Sequence[str],
    operations: Sequence[str],
) -> dict[str, Any]:
    """Which WorkflowSpec witnesses a fixture case carries, and why each other one is unresolved.

    A case names a witness when its id is the witness id or its provenance names ``witness:<id>``.
    It carries the witness only when it is executable and states the input and expectations the
    witness declares (:func:`_states`). *cases* satisfy the fixture-IR shape. Nothing here makes a
    witness a case: the closure binds the fixture document the cases were lowered from, and a
    WorkflowSpec witness is not in it.
    """
    lowering = lower_declared_witnesses(
        witnesses, law_refs=law_refs, operations=operations
    )
    reasons = {u["witness_ref"]: u["reasons"] for u in lowering.unresolved}
    ids = {*reasons, *(c["id"] for c in lowering.cases)}
    declared = {
        w["id"]: w
        for w in reversed(witnesses)
        if isinstance(w, Mapping) and isinstance(w.get("id"), str)
    }
    carried: dict[str, list[str]] = {}
    unresolved = []
    for witness in sorted(ids):
        named = [
            c
            for c in cases
            if witness == c["id"]
            or f"witness:{witness}" == c["provenance"].get("derivation_ref")
        ]
        stated = [c for c in named if _states(c, declared[witness])]
        executable = [c["id"] for c in stated if c["disposition"] == "executable"]
        if executable:
            carried[witness] = executable
            continue
        if stated:
            why = ["witness_case_unresolved"]
        elif named:
            why = ["witness_case_differs_from_its_declaration"]
        else:
            why = reasons.get(witness) or ["witness_not_carried_by_a_fixture_document"]
        unresolved.append(
            {"witness_ref": witness, "result": "unresolved", "reasons": why}
        )
    return {
        "source": _WITNESSES_FIELD,
        "declared": len(witnesses),
        "carried": carried,
        "unresolved": unresolved,
        "malformed": [
            {"code": r.code, "field": r.field, "detail": r.detail}
            for r in lowering.refusals
        ],
    }


def _interface_view(
    fixture_ir: Mapping[str, Any], surfaces: Sequence[Mapping[str, Any]]
) -> dict[str, Any]:
    """*fixture_ir* with the public surfaces where the schema has interface actions; validation only.

    ``effect_class`` is a placeholder: a surface declares none. It is ``read_observation`` so that
    an observation, which already leaves its case unresolved, is not reported a second time.
    """
    return {
        **fixture_ir,
        "interface_surface": {
            **fixture_ir["interface_surface"],
            "actions": [
                {
                    "action_ref": s["id"],
                    "request_contract_ref": s["contract_ref"],
                    "result_contract_ref": s["contract_ref"],
                    "effect_class": "read_observation",
                }
                for s in surfaces
            ],
        },
    }


# ─────────────────────────────────────────────────────────────────────────────
# Subject: product source plus the package build
# ─────────────────────────────────────────────────────────────────────────────


def _subject(
    package: PackageBuild,
    repository: Mapping[str, Any],
    repo_root: Path,
    revision: str,
    committed: CommittedSource,
) -> tuple[DependencySubject | None, list[dict[str, str]]]:
    """The subject, refused unless its product files are exactly those of *revision*."""
    emission = package.manifest["emission"]
    planned = {str(a["path"]) for a in generated_artifacts(emission)}
    provenanced = (
        product_authored_records(
            repository,
            repo_root,
            _declared_root_files(
                repository.get("repository_structure") or {}, repo_root
            ),
            _attested_paths(repo_root),
        )
        if product_authored_active()
        else {}
    )
    subject, refusals = compose_subject(
        emission,
        {
            a.relative_path: a.content
            for a in package.plan.artifacts
            if a.relative_path in planned
        },
        repo_root=repo_root,
        source_revision=revision,
        provenanced=provenanced,
        source_subtree=committed.subtree,
    )
    if subject is not None:
        layout = emission["package_layout"]
        refusals = revision_differences(
            committed,
            {
                record["source_path"]: subject.files[record["path"]]
                for record in subject.accounted
                if record["origin"] == PRODUCT_AUTHORED
            },
            directories={
                package_directory(package, layout["package_dir"])
                for package in layout["packages"]
            },
            generated=planned,
            commit=revision,
        )
    return (None if refusals else subject), _staged("subject", refusals)


def _module(path: str) -> str:
    """The module a ``.py`` file is imported as, written with ``/``."""
    parent, _, name = path.rpartition("/")
    stem = name.removesuffix(".py")
    return parent if stem == "__init__" else f"{parent}/{stem}".lstrip("/")


def _shadow_refusals(subject: DependencySubject) -> list[dict[str, str]]:
    """A product file that an import would load in place of a compiled module, or beside one."""
    origins = {str(r["path"]): r["origin"] for r in subject.accounted}
    compiled = {_module(p): p for p, o in origins.items() if o != PRODUCT_AUTHORED}
    return [
        _refusal(
            "subject",
            "product_source_shadows_a_compiled_module",
            path,
            f"it is imported under the name of the compiled {compiled[_module(path)]}",
        )
        for path, origin in sorted(origins.items())
        if origin == PRODUCT_AUTHORED and _module(path) in compiled
    ]


def _bind_consumed(
    package: Mapping[str, Any],
    given: Iterable[Any],
    subject_packages: Sequence[str],
) -> tuple[list[dict[str, Any]], dict[str, bytes], list[dict[str, str]]]:
    """The closure's ``consumed_packages``, the trees they name, and what does not compose.

    The entries are the records of *package*'s own manifest, verbatim and in order, each with the
    directory its tree is copied to. A consumed package is used with exactly what it was compiled
    against, so that must be bound too, under the same record.
    """
    trees = {m["product_ref"]: (m, files) for m, files in map(package_files, given)}
    records = package.get("consumed_packages") or []
    entries: list[dict[str, Any]] = []
    files: dict[str, bytes] = {}
    refusals: list[dict[str, str]] = []
    for index, record in enumerate(records):
        provider = record["product_ref"]
        manifest, tree = trees[provider]
        if digest(manifest) != record["manifest_digest"]:
            raise RevisionMismatch(
                "a consumed package changed while its consumer was compiled",
                diagnostics={"product_ref": provider},
            )
        directory = f"{CONSUMED_DIR}/{index}"
        entries.append({**record, "dir": directory})
        files.update({f"{directory}/{path}": raw for path, raw in tree.items()})
        refusals.extend(
            needs_another_package(provider, need)
            for need in manifest.get("consumed_packages") or []
            if need not in records
        )
        if record["import_package"] in subject_packages:
            refusals.append(
                _refusal(
                    "package",
                    "consumed_package_is_also_product_source",
                    f"--consumed-package {provider}",
                    f"the product ships its own {record['import_package']}",
                )
            )
    return entries, files, refusals


def _callable_refusals(
    bindings: Mapping[str, str], subject: DependencySubject, repo_root: Path
) -> list[dict[str, str]]:
    """Every bound target must be one top-level definition of a product-owned subject module."""
    refusals: list[dict[str, str]] = []
    for surface, target in sorted(bindings.items()):
        module, name = split_target(target)
        stem = module.replace(".", "/")
        where = f"{SURFACES_BLOCK}.{surface}"
        found = [
            path
            for path in (f"{stem}.py", f"{stem}/__init__.py")
            if path in subject.files
        ]
        if len(found) != 1:
            refusals.append(
                _refusal(
                    "subject",
                    "local_call_binding_outside_subject",
                    where,
                    f"{module} is {len(found)} modules of the bound subject",
                )
            )
            continue
        problem = verify_source_coordinate(
            f"{subject.source_paths[found[0]]}::{name}", repo_root
        )
        if problem is not None:
            refusals.append(
                _refusal(
                    "subject",
                    "local_call_callable_not_defined",
                    where,
                    f"{target}: {problem[1].replace('implementation_ref ', '')}",
                )
            )
    return refusals


# ─────────────────────────────────────────────────────────────────────────────
# Birth package: the repository files every born repository carries
# ─────────────────────────────────────────────────────────────────────────────


def _entrypoint(emission: Mapping[str, Any], kind: Any) -> str:
    """Who starts the package, for its documents: a service has its own entrypoint or an open one."""
    if kind != SERVICE_KIND:
        return "none; the consumer owns the process lifecycle"
    module = f"{emission['import_package']}.{ENTRYPOINT_MODULE}"
    if any(
        a["path"].endswith(f"/{ENTRYPOINT_MODULE}.py") for a in emission["artifacts"]
    ):
        return f"{module}:{ASGI_FACTORY}, an ASGI application factory"
    return "unresolved; the RepositorySpec declares no node_runtime construction graph"


def _deploy_files(
    repository: Mapping[str, Any],
    coordinate: str,
    package: str,
    readiness_path: str,
    root: Path,
) -> tuple[list[tuple[str, str, Any]], list[dict[str, Any]]]:
    """The deployment profile and the image build of a service, each only when it is determined.

    The construction graph was judged when the package was built, so only what it takes from the
    environment is read here.
    """
    declared = repository.get("node_runtime")
    runtime = None
    if declared is not None:
        taken = {
            value["env"]: value.get("secret", False)
            for obj in declared["objects"]
            for value in [*obj.get("args", []), *obj.get("kwargs", {}).values()]
            if "env" in value
        }
        runtime = {
            "environment": [{"name": n, "secret": taken[n]} for n in sorted(taken)]
        }
    packaging = repository.get("packaging") or {}
    lock = root / DEPENDENCY_LOCK
    profile, open_profile = deployment_profile(
        repository,
        coordinate=coordinate,
        runtime=runtime,
        readiness_path=readiness_path,
        served_by=HTTP_SERVICE,
    )
    image, open_image = image_build(
        package=package,
        asgi_factory=ASGI_FACTORY,
        runtime=runtime,
        distribution={"status": "declared"},
        resolved={
            "python_runtime_constraint": packaging.get("requires_python"),
            "dependency_intent": packaging.get("runtime_dependencies"),
            "distribution_name": packaging.get("distribution_name"),
        },
        lock=lock.read_bytes() if lock.is_file() else None,
        served_by=HTTP_SERVICE,
    )
    open_image = [
        {**u, "reason": _NO_LOCK} if u["field"] == LOCK_FIELD else u for u in open_image
    ]
    files: list[tuple[str, str, Any]] = []
    if profile is not None:
        files.append((DEPLOYMENT_FILE, "yaml", profile))
    if image is not None:
        files.append((DOCKERFILE, DOCKERFILE_TARGET, image))
    return files, [*open_profile, *open_image]


def _birth_package(
    product: ProductBuild,
    package: PackageBuild,
    repository: Mapping[str, Any],
    paths: Mapping[str, Path],
    candidate: ImplementationV2Candidate | None = None,
) -> tuple[RepoContractsBuild, list[dict[str, Any]]]:
    emission = package.manifest["emission"]
    kind = (product.product_manifest.get("product") or {}).get("kind")
    emitted: list[tuple[str, str, Any]] = [(CI_FILE, "json", ci_consumer(kind))]
    fields = emission["installable_artifact"]["fields"]
    target_binding = package.manifest["target_binding"]
    if candidate is None:
        binding = implementation_authority(
            paths["authority_lock_path"], target_binding=target_binding
        ).binding(target_binding)
    else:
        # The admitted lock holds no candidate binding; the package was built under this authority.
        binding = candidate.authority.binding(target_binding)
    if not (binding or {}).get("rules"):
        raise TargetBindingMissing(
            "the documents state the target binding's rules, and its authority holds none",
            diagnostics={"binding_ref": target_binding},
        )
    make, unknowns = repo_mk(
        repository,
        {"pyproject": emission["installable_artifact"]},
        repo_root=paths["repository_path"].resolve().parent,
        package=emission["import_package"],
        entrypoint=False,
        product_kind=kind,
    )
    if make is not None:
        emitted.append((REPO_MK_FILE, REPO_TARGET, make))
    if kind == SERVICE_KIND:
        files, still_open = _deploy_files(
            repository,
            repository_coordinate(
                repository, product.product_manifest.get("identity") or {}
            ),
            emission["import_package"],
            (binding or {})["maps"]["readiness"]["path"],
            paths["repository_path"].resolve().parent,
        )
        emitted += files
        unknowns = [*unknowns, *still_open]
    build = compile_repo_contracts(
        product,
        topology_path=paths["topology_path"],
        repository_path=paths["repository_path"],
        workflow_path=paths["workflow_path"],
        authority_lock_path=paths["authority_lock_path"],
        emitted=emitted,
        package_facts={
            "package": emission["import_package"],
            "distribution": {
                "name": fields["package_identity"]["value"],
                "version": fields["version_declaration"]["value"],
            },
            "entrypoint": _entrypoint(emission, kind),
            "target_binding": target_binding,
            "binding_rules": (binding or {}).get("rules"),
        },
    )
    return build, sorted([*unknowns, *build.unknowns], key=lambda u: str(u["field"]))


# ─────────────────────────────────────────────────────────────────────────────
# The closure
# ─────────────────────────────────────────────────────────────────────────────


def _closure_schema_binding(
    record: Mapping[str, Any], fixture_schema: str
) -> dict[str, Any]:
    """The bindings of the schemas this closure carries; ``fixture_ir`` names the emitted one.

    The runner requires ``schemas.fixture_ir.ref`` to be the fixture IR's own schema. No harness
    surface is part of the closure, so no harness-surface schema is bound.
    """
    schemas = {
        k: v
        for k, v in record["schemas"].items()
        if k not in ("harness_surface", HARNESS_SURFACE_V2_KEY)
    }
    successor = schemas.pop(FIXTURE_IR_V2_KEY, None)
    if fixture_schema == FIXTURE_IR_SCHEMA_V2 and successor is not None:
        schemas["fixture_ir"] = successor
    return {**record, "schemas": schemas}


def compile_dependency_conformance(
    *,
    topology: Mapping[str, Any],
    workflow: Any,
    paths: Mapping[str, Path],
    product: ProductBuild,
    implementation: ImplementationBuild | None,
    source_revision: str | None,
    schemas: Mapping[str, Mapping[str, Any]],
    schema_binding: Callable[[str, str], Mapping[str, Any]],
    strict: bool = False,
    candidate: ImplementationV2Candidate | None = None,
    consumed_packages: Iterable[Any] = (),
    package: PackageBuild | None = None,
) -> DependencyConformance:
    """Build the dependency closure in memory, or collect every typed refusal met.

    *paths* are the ``topology_path``, ``repository_path``, ``workflow_path`` and
    ``authority_lock_path`` inputs. *implementation* is the realizable Stage 14 build, or None when
    the caller already holds its refusal. *schemas* are the bound candidate schemas.
    *schema_binding* renders the closure's schema-binding record for one fixture-IR schema at one
    authority revision. *consumed_packages* are the directories *product* was compiled against.
    *candidate* is the behavior-contract candidate *implementation* was produced under (docs/adr/0020).
    *package* is the verified package build of *product*, when the caller has it (docs/adr/0043); none is
    compiled then, and *implementation* is None.
    """
    result = DependencyConformance(package=package)
    refusals = result.refusals
    repo_root = paths["repository_path"].resolve().parent
    repository = yaml.safe_load(paths["repository_path"].read_text())
    manifest = product.product_manifest
    # From the lock's verified bytes. The lock's own label may be another one, and the package
    # built here states this one.
    authority_revision = str(manifest["authority"]["authority_revision"] or "")
    conformance = topology.get("conformance") or {}
    profile_refs = list(conformance.get("profile_refs") or [])
    interfaces = manifest.get("interfaces") or {}
    declared = interfaces.get("public_programmatic_surfaces")
    declared = [] if says_nothing(declared) else declared
    surfaces = [
        s
        for s in (declared if isinstance(declared, list) else [])
        if isinstance(s, Mapping)
    ]
    if not isinstance(declared, list) or len(surfaces) != len(declared):
        refusals.append(
            _refusal(
                "conformance",
                "public_surface_malformed",
                "interfaces.public_programmatic_surfaces",
                "the public programmatic surfaces are a list of mappings",
            )
        )
    malformed = [
        (index, key)
        for index, surface in enumerate(surfaces)
        for key in ("id", "contract_ref")
        if not isinstance(surface.get(key), str) or not surface[key]
    ]
    refusals.extend(
        _refusal(
            "conformance",
            "public_surface_malformed",
            f"interfaces.public_programmatic_surfaces[{index}].{key}",
            f"a public programmatic surface declares a {key}",
        )
        for index, key in malformed
    )
    surfaces = [
        s for i, s in enumerate(surfaces) if i not in {index for index, _ in malformed}
    ]
    operations = [str(s["id"]) for s in surfaces]

    revision, committed, revision_refusals = source_coordinate(
        source_revision, repository, repo_root
    )
    refusals.extend(revision_refusals)
    suite: WitnessSuite | None = None
    declared_suite = declared_witness_suite(repository)
    if declared_suite is not None and committed is not None and revision is not None:
        suite, suite_refusals = resolve_witness_suite(
            declared_suite, repository, repo_root, committed, revision
        )
        refusals.extend(_staged("witnesses", suite_refusals))
    if declared_suite is not None and candidate is not None:
        refusals.append(
            _refusal(
                "witnesses",
                "witness_suite_needs_an_admitted_binding",
                WITNESS_FIELD,
                f"{WITNESS_BINDING} is a suite of {CLOSURE_SCHEMA_V3}, and a pending binding gets "
                f"{CLOSURE_SCHEMA_V2}",
            )
        )
    if not surfaces and not malformed:
        refusals.append(
            _refusal(
                "conformance",
                "no_public_programmatic_surface",
                "interfaces.public_programmatic_surfaces",
                "the product declares no public programmatic surface to call in-process",
            )
        )
    if interfaces.get("actions"):
        refusals.append(
            _refusal(
                "conformance",
                "interface_actions_not_expressible",
                "interfaces.actions",
                f"{SUITE_BINDING} carries public programmatic surfaces only; a fixture IR that "
                "names an action is refused as Gate evidence, and one that omits a declared "
                "action misstates the product",
            )
        )
    refusals.extend(product_gate_refusals(manifest, repository, repo_root))

    lock_path = paths["authority_lock_path"]
    lock = yaml.safe_load(lock_path.read_text()) or {}
    laws, law_refusals = profile_laws(
        (lock.get("resolved_product_closure") or {}).get("conformance_profiles") or [],
        lock_path.resolve().parent,
        profile_refs,
    )
    refusals.extend(_staged("conformance", law_refusals))

    bound = profile_bindings(manifest)
    cases = _Cases(
        operations,
        # A suite that did not resolve is refused already; its witnesses are not refused again.
        None if declared_suite is None else (suite.names if suite else ()),
    )
    harness, documents, file_refusals, digests, sets = resolve_conformance_files(
        topology,
        repository,
        repo_root,
        {ref: b["conformance_class"] for ref, b in bound.items()},
        harness_required=False,
        prepare=cases.prepare,
    )
    refusals.extend(file_refusals)
    if isinstance(harness, Mapping):
        refusals.extend(
            _refusal("harness_surface", v["rule"], "harness_surface", v["detail"])
            for v in harness_surface_violations(
                harness,
                schemas[
                    HARNESS_SURFACE_V2_KEY
                    if harness.get("schema") == HARNESS_SURFACE_SCHEMA_V2
                    else "harness_surface"
                ],
                repo_root=repo_root,
                interface_actions=operations,
                harness_root=None,
            )
        )

    subject: DependencySubject | None = None
    if implementation is not None:
        try:
            result.package = compile_package(
                product,
                implementation,
                authority_lock_path=lock_path,
                repository_path=paths["repository_path"],
                candidate=candidate,
            )
        except SemanticCompilerError as exc:
            refusals.append(
                _refusal(
                    "package",
                    exc.typed_ref,
                    "package-build",
                    f"{exc}: {json.dumps(exc.diagnostics, sort_keys=True, default=str)}"
                    if exc.diagnostics
                    else str(exc),
                )
            )
    if result.package is not None and revision is not None and committed is not None:
        subject, subject_refusals = _subject(
            result.package, repository, repo_root, revision, committed
        )
        refusals.extend(subject_refusals)
        if subject is not None:
            refusals.extend(_shadow_refusals(subject))
        if manifest["product"]["kind"] == SERVICE_KIND and candidate is None:
            lock = next(
                (
                    a.content
                    for a in result.package.plan.artifacts
                    if a.relative_path == DEPENDENCY_LOCK
                ),
                None,
            )
            refusals.extend(
                _staged(
                    "lock",
                    lock_refusals(
                        lock,
                        committed=committed,
                        commit=revision,
                        consumed=result.package.manifest.get("consumed_packages") or [],
                    ),
                )
            )

    document = documents[0] if len(documents) == 1 and not file_refusals else None
    bindings: dict[str, str] = {}
    if isinstance(document, Mapping):
        # A witness calls the product itself, so its suite needs no surface bound to a callable.
        if declared_suite is None or SURFACES_BLOCK in document:
            bindings, binding_refusals = surface_bindings(
                document.get(SURFACES_BLOCK), surfaces
            )
            refusals.extend(_staged("fixtures", binding_refusals))
        if suite is not None and not cases.cited:
            refusals.append(
                _refusal(
                    "fixtures",
                    "no_witness_cited",
                    "conformance.fixture_case_refs",
                    f"{WITNESS_FIELD} is declared and no law of the fixture document cites one of "
                    "its witnesses",
                )
            )
        if subject is not None:
            refusals.extend(_callable_refusals(bindings, subject, repo_root))
    witnesses = workflow_witnesses(workflow)
    fixture_ir: dict[str, Any] | None = None
    # With a declared action there is no interface surface to lower: refused above.
    if isinstance(document, Mapping) and not interfaces.get("actions"):
        marked = (
            mark_inexpressible(document, bindings)
            if declared_suite is None
            else mark_table_cases(document)
        )
        if "interface_surface" not in marked:
            # local-call/v2 states neither a problem contract nor a setup port, so a document that
            # declares no interface surface has nothing left out.
            marked["interface_surface"] = lower_interface_surface(
                manifest, harness, {"problem_contract_refs": [], "setup_ports": []}
            )
        lowering = lower_fixture_ir(
            marked,
            manifest=manifest,
            closure_digest=closure_digest(manifest),
            authority_revision=authority_revision,
            harness_surface=harness,
            repository=repository,
            repo_root=repo_root,
            compiler_version=SemanticCompiler.version,
            target_contracts=_target_contracts(product, repository, repo_root),
            profile_laws=laws,
        )
        refusals.extend(_staged("fixtures", lowering.refusals))
        fixture_ir = lowering.fixture_ir
    if witnesses and not conformance.get("fixture_case_refs"):
        refusals.append(
            _refusal(
                "fixtures",
                "declared_witnesses_not_executable",
                _WITNESSES_FIELD,
                _witness_summary(
                    witness_coverage(
                        witnesses, [], law_refs=cases.law_refs, operations=operations
                    )
                ),
            )
        )
    if fixture_ir is None or refusals:
        return result

    view = _interface_view(fixture_ir, surfaces)
    v2 = fixture_ir["schema"] == FIXTURE_IR_SCHEMA_V2
    refusals.extend(
        _refusal("fixtures", v["rule"], "fixture_ir", v["detail"])
        for v in fixture_ir_violations(
            view,
            without_minimum(schemas[FIXTURE_IR_V2_KEY if v2 else "fixture_ir"])
            if suite is not None
            else schemas[FIXTURE_IR_V2_KEY if v2 else "fixture_ir"],
            evidence=FixtureEvidence(
                closure_digest=closure_digest(manifest),
                interface_surface={
                    k: view["interface_surface"][k]
                    for k in (
                        "actions",
                        "problem_contract_refs",
                        "setup_ports",
                        "forbidden_actions",
                    )
                },
                law_closure={
                    e["law_ref"]: {"law_kind": e["law_kind"], "source": e["source"]}
                    for e in fixture_ir["law_index"]
                },
                harness_surface=harness,
            ),
        )
    )
    if refusals:
        return result
    # With a witness suite the rules look for its witnesses where the schema has cases.
    witnessed = witness_view(fixture_ir, cases.cited) if suite else fixture_ir
    conformance_ir = derive_conformance_ir(
        witnessed,
        authority_revision=authority_revision,
        compiler_version=SemanticCompiler.version,
        profile_refs=profile_refs,
    )
    refusals.extend(
        _refusal("conformance", v["rule"], "conformance_ir", v["detail"])
        for v in conformance_ir_violations(
            conformance_ir, schemas["conformance_ir"], fixture_ir=witnessed
        )
    )
    conformance_ir = bind_fixture_ir(conformance_ir, fixture_ir)
    if refusals or result.package is None or subject is None or revision is None:
        return result

    consumed, consumed_files, consumed_refusals = _bind_consumed(
        result.package.manifest, consumed_packages, subject.packages
    )
    refusals.extend(consumed_refusals)
    if suite is not None:
        packages = [*subject.packages, *(c["import_package"] for c in consumed)]
        refusals.extend(_staged("witnesses", shadowed_packages(suite, packages)))
    if refusals:
        return result
    result.birth_package, birth_unknowns = _birth_package(
        product, result.package, repository, paths, candidate
    )
    package_digest = result.package.receipt["output"]["digest"]
    subject_evidence = evidence(
        subject,
        generated_emission(result.package.manifest["emission"]),
        source_revision=revision,
        package_manifest_digest=package_digest,
        source_subtree=committed.subtree if committed is not None else "",
    )
    binding = _closure_schema_binding(
        schema_binding(fixture_ir["schema"], authority_revision), fixture_ir["schema"]
    )
    ir_bytes = _json_bytes(conformance_ir)
    suite_binding, suite_files = (
        (SUITE_BINDING, {CASES_FILE: _json_bytes(case_table(fixture_ir, bindings))})
        if suite is None
        else (
            WITNESS_BINDING,
            {
                **suite.files,
                INDEX_FILE: _json_bytes(witness_index(fixture_ir, suite, cases.cited)),
            },
        )
    )
    result.files = {
        IR_FILE: ir_bytes,
        FIXTURE_IR_FILE: _json_bytes(fixture_ir),
        **{f"{SUITE_DIR}/{path}": raw for path, raw in suite_files.items()},
        SUBJECT_MANIFEST_FILE: subject.manifest,
        SUBJECT_EVIDENCE_FILE: _json_bytes(subject_evidence),
        **{f"{SUBJECT_DIR}/{path}": raw for path, raw in subject.files.items()},
        **consumed_files,
    }
    result.closure = {
        "schema": CLOSURE_SCHEMA_V3,
        "product_ref": conformance_ir["subject"]["product_ref"],
        "ir": IR_FILE,
        "ir_digest": digest_bytes(ir_bytes),
        "fixture_ir": FIXTURE_IR_FILE,
        "fixture_ir_digest": digest(fixture_ir),
        "suite_dir": SUITE_DIR,
        "suite_files": [
            {"path": path, "sha256": digest_bytes(raw)}
            for path, raw in sorted(suite_files.items())
        ],
        "suite_binding": suite_binding,
        "source_revision": revision,
        "profile_refs": profile_refs,
        "authority_revision": authority_revision,
        "authority_status": binding["authority_status"],
        "schema_binding": binding,
        "product_manifest_closure_digest": closure_digest(manifest),
        "compiler": {
            "name": "l9-semantic-compiler",
            "version": SemanticCompiler.version,
        },
        "subject": {
            "kind": manifest["product"]["kind"],
            "archetype_ref": manifest["product"]["archetype_ref"],
            "dir": SUBJECT_DIR,
            "manifest": SUBJECT_MANIFEST_FILE,
            "manifest_digest": subject.manifest_digest,
        },
        "package": {"dir": PACKAGE_DIR, "manifest_digest": package_digest},
        "consumed_packages": consumed,
        "fixture_case_sets": bound_fixture_sets(sets, bound)
        or [
            # One unkeyed document is the case source of every bound profile.
            {
                "profile_ref": ref,
                "fixture_case_ref": conformance["fixture_case_refs"][0]["ref"],
                "fixture_case_digest": digests["fixture_case_refs[0]"],
            }
            for ref in profile_refs
        ],
    }
    if candidate is not None:
        # v3 binds a package whose target binding is admitted. This one is pending, so its closure
        # stays v2, the form that states a rehearsal and names no package (docs/adr/0025).
        result.closure["schema"] = CLOSURE_SCHEMA_V2
        for key in ("package", "consumed_packages"):
            del result.closure[key]
        del result.closure["subject"]["archetype_ref"]
    birth_files = {
        a.relative_path: a.content for a in result.birth_package.plan.artifacts
    }
    result.conformance_requirements = {
        "suite_binding": suite_binding,
        "unknowns": [
            dict(FIXTURE_IR_GAP),
            *([dict(WITNESS_IR_GAP)] if suite is not None else []),
        ],
        **(
            {
                "witness_suite": {
                    **suite.record(),
                    "cited": [w["id"] for w in cases.cited],
                    # Bound with the module and run by nothing: no law cites them.
                    "not_cited": sorted(
                        set(suite.names) - {w["id"] for w in cases.cited}
                    ),
                    "cases_not_run": [c["id"] for c in fixture_ir["fixture_cases"]],
                }
            }
            if suite is not None
            else {}
        ),
        "declared_witnesses": witness_coverage(
            witnesses,
            fixture_ir["fixture_cases"],
            law_refs=cases.law_refs,
            operations=operations,
        ),
        "subject_evidence": {
            "path": f"conformance/{SUBJECT_EVIDENCE_FILE}",
            "digest": digest_bytes(result.files[SUBJECT_EVIDENCE_FILE]),
        },
        "package": {
            "path": f"conformance/{PACKAGE_DIR}",
            "manifest_digest": package_digest,
        },
        "birth_package": {
            "artifacts": [
                {"path": path, "digest": digest_bytes(raw)}
                for path, raw in sorted(birth_files.items())
            ],
            "unknowns": birth_unknowns,
        },
    }
    if strict:
        result.birth_ready = verify_package_birth_ready(
            package_manifest={
                **result.package.manifest,
                "emission": generated_emission(result.package.manifest["emission"]),
            },
            birth_files=birth_files,
            birth_unknowns=birth_unknowns,
            topology=topology,
            product_manifest=manifest,
        )
    return result


def _witness_summary(coverage: Mapping[str, Any]) -> str:
    """One line per distinct reason set, so no declared witness goes unnamed."""
    groups: dict[str, list[str]] = {}
    for entry in coverage["unresolved"]:
        groups.setdefault(", ".join(entry["reasons"]), []).append(entry["witness_ref"])
    named = "; ".join(f"{' '.join(ids)}: {why}" for why, ids in groups.items())
    malformed = "; ".join(f"{m['field']}: {m['code']}" for m in coverage["malformed"])
    return (
        f"{coverage['declared']} declared witnesses and no fixture document carries one as an "
        f"executable case ({'; '.join(p for p in (named, malformed) if p)})"
    )


__all__ = [
    "CLOSURE_SCHEMA_V2",
    "CLOSURE_SCHEMA_V3",
    "DEPENDENCY_KIND",
    "SERVICE_KIND",
    "DependencyConformance",
    "FIXTURE_IR_GAP",
    "compile_dependency_conformance",
    "declared_witness_suite",
    "declares_cases",
    "source_coordinate",
    "witness_coverage",
]

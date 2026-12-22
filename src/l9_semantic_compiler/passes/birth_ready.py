"""Birth-ready acceptance (ADR-0010): the completeness predicate the strict CLI applies.

``node-build`` intentionally keeps a partial-build ABI: a product that declares no
``node_runtime`` still compiles to a useful package plus a typed Unknown, and that is correct for
exploration. A **birth-ready** build is a different claim: the artifact is complete for the
declared, verified build contract, so every canonically applicable runtime, packaging,
registration, contract and conformance obligation must be satisfied or refused by name.

This module owns that predicate and nothing else. It reads only the already-compiled NodeBuild
manifest and the product's own declarations; it never re-derives semantics, never invents a
missing coordinate, and never turns a success into admission, realization or deployment.

Three rules, each derived rather than hardcoded:

1. **No blocking Unknown.** The node birth record carries a typed Unknown for every coordinate the
   inputs did not determine. A subset of those coordinates is *externally* owned -- runtime
   identity, routing address and the l9-deploy deployment profile are environment/release facts
   this compiler must never fabricate -- so they are permitted and reported, not refused
   (:func:`is_externally_owned`). Every other Unknown blocks birth.
2. **The runnable composition root exists.** The server-entrypoint obligation must be discharged
   and the rendered ASGI module must expose the factory the package is served with.
3. **Canonical conformance cannot be waived by a flag.** A product build only succeeds when the
   declared ``conformance.required_classes`` covers the archetype's own conformance classes
   (``conformance_requirements_resolved`` in :func:`..product.compiler.compile_product`). So a
   non-empty declared class set at a successful build *is* the canonical obligation, and
   ``final_conformance_required: false`` against it is an unauthorized opt-out, not a choice.

The obligations strict birth does **not** discharge are recorded, not guessed. Each is an
execution, environment, release or Core-owned fact that only its owner's repository or runtime can
establish; no compiler-side check has a repository fact that would discharge it, so this predicate
reports them with their owner (:data:`BLOCKED_BIRTH_OBLIGATIONS`, surfaced as the verdict's
``blocked`` field) instead of pretending to have closed them. ``birth_ready`` means "every
obligation a compiler-side check can discharge from repository facts alone is satisfied", never
"every obligation of a born node is discharged".
"""

from __future__ import annotations

import ast
from collections.abc import Mapping, Sequence
from typing import Any

from .conformance import REPOSITORY_STRUCTURE_REALIZED

BIRTH_READY_SCHEMA = "l9.semantic-compiler.birth-ready/v1"
SERVER_ENTRYPOINT_OBLIGATION = "server_entrypoint"
ASGI_FACTORY = "build_app"
ASGI_MODULE = "asgi.py"
# Coordinates this compiler must not fabricate: they are environment, release or deploy facts.
EXTERNALLY_OWNED_UNKNOWNS = frozenset({"node_id", "internal_url"})
# The l9-deploy deployment profile is one coordinate the deploy pass reports under a family of
# field names (ADR-0009): the declaration itself (``deployment``), the fields a block leaves
# undetermined (``deployment.owner_team``, ``deployment.secrets_project_slug``) and the non-secret
# variables the node_runtime graph needs valued (``deployment.environment.<NAME>``). All of them
# name that one externally owned coordinate, so the vocabulary is the family, never a list of
# literal field names. The image build is binding-determined (ADR-0009): no Unknown carries it.
DEPLOYMENT_COORDINATE = "l9-deploy deployment-profile/v2"
DEPLOYMENT_FIELD = "deployment"


def is_externally_owned(field: str) -> bool:
    """Whether *field* names a coordinate this compiler must report, never fabricate."""
    return (
        field in EXTERNALLY_OWNED_UNKNOWNS
        or field == DEPLOYMENT_FIELD
        or field.startswith(f"{DEPLOYMENT_FIELD}.")
    )


# Birth artifacts whose absence leaves the package non-runnable or non-installable, as the node
# birth binding (l9.binding/node-birth-package@1) emits them. Documents and Repo.mk are included:
# a node repository without its execution facade or compiled documents is not a born node.
REQUIRED_BIRTH_ARTIFACTS = (
    ".l9/architecture.yaml",
    ".l9/ci.json",
    ".l9/gate-registration.json",
    ".l9/node-runtime.json",
    ".l9/ownership.yaml",
    ".l9/repo-contracts.json",
    "AGENTS.md",
    "ARCHITECTURE.md",
    "README.md",
    "Repo.mk",
    "llm.txt",
)

# The strict-birth obligations this predicate deliberately does not discharge (C01 "What strict
# birth leaves unchecked", in its order). Each is a fact no repository input can establish: the
# suite/pip/image/driver/product-behaviour items need execution, and the node identity, secrets,
# deployment-targets and Core-stamp items are owned by another repository or runtime. They are the
# handoff, not a defect to paper over: the verdict reports each with its owner and still says
# "birth_ready" only about what it can actually discharge. The set is a closed literal precisely so
# that widening it is a visible, reviewable change (as with :data:`EXTERNALLY_OWNED_UNKNOWNS`).
BLOCKED_BIRTH_OBLIGATIONS = (
    {
        "obligation": "node.conformance_suite_run",
        "owner": "l9-conformance",
        "detail": "the conformance suite is compiled, never run; only l9-conformance issues the "
        "final conformance receipt",
    },
    {
        "obligation": "node.installability_executed",
        "owner": "Core",
        "detail": "installability is declared, not executed; pip install of the node distribution "
        "is never run by this compiler",
    },
    {
        "obligation": "node.image_built",
        "owner": "l9-deploy",
        "detail": "the Docker image is never built and the container is never run, so the serving "
        "command is never exercised",
    },
    {
        "obligation": "node.deployment_targets",
        "owner": "l9-deploy",
        "detail": "the deployment targets section is human-owned and never emitted or checked",
    },
    {
        "obligation": "node.external_unknowns_resolved",
        "owner": "Gate",
        "detail": "node_id, internal_url and the deployment family stay open at birth; they are "
        "reported, never fabricated",
    },
    {
        "obligation": "node.secrets_provisioned",
        "owner": "Gate",
        "detail": "secrets and signing material are named, never verified as provisioned",
    },
    {
        "obligation": "node.core_files_stamped",
        "owner": "Core",
        "detail": ".l9/repo-workflow.json, Makefile and requirements-ci.txt are written by Core's "
        "tools.l9_repo stamp at birth, never by this compiler",
    },
    {
        "obligation": "node.driver_factory_runtime",
        "owner": "l9-conformance",
        "detail": "the driver factory is statically checked, never imported or run",
    },
    {
        "obligation": "node.product_behavior_executed",
        "owner": "l9-conformance",
        "detail": "product behavior is bound, never executed by the compiler",
    },
)


def _mapping(value: Any) -> Mapping[str, Any]:
    return value if isinstance(value, Mapping) else {}


def _paths(entries: Any) -> set[str]:
    if not isinstance(entries, Sequence) or isinstance(entries, (str, bytes)):
        return set()
    return {
        str(entry.get("path"))
        for entry in entries
        if isinstance(entry, Mapping) and entry.get("path")
    }


def _blocking_unknowns(birth: Mapping[str, Any]) -> list[dict[str, str]]:
    unknowns = birth.get("unknowns")
    if not isinstance(unknowns, Sequence) or isinstance(unknowns, (str, bytes)):
        return []
    blocking = []
    for entry in unknowns:
        if not isinstance(entry, Mapping):
            continue
        field = str(entry.get("field") or "")
        if is_externally_owned(field):
            continue
        blocking.append(
            {
                "field": field,
                "blocks": str(entry.get("blocks") or ""),
                "reason": str(entry.get("reason") or ""),
            }
        )
    return blocking


def _asgi_factory_problem(files: Mapping[str, bytes], package: str) -> str | None:
    """Why the rendered server entrypoint does not expose the factory, or ``None``."""
    path = f"src/{package}/{ASGI_MODULE}"
    raw = files.get(path)
    if raw is None:
        return f"{path} was not emitted"
    try:
        tree = ast.parse(raw, filename=path)
    except SyntaxError:
        return f"{path} is not valid Python"
    defined = {
        node.name
        for node in tree.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
    }
    if ASGI_FACTORY not in defined:
        return f"{path} defines no top-level {ASGI_FACTORY}()"
    return None


def conformance_waiver(topology: Mapping[str, Any]) -> dict[str, Any] | None:
    """The unauthorized opt-out record when declared classes exist but final proof is disabled."""
    conformance = _mapping(topology.get("conformance"))
    classes = conformance.get("required_classes")
    declared = (
        [c for c in classes if isinstance(c, str) and c]
        if isinstance(classes, Sequence) and not isinstance(classes, (str, bytes))
        else []
    )
    if not declared:
        return None
    if conformance.get("final_conformance_required") is True:
        return None
    return {
        "field": "conformance.final_conformance_required",
        "declared_classes": declared,
        "reason": (
            "the product declares canonically applicable conformance classes but disables the "
            "final conformance proof; a product flag cannot waive a class obligation"
        ),
    }


def _manifest_gaps(product_manifest: Any) -> list[dict[str, str]]:
    """Every gap the ProductManifest still names: a build past it is not a born product."""
    gaps = (
        product_manifest.get("unresolved")
        if isinstance(product_manifest, Mapping)
        else None
    )
    if not isinstance(gaps, list):
        return [
            {
                "obligation": "product.manifest",
                "field": "unresolved",
                "detail": "the ProductManifest carries no well-formed unresolved list",
            }
        ]
    return [
        {
            "obligation": "product.unresolved",
            "field": str(gap),
            "detail": "the ProductManifest is not resolved; a build does not discharge it",
        }
        for gap in gaps
        # W2-3: birth realizes the declared roots; realization is judged after birth.
        if gap != f"resolved_manifest_gate:{REPOSITORY_STRUCTURE_REALIZED}"
    ]


def verify_birth_ready(
    node: Any,
    *,
    topology: Mapping[str, Any],
    product_manifest: Mapping[str, Any],
    files: Mapping[str, bytes] | None = None,
) -> dict[str, Any]:
    """The birth-ready verdict for one compiled NodeBuild.

        *files* are the artifact bytes keyed by package-relative path; when omitted the rendered plan
        is used. *product_manifest* is the ProductManifest the node was lowered from: a node built past a
    later-stage material unknown is still not birth-ready. Nothing here mutates, writes or admits: the
    verdict is evidence about one build.
    """
    manifest = node.manifest
    birth = _mapping(manifest.get("birth"))
    package = str(manifest.get("package") or "")
    generated = _paths(manifest.get("generated"))
    artifacts = _paths(birth.get("artifacts"))
    obligations = birth.get("generated_obligations") or []
    payload = (
        dict(files)
        if files is not None
        else {a.relative_path: a.content for a in node.plan.artifacts}
    )
    missing: list[dict[str, str]] = []
    # A build may proceed past a material unknown that blocks only a later stage; birth readiness
    # may not. Every gap the ProductManifest still names keeps the node from being born.
    missing.extend(_manifest_gaps(product_manifest))
    for entry in _blocking_unknowns(birth):
        missing.append({"obligation": "node.birth.unknown", **entry})
    if SERVER_ENTRYPOINT_OBLIGATION not in obligations:
        missing.append(
            {
                "obligation": "node.server_entrypoint",
                "field": "node_runtime",
                "detail": "the build discharged no server-entrypoint obligation",
            }
        )
    problem = _asgi_factory_problem(payload, package) if package else "no package name"
    if problem is not None:
        missing.append(
            {"obligation": "node.asgi_factory", "field": ASGI_MODULE, "detail": problem}
        )
    for path in REQUIRED_BIRTH_ARTIFACTS:
        if path not in artifacts or path not in payload:
            missing.append(
                {
                    "obligation": "node.birth_artifact",
                    "field": path,
                    "detail": "the birth package does not carry this artifact",
                }
            )
    distribution = _mapping(manifest.get("distribution"))
    if not distribution.get("pyproject") or not distribution.get("name"):
        missing.append(
            {
                "obligation": "node.distribution",
                "field": "packaging.node_distribution",
                "detail": "the node declares no installable distribution",
            }
        )
    waiver = conformance_waiver(topology)
    if waiver is not None:
        missing.append({"obligation": "node.conformance_requirement", **waiver})
    external = sorted(
        {
            str(entry.get("field"))
            for entry in (_mapping(manifest.get("birth")).get("unknowns") or [])
            if isinstance(entry, Mapping)
            and is_externally_owned(str(entry.get("field")))
        }
    )
    return {
        "schema": BIRTH_READY_SCHEMA,
        "ready": not missing,
        "status": "birth_ready" if not missing else "refused",
        "package": package,
        "generated": sorted(generated),
        "birth_artifacts": sorted(artifacts),
        "missing": missing,
        # The handoff: obligations this predicate never discharges, with their external owners.
        # Recording them keeps the verdict honest without turning readiness into a refusal.
        "blocked": [dict(entry) for entry in BLOCKED_BIRTH_OBLIGATIONS],
        "externally_owned_unknowns": external,
        "conformance_classes": [
            c
            for c in _mapping(topology.get("conformance")).get("required_classes") or []
            if isinstance(c, str)
        ],
        "grants_authority": False,
    }


# The repository files a dependency's birth package must carry: the node list without the documents
# that exist only for a served, Gate-registered runtime (ADR-0014).
REQUIRED_PACKAGE_BIRTH_ARTIFACTS = (
    ".l9/architecture.yaml",
    ".l9/ci.json",
    ".l9/ownership.yaml",
    ".l9/repo-contracts.json",
    "AGENTS.md",
    "ARCHITECTURE.md",
    "README.md",
    "Repo.mk",
    "llm.txt",
)

# What a dependency's compiler-side readiness never discharges, with the owner of each.
BLOCKED_PACKAGE_BIRTH_OBLIGATIONS = (
    {
        "obligation": "package.conformance_suite_run",
        "owner": "l9-conformance",
        "detail": "the case table is compiled, never run; only l9-conformance issues the final "
        "conformance receipt",
    },
    {
        "obligation": "package.installability_executed",
        "owner": "l9-conformance",
        "detail": "installability is declared, not executed; the conformance subject is bound "
        "source, which is no evidence that a built artifact installs",
    },
    {
        "obligation": "package.core_files_stamped",
        "owner": "Core",
        "detail": ".l9/repo-workflow.json, Makefile and requirements-ci.txt are written by Core's "
        "tools.l9_repo stamp at birth, never by this compiler",
    },
)


def verify_package_birth_ready(
    *,
    package_manifest: Mapping[str, Any],
    birth_files: Mapping[str, bytes],
    birth_unknowns: Sequence[Mapping[str, Any]],
    topology: Mapping[str, Any],
    product_manifest: Mapping[str, Any],
) -> dict[str, Any]:
    """The birth-ready verdict for a product whose build is an installable package, not a node.

    The kind-neutral rules of ADR-0010 apply unchanged: no gap in the ProductManifest, no blocking
    Unknown, every birth artifact present, no waived conformance class. The node rules (a server
    entrypoint, a runtime contract, a Gate registration, a deployment profile) have no subject here
    and are not evaluated: the consumer owns the process lifecycle.
    """
    emission = _mapping(package_manifest.get("emission"))
    generated = _paths(emission.get("artifacts"))
    missing = _manifest_gaps(product_manifest)
    missing.extend(
        {"obligation": "package.birth.unknown", **entry}
        for entry in _blocking_unknowns({"unknowns": list(birth_unknowns)})
    )
    missing.extend(
        {
            "obligation": "package.birth_artifact",
            "field": path,
            "detail": "the birth package does not carry this artifact",
        }
        for path in REQUIRED_PACKAGE_BIRTH_ARTIFACTS
        if path not in birth_files
    )
    installable = _mapping(emission.get("installable_artifact")).get("path")
    if installable not in generated:
        missing.append(
            {
                "obligation": "package.distribution",
                "field": "packaging",
                "detail": "the package build generated no installable distribution",
            }
        )
    waiver = conformance_waiver(topology)
    if waiver is not None:
        missing.append({"obligation": "package.conformance_requirement", **waiver})
    return {
        "schema": BIRTH_READY_SCHEMA,
        "ready": not missing,
        "status": "birth_ready" if not missing else "refused",
        "package": str(emission.get("import_package") or ""),
        "generated": sorted(generated),
        "birth_artifacts": sorted(birth_files),
        "missing": missing,
        "blocked": [dict(entry) for entry in BLOCKED_PACKAGE_BIRTH_OBLIGATIONS],
        "externally_owned_unknowns": [],
        "conformance_classes": [
            c
            for c in _mapping(topology.get("conformance")).get("required_classes") or []
            if isinstance(c, str)
        ],
        "grants_authority": False,
    }


__all__ = [
    "ASGI_FACTORY",
    "BIRTH_READY_SCHEMA",
    "BLOCKED_BIRTH_OBLIGATIONS",
    "BLOCKED_PACKAGE_BIRTH_OBLIGATIONS",
    "DEPLOYMENT_COORDINATE",
    "DEPLOYMENT_FIELD",
    "EXTERNALLY_OWNED_UNKNOWNS",
    "REQUIRED_BIRTH_ARTIFACTS",
    "REQUIRED_PACKAGE_BIRTH_ARTIFACTS",
    "SERVER_ENTRYPOINT_OBLIGATION",
    "conformance_waiver",
    "is_externally_owned",
    "verify_birth_ready",
    "verify_package_birth_ready",
]

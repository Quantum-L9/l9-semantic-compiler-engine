"""Phase A structural closure: one sealed record over the artifacts ``compile_node`` produces.

C02 (node_distribution), C03 (node_deploy digest pin) and C04 (birth_ready) each check one
artifact in isolation. Nothing yet proves the three were produced from the same resolved inputs:
the distribution plan, the deploy artifacts and the strict-birth verdict could disagree, and each
would still pass its own check. This module owns the closure predicate that refuses that drift.

``compile_realization_closure`` reads only the already-compiled NodeBuild (manifest plus artifact
plan). It seals a Phase A structural record whose fields are read from that build, never invented:

* **package** -- the declared node distribution name, import package and version;
* **entrypoints** -- the server ASGI factory the Dockerfile serves and each bound registration
  callable;
* **dependencies** -- the distribution's declared dependency identities and the closure they form;
* **deploy** -- the rendered base image digest and the install closure the Dockerfile pins.

It refuses, with a precise diagnostic, any disagreement between those artifacts: a deploy install
set that differs from the distribution closure, a server entrypoint the package does not declare, a
pyproject whose name or version drifts from the distribution record, or a base image that moves off
the pinned binding digest.

Build, install and image verification are execution facts this compiler never performs. They are
recorded as separate ``not_measured`` outcomes, and a rendered Dockerfile is never recorded as a
built artifact.
"""

from __future__ import annotations

import ast
import json
import re
import tomllib
from collections.abc import Mapping, Sequence
from typing import Any

from ..engine.canonical import digest, digest_bytes
from ..engine.errors import UnsatisfiedPrecondition
from .birth_ready import ASGI_FACTORY
from .node_deploy import BASE_IMAGE, BASE_IMAGE_DIGEST, DOCKERFILE
from .node_distribution import DECLARED, PYPROJECT_FILE

REALIZATION_CLOSURE_SCHEMA = "l9.semantic-compiler.realization-closure/v1"
NOT_MEASURED = "not_measured"
SERVER_ENTRYPOINT_KIND = "server"
REGISTRATION_ENTRYPOINT_KIND = "registration"

_FROM_LINE = re.compile(r"^FROM\s+(\S+)(?:\s+AS\s+\S+)?\s*$")
_QUOTED = re.compile(r"'([^']*)'")


class RealizationClosureRefused(UnsatisfiedPrecondition):
    """The Phase A artifacts do not agree; ``diagnostics['refusals']`` lists why."""


def _mapping(value: Any) -> Mapping[str, Any]:
    return value if isinstance(value, Mapping) else {}


def _refusal(code: str, field: str, detail: str, **extra: Any) -> dict[str, Any]:
    return {"code": code, "field": field, "detail": detail, **extra}


def _raise(refusals: list[dict[str, Any]], package: str) -> None:
    raise RealizationClosureRefused(
        "the Phase A artifacts do not agree; a structural closure cannot be sealed",
        diagnostics={"package": package, "refusals": refusals},
    )


def _top_level_defs(content: bytes) -> set[str]:
    try:
        tree = ast.parse(content)
    except (SyntaxError, ValueError):
        return set()
    return {
        node.name
        for node in tree.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
    }


def _from_images(text: str) -> list[str]:
    images: list[str] = []
    for line in text.splitlines():
        match = _FROM_LINE.match(line)
        if match is not None:
            images.append(match.group(1))
    return images


def _dockerfile_command(text: str) -> list[str] | None:
    for line in text.splitlines():
        if line.startswith("CMD "):
            try:
                command = json.loads(line[len("CMD ") :])
            except json.JSONDecodeError:
                return None
            if isinstance(command, list) and all(
                isinstance(part, str) for part in command
            ):
                return command
            return None
    return None


def _factory_entrypoint(command: list[str]) -> str | None:
    for index, part in enumerate(command):
        if part == "--factory" and index + 1 < len(command):
            return command[index + 1]
    return None


def _install_set(text: str) -> list[str]:
    """The declared requirements the Dockerfile's locked install demonstrably covers.

    SCE-M2-LOCKED-INSTALL: the image installs the closure its product lock records (hash-checked
    ``name==version`` lines and commit-pinned git requirements), and records the declared
    requirements it covers on the ``# Declared requirements`` comment line. The declared list is
    returned only when every declared name is among the names the install actually pins;
    otherwise the pinned requirements themselves are returned, so the caller's comparison with
    the distribution closure fails and names both.
    """
    declared: list[str] = []
    pinned: list[str] = []
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("# Declared requirements"):
            declared = _QUOTED.findall(stripped)
        elif "--hash=" in stripped or " @ git+" in stripped:
            pinned += [
                q for q in _QUOTED.findall(stripped) if "--hash=" in q or " @ git+" in q
            ]
    pinned_names = {_requirement_name(p) for p in pinned}
    if declared and all(_requirement_name(d) in pinned_names for d in declared):
        return sorted(set(declared))
    return sorted(set(pinned))


def _requirement_name(requirement: str) -> str:
    match = re.match(r"^\s*([A-Za-z0-9][A-Za-z0-9._-]*)", requirement)
    return re.sub(r"[-_.]+", "-", match.group(1)).lower() if match else requirement


def _distribution_closure(distribution: Mapping[str, Any]) -> list[str]:
    base = distribution.get("dependency_identities")
    requirements: set[str] = set()
    if isinstance(base, Sequence) and not isinstance(base, (str, bytes)):
        requirements.update(
            str(identity.get("requirement"))
            for identity in base
            if isinstance(identity, Mapping) and identity.get("requirement")
        )
    optional = distribution.get("optional_dependency_identities")
    if isinstance(optional, Mapping):
        for group in optional.values():
            if isinstance(group, Sequence) and not isinstance(group, (str, bytes)):
                requirements.update(
                    str(identity.get("requirement"))
                    for identity in group
                    if isinstance(identity, Mapping) and identity.get("requirement")
                )
    return sorted(requirements)


def _pyproject_name_version(content: bytes) -> tuple[str | None, str | None]:
    try:
        document = tomllib.loads(content.decode("utf-8"))
    except (tomllib.TOMLDecodeError, UnicodeDecodeError):
        return None, None
    project = document.get("project") if isinstance(document, Mapping) else None
    if not isinstance(project, Mapping):
        return None, None
    return project.get("name"), project.get("version")


def compile_realization_closure(node: Any) -> dict[str, Any]:
    """Seal the Phase A structural closure of one compiled NodeBuild, or refuse precisely.

    Nothing here mutates, writes or admits. The record is evidence about one build, and its digest
    covers the exact canonical JSON of the record; build, install and image verification are
    recorded ``not_measured`` rather than claimed.
    """
    manifest = _mapping(node.manifest)
    artifacts: dict[str, bytes] = {}
    for artifact in node.plan.artifacts:
        artifacts[str(artifact.relative_path)] = artifact.content

    distribution = _mapping(manifest.get("distribution"))
    package = str(manifest.get("package") or "")
    birth = _mapping(manifest.get("birth"))
    deploy = _mapping(birth.get("deploy"))

    declared = distribution.get("status") == DECLARED
    name = distribution.get("name") if declared else None
    version = distribution.get("version") if declared else None
    if not declared:
        _raise(
            [
                _refusal(
                    "distribution_not_declared",
                    "packaging.node_distribution",
                    "package name and version are read only from the declared node "
                    "distribution, never invented",
                )
            ],
            package,
        )
    if not isinstance(name, str) or not name:
        _raise(
            [
                _refusal(
                    "distribution_name_undeclared",
                    "packaging.node_distribution.name",
                    "the node distribution declares no package name to seal",
                )
            ],
            package,
        )
    if not isinstance(version, str) or not version:
        _raise(
            [
                _refusal(
                    "distribution_version_undeclared",
                    "packaging.node_distribution.version_source",
                    "the node distribution declares no version to seal",
                )
            ],
            package,
        )

    bound = manifest.get("bound")
    bound_entries = (
        [entry for entry in bound if isinstance(entry, Mapping)]
        if isinstance(bound, Sequence) and not isinstance(bound, (str, bytes))
        else []
    )
    refusals: list[dict[str, Any]] = []
    distribution_closure = _distribution_closure(distribution)
    entrypoints: list[dict[str, str]] = []

    pyproject = _mapping(distribution.get("pyproject"))
    pyproject_path = str(pyproject.get("path") or PYPROJECT_FILE)
    pyproject_content = artifacts.get(pyproject_path)
    if pyproject_content is None:
        refusals.append(
            _refusal(
                "pyproject_absent",
                pyproject_path,
                "the distribution records a pyproject artifact that is not in the build",
            )
        )
    else:
        parsed_name, parsed_version = _pyproject_name_version(pyproject_content)
        if parsed_name != name:
            refusals.append(
                _refusal(
                    "pyproject_name_mismatch",
                    pyproject_path,
                    "the rendered pyproject name drifts from the declared distribution",
                    expected=name,
                    observed=parsed_name,
                )
            )
        if parsed_version != version:
            refusals.append(
                _refusal(
                    "pyproject_version_mismatch",
                    pyproject_path,
                    "the rendered pyproject version drifts from the declared distribution",
                    expected=version,
                    observed=parsed_version,
                )
            )

    dockerfile_content = artifacts.get(DOCKERFILE)
    expected_factory = f"{package}.asgi:{ASGI_FACTORY}"
    base_image: str | None = None
    deploy_install_set: list[str] = []
    if dockerfile_content is None:
        refusals.append(
            _refusal(
                "deploy_dockerfile_absent",
                DOCKERFILE,
                "the declared node distribution and composition root have no rendered "
                "Dockerfile to close over",
            )
        )
    else:
        text = dockerfile_content.decode("utf-8")
        base_images = _from_images(text)
        if len(base_images) != 2 or len(set(base_images)) != 1:
            refusals.append(
                _refusal(
                    "deploy_base_image_mismatch",
                    DOCKERFILE,
                    "both Dockerfile stages must pin the same base image",
                    observed=base_images,
                )
            )
            base_image = base_images[0] if base_images else None
        else:
            base_image = base_images[0]
        expected_base = f"{BASE_IMAGE}@{BASE_IMAGE_DIGEST}"
        if base_image != expected_base:
            refusals.append(
                _refusal(
                    "deploy_base_image_unpinned",
                    DOCKERFILE,
                    "the rendered base image is not the pinned binding image",
                    expected=expected_base,
                    observed=base_image,
                )
            )
        command = _dockerfile_command(text)
        factory = _factory_entrypoint(command) if command is not None else None
        if factory != expected_factory:
            refusals.append(
                _refusal(
                    "server_entrypoint_mismatch",
                    DOCKERFILE,
                    "the Dockerfile serves an entrypoint the package does not declare",
                    expected=expected_factory,
                    observed=factory,
                )
            )
        asgi_path = f"src/{package}/asgi.py"
        asgi_content = artifacts.get(asgi_path)
        if asgi_content is None:
            refusals.append(
                _refusal(
                    "server_entrypoint_undeclared",
                    asgi_path,
                    "the package declares no server entrypoint module",
                )
            )
        elif ASGI_FACTORY not in _top_level_defs(asgi_content):
            refusals.append(
                _refusal(
                    "server_entrypoint_factory_undeclared",
                    asgi_path,
                    "the server entrypoint module does not define the factory",
                )
            )
        deploy_install_set = _install_set(text)
        if sorted(deploy_install_set) != distribution_closure:
            refusals.append(
                _refusal(
                    "deploy_install_set_mismatch",
                    DOCKERFILE,
                    "the Dockerfile install set differs from the distribution dependency "
                    "closure",
                    distribution_closure=distribution_closure,
                    deploy_install_set=deploy_install_set,
                )
            )

    entrypoints.append({"kind": SERVER_ENTRYPOINT_KIND, "ref": expected_factory})
    for entry in bound_entries:
        registration = entry.get("registration")
        if not isinstance(registration, str) or not registration:
            refusals.append(
                _refusal(
                    "registration_entrypoint_malformed",
                    "bound",
                    "a bound action records no registration entrypoint",
                )
            )
            continue
        module, _, callable_name = registration.rpartition(".")
        if not module or not callable_name:
            refusals.append(
                _refusal(
                    "registration_entrypoint_malformed",
                    "bound",
                    "a registration entrypoint is not a module.callable reference",
                )
            )
            continue
        entrypoints.append({"kind": REGISTRATION_ENTRYPOINT_KIND, "ref": registration})
        # python_node.module_for_source names src/<pkg>/__init__.py as "<pkg>", so a module
        # coordinate resolves to exactly one of the plain module or the package initializer.
        stem = f"src/{module.replace('.', '/')}"
        present = [
            path for path in (f"{stem}.py", f"{stem}/__init__.py") if path in artifacts
        ]
        if not present:
            refusals.append(
                _refusal(
                    "registration_entrypoint_undeclared",
                    f"{stem}.py",
                    "a registration entrypoint names a module the package does not "
                    "declare",
                    candidates=[f"{stem}.py", f"{stem}/__init__.py"],
                )
            )
            continue
        if len(present) > 1:
            refusals.append(
                _refusal(
                    "registration_entrypoint_ambiguous",
                    stem,
                    "a registration module coordinate resolves to both a module file and "
                    "a package initializer",
                    candidates=present,
                )
            )
            continue
        (module_path,) = present
        if callable_name not in _top_level_defs(artifacts[module_path]):
            refusals.append(
                _refusal(
                    "registration_entrypoint_callable_undeclared",
                    module_path,
                    "the registration module does not define the registration callable",
                    callable=callable_name,
                )
            )

    if refusals:
        _raise(refusals, package)

    record: dict[str, Any] = {
        "schema": REALIZATION_CLOSURE_SCHEMA,
        "package": {
            "name": name,
            "import_name": package,
            "version": version,
            "version_source": distribution.get("version_source"),
        },
        "entrypoints": entrypoints,
        "dependencies": {
            "base": distribution.get("dependency_identities") or [],
            "optional": distribution.get("optional_dependency_identities") or {},
            "closure": distribution_closure,
        },
        "deploy": {
            "base_image": base_image,
            "image_built": NOT_MEASURED,
            "dockerfile": {
                "path": DOCKERFILE,
                "digest": digest_bytes(dockerfile_content)
                if dockerfile_content is not None
                else None,
                "rendered": True,
                "built": False,
            },
            "install_closure": deploy_install_set,
            "artifacts": sorted(deploy.get("emitted") or []),
            "binding": deploy.get("binding"),
            "schema_input": deploy.get("schema_input"),
        },
        "outcomes": {
            "build": NOT_MEASURED,
            "install": NOT_MEASURED,
            "image_verification": NOT_MEASURED,
            "conformance": NOT_MEASURED,
        },
        "authority_status": manifest.get("authority_status"),
        "target_binding": manifest.get("target_binding"),
        "implementation_ir_digest": manifest.get("implementation_ir_digest"),
    }
    record["digest"] = digest(record)
    return record


__all__ = [
    "NOT_MEASURED",
    "REALIZATION_CLOSURE_SCHEMA",
    "RealizationClosureRefused",
    "compile_realization_closure",
]

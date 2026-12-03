"""Phase A structural closure: one sealed record over the artifacts ``compile_node`` produces.

Three claims, kept apart:

* a generic complete node yields a stable closure digest across two compiles, and the record's
  build/install/image outcomes are ``not_measured`` -- a rendered Dockerfile is never a built
  artifact;
* the content-to-record candidate specimen, which declares no installable node distribution, is
  refused precisely (its package name and version are never invented);
* a deploy install set that drifts from the distribution closure is refused, as is a server
  entrypoint the package does not declare.
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest
import yaml
from test_birth_ready import STATE_RUNTIME, _compile, _declared

from l9_semantic_compiler.engine.models import ArtifactPlan
from l9_semantic_compiler.passes.node_deploy import DOCKERFILE
from l9_semantic_compiler.passes.realization_closure import (
    NOT_MEASURED,
    REALIZATION_CLOSURE_SCHEMA,
    RealizationClosureRefused,
    compile_realization_closure,
)
from l9_semantic_compiler.product.compiler import NodeBuild

_SPECIMEN = Path("tests/specimens/content-to-record")


def test_a_generic_complete_node_yields_a_stable_closure_digest(tmp_path):
    first = compile_realization_closure(
        _compile(_declared(tmp_path / "a", runtime=STATE_RUNTIME))
    )
    second = compile_realization_closure(
        _compile(_declared(tmp_path / "b", runtime=STATE_RUNTIME))
    )
    assert first["schema"] == REALIZATION_CLOSURE_SCHEMA
    assert first == second
    assert first["digest"] == second["digest"]
    # Execution outcomes are recorded, never claimed: nothing here built, installed or ran.
    assert first["outcomes"]["build"] == NOT_MEASURED
    assert first["outcomes"]["install"] == NOT_MEASURED
    assert first["outcomes"]["image_verification"] == NOT_MEASURED
    assert first["outcomes"]["conformance"] == NOT_MEASURED
    # A rendered Dockerfile is never a built artifact.
    assert first["deploy"]["dockerfile"]["rendered"] is True
    assert first["deploy"]["dockerfile"]["built"] is False
    assert first["deploy"]["image_built"] == NOT_MEASURED
    # The install set the Dockerfile pins is the distribution's own dependency closure.
    assert first["deploy"]["install_closure"] == first["dependencies"]["closure"]
    # The record binds the package identity and the served server entrypoint.
    assert first["package"]["name"] == "l9-state-node"
    assert first["package"]["import_name"] == "l9_state_node"
    assert first["package"]["version"] == "0.1.0"
    assert {
        entry["ref"] for entry in first["entrypoints"] if entry["kind"] == "server"
    } == {"l9_state_node.asgi:build_app"}


def test_the_content_to_record_specimen_is_refused_precisely():
    repository = yaml.safe_load((_SPECIMEN / "repository-spec.yaml").read_text())
    # The candidate declares neither an installable node distribution nor a runtime graph, so
    # no package name, version or deploy digest exists to seal.
    assert "packaging" not in repository
    assert "node_runtime" not in repository
    node = NodeBuild(
        ArtifactPlan("l9.artifact-plan/v1", ()),
        {
            "package": "l9_content_to_record_node",
            "distribution": {"status": "not_declared"},
            "birth": {
                "binding": "l9.binding/node-birth-package@1",
                "authority_status": "candidate_not_admitted",
                "generated_obligations": [],
                "deploy": {
                    "binding": "l9.binding/python-gate-node-image@1",
                    "emitted": [],
                },
                "artifacts": [],
                "unknowns": [
                    {
                        "field": "node_runtime",
                        "reason": "the RepositorySpec declares no node_runtime construction graph",
                        "blocks": "src/l9_content_to_record_node/asgi.py",
                    }
                ],
            },
            "bound": [],
        },
        {},
    )
    with pytest.raises(RealizationClosureRefused) as exc:
        compile_realization_closure(node)
    assert exc.value.diagnostics["package"] == "l9_content_to_record_node"
    (refusal,) = exc.value.diagnostics["refusals"]
    assert refusal["code"] == "distribution_not_declared"
    assert refusal["field"] == "packaging.node_distribution"


def test_a_tampered_deploy_install_set_is_refused(tmp_path):
    node = _compile(_declared(tmp_path, runtime=STATE_RUNTIME))
    artifacts = []
    for artifact in node.plan.artifacts:
        if artifact.relative_path == DOCKERFILE:
            tampered = artifact.content.replace(
                b"'pymongo==4.18.2'", b"'pymongo==9.9.9'"
            )
            artifacts.append(replace(artifact, content=tampered))
        else:
            artifacts.append(artifact)
    tampered = replace(node, plan=replace(node.plan, artifacts=tuple(artifacts)))
    with pytest.raises(RealizationClosureRefused) as exc:
        compile_realization_closure(tampered)
    codes = {refusal["code"] for refusal in exc.value.diagnostics["refusals"]}
    assert "deploy_install_set_mismatch" in codes


def test_an_entrypoint_the_package_does_not_declare_is_refused(tmp_path):
    node = _compile(_declared(tmp_path, runtime=STATE_RUNTIME))
    asgi_path = f"src/{node.manifest['package']}/asgi.py"
    artifacts = []
    for artifact in node.plan.artifacts:
        if artifact.relative_path == asgi_path:
            artifacts.append(replace(artifact, content=b"VALUE = 1\n"))
        else:
            artifacts.append(artifact)
    tampered = replace(node, plan=replace(node.plan, artifacts=tuple(artifacts)))
    with pytest.raises(RealizationClosureRefused) as exc:
        compile_realization_closure(tampered)
    codes = {refusal["code"] for refusal in exc.value.diagnostics["refusals"]}
    assert "server_entrypoint_factory_undeclared" in codes


def _registration_coordinate(node):
    """The first bound registration of a declared node, split into module and callable."""
    bound = [entry for entry in node.manifest["bound"] if entry.get("registration")]
    assert bound, "the declared fixture binds at least one registration entrypoint"
    module, _, callable_name = bound[0]["registration"].rpartition(".")
    return module, callable_name


def _with_artifacts(node, artifacts):
    return replace(node, plan=replace(node.plan, artifacts=tuple(artifacts)))


def _rehomed(node, module, callable_name, new_module):
    """Move the registration module's content to ``new_module`` and repoint the coordinate."""
    old_path = f"src/{module.replace('.', '/')}.py"
    content = next(
        a.content for a in node.plan.artifacts if a.relative_path == old_path
    )
    template = next(a for a in node.plan.artifacts if a.relative_path == old_path)
    new_path = f"src/{new_module.replace('.', '/')}/__init__.py"
    artifacts = [a for a in node.plan.artifacts if a.relative_path != old_path]
    artifacts.append(replace(template, relative_path=new_path, content=content))
    bound = [dict(entry) for entry in node.manifest["bound"]]
    for entry in bound:
        if entry.get("registration") == f"{module}.{callable_name}":
            entry["registration"] = f"{new_module}.{callable_name}"
    manifest = dict(node.manifest, bound=bound)
    return replace(_with_artifacts(node, artifacts), manifest=manifest)


def test_a_package_initializer_registration_coordinate_is_accepted(tmp_path):
    node = _compile(_declared(tmp_path, runtime=STATE_RUNTIME))
    module, callable_name = _registration_coordinate(node)
    rehomed = _rehomed(node, module, callable_name, module)
    record = compile_realization_closure(rehomed)
    refs = {entry["ref"] for entry in record["entrypoints"]}
    assert f"{module}.{callable_name}" in refs


def test_a_missing_registration_callable_is_refused(tmp_path):
    node = _compile(_declared(tmp_path, runtime=STATE_RUNTIME))
    module, callable_name = _registration_coordinate(node)
    path = f"src/{module.replace('.', '/')}.py"
    artifacts = [
        replace(a, content=b"def renamed(app):\n    return app\n")
        if a.relative_path == path
        else a
        for a in node.plan.artifacts
    ]
    with pytest.raises(RealizationClosureRefused) as exc:
        compile_realization_closure(_with_artifacts(node, artifacts))
    refusals = [
        r
        for r in exc.value.diagnostics["refusals"]
        if r["code"] == "registration_entrypoint_callable_undeclared"
    ]
    assert refusals and refusals[0]["field"] == path
    assert refusals[0]["callable"] == callable_name


def test_a_module_and_package_initializer_together_are_refused(tmp_path):
    node = _compile(_declared(tmp_path, runtime=STATE_RUNTIME))
    module, _ = _registration_coordinate(node)
    path = f"src/{module.replace('.', '/')}.py"
    template = next(a for a in node.plan.artifacts if a.relative_path == path)
    extra = replace(
        template, relative_path=f"src/{module.replace('.', '/')}/__init__.py"
    )
    with pytest.raises(RealizationClosureRefused) as exc:
        compile_realization_closure(
            _with_artifacts(node, [*node.plan.artifacts, extra])
        )
    codes = {r["code"] for r in exc.value.diagnostics["refusals"]}
    assert "registration_entrypoint_ambiguous" in codes


def test_a_missing_registration_module_is_refused(tmp_path):
    node = _compile(_declared(tmp_path, runtime=STATE_RUNTIME))
    module, _ = _registration_coordinate(node)
    path = f"src/{module.replace('.', '/')}.py"
    artifacts = [a for a in node.plan.artifacts if a.relative_path != path]
    with pytest.raises(RealizationClosureRefused) as exc:
        compile_realization_closure(_with_artifacts(node, artifacts))
    codes = {r["code"] for r in exc.value.diagnostics["refusals"]}
    assert "registration_entrypoint_undeclared" in codes

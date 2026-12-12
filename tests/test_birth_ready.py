"""Birth-ready acceptance (ADR-0010): the strict predicate and the one-command CLI.

Two claims are proven here, and kept apart:

* the **predicate** is a pure function of one compiled node's manifest, so every refusal it can
  make is exercised on a real build with exactly one obligation removed;
* the **command** is the existing ``node-build`` extended, so the exploratory ABI is proven
  unchanged next to the strict one, and the artifact the closure binds is proven to be the
  artifact the command wrote.

The specimen is the real ``l9-state`` source with the declarations State owns (ADR-0010 and the
deploy block of ADR-0009), never a compiler-side special case. ``l9.ledger`` is the independent
second Node: a different package, action surface and environment, compiled by the same command
with no State branch.
"""

from __future__ import annotations

import copy
from dataclasses import replace
from pathlib import Path

import pytest
import yaml
from test_birth_closure import _state as _specimen_state

from l9_semantic_compiler.cli import main
from l9_semantic_compiler.engine.errors import AmbiguousSemantics, UnresolvedReference
from l9_semantic_compiler.passes.binding_selection import resolve_target_binding
from l9_semantic_compiler.passes.birth_ready import (
    BLOCKED_BIRTH_OBLIGATIONS,
    REQUIRED_BIRTH_ARTIFACTS,
    conformance_waiver,
    is_externally_owned,
    verify_birth_ready,
)
from l9_semantic_compiler.passes.node_deploy import deployment_profile
from l9_semantic_compiler.passes.packaging import INCLUDE_VERIFIED_BOUND_SOURCE
from l9_semantic_compiler.product.birth_closure import (
    BirthClosureRefused,
    compile_birth_closure,
)
from l9_semantic_compiler.product.compiler import (
    compile_implementation,
    compile_node,
    compile_product,
    implementation_authority,
)

STATE_RUNTIME = {
    "schema": "l9.node-runtime/v1",
    "inbound": {"urn:l9:state:port:GateActions:1.0": "service"},
    "objects": [
        {
            "id": "mongo_client",
            "call": "pymongo:AsyncMongoClient",
            "args": [{"env": "L9_STATE_MONGO_URI", "secret": True}],
        },
        {
            "id": "store",
            "adapter_ref": "urn:l9:state:adapter:MongoStateStore:1.0",
            "call": "src/l9_state/adapters/mongodb.py::MongoStateStore",
            "args": [{"ref": "mongo_client"}, {"env": "L9_STATE_MONGO_DATABASE"}],
        },
        {
            "id": "catalog",
            "adapter_ref": "urn:l9:state:adapter:ConfiguredContractCatalog:1.0",
            "call": "src/l9_state/catalog.py::ConfiguredContractCatalog",
        },
        {
            "id": "cursor_codec",
            "call": "src/l9_state/cursor.py::CursorCodec",
            "args": [
                {"env": "L9_STATE_CURSOR_SECRET", "secret": True, "encoding": "utf-8"}
            ],
        },
        {
            "id": "service",
            "call": "src/l9_state/service.py::StateService",
            "args": [{"ref": "store"}, {"ref": "catalog"}],
            "kwargs": {"cursor_codec": {"ref": "cursor_codec"}},
        },
    ],
}

DRIVER = "l9_state_conformance_harness.driver:create_driver"

LEDGER_RUNTIME = {
    "schema": "l9.node-runtime/v1",
    "inbound": {"urn:l9:ledger:port:GateActions:1.0": "service"},
    "objects": [
        {
            "id": "service",
            "call": "src/ledger/service.py::LedgerService",
        },
    ],
}


def _declared(tmp_path, *, runtime=None, driver=True, final=True, deployment_env=None):
    """The State specimen with the declarations State itself owns (ADR-0010, ADR-0009)."""
    args = _specimen_state(tmp_path, driver=DRIVER if driver else None, final=final)
    path = Path(args["repository_path"])
    repository = yaml.safe_load(path.read_text())
    if runtime is not None:
        repository["node_runtime"] = copy.deepcopy(runtime)
    if deployment_env is not None:
        repository["deployment"]["environment"] = dict(deployment_env)
    path.write_text(yaml.safe_dump(repository, sort_keys=False))
    return args


def _catalog(args):
    """The declared contract catalog, which the A10 specimen carries under contracts/."""
    return args.get("contract_catalog_path") or (
        Path(args["repository_path"]).parent / "contracts" / "compiler-core.yaml"
    )


def _compile(args):
    return _compile_both(args)[1]


def _manifest(args):
    return _compile_both(args)[0].product_manifest


def _compile_both(args):
    product = compile_product(
        topology_path=args["topology_path"],
        repository_path=args["repository_path"],
        workflow_path=args["workflow_path"],
        authority_lock_path=args["authority_lock_path"],
        contract_catalog_path=_catalog(args),
    )
    built = compile_implementation(
        product,
        authority_lock_path=args["authority_lock_path"],
        repository_path=args["repository_path"],
        target_binding="l9.binding/python-gate-node@1",
    )
    return product, compile_node(
        product,
        built,
        authority_lock_path=args["authority_lock_path"],
        repository_path=args["repository_path"],
        packaging_mode=INCLUDE_VERIFIED_BOUND_SOURCE,
        topology_path=args["topology_path"],
        workflow_path=args["workflow_path"],
    )


def _topology(args):
    return yaml.safe_load(Path(args["topology_path"]).read_text())


def _cli(args, out, *, extra=()):
    return main(
        [
            "node-build",
            "--topology",
            str(args["topology_path"]),
            "--repository-spec",
            str(args["repository_path"]),
            "--workflow-spec",
            str(args["workflow_path"]),
            "--authority-lock",
            str(args["authority_lock_path"]),
            "--contract-catalog",
            str(_catalog(args)),
            "--output-dir",
            str(out),
            *extra,
        ]
    )


def _strict_cli(source_root, out, *, revision="a" * 40, extra=()):
    return main(
        [
            "node-build",
            "--source-root",
            str(source_root),
            "--output-dir",
            str(out),
            "--birth-ready",
            "--source-revision",
            revision,
            *extra,
        ]
    )


# ─────────────────────────────────────────────────────────────────────────────
# The predicate
# ─────────────────────────────────────────────────────────────────────────────


def test_a_complete_node_is_birth_ready_and_reports_only_external_unknowns(tmp_path):
    args = _declared(tmp_path, runtime=STATE_RUNTIME)
    node = _compile(args)
    verdict = verify_birth_ready(
        node, topology=_topology(args), product_manifest=_manifest(args)
    )
    assert verdict["ready"] is True
    assert verdict["missing"] == []
    assert verdict["package"] == "l9_state_node"
    assert "src/l9_state_node/asgi.py" in verdict["generated"]
    assert set(REQUIRED_BIRTH_ARTIFACTS) <= set(verdict["birth_artifacts"])
    # The declared deployment block determines both deploy artifacts (ADR-0009).
    assert {".l9/deployment.yaml", "Dockerfile"} <= set(verdict["birth_artifacts"])
    assert all(is_externally_owned(f) for f in verdict["externally_owned_unknowns"])
    assert verdict["conformance_classes"] == [
        "core",
        "capability",
        "runtime",
        "adapter",
    ]
    # A verdict is evidence about one build; it is never admission.
    assert verdict["grants_authority"] is False


def test_a_complete_node_reports_each_blocked_obligation_with_its_owner(tmp_path):
    """The verdict is the honest handoff: it names what it does not discharge, never hides it."""
    args = _declared(tmp_path, runtime=STATE_RUNTIME)
    node = _compile(args)
    verdict = verify_birth_ready(
        node, topology=_topology(args), product_manifest=_manifest(args)
    )
    assert verdict["ready"] is True
    blocked = {entry["obligation"]: entry for entry in verdict["blocked"]}
    assert set(blocked) == {entry["obligation"] for entry in BLOCKED_BIRTH_OBLIGATIONS}
    assert all(
        isinstance(entry["owner"], str) and entry["owner"] for entry in blocked.values()
    )
    # Recording the boundary never turns readiness into a refusal.
    assert verdict["missing"] == []


def test_blocked_birth_obligations_name_each_c01_section_3_item():
    """C01 section 3 lists nine unchecked obligations; each is recorded with its external owner."""
    owners = {
        entry["obligation"]: entry["owner"] for entry in BLOCKED_BIRTH_OBLIGATIONS
    }
    assert owners == {
        "node.conformance_suite_run": "l9-conformance",
        "node.installability_executed": "Core",
        "node.image_built": "l9-deploy",
        "node.deployment_targets": "l9-deploy",
        "node.external_unknowns_resolved": "Gate",
        "node.secrets_provisioned": "Gate",
        "node.core_files_stamped": "Core",
        "node.driver_factory_runtime": "l9-conformance",
        "node.product_behavior_executed": "l9-conformance",
    }
    assert {entry["owner"] for entry in BLOCKED_BIRTH_OBLIGATIONS} == {
        "l9-conformance",
        "l9-deploy",
        "Core",
        "Gate",
    }


def test_an_undeclared_node_runtime_is_refused_with_its_own_coordinate(tmp_path):
    args = _declared(tmp_path, runtime=None)
    node = _compile(args)
    verdict = verify_birth_ready(
        node, topology=_topology(args), product_manifest=_manifest(args)
    )
    assert verdict["ready"] is False
    fields = {entry.get("field") for entry in verdict["missing"]}
    assert "node_runtime" in fields
    assert any(
        "src/l9_state_node/asgi.py" in entry.get("blocks", "")
        for entry in verdict["missing"]
    )
    assert {entry["obligation"] for entry in verdict["missing"]} >= {
        "node.birth.unknown",
        "node.server_entrypoint",
        "node.asgi_factory",
        "node.birth_artifact",
    }


def test_a_missing_birth_artifact_is_named_exactly(tmp_path):
    args = _declared(tmp_path, runtime=STATE_RUNTIME)
    node = _compile(args)
    kept = [a for a in node.plan.artifacts if a.relative_path != "Repo.mk"]
    trimmed = replace(node, plan=replace(node.plan, artifacts=tuple(kept)))
    verdict = verify_birth_ready(
        trimmed, topology=_topology(args), product_manifest=_manifest(args)
    )
    assert verdict["ready"] is False
    assert {
        "obligation": "node.birth_artifact",
        "field": "Repo.mk",
        "detail": ("the birth package does not carry this artifact"),
    } in verdict["missing"]


def test_a_server_entrypoint_without_the_factory_is_refused(tmp_path):
    args = _declared(tmp_path, runtime=STATE_RUNTIME)
    node = _compile(args)
    payload = {a.relative_path: a.content for a in node.plan.artifacts}
    payload["src/l9_state_node/asgi.py"] = b"VALUE = 1\n"
    verdict = verify_birth_ready(
        node, topology=_topology(args), product_manifest=_manifest(args), files=payload
    )
    assert verdict["ready"] is False
    assert any(
        entry["obligation"] == "node.asgi_factory" for entry in verdict["missing"]
    )


def test_a_product_flag_cannot_waive_a_declared_conformance_class():
    topology = {
        "conformance": {
            "required_classes": ["core", "capability", "runtime", "adapter"],
            "final_conformance_required": False,
        }
    }
    waiver = conformance_waiver(topology)
    assert waiver is not None
    assert waiver["field"] == "conformance.final_conformance_required"
    assert waiver["declared_classes"] == [
        "core",
        "capability",
        "runtime",
        "adapter",
    ]


def test_a_product_without_declared_classes_has_no_waiver():
    assert conformance_waiver({"conformance": {"required_classes": []}}) is None
    assert (
        conformance_waiver({"conformance": {"final_conformance_required": False}})
        is None
    )


def test_every_deploy_coordinate_the_emitter_reports_is_externally_owned():
    """The vocabulary follows the emitter. A list frozen before ADR-0009 turned main red."""
    runtime = {
        "objects": [],
        "inbound": ["service"],
        "environment": [
            {
                "name": "L9_STATE_MONGO_DATABASE",
                "secret": False,
                "consumed_by": ["store"],
            }
        ],
    }
    coordinate = "Quantum-L9/l9-state"
    declared, declared_unknowns = deployment_profile(
        {
            "deployment": {
                "schema": "l9.node-deployment/v1",
                "environment": {},
            }
        },
        coordinate=coordinate,
        runtime=runtime,
        readiness_path="/v1/ready",
    )
    undeclared, undeclared_unknowns = deployment_profile(
        {}, coordinate=coordinate, runtime=runtime, readiness_path="/v1/ready"
    )
    assert (declared, undeclared) == (None, None)
    fields = {u["field"] for u in declared_unknowns + undeclared_unknowns}
    assert fields == {
        "deployment",
        "deployment.owner_team",
        "deployment.secrets_project_slug",
        "deployment.environment.L9_STATE_MONGO_DATABASE",
    }
    assert all(is_externally_owned(field) for field in fields)


# ─────────────────────────────────────────────────────────────────────────────
# Target-binding selection from the pinned catalog
# ─────────────────────────────────────────────────────────────────────────────


def test_the_pinned_catalog_resolves_the_one_applicable_binding(tmp_path):
    args = _declared(tmp_path, runtime=STATE_RUNTIME)
    authority = implementation_authority(args["authority_lock_path"])
    assert resolve_target_binding(authority, "node") == "l9.binding/python-gate-node@1"


def test_the_pinned_catalog_resolves_the_dependency_binding(tmp_path):
    # Admitted v3.55.0 (@88f6f96c, ADR-046) carries l9.binding/python-dependency-package@1, so a
    # dependency now has exactly one applicable binding (SCE-REPIN, CTO ANSWER B12 Q1).
    args = _declared(tmp_path, runtime=STATE_RUNTIME)
    authority = implementation_authority(args["authority_lock_path"])
    assert (
        resolve_target_binding(authority, "dependency")
        == "l9.binding/python-dependency-package@1"
    )


def test_no_applicable_binding_is_a_typed_refusal(tmp_path):
    # A kind the pinned catalog binds no target for is refused, never defaulted. Before SCE-REPIN
    # that kind was `dependency`; at admitted v3.55.0 both admitted kinds have a binding, so the
    # witness is `sdk`, the catalog's own unresolved kind (product_kinds.yaml
    # catalog_status.unresolved_kinds), which no binding declares (SCE-STALE-TEST-01).
    args = _declared(tmp_path, runtime=STATE_RUNTIME)
    authority = implementation_authority(args["authority_lock_path"])
    with pytest.raises(UnresolvedReference) as exc:
        resolve_target_binding(authority, "sdk")
    assert exc.value.diagnostics["product_kind"] == "sdk"
    assert exc.value.diagnostics["catalog_revision"] == authority.revision


def test_two_applicable_bindings_require_an_explicit_coordinate(tmp_path):
    args = _declared(tmp_path, runtime=STATE_RUNTIME)
    authority = implementation_authority(args["authority_lock_path"])
    duplicated = copy.deepcopy(dict(authority.binding_catalog))
    twin = next(
        entry
        for entry in duplicated["bindings"]
        if entry.get("id") == "l9.binding/python-gate-node@1"
    )
    duplicated["bindings"].append({**twin, "id": "l9.binding/python-gate-node@2"})
    with pytest.raises(AmbiguousSemantics) as exc:
        resolve_target_binding(replace(authority, binding_catalog=duplicated), "node")
    assert exc.value.diagnostics["candidates"] == [
        "l9.binding/python-gate-node@1",
        "l9.binding/python-gate-node@2",
    ]


# ─────────────────────────────────────────────────────────────────────────────
# The command
# ─────────────────────────────────────────────────────────────────────────────


def test_one_command_builds_state_birth_ready_without_naming_a_binding(
    tmp_path, capsys
):
    args = _declared(tmp_path, runtime=STATE_RUNTIME)
    out = tmp_path / "build"
    source_root = Path(args["repository_path"]).parent
    assert _strict_cli(source_root, out) == 0
    report = yaml.safe_load(capsys.readouterr().out)
    assert report["status"] == "birth_ready"
    assert report["target_binding"] == "l9.binding/python-gate-node@1"
    assert report["birth_ready"]["ready"] is True
    # The same artifact is written once and bound once.
    assert (out / "node" / "evidence" / "artifact-manifest.yaml").is_file()
    closure = yaml.safe_load((out / "conformance" / "closure.json").read_text())
    assert closure["source_revision"] == "a" * 40
    assert closure["artifact_manifest_digest"]
    written = yaml.safe_load(
        (out / "node" / "evidence" / "compilation-receipt.yaml").read_text()
    )
    assert written["output"]["digest"] == closure["artifact_manifest_digest"]
    assert (
        report["conformance"]["artifact_manifest_digest"]
        == (closure["artifact_manifest_digest"])
    )
    manifest = yaml.safe_load(
        (out / "node" / "evidence" / "artifact-manifest.yaml").read_text()
    )
    assert (
        report["conformance"]["node_manifest_digest"] == (manifest["manifest_digest"])
    )
    assert (out / "conformance" / "suite" / "test_l9_conformance.py").is_file()
    requirements = yaml.safe_load((out / "birth-requirements.json").read_text())
    assert requirements["birth_ready"]["status"] == "birth_ready"


def test_one_command_refuses_an_incomplete_node_and_leaves_no_closure(tmp_path, capsys):
    args = _declared(tmp_path, runtime=None)
    out = tmp_path / "build"
    source_root = Path(args["repository_path"]).parent
    assert _strict_cli(source_root, out) == 2
    report = yaml.safe_load(capsys.readouterr().out)
    assert report["status"] == "refused"
    assert report["birth_ready"]["ready"] is False
    # No stale success evidence survives a refusal.
    assert not (out / "conformance").exists()
    assert not (out / "birth-requirements.json").exists()


def test_the_exploratory_command_still_reports_a_partial_build(tmp_path, capsys):
    args = _declared(tmp_path, runtime=None)
    out = tmp_path / "build"
    assert _cli(args, out) == 0
    report = yaml.safe_load(capsys.readouterr().out)
    assert report["status"] == "built_unrealized"
    # ADR-0009 removed the two undetermined-artifact Unknowns, and the deployment block is now
    # declared, so the only coordinate left undetermined is the composition root itself.
    assert [u["field"] for u in report["birth"]["unknowns"]] == ["node_runtime"]
    assert report["birth"]["artifacts"]
    assert not (out / "conformance").exists()


def test_the_strict_path_carries_no_product_identifier():
    """Generic reuse is a property of the code, so it is checked against the code itself."""
    modules = [
        Path("src/l9_semantic_compiler/passes/birth_ready.py"),
        Path("src/l9_semantic_compiler/passes/binding_selection.py"),
    ]
    for module in modules:
        text = module.read_text().lower()
        for token in ("l9_state", "l9-state", "l9.state", "state_service"):
            assert token not in text, (module, token)


def test_the_same_command_accepts_a_completely_different_runtime_graph(
    tmp_path, capsys
):
    """The construction graph is data: renaming every object and variable changes no branch."""
    renamed = {
        "schema": "l9.node-runtime/v1",
        "inbound": {"urn:l9:state:port:GateActions:1.0": "app_root"},
        "objects": [
            {
                "id": "client",
                "call": "pymongo:AsyncMongoClient",
                "args": [{"env": "ALT_URI", "secret": True}],
            },
            {
                "id": "store",
                "adapter_ref": "urn:l9:state:adapter:MongoStateStore:1.0",
                "call": "src/l9_state/adapters/mongodb.py::MongoStateStore",
                "args": [{"ref": "client"}, {"env": "ALT_DB"}],
            },
            {
                "id": "catalog",
                "adapter_ref": "urn:l9:state:adapter:ConfiguredContractCatalog:1.0",
                "call": "src/l9_state/catalog.py::ConfiguredContractCatalog",
            },
            {
                "id": "codec",
                "call": "src/l9_state/cursor.py::CursorCodec",
                "args": [{"env": "ALT_CURSOR", "secret": True, "encoding": "utf-8"}],
            },
            {
                "id": "app_root",
                "call": "src/l9_state/service.py::StateService",
                "args": [{"ref": "store"}, {"ref": "catalog"}],
                "kwargs": {"cursor_codec": {"ref": "codec"}},
            },
        ],
    }
    # The declaration follows the graph: the database variable is renamed with it, which is the
    # point of the test -- no branch anywhere knows the State variable's name.
    args = _declared(tmp_path, runtime=renamed, deployment_env={"ALT_DB": "l9_state"})
    out = tmp_path / "build"
    assert _strict_cli(Path(args["repository_path"]).parent, out) == 0
    report = yaml.safe_load(capsys.readouterr().out)
    assert report["status"] == "birth_ready"
    runtime = yaml.safe_load((out / "node" / ".l9" / "node-runtime.json").read_text())
    assert {e["name"] for e in runtime["environment"]["required"]} == {
        "ALT_CURSOR",
        "ALT_DB",
        "ALT_URI",
    }


def test_repeating_the_command_reproduces_the_same_artifact(tmp_path, capsys):
    args = _declared(tmp_path, runtime=STATE_RUNTIME)
    source_root = Path(args["repository_path"]).parent
    first, second = tmp_path / "a", tmp_path / "b"
    assert _strict_cli(source_root, first) == 0
    capsys.readouterr()
    assert _strict_cli(source_root, second) == 0
    capsys.readouterr()
    a = yaml.safe_load(
        (first / "node" / "evidence" / "artifact-manifest.yaml").read_text()
    )
    b = yaml.safe_load(
        (second / "node" / "evidence" / "artifact-manifest.yaml").read_text()
    )
    assert a["manifest_digest"] == b["manifest_digest"]
    assert a["generated"] == b["generated"]


def test_a_product_flag_cannot_opt_out_of_the_closure(tmp_path, capsys):
    args = _declared(tmp_path, runtime=STATE_RUNTIME, final=False)
    out = tmp_path / "build"
    assert _strict_cli(Path(args["repository_path"]).parent, out) == 2
    report = yaml.safe_load(capsys.readouterr().out)
    assert report["status"] == "refused"
    assert report["typed_failure"].endswith("BIRTH_NOT_READY")
    obligations = [m["obligation"] for m in report["birth_ready"]["missing"]]
    assert "node.conformance_requirement" in obligations
    assert not (out / "conformance").exists()


def test_the_closure_itself_refuses_a_birth_ready_claim_it_cannot_bind(tmp_path):
    args = _declared(tmp_path, runtime=STATE_RUNTIME, final=False)
    with pytest.raises(BirthClosureRefused) as exc:
        compile_birth_closure(
            topology_path=Path(args["topology_path"]),
            repository_path=Path(args["repository_path"]),
            workflow_path=Path(args["workflow_path"]),
            authority_lock_path=Path(args["authority_lock_path"]),
            target_binding="l9.binding/python-gate-node@1",
            source_revision="b" * 40,
            contract_catalog_path=_catalog(args),
            strict=True,
        )
    assert exc.value.diagnostics["field"] == ("conformance.final_conformance_required")


def test_birth_closure_without_strict_keeps_reporting_the_absent_requirement(
    tmp_path, capsys
):
    args = _declared(tmp_path, runtime=STATE_RUNTIME, final=False)
    out = tmp_path / "build"
    assert (
        main(
            [
                "birth-closure",
                "--topology",
                str(args["topology_path"]),
                "--repository-spec",
                str(args["repository_path"]),
                "--workflow-spec",
                str(args["workflow_path"]),
                "--authority-lock",
                str(args["authority_lock_path"]),
                "--contract-catalog",
                str(_catalog(args)),
                "--target-binding",
                "l9.binding/python-gate-node@1",
                "--output-dir",
                str(out),
            ]
        )
        == 0
    )
    report = yaml.safe_load(capsys.readouterr().out)
    assert report["status"] == "conformance_not_required"


def test_source_root_rebases_every_declaration_input(tmp_path, capsys):
    """The command works from outside the source tree, which is the point of --source-root."""
    args = _declared(tmp_path, runtime=STATE_RUNTIME)
    source_root = Path(args["repository_path"]).parent
    out = tmp_path / "build"
    assert _strict_cli(source_root, out) == 0
    capsys.readouterr()
    assert (out / "node" / "evidence" / "artifact-manifest.yaml").is_file()

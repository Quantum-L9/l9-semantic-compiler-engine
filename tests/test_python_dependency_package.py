"""Stage 15 for a consumer-composed Python dependency package (``passes/python_dependency.py``).

The product is a generic synthetic ``dependency`` (``tests/fixtures/synthetic_dependency_package``):
a hand-built ``l9.implementation-ir/v2`` that the admitted schema bytes accept, lowered through
the admitted ``l9.binding/python-dependency-package@1`` entry read from the pinned catalog
(``authority/admitted/.github/binding_catalog.yaml``). The binding's own declared selection is
evaluated by ``declared_selection.evaluate_selection``; nothing here resolves the ecosystem by hand.

The schema is ``l9.schema/implementation-ir@2`` as admitted at v3.58.0 (blob ``61588fa8``). Since
the pin moved to v3.62.0 (ADR-0012) the compiler pins those same bytes as
``authority/admitted/.github/implementation_ir_v2.schema.yaml``, so the IR is checked against both
the carried evidence copy and the pinned file, and the two are shown to be one blob.

The pass is called directly here. ``product/compiler.py`` ``compile_package`` calls it for the
``package-build`` command (ADR-0013); that route is exercised by ``tests/test_package_build.py``.
"""

from __future__ import annotations

import ast
import copy
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
import yaml
from test_composition_root_consumer_lifecycle import _V358_SCHEMA_TEXT
from test_python_node_lint import CORE_PRESET

from l9_semantic_compiler.engine.canonical import digest, digest_bytes
from l9_semantic_compiler.engine.errors import (
    AmbiguousSemantics,
    LoweringUnavailable,
    SemanticCompilerError,
    UnresolvedReference,
    UnsatisfiedPrecondition,
)
from l9_semantic_compiler.passes import distribution_plan as dp
from l9_semantic_compiler.passes import python_dependency as pd
from l9_semantic_compiler.passes.declared_selection import (
    ecosystem_resolution,
    evaluate_selection,
)
from l9_semantic_compiler.passes.implementation import (
    CONSUMER_LIFECYCLE_RULE,
    CONSUMER_OWNED_ROOT_REASON,
)
from l9_semantic_compiler.passes.node_distribution import with_type_marker
from l9_semantic_compiler.passes.repository_operations import (
    PYPROJECT_BINDING,
    render_pyproject,
)
from l9_semantic_compiler.passes.validate import schema_violations

ROOT = Path(__file__).resolve().parents[1]
ADMITTED = ROOT / "authority/admitted/.github"
RESIDUAL = ROOT / "tests/fixtures/synthetic_dependency_package/residual"
CATALOG = yaml.safe_load((ADMITTED / "binding_catalog.yaml").read_text("utf-8"))
PRODUCT_KINDS = yaml.safe_load((ADMITTED / "product_kinds.yaml").read_text("utf-8"))
BINDING_ID = "l9.binding/python-dependency-package@1"
(BINDING,) = [b for b in CATALOG["bindings"] if b["id"] == BINDING_ID]

PRODUCT = "l9.synthetic-dependency"
PACKAGE = "synthetic_dependency"
SURFACE_PATH = f"src/{PACKAGE}/__init__.py"
MARKER_PATH = f"src/{PACKAGE}/py.typed"
INBOUND = f"{PRODUCT}.port/evaluation"
CLOCK = f"{PRODUCT}.port/clock"
AUDIT = f"{PRODUCT}.port/audit"
ADAPTER = f"{PRODUCT}.adapter/fixed-clock"
SERVICE_REF = f"src/{PACKAGE}/core/service.py::SyntheticService"
CLOCK_REF = f"src/{PACKAGE}/core/ports.py::ClockPort"
ADAPTER_REF = f"src/{PACKAGE}/core/adapters.py::FixedClock"
SURFACES = [
    {
        "id": "evaluation",
        "capability_ref": f"{PRODUCT}.capability/evaluation",
        "contract_ref": f"{PRODUCT}.contract/evaluate@1",
    },
    {
        "id": "inspection",
        "capability_ref": f"{PRODUCT}.capability/inspection",
        "contract_ref": f"{PRODUCT}.contract/inspect@1",
    },
]
PACKAGING = {
    "distribution_name": "synthetic-dependency",
    "import_package": PACKAGE,
    "version": "0.1.0",
    "requires_python": ">=3.11",
    "runtime_dependencies": [],
    "build_system": {
        "backend": "setuptools.build_meta",
        "requires": ["setuptools>=75"],
        "package_dir": {"": "src"},
        "packages": [PACKAGE, f"{PACKAGE}.core"],
    },
}
_DIGEST = "sha256:" + "0" * 64
COMPILER_VERSION = "0.0.0-test"
# Anything a Node, Gate, service or transport realization would carry.
FOREIGN_MARKERS = (
    "constellation_node_sdk",
    "create_node_app",
    "create_app",
    "register_handler",
    "fastapi",
    "uvicorn",
    "asgi",
    "gate",
)


def _ir() -> dict[str, Any]:
    return {
        "schema": "l9.implementation-ir/v2",
        "subject": {
            "product_ref": PRODUCT,
            "product_kind": "dependency",
            "archetype_ref": "l9.dependency-archetype/semantic-subsystem@1",
            "manifest_digest": _DIGEST,
        },
        "authority": {
            "authority_revision": "Quantum-L9/.github@" + "0" * 40,
            "compilation_profile_ref": "l9.compilation/product-build@1",
            "stage": "implementation",
        },
        "target": {"binding_ref": BINDING_ID, "technology": "python"},
        "interfaces": {
            "actions": [
                {
                    "action_ref": "synthetic.evaluate",
                    "request_contract_ref": f"{PRODUCT}.contract/evaluate@1",
                    "effect_class": "derived_artifact_production",
                    "consequential": False,
                    "inbound_port_ref": INBOUND,
                    "behavior": {
                        "disposition": "bound",
                        "implementation_ref": SERVICE_REF,
                    },
                }
            ],
            "forbidden_actions": ["synthetic.approve"],
            "public_programmatic_surfaces": copy.deepcopy(SURFACES),
        },
        "ports": [
            {
                "port_ref": INBOUND,
                "direction": "inbound",
                "contract_refs": [f"{PRODUCT}.contract/evaluate@1"],
                "required": True,
                "disposition": "bound",
                "implementation_ref": SERVICE_REF,
            },
            {
                "port_ref": CLOCK,
                "direction": "outbound",
                "contract_refs": [f"{PRODUCT}.contract/clock@1"],
                "required": True,
                "disposition": "bound",
                "implementation_ref": CLOCK_REF,
            },
            {
                "port_ref": AUDIT,
                "direction": "outbound",
                "contract_refs": [f"{PRODUCT}.contract/audit@1"],
                "required": False,
                "disposition": "unresolved",
            },
        ],
        "adapters": [
            {
                "adapter_ref": ADAPTER,
                "realizes_port_ref": CLOCK,
                "disposition": "bound",
                "implementation_ref": ADAPTER_REF,
            }
        ],
        "composition": {
            "root": {
                "binding_map": "composition_root",
                "disposition": "consumer_owned",
                "reason": CONSUMER_OWNED_ROOT_REASON,
            },
            "dependencies": [
                {"port_ref": INBOUND, "satisfied_by": []},
                {"port_ref": CLOCK, "satisfied_by": [ADAPTER]},
            ],
        },
        "conformance": [],
        "unresolved": [
            {
                "obligation_ref": AUDIT,
                "result": "unresolved",
                "reason": "optional port declares no adapter and no inbound action",
            }
        ],
        "provenance": {
            "manifest_digest": _DIGEST,
            "product_topology_digest": _DIGEST,
            "repository_spec_digest": _DIGEST,
            "workflow_spec_digest": _DIGEST,
            "behavior_contracts": [],
            "compiler": {"compiler_version": COMPILER_VERSION},
        },
    }


def _manifest(**overrides: Any) -> dict[str, Any]:
    """Only the manifest paths the binding's declared selection reads."""
    manifest: dict[str, Any] = {
        "product": {"kind": "dependency"},
        "identity": {"semantic_owner": "Quantum-L9/synthetic-dependency"},
        "build": {"target_binding_refs": [BINDING_ID]},
    }
    manifest.update(overrides)
    return manifest


def _selection(
    manifest: dict[str, Any] | None = None, binding: dict[str, Any] | None = None
) -> dict[str, Any]:
    binding = BINDING if binding is None else binding
    catalog = {"bindings": [*CATALOG["bindings"], binding]}
    outcome = evaluate_selection(
        _manifest() if manifest is None else manifest,
        binding_ref=binding["id"],
        binding=binding,
        binding_catalog=catalog,
        product_kinds=PRODUCT_KINDS,
    )
    assert outcome is not None
    return outcome


def product_repository(tmp_path: Path) -> Path:
    """A product repository holding only the residual implementation."""
    root = tmp_path / "product"
    shutil.copytree(RESIDUAL, root)
    return root


def emit(repo_root: Path, **overrides: Any) -> pd.DependencyPackage:
    ir = overrides.pop("ir", None) or _ir()
    arguments: dict[str, Any] = {
        "binding": BINDING,
        "binding_catalog": CATALOG,
        "repository": {"packaging": copy.deepcopy(PACKAGING)},
        "selection": _selection(),
        "admission": "admitted",
        "repo_root": repo_root,
        "ir_digest": digest(ir),
        "compiler_version": COMPILER_VERSION,
    }
    arguments.update(overrides)
    return pd.emit_python_dependency_package(ir, **arguments)


def _files(package: pd.DependencyPackage) -> dict[str, bytes]:
    return {a.relative_path: a.content for a in package.artifacts}


# ── the fixture is honest ─────────────────────────────────────────────────────


def test_the_synthetic_ir_has_the_admitted_v2_shape():
    assert schema_violations(_ir(), yaml.safe_load(_V358_SCHEMA_TEXT)) == []
    # ADR-0012: the pinned v3.62.0 contract is that same blob, so the pinned file accepts it too.
    pinned = (ADMITTED / "implementation_ir_v2.schema.yaml").read_text("utf-8")
    assert pinned == _V358_SCHEMA_TEXT
    assert schema_violations(_ir(), yaml.safe_load(pinned)) == []


def test_the_dependency_bindings_declare_this_lowering_and_no_node_binding_does():
    assert pd.applies(BINDING)
    others = [b["id"] for b in CATALOG["bindings"] if pd.applies(b)]
    assert others == [BINDING_ID, "l9.binding/python-dependency-package@2"]
    assert not pd.applies(None)


def test_the_real_selection_resolves_the_ecosystem_from_the_declared_binding_ref():
    outcome = _selection()
    assert outcome["predicates"]["python_ecosystem"] == {"status": "resolved"}
    assert ecosystem_resolution(outcome, admission="admitted") == {
        "binding": BINDING_ID,
        "ecosystem": "python",
        "admission": "admitted",
    }


@pytest.mark.parametrize(
    "outcome",
    [
        None,
        {},
        {
            "result": "refused",
            "predicates": {"python_ecosystem": {"status": "resolved"}},
        },
        {"result": "selected", "predicates": {}},
        {"result": "selected", "predicates": {"python_ecosystem": "resolved"}},
        {
            "result": "selected",
            "predicates": {"python_ecosystem": {"status": "unresolved"}},
        },
    ],
)
def test_no_other_outcome_resolves_the_ecosystem(outcome):
    assert ecosystem_resolution(outcome, admission="admitted") is None


# ── emission ──────────────────────────────────────────────────────────────────


def test_emission_is_byte_deterministic_and_independent_of_the_repository_location(
    tmp_path,
):
    first = emit(product_repository(tmp_path / "a"))
    again = emit(product_repository(tmp_path / "a2"))
    elsewhere = emit(product_repository(tmp_path / "somewhere" / "else"))
    assert _files(first) == _files(again) == _files(elsewhere)
    assert first.record == again.record == elsewhere.record
    assert first.artifacts == again.artifacts == elsewhere.artifacts


def test_exactly_the_licensed_files_are_emitted_and_none_is_a_node_or_service_file(
    tmp_path,
):
    files = _files(emit(product_repository(tmp_path)))
    assert sorted(files) == ["pyproject.toml", SURFACE_PATH, MARKER_PATH]
    for path, content in files.items():
        text = content.decode("utf-8").lower()
        assert not [m for m in FOREIGN_MARKERS if m in text], path
    # The generated module imports nothing and defines no callable: it only declares.
    tree = ast.parse(files[SURFACE_PATH])
    kinds = {type(node) for node in tree.body}
    assert kinds == {ast.Expr, ast.Assign}
    assert not [n for n in ast.walk(tree) if isinstance(n, ast.Import | ast.ImportFrom)]


def test_the_package_public_surface_is_exactly_the_ir_surfaces_in_order(tmp_path):
    files = _files(emit(product_repository(tmp_path)))
    # Every statement after the docstring is a literal assignment; read, never executed.
    namespace = {
        node.targets[0].id: ast.literal_eval(node.value)
        for node in ast.parse(files[SURFACE_PATH]).body
        if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name)
    }
    assert namespace["PUBLIC_PROGRAMMATIC_SURFACE_FIELDS"] == (
        "id",
        "capability_ref",
        "contract_ref",
    )
    assert namespace["PUBLIC_PROGRAMMATIC_SURFACES"] == tuple(
        (s["id"], s["capability_ref"], s["contract_ref"]) for s in SURFACES
    )
    assert namespace["__all__"] == (
        "PUBLIC_PROGRAMMATIC_SURFACE_FIELDS",
        "PUBLIC_PROGRAMMATIC_SURFACES",
    )
    public = {n for n in namespace if not n.startswith("_")}
    assert public == set(namespace["__all__"])


def test_the_generated_module_binds_its_exact_inputs(tmp_path):
    ir = _ir()
    files = _files(emit(product_repository(tmp_path), ir=ir))
    docstring = ast.get_docstring(ast.parse(files[SURFACE_PATH]))
    assert docstring is not None
    assert digest(ir) in docstring
    assert BINDING_ID in docstring
    assert ir["authority"]["authority_revision"] in docstring
    changed = _ir()
    changed["interfaces"]["forbidden_actions"].append("synthetic.promote")
    other = _files(emit(product_repository(tmp_path / "other"), ir=changed))
    assert other[SURFACE_PATH] != files[SURFACE_PATH]
    assert other["pyproject.toml"] == files["pyproject.toml"]


def test_the_pyproject_is_the_distribution_plans_document_through_the_admitted_binding(
    tmp_path,
):
    package = emit(product_repository(tmp_path))
    plan = dp.distribution_plan(
        repository={"packaging": PACKAGING},
        binding_catalog=CATALOG,
        ecosystem_resolution=ecosystem_resolution(_selection(), admission="admitted"),
    )
    assert plan["status"] == dp.RESOLVED
    assert _files(package)["pyproject.toml"] == render_pyproject(
        with_type_marker(plan["pyproject"]["document"], PACKAGING["import_package"])
    )
    installable = package.record["installable_artifact"]
    assert installable["binding"] == PYPROJECT_BINDING
    assert package.record["ecosystem"] == {
        "status": "resolved",
        "ecosystem": "python",
        "binding": BINDING_ID,
        "admission": "admitted",
    }


def test_the_generated_python_is_accepted_by_the_core_lint_preset(tmp_path):
    files = _files(emit(product_repository(tmp_path)))
    consumer = tmp_path / "consumer"
    target = consumer / SURFACE_PATH
    target.parent.mkdir(parents=True)
    target.write_bytes(files[SURFACE_PATH])
    (consumer / "ruff.toml").write_bytes(CORE_PRESET.read_bytes())
    for arguments in (
        ["check", "--no-cache", "--config", "ruff.toml", "src"],
        ["format", "--check", "--diff", "--no-cache", "--config", "ruff.toml", "src"],
    ):
        done = subprocess.run(
            [sys.executable, "-m", "ruff", *arguments],
            cwd=consumer,
            capture_output=True,
            text=True,
            check=False,
        )
        assert done.returncode == 0, done.stdout + done.stderr


# ── the record: digests, residual seams, nothing claimed ──────────────────────


def test_the_record_binds_every_artifact_by_digest(tmp_path):
    package = emit(product_repository(tmp_path))
    record = package.record
    assert record["schema"] == pd.EMISSION_SCHEMA
    assert record["implementation_ir_digest"] == digest(_ir())
    by_path = {a["path"]: a for a in record["artifacts"]}
    assert set(by_path) == set(_files(package))
    for artifact in package.artifacts:
        entry = by_path[artifact.relative_path]
        assert entry["classification"] == "generated"
        assert entry["digest"] == digest_bytes(artifact.content)
        assert entry["target_ir_digest"] == artifact.target_ir_digest
        assert entry["digest_basis"] == {"status": "unresolved", "unknown": "U-07"}
    assert by_path["pyproject.toml"]["binding"] == PYPROJECT_BINDING
    assert by_path[SURFACE_PATH]["binding"] == BINDING_ID
    body = {k: v for k, v in record.items() if k != "record_digest"}
    assert record["record_digest"] == digest(body)


def test_residual_seams_are_exactly_the_bound_coordinates_and_the_other_initializers(
    tmp_path,
):
    record = emit(product_repository(tmp_path)).record
    initializers = [r for r in record["residual"] if r["kind"] == "package_initializer"]
    assert initializers == [
        {
            "kind": "package_initializer",
            "package": f"{PACKAGE}.core",
            "path": f"src/{PACKAGE}/core/__init__.py",
        }
    ]
    bound = [r for r in record["residual"] if r["kind"] == "bound_implementation"]
    assert [
        (b["obligation_ref"], b["binding_map"], b["module"], b["symbol"]) for b in bound
    ] == [
        (
            INBOUND,
            "inbound_port_implementation",
            f"{PACKAGE}.core.service",
            "SyntheticService",
        ),
        (CLOCK, "outbound_port", f"{PACKAGE}.core.ports", "ClockPort"),
        (ADAPTER, "adapter_requirement", f"{PACKAGE}.core.adapters", "FixedClock"),
    ]
    assert [b["implementation_ref"] for b in bound] == [
        SERVICE_REF,
        CLOCK_REF,
        ADAPTER_REF,
    ]
    # No residual path is generated: the product supplies every one of them.
    generated = {a["path"] for a in record["artifacts"]}
    assert not generated & {r["path"] for r in record["residual"]}


def _imported(record) -> list[tuple[str, str]]:
    return [
        (r["path"], r["module"])
        for r in record["residual"]
        if r["kind"] == "imported_module"
    ]


def test_every_module_the_bound_source_imports_is_residual_and_no_other(tmp_path):
    root = product_repository(tmp_path)
    core = root / f"src/{PACKAGE}/core"
    with (core / "service.py").open("a", encoding="utf-8") as handle:
        # The generated surface is importable from bound source and is never residual.
        handle.write(
            f"import json\nfrom {PACKAGE} import PUBLIC_PROGRAMMATIC_SURFACES\n"
            "from . import first\n"
        )
    (core / "first.py").write_text("from .second import X\n", "utf-8")
    (core / "second.py").write_text("X = 1\n", "utf-8")
    (core / "unused.py").write_text("Y = 1\n", "utf-8")
    assert _imported(emit(root).record) == [
        (f"src/{PACKAGE}/core/first.py", f"{PACKAGE}.core.first"),
        (f"src/{PACKAGE}/core/second.py", f"{PACKAGE}.core.second"),
    ]


def test_an_import_from_a_package_the_artifact_does_not_ship_is_refused(tmp_path):
    root = product_repository(tmp_path)
    other = root / f"src/{PACKAGE}/undeclared"
    other.mkdir()
    (other / "__init__.py").write_text("", "utf-8")
    with (root / f"src/{PACKAGE}/core/service.py").open("a", encoding="utf-8") as f:
        f.write(f"import {PACKAGE}.undeclared\n")
    with pytest.raises(UnresolvedReference) as caught:
        emit(root)
    assert caught.value.diagnostics["module"] == f"{PACKAGE}.undeclared"


def test_the_import_closure_follows_a_renamed_package_directory(tmp_path):
    root = product_repository(tmp_path)
    (root / f"src/{PACKAGE}/core").rename(root / "lib")
    (root / "lib/helper.py").write_text("X = 1\n", "utf-8")
    with (root / "lib/service.py").open("a", encoding="utf-8") as handle:
        handle.write(f"from {PACKAGE}.core.helper import X\n")
    packaging = copy.deepcopy(PACKAGING)
    packaging["build_system"]["package_dir"][f"{PACKAGE}.core"] = "lib"

    def relocate(node):
        if isinstance(node, dict):
            return {k: relocate(v) for k, v in node.items()}
        if isinstance(node, list):
            return [relocate(v) for v in node]
        if isinstance(node, str):
            return node.replace(f"src/{PACKAGE}/core/", "lib/")
        return node

    record = emit(root, ir=relocate(_ir()), repository={"packaging": packaging}).record
    assert _imported(record) == [("lib/helper.py", f"{PACKAGE}.core.helper")]


def test_an_optional_port_without_an_adapter_is_left_alone(tmp_path):
    record = emit(product_repository(tmp_path)).record
    assert record["optional_ports_unrealized"] == [AUDIT]
    assert AUDIT not in {r.get("obligation_ref") for r in record["residual"]}


def test_nothing_is_reported_realized_and_every_open_realization_is_carried(tmp_path):
    record = emit(product_repository(tmp_path)).record
    assert record["realization"] == {
        "status": "not_claimed",
        "rules": list(pd.REALIZATION_RULES),
    }
    open_items = record["unresolved_realizations"]
    # The binding's own carried requirement (Gate exposure) and its unknown artifact form.
    assert {
        "source": "binding_selection",
        "clause": "gate_exposure",
        "requirement": "forbidden:implicit_gate_registration",
        "grounded_in": "product_kinds.yaml#kinds.dependency.forbidden",
        "status": "unresolved",
        "carried_as": "unresolved_realization",
    } in open_items
    assert {
        "source": "binding_selection",
        "predicate": "distribution_form",
        "status": "unresolved",
        "reason": "artifact_form_vocabulary_unadmitted",
        "owner": "Quantum-L9/.github",
    } in open_items
    # No admitted field links a surface to an implementation: recorded, never inferred.
    surfaces = [i for i in open_items if i.get("realization") == pd.SURFACE_MAP]
    assert surfaces == [
        {
            "realization": "public_programmatic_surface",
            "surface": s["id"],
            "status": "unresolved",
            "reason": pd.SURFACE_IMPLEMENTATION_UNADMITTED,
            "owner": "Quantum-L9/.github",
        }
        for s in SURFACES
    ]


def test_the_lowering_keys_on_what_a_binding_declares_never_on_its_id(tmp_path):
    renamed = {**copy.deepcopy(BINDING), "id": "l9.binding/synthetic-renamed@1"}
    renamed["selection"]["python_ecosystem"]["resolved_when_any"][1]["contains"] = (
        renamed["id"]
    )
    ir = _ir()
    ir["target"]["binding_ref"] = renamed["id"]
    manifest = _manifest(build={"target_binding_refs": [renamed["id"]]})
    package = emit(
        product_repository(tmp_path),
        ir=ir,
        binding=renamed,
        selection=_selection(manifest, renamed),
    )
    assert sorted(_files(package)) == ["pyproject.toml", SURFACE_PATH, MARKER_PATH]
    assert package.record["binding"] == renamed["id"]


# ── refusals: typed, and nothing is emitted ───────────────────────────────────


def _refused(error: type[SemanticCompilerError], tmp_path: Path, **overrides: Any):
    with pytest.raises(error) as caught:
        emit(product_repository(tmp_path), **overrides)
    assert type(caught.value) is error
    return caught.value


def test_an_unresolved_ecosystem_is_refused_with_its_declared_code_and_owner(tmp_path):
    # Neither a language constraint nor a target binding ref: the binding's own unknown.
    selection = _selection(_manifest(build={}))
    ecosystem = selection["predicates"]["python_ecosystem"]
    assert ecosystem["status"] == "unresolved"
    error = _refused(UnsatisfiedPrecondition, tmp_path, selection=selection)
    assert error.diagnostics["ecosystem"]["reason"] == "python_ecosystem_unresolved"
    assert ("ecosystem", "python_ecosystem_unresolved") in {
        (u["field"], u["reason"]) for u in error.diagnostics["unresolved"]
    }


def test_an_incompatible_ecosystem_is_refused(tmp_path):
    manifest = _manifest(
        technology={
            "language_constraints": ["technology_capabilities.yaml#technologies[go]"]
        }
    )
    selection = _selection(manifest)
    assert selection["predicates"]["python_ecosystem"] == {
        "status": "unresolved",
        "reason": "incompatible_until_resolved",
    }
    _refused(UnsatisfiedPrecondition, tmp_path, selection=selection)


@pytest.mark.parametrize("selection", [None, {}, {"result": "refused"}])
def test_a_binding_that_was_not_selected_is_refused(tmp_path, selection):
    _refused(UnsatisfiedPrecondition, tmp_path, selection=selection)


def test_a_selection_of_another_binding_is_refused(tmp_path):
    selection = {**_selection(), "binding": "l9.binding/another@1"}
    _refused(UnsatisfiedPrecondition, tmp_path, selection=selection)


def test_an_unstated_admission_status_resolves_nothing(tmp_path):
    error = _refused(UnsatisfiedPrecondition, tmp_path, admission="assumed")
    assert error.diagnostics["ecosystem"]["status"] == "unresolved"


@pytest.mark.parametrize(
    ("pointer", "reason"),
    [
        ("version", "not_declared"),
        ("distribution_name", "not_declared"),
        ("build_system", "not_declared"),
    ],
)
def test_unresolved_packaging_is_refused_with_the_exact_field(
    tmp_path, pointer, reason
):
    packaging = copy.deepcopy(PACKAGING)
    del packaging[pointer]
    error = _refused(
        UnsatisfiedPrecondition, tmp_path, repository={"packaging": packaging}
    )
    assert (f"/packaging/{pointer}", reason) in {
        (u["field"], u["reason"]) for u in error.diagnostics["unresolved"]
    }


def test_absent_packaging_is_refused(tmp_path):
    error = _refused(UnsatisfiedPrecondition, tmp_path, repository={})
    assert error.diagnostics["unresolved"][0]["field"] == "/packaging"


def test_a_catalog_without_the_pyproject_binding_is_refused(tmp_path):
    catalog = {
        "bindings": [b for b in CATALOG["bindings"] if b["id"] != PYPROJECT_BINDING]
    }
    _refused(UnsatisfiedPrecondition, tmp_path, binding_catalog=catalog)


def _binding(mutate) -> dict[str, Any]:
    binding = copy.deepcopy(BINDING)
    mutate(binding)
    return binding


@pytest.mark.parametrize(
    "mutate",
    [
        lambda b: b["target"].update(technology="go"),
        lambda b: b["target"].update(transport_technology="gate-sdk"),
        lambda b: b["maps"].pop("public_programmatic_surface"),
        lambda b: b["maps"].update(installable_artifact="l9.binding/other@1"),
        lambda b: b["maps"].update(composition_root="generated_factory"),
        lambda b: b["rules"].remove(CONSUMER_LIFECYCLE_RULE),
    ],
)
def test_a_binding_that_does_not_declare_this_lowering_is_refused(tmp_path, mutate):
    _refused(LoweringUnavailable, tmp_path, binding=_binding(mutate))


def test_every_node_binding_in_the_admitted_catalog_is_refused(tmp_path):
    nodes = [
        b
        for b in CATALOG["bindings"]
        if (b.get("applies_to") or {}).get("product_kind") == "node"
    ]
    assert nodes
    for binding in nodes:
        _refused(LoweringUnavailable, tmp_path / binding["id"], binding=binding)


def _mutated_ir(mutate) -> dict[str, Any]:
    ir = _ir()
    mutate(ir)
    return ir


@pytest.mark.parametrize(
    "mutate",
    [
        lambda ir: ir.update(schema="l9.implementation-ir/v1"),
        lambda ir: ir["subject"].update(product_kind="node"),
        lambda ir: ir["target"].update(binding_ref="l9.binding/python-gate-node@1"),
        lambda ir: ir["target"].update(transport_technology="gate-sdk"),
        lambda ir: ir["composition"]["root"].update(disposition="generable"),
        lambda ir: ir["composition"]["root"].update(disposition="unresolved"),
        lambda ir: ir["interfaces"].pop("public_programmatic_surfaces"),
        lambda ir: ir["interfaces"].update(public_programmatic_surfaces=[]),
        lambda ir: ir["interfaces"]["actions"][0]["behavior"].update(
            implementation_ref=ADAPTER_REF
        ),
    ],
)
def test_an_ir_this_binding_cannot_realize_is_refused(tmp_path, mutate):
    _refused(UnsatisfiedPrecondition, tmp_path, ir=_mutated_ir(mutate))


def test_an_unresolved_required_obligation_is_refused_by_name(tmp_path):
    def unbind(ir):
        del ir["ports"][0]["implementation_ref"]
        ir["ports"][0]["disposition"] = "unresolved"
        ir["unresolved"].append(
            {
                "obligation_ref": INBOUND,
                "result": "unresolved",
                "reason": "required port declares no implementation_ref",
            }
        )

    error = _refused(UnsatisfiedPrecondition, tmp_path, ir=_mutated_ir(unbind))
    assert error.diagnostics["blockers"] == [INBOUND]


def test_a_malformed_surface_entry_is_never_completed(tmp_path):
    def extra_key(ir):
        ir["interfaces"]["public_programmatic_surfaces"][0]["implementation_ref"] = (
            SERVICE_REF
        )

    _refused(UnresolvedReference, tmp_path, ir=_mutated_ir(extra_key))


def test_duplicate_surface_ids_are_ambiguous(tmp_path):
    def duplicate(ir):
        ir["interfaces"]["public_programmatic_surfaces"].append(dict(SURFACES[0]))

    _refused(AmbiguousSemantics, tmp_path, ir=_mutated_ir(duplicate))


def test_a_behavior_contract_has_no_lowering(tmp_path):
    def contract(ir):
        ir["provenance"]["behavior_contracts"].append(
            {"ref": "l9.behavior/x@1", "digest": _DIGEST}
        )

    _refused(LoweringUnavailable, tmp_path, ir=_mutated_ir(contract))


def test_a_required_port_direction_the_binding_does_not_map_is_refused(tmp_path):
    def extension(ir):
        ir["ports"][1]["direction"] = "extension"

    _refused(LoweringUnavailable, tmp_path, ir=_mutated_ir(extension))


def test_missing_residual_source_is_refused_never_generated(tmp_path):
    root = product_repository(tmp_path)
    (root / f"src/{PACKAGE}/core/service.py").unlink()
    with pytest.raises(UnresolvedReference) as caught:
        emit(root)
    assert caught.value.diagnostics["implementation_ref"] == SERVICE_REF


def test_a_bound_implementation_outside_the_declared_layout_is_refused(tmp_path):
    packaging = copy.deepcopy(PACKAGING)
    packaging["build_system"]["packages"] = [PACKAGE]
    error = _refused(
        UnsatisfiedPrecondition, tmp_path, repository={"packaging": packaging}
    )
    assert error.diagnostics["implementation_ref"] == SERVICE_REF
    assert error.diagnostics["declared_packages"] == [PACKAGE]


def test_a_bound_implementation_at_the_generated_surface_path_is_refused(tmp_path):
    root = product_repository(tmp_path)
    (root / SURFACE_PATH).write_text("class SyntheticService:\n    pass\n", "utf-8")

    def rebind(ir):
        coordinate = f"{SURFACE_PATH}::SyntheticService"
        ir["ports"][0]["implementation_ref"] = coordinate
        ir["interfaces"]["actions"][0]["behavior"]["implementation_ref"] = coordinate

    with pytest.raises(AmbiguousSemantics) as caught:
        emit(root, ir=_mutated_ir(rebind))
    assert caught.value.diagnostics["path"] == SURFACE_PATH


# ── layout ────────────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("package", "package_dir", "expected"),
    [
        ("a", {"": "src"}, "src/a"),
        ("a.b", {"": "src"}, "src/a/b"),
        ("a.b", {"a": "lib"}, "lib/b"),
        ("a.b.c", {"a": "lib", "a.b": "other"}, "other/c"),
        ("a", {"a": "lib", "": "src"}, "lib"),
        ("z.y", {"a": "lib"}, "z/y"),
    ],
)
def test_package_directory_follows_the_declared_package_dir(
    package, package_dir, expected
):
    assert pd.package_directory(package, package_dir) == expected


def test_no_source_names_the_test_fixture():
    for path in (ROOT / "src").rglob("*.py"):
        assert "synthetic_dependency_package" not in path.read_text("utf-8"), path

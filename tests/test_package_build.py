"""``package-build``: Stages 13-15 for a consumer-composed installable package (ADR-0013).

End to end through the real CLI, on a synthetic ``dependency`` product on disk:
``product-lock`` -> ``product-build`` -> ``implementation-build`` -> ``package-build``, then the
emitted tree is laid over the product's residual source, built into a wheel and installed.

The product is the compiler's own dependency re-declared (``_product``): its ProductTopology gains
one public programmatic surface, a bound inbound port and a declared target binding, and loses the
self-host conformance profile a derived lock cannot carry; its RepositorySpec gains a ``packaging``
block. The bound source is the generic residual tree of ``tests/fixtures/synthetic_dependency_package``.
Nothing here names a product, and no pass is called directly except to state an expectation.
"""

from __future__ import annotations

import copy
import datetime
import shutil
import subprocess
import sys
import venv
import zipfile
from pathlib import Path
from typing import Any

import pytest
import yaml
from test_product import _CANONICAL_AUTHORITY_REVISION, _canonical_authority_store
from test_python_dependency_package import PACKAGE, PACKAGING, RESIDUAL
from test_python_dependency_package_install import _BUILD, _run

from l9_semantic_compiler.cli import main
from l9_semantic_compiler.engine.canonical import digest, digest_bytes
from l9_semantic_compiler.engine.errors import RevisionMismatch
from l9_semantic_compiler.engine.loader import load_document
from l9_semantic_compiler.passes import workflow_lowering as wl
from l9_semantic_compiler.passes.validate import validate_seed
from l9_semantic_compiler.product.compiler import (
    compile_product,
    verify_implementation_build,
    verify_package_build,
)

ROOT = Path(__file__).resolve().parents[1]
BINDING = "l9.binding/python-dependency-package@1"
NODE_BINDING = "l9.binding/python-gate-node@1"
PORT = "l9.semantic-compiler.port/semantic-compilation"
SURFACE = {
    "id": "semantic-compilation",
    "capability_ref": "l9.capability/semantic-compilation",
    "contract_ref": "l9.semantic-compiler.contract/compile@1",
}
SERVICE_REF = f"src/{PACKAGE}/core/service.py::SyntheticService"
SURFACE_PATH = f"src/{PACKAGE}/__init__.py"
PYTHON_TECHNOLOGY = "technology_capabilities.yaml#technologies[python]"
RESIDUALS_FILE = "implementation-residuals.yaml"
RESIDUALS_SCHEMA = "l9.semantic-compiler.implementation-residuals/v1"
GENERATED = ["pyproject.toml", SURFACE_PATH, f"src/{PACKAGE}/py.typed"]
EVIDENCE = ["evidence/artifact-manifest.yaml", "evidence/compilation-receipt.yaml"]
_INVALID_SPEC = "l9.semantic-compiler.error/INVALID_SPEC"
_UNRESOLVED_REFERENCE = "l9.semantic-compiler.error/UNRESOLVED_REFERENCE"
_UNSATISFIED = "l9.semantic-compiler.error/UNSATISFIED_PRECONDITION"
# Authoritative sources the RepositorySpec declares besides the three roots and the catalog.
_DECLARED_SOURCES = (
    "src/l9_semantic_compiler/resources/bindings.yaml",
    "profiles/repository-self-host.yaml",
)


def _product(root: Path, *, topology=None, workflow=None) -> Path:
    """Write the synthetic dependency's source root; *topology* / *workflow* edit the documents."""
    root.mkdir(parents=True)
    t = yaml.safe_load((ROOT / "product-topology.yaml").read_text("utf-8"))
    t["interfaces"]["public_programmatic_surfaces"] = [dict(SURFACE)]
    t["ports"]["inbound"][0]["implementation_ref"] = SERVICE_REF
    t["build"]["target_binding_refs"] = [BINDING]
    # A derived lock binds no self-host conformance profile.
    t["conformance"]["profile_refs"] = []
    if topology is not None:
        topology(t)
    (root / "product-topology.yaml").write_text(
        yaml.safe_dump(t, sort_keys=False), "utf-8"
    )
    r = yaml.safe_load((ROOT / "repository-spec.yaml").read_text("utf-8"))
    r["product_binding"]["topology"]["digest"] = load_document(
        root / "product-topology.yaml"
    ).digest
    # The compiler's own stage ledgers are not this product's.
    r["repository_structure"].pop("compiler_domain_ledgers")
    r["packaging"] = copy.deepcopy(PACKAGING)
    (root / "repository-spec.yaml").write_text(
        yaml.safe_dump(r, sort_keys=False), "utf-8"
    )
    w = yaml.safe_load((ROOT / "workflow-spec.yaml").read_text("utf-8"))
    if workflow is not None:
        workflow(w)
    (root / "workflow-spec.yaml").write_text(
        yaml.safe_dump(w, sort_keys=False), "utf-8"
    )
    shutil.copytree(ROOT / "contracts", root / "contracts")
    shutil.copytree(RESIDUAL / "src", root / "src")
    for relative in _DECLARED_SOURCES:
        (root / relative).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / relative, root / relative)
    return root


def _cli(capsys, *argv: str) -> tuple[int, dict[str, Any]]:
    capsys.readouterr()
    code = main(list(argv))
    return code, yaml.safe_load(capsys.readouterr().out)


def _inputs(root: Path) -> list[str]:
    return [
        "--topology",
        str(root / "product-topology.yaml"),
        "--repository-spec",
        str(root / "repository-spec.yaml"),
        "--workflow-spec",
        str(root / "workflow-spec.yaml"),
    ]


def _lock(capsys, root: Path, store: Path) -> None:
    code, report = _cli(
        capsys,
        "product-lock",
        *_inputs(root),
        "--authority-root",
        str(store),
        "--authority-revision",
        _CANONICAL_AUTHORITY_REVISION,
        "--output",
        str(root / "semantics.lock.yaml"),
    )
    assert code == 0, report
    assert report["status"] == "generated"


def _package_build(capsys, root: Path, store: Path, out: Path, *extra: str):
    return _cli(
        capsys,
        "package-build",
        "--source-root",
        str(root),
        "--authority-root",
        str(store),
        "--output-dir",
        str(out),
        *extra,
    )


def _tree(directory: Path) -> dict[str, bytes]:
    return {
        path.relative_to(directory).as_posix(): path.read_bytes()
        for path in sorted(directory.rglob("*"))
        if path.is_file()
    }


@pytest.fixture(scope="module")
def store(tmp_path_factory) -> Path:
    return _canonical_authority_store(tmp_path_factory.mktemp("authority"))


@pytest.fixture
def product(tmp_path, capsys, store) -> Path:
    root = _product(tmp_path / "product")
    _lock(capsys, root, store)
    return root


# ── lock -> product-build -> implementation-build -> package-build ───────────


def test_every_stage_runs_through_the_cli_and_the_package_is_built_unrealized(
    tmp_path, capsys, product, store
):
    out = tmp_path / "stages"
    stage = [
        "--source-root",
        str(product),
        "--authority-root",
        str(store),
    ]
    code, built = _cli(
        capsys, "product-build", *stage, "--output-dir", str(out / "product")
    )
    # This product is not a git checkout, so no committed bytes attest its source (CNV-17) and the
    # manifest is not `resolved`; that gate does not stop a build (`manifest_gate_failures`). The
    # committed case is tests/test_dependency_closure.py.
    assert code == 2
    assert built["unresolved"] == [
        "resolved_manifest_gate:repository_structure_realized"
    ]
    code, implementation = _cli(
        capsys,
        "implementation-build",
        *stage,
        "--output-dir",
        str(out / "implementation"),
    )
    assert code == 0, implementation
    assert implementation["status"] == "realizable"
    assert implementation["target_binding"] == BINDING
    # Realizable, and the residual obligations are stated beside it, never folded into it.
    assert implementation["residual_obligations"]["total"] > 0
    assert implementation["files"] == [
        str(out / "implementation" / name)
        for name in (
            "implementation-ir.yaml",
            "implementation-ir.receipt.yaml",
            RESIDUALS_FILE,
        )
    ]

    code, report = _package_build(capsys, product, store, tmp_path / "build")
    assert code == 0, report
    assert report["status"] == "built_unrealized"
    assert report["target_binding"] == BINDING
    assert report["binding_admission"] == "admitted"
    assert report["package"] == PACKAGE
    assert report["generated"] == GENERATED
    assert report["unresolved"] == []
    assert report["rewritten"] == [*GENERATED, *EVIDENCE]
    assert report["residual"] == [
        {"kind": "package_initializer", "path": f"src/{PACKAGE}/core/__init__.py"},
        {"kind": "bound_implementation", "path": f"src/{PACKAGE}/core/service.py"},
        # The bound service imports it.
        {"kind": "imported_module", "path": f"src/{PACKAGE}/core/ports.py"},
    ]
    # The stage-by-stage commands and the one command produce the same Stage 13 and 14 bytes.
    for name in ("product", "implementation"):
        assert _tree(out / name) == _tree(tmp_path / "build" / name)
    package = tmp_path / "build" / "package"
    assert sorted(_tree(package)) == sorted([*GENERATED, *EVIDENCE])
    manifest = verify_package_build(package)
    assert manifest["realized"] is False
    assert manifest["implementation_ir_schema"] == "l9.implementation-ir/v2"
    assert manifest["emission"]["realization"]["status"] == "not_claimed"
    assert manifest["emission"]["public_programmatic_surfaces"] == [SURFACE]
    ir = verify_implementation_build(tmp_path / "build" / "implementation")
    assert manifest["implementation_ir_digest"] == digest(ir)
    for entry in manifest["emission"]["artifacts"]:
        assert digest_bytes((package / entry["path"]).read_bytes()) == entry["digest"]
    receipt = yaml.safe_load((package / EVIDENCE[1]).read_text("utf-8"))
    assert receipt["result"] == "pass"
    assert receipt["operation"] == "target_artifacts"
    assert receipt["output"]["digest"] == digest(manifest)
    assert receipt["verification_basis"]["realization"] == "not_claimed"
    assert "pending_admission" not in receipt["governing_coordinates"]
    # Product source is read, never written.
    assert not (product / SURFACE_PATH).exists()
    assert not (product / "pyproject.toml").exists()


def test_what_the_binding_and_the_schema_leave_open_is_recorded_not_resolved(
    tmp_path, capsys, product, store
):
    code, report = _package_build(capsys, product, store, tmp_path / "build")
    assert code == 0, report
    manifest = verify_package_build(tmp_path / "build" / "package")
    selection = manifest["binding_selection"]
    assert selection["result"] == "selected"
    assert selection["predicates"]["python_ecosystem"] == {"status": "resolved"}
    # The binding declares distribution_form unknown and carries gate_exposure on every outcome.
    assert selection["predicates"]["distribution_form"]["status"] == "unresolved"
    assert [c["clause"] for c in selection["carried"]] == ["gate_exposure"]
    unresolved = report["unresolved_realizations"]
    assert unresolved == manifest["emission"]["unresolved_realizations"]
    assert [
        (u.get("clause") or u.get("predicate") or u["realization"]) for u in unresolved
    ] == [
        "gate_exposure",
        "distribution_form",
        "public_programmatic_surface",
    ]
    # No callable is exported: the v2 contract gives a surface no link to its implementation.
    surface = (tmp_path / "build" / "package" / SURFACE_PATH).read_text("utf-8")
    assert "SyntheticService" not in surface
    assert "import " not in surface


def test_the_emitted_tree_builds_installs_and_imports(tmp_path, capsys, product, store):
    code, report = _package_build(capsys, product, store, tmp_path / "build")
    assert code == 0, report
    package = tmp_path / "build" / "package"
    tree = tmp_path / "tree"
    # Exactly the generated files and the residual source the report names: nothing else is needed.
    for residual in report["residual"]:
        (tree / residual["path"]).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(product / residual["path"], tree / residual["path"])
    for path in GENERATED:
        assert not (tree / path).exists(), "a generated path collides with residual"
        (tree / path).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(package / path, tree / path)
    dist = tmp_path / "dist"
    dist.mkdir()
    wheel = dist / _run([sys.executable, "-c", _BUILD, str(dist)], tree).split()[-1]
    with zipfile.ZipFile(wheel) as archive:
        assert (
            archive.read(f"{PACKAGE}/__init__.py")
            == (package / SURFACE_PATH).read_bytes()
        )
    environment = tmp_path / "venv"
    venv.EnvBuilder(with_pip=True, clear=True).create(environment)
    python = environment / "bin" / "python"
    _run(
        [
            str(python),
            "-m",
            "pip",
            "install",
            "--no-index",
            "--no-deps",
            "--disable-pip-version-check",
            str(wheel),
        ],
        tmp_path,
    )
    # -I: neither the source tree nor the working directory is importable, only the install.
    probe = (
        f"import {PACKAGE}; from {PACKAGE}.core.service import SyntheticService; "
        f"print({PACKAGE}.PUBLIC_PROGRAMMATIC_SURFACES)"
    )
    assert _run([str(python), "-I", "-c", probe], tmp_path).strip() == str(
        (tuple(SURFACE.values()),)
    )


def test_two_runs_are_byte_identical(tmp_path, capsys, product, store):
    first = _package_build(capsys, product, store, tmp_path / "a")
    second = _package_build(capsys, product, store, tmp_path / "b")
    assert first[0] == second[0] == 0
    assert _tree(tmp_path / "a") == _tree(tmp_path / "b")
    # A rerun clears its own evidence first (a refusal must leave none) and rewrites only that:
    # the generated package files are byte-preserved.
    code, again = _package_build(capsys, product, store, tmp_path / "a")
    assert code == 0 and again["rewritten"] == EVIDENCE
    assert _tree(tmp_path / "a") == _tree(tmp_path / "b")


def test_the_subprocess_entry_point_produces_the_same_bytes(
    tmp_path, capsys, product, store
):
    code, _ = _package_build(capsys, product, store, tmp_path / "in-process")
    assert code == 0
    done = subprocess.run(
        [
            sys.executable,
            "-m",
            "l9_semantic_compiler",
            "package-build",
            "--source-root",
            str(product),
            "--authority-root",
            str(store),
            "--output-dir",
            str(tmp_path / "subprocess"),
        ],
        capture_output=True,
        text=True,
        check=False,
        env={"PYTHONPATH": str(ROOT / "src"), "PATH": "/usr/bin:/bin"},
    )
    assert done.returncode == 0, done.stdout + done.stderr
    assert _tree(tmp_path / "in-process") == _tree(tmp_path / "subprocess")


# ── workflow lowering: an internal stage, visible only as residual obligations ──


def test_the_lowered_workflow_is_held_beside_the_build_and_never_written(
    tmp_path, capsys, product, store
):
    arguments = {
        "topology_path": product / "product-topology.yaml",
        "repository_path": product / "repository-spec.yaml",
        "workflow_path": product / "workflow-spec.yaml",
        "authority_lock_path": product / "semantics.lock.yaml",
        "contract_catalog_path": product / "contracts/compiler-core.yaml",
        "authority_root": store,
    }
    build = compile_product(**arguments)
    source = load_document(product / "workflow-spec.yaml")
    assert build.workflow_lowering == wl.lower_workflow(
        source.document, source_digest=source.digest
    )
    assert (
        build.workflow_lowering["source"]["digest"]
        == build.workflow_ir["source_digest"]
    )
    assert build.workflow_lowering["status"] == wl.WORKFLOW_LOWERING_STATUS
    # Excluded from build identity, like the other evidence beside the build.
    from dataclasses import replace

    assert replace(build, workflow_lowering=None) == build

    code, _ = _package_build(capsys, product, store, tmp_path / "build")
    assert code == 0
    written = _tree(tmp_path / "build")
    assert sorted(p for p in written if p.startswith("product/")) == [
        "product/conformance-stages.yaml",
        "product/product-manifest.yaml",
        "product/product-topology.ir.yaml",
        "product/repository-spec.ir.yaml",
        "product/workflow-spec.ir.yaml",
    ]
    # The internal schema id appears in one file only: the residuals document that cites it.
    marker = wl.WORKFLOW_LOWERING_SCHEMA.encode()
    assert [p for p, raw in written.items() if marker in raw] == [
        f"implementation/{RESIDUALS_FILE}"
    ]
    workflow_ir = yaml.safe_load(written["product/workflow-spec.ir.yaml"])
    assert workflow_ir == build.workflow_ir
    assert set(workflow_ir) == {"schema", "source_digest", "payload"}
    with pytest.raises(wl.UnlicensedWorkflowProjection):
        wl.publish_lowered_workflow(build.workflow_lowering)


def test_the_residual_obligations_are_the_stage_14_evidence(
    tmp_path, capsys, product, store
):
    code, report = _package_build(capsys, product, store, tmp_path / "build")
    assert code == 0, report
    out = tmp_path / "build" / "implementation"
    document = yaml.safe_load((out / RESIDUALS_FILE).read_text("utf-8"))
    source = load_document(product / "workflow-spec.yaml")
    lowered = wl.lower_workflow(source.document, source_digest=source.digest)
    assert document["schema"] == RESIDUALS_SCHEMA
    assert document["status"] == "compiler_owned_not_admitted"
    assert document["implementation_ir"] == {
        "schema": "l9.implementation-ir/v2",
        "digest": digest(verify_implementation_build(out)),
    }
    assert document["workflow_lowering"]["digest"] == lowered["digest"]
    assert document["workflow_lowering"]["source"]["digest"] == source.digest
    assert document["workflow_lowering"]["passes"] == len(lowered["passes"])
    assert document["workflow_lowering"]["pass_body_seams"] == [
        seam["id"] for seam in wl.residual_seams(lowered)
    ]
    assert (
        document["workflow_lowering"]["unreachable_states"]
        == lowered["unreachable_states"]
    )
    assert document["workflow_lowering"]["publication"]["status"] == "refused"
    # Every residual obligation, verbatim, each marked unresolved; none dropped, none added.
    assert [
        {k: v for k, v in entry.items() if k != "result"}
        for entry in document["residual_obligations"]
    ] == lowered["residual_obligations"]
    assert {entry["result"] for entry in document["residual_obligations"]} == {
        "unresolved"
    }
    kinds = [entry["kind"] for entry in lowered["residual_obligations"]]
    assert document["summary"] == {
        "total": len(kinds),
        "by_kind": {kind: kinds.count(kind) for kind in sorted(set(kinds))},
    }
    assert document["summary"]["by_kind"]["pass_body"] == len(lowered["passes"])
    assert document["realization"]["status"] == "not_claimed"
    # Only obligations: the lowered state machine itself is not here.
    assert not {"states", "transitions", "initial_state", "outcomes"} & set(
        document["workflow_lowering"]
    )
    # The CLI report, the package manifest and the package receipt cite this one document.
    summary = report["residual_obligations"]
    assert summary["document_digest"] == document["document_digest"]
    assert summary["total"] == document["summary"]["total"]
    manifest = verify_package_build(tmp_path / "build" / "package")
    assert manifest["residual_obligations"] == summary
    receipt = yaml.safe_load(
        (tmp_path / "build" / "package" / EVIDENCE[1]).read_text("utf-8")
    )
    assert {"ref": RESIDUALS_SCHEMA, "digest": document["document_digest"]} in receipt[
        "inputs"
    ]
    # What the lowering does not read is named, and the summary says that it exists.
    uncovered = document["workflow_lowering"]["sections_not_covered"]
    assert uncovered == lowered["sections_not_covered"]
    assert {"failure_semantics.rules", "recovery", "preconditions"} <= set(uncovered)
    assert summary["sections_not_covered"] == len(uncovered)
    # The admitted IR carries none of it; its receipt names the document by digest only.
    assert b"residual" not in (out / "implementation-ir.yaml").read_bytes()
    stage_14 = yaml.safe_load(
        (out / "implementation-ir.receipt.yaml").read_text("utf-8")
    )
    assert stage_14["verification_basis"]["residual_obligations"] == {
        "ref": RESIDUALS_SCHEMA,
        "digest": document["document_digest"],
    }


def test_an_altered_residuals_document_fails_closed(tmp_path, capsys, product, store):
    code, _ = _package_build(capsys, product, store, tmp_path / "build")
    assert code == 0
    out = tmp_path / "build" / "implementation"
    path = out / RESIDUALS_FILE
    original = path.read_text("utf-8")
    document = yaml.safe_load(original)
    document["residual_obligations"].pop()
    path.write_text(yaml.safe_dump(document, sort_keys=True), "utf-8")
    with pytest.raises(RevisionMismatch):
        verify_implementation_build(out)
    # Rewritten with a recomputed digest: consistent with itself, not with the receipt.
    document["residual_obligations"] = []
    document["realization"]["status"] = "realized"
    del document["document_digest"]
    document["document_digest"] = digest(document)
    path.write_text(yaml.safe_dump(document, sort_keys=True), "utf-8")
    with pytest.raises(RevisionMismatch):
        verify_implementation_build(out)
    path.unlink()
    with pytest.raises(RevisionMismatch):
        verify_implementation_build(out)
    path.write_text(original, "utf-8")
    verify_implementation_build(out)


def test_a_workflow_stage_1_accepts_but_lowering_refuses_is_a_typed_refusal(
    tmp_path, capsys, store
):
    def out_of_terminal(workflow: dict[str, Any]) -> None:
        workflow["transitions"]["global"].append(
            {"from": "succeeded", "when": "revoked", "to": "failed"}
        )

    root = _product(tmp_path / "product", workflow=out_of_terminal)
    # Stage 1 accepts it.
    validate_seed(yaml.safe_load((root / "workflow-spec.yaml").read_text("utf-8")))
    _lock(capsys, root, store)
    for command, extra in (
        ("product-build", ["--output-dir", str(tmp_path / "p")]),
        ("implementation-build", ["--output-dir", str(tmp_path / "i")]),
        ("package-build", ["--output-dir", str(tmp_path / "k")]),
    ):
        code, report = _cli(
            capsys,
            command,
            "--source-root",
            str(root),
            "--authority-root",
            str(store),
            *extra,
        )
        assert code == 2, command
        assert report["status"] == "refused", command
        assert report["typed_failure"] == "l9.semantic-compiler.error/INVALID_SPEC"
        assert report["diagnostics"]["rule"] == "transition_from_terminal_state"
    assert not (tmp_path / "p").exists() or not _tree(tmp_path / "p")
    assert not _tree(tmp_path / "k")


_DATE = datetime.date(2026, 1, 1)


def _dated_pass(workflow: dict[str, Any]) -> None:
    workflow["passes"][0]["effective_from"] = _DATE


def _dated_rule(workflow: dict[str, Any]) -> None:
    workflow["transitions"]["rules"] = [{"rule": "prose", "since": _DATE}]


def _dated_outcome(workflow: dict[str, Any]) -> None:
    workflow["failure_semantics"]["outcomes"] = {"resolved": {"since": _DATE}}


def _listed_initial_state(workflow: dict[str, Any]) -> None:
    workflow["state_machine"]["initial_state"] = ["requested"]


@pytest.mark.parametrize(
    ("edit", "field"),
    [
        (_dated_pass, "passes[0].effective_from"),
        (_dated_rule, "transitions.rules[0].since"),
        (_dated_outcome, "failure_semantics.outcomes.resolved.since"),
        (_listed_initial_state, "state_machine.initial_state"),
    ],
)
def test_a_workflow_value_the_lowering_cannot_bind_is_a_typed_refusal_in_every_command(
    tmp_path, capsys, store, edit, field
):
    root = _product(tmp_path / "product", workflow=edit)
    _lock(capsys, root, store)
    for command in ("product-build", "implementation-build", "package-build"):
        code, report = _cli(
            capsys,
            command,
            "--source-root",
            str(root),
            "--authority-root",
            str(store),
            "--output-dir",
            str(tmp_path / command),
        )
        assert code == 2, command
        assert report["typed_failure"] == _INVALID_SPEC, command
        assert report["diagnostics"]["field"] == field, command


def test_a_date_the_lowering_does_not_read_still_builds(tmp_path, capsys, store):
    def dated(workflow: dict[str, Any]) -> None:
        workflow["provenance"]["accepted_on"] = _DATE
        workflow["failure_semantics"]["reviewed_on"] = _DATE

    root = _product(tmp_path / "product", workflow=dated)
    _lock(capsys, root, store)
    code, report = _package_build(capsys, root, store, tmp_path / "build")
    assert code == 0, report


# ── refusals of the package stage ────────────────────────────────────────────


def _refused(tmp_path, capsys, store, *extra: str, **edits):
    root = _product(tmp_path / "product", **edits)
    _lock(capsys, root, store)
    code, report = _package_build(capsys, root, store, tmp_path / "build", *extra)
    assert code == 2, report
    assert report["status"] == "refused"
    # Nothing of the package stage is left behind.
    package = tmp_path / "build" / "package"
    assert not package.exists() or not _tree(package)
    return report


def test_an_unbound_public_port_is_refused_by_the_emitter(tmp_path, capsys, store):
    def unbind(topology: dict[str, Any]) -> None:
        del topology["ports"]["inbound"][0]["implementation_ref"]

    report = _refused(tmp_path, capsys, store, topology=unbind)
    assert report["typed_failure"] == _UNSATISFIED
    assert report["realization_blockers"] == [PORT, "semantic.compile"]
    assert report["diagnostics"] == {"blockers": [PORT, "semantic.compile"]}
    # Stage 14 still wrote its unresolved IR and the residuals document beside it.
    assert (tmp_path / "build" / "implementation" / RESIDUALS_FILE).is_file()


_MISSING = "l9.semantic-compiler.contract/nothing@9"


@pytest.mark.parametrize("on_port", [False, True])
def test_a_public_surface_with_an_unknown_contract_is_refused_before_any_file(
    tmp_path, capsys, store, on_port
):
    def dangle(topology: dict[str, Any]) -> None:
        topology["interfaces"]["public_programmatic_surfaces"][0]["contract_ref"] = (
            _MISSING
        )
        if on_port:
            topology["ports"]["inbound"][0]["contract_refs"].append(_MISSING)

    report = _refused(tmp_path, capsys, store, topology=dangle)
    if on_port:
        # The port that carries it does not resolve, so the manifest gate refuses first.
        assert report["typed_failure"] == _UNSATISFIED
        assert "required_ports_resolved" in str(report["diagnostics"])
    else:
        assert report["typed_failure"] == _UNRESOLVED_REFERENCE
        assert report["diagnostics"] == {
            "surfaces": [{"id": SURFACE["id"], "contract_ref": _MISSING}]
        }
    assert _tree(tmp_path / "build") == {}


def test_a_public_surface_with_an_undeclared_capability_is_refused_before_any_file(
    tmp_path, capsys, store
):
    ref = "l9.capability/nothing"

    def dangle(topology: dict[str, Any]) -> None:
        topology["interfaces"]["public_programmatic_surfaces"][0]["capability_ref"] = (
            ref
        )

    report = _refused(tmp_path, capsys, store, topology=dangle)
    assert report["typed_failure"] == _UNRESOLVED_REFERENCE
    assert report["diagnostics"] == {
        "surfaces": [{"surface": SURFACE["id"], "capability_ref": ref}]
    }
    assert _tree(tmp_path / "build") == {}


def test_an_import_of_a_product_module_with_no_source_is_refused(
    tmp_path, capsys, product, store
):
    (product / f"src/{PACKAGE}/core/ports.py").unlink()
    code, report = _package_build(capsys, product, store, tmp_path / "build")
    assert code == 2
    assert report["typed_failure"] == _UNRESOLVED_REFERENCE
    assert report["diagnostics"] == {
        "module": f"{PACKAGE}.core.ports",
        "importer": f"{PACKAGE}.core.service",
    }
    assert not (tmp_path / "build" / "package").exists()


def test_a_bound_coordinate_outside_the_declared_layout_is_refused(
    tmp_path, capsys, store
):
    def elsewhere(topology: dict[str, Any]) -> None:
        topology["ports"]["inbound"][0]["implementation_ref"] = (
            "contracts/compiler-core.yaml"
        )

    report = _refused(tmp_path, capsys, store, topology=elsewhere)
    assert report["typed_failure"] == _UNSATISFIED
    assert report["diagnostics"]["declared_packages"] == [PACKAGE, f"{PACKAGE}.core"]


def test_an_undeclared_ecosystem_is_refused_naming_the_bindings_own_predicate(
    tmp_path, capsys, store
):
    def undeclare(topology: dict[str, Any]) -> None:
        del topology["build"]["target_binding_refs"]

    report = _refused(tmp_path, capsys, store, topology=undeclare)
    assert report["typed_failure"] == _UNSATISFIED
    diagnostics = report["diagnostics"]
    assert diagnostics["binding"] == BINDING
    assert diagnostics["predicate"]["status"] == "unresolved"
    assert diagnostics["predicate"]["reason"] == "python_ecosystem_unresolved"
    assert diagnostics["predicate"]["owner_path"] == "identity.semantic_owner"
    assert diagnostics["resolved_when_any"] == [
        {"path": "technology.language_constraints", "contains": PYTHON_TECHNOLOGY},
        {"path": "build.target_binding_refs", "contains": BINDING},
    ]


def test_a_declared_language_constraint_alone_resolves_the_ecosystem(
    tmp_path, capsys, store
):
    def by_language(topology: dict[str, Any]) -> None:
        del topology["build"]["target_binding_refs"]
        topology["technology"]["language_constraints"] = [PYTHON_TECHNOLOGY]

    root = _product(tmp_path / "product", topology=by_language)
    _lock(capsys, root, store)
    code, report = _package_build(capsys, root, store, tmp_path / "build")
    assert code == 0, report
    manifest = yaml.safe_load(
        (tmp_path / "build/product/product-manifest.yaml").read_text("utf-8")
    )
    assert "build" not in manifest


def test_a_second_declared_implementation_binding_is_incompatible_until_resolved(
    tmp_path, capsys, store
):
    def two(topology: dict[str, Any]) -> None:
        topology["build"]["target_binding_refs"] = [BINDING, NODE_BINDING]

    report = _refused(
        tmp_path, capsys, store, "--target-binding", BINDING, topology=two
    )
    assert report["typed_failure"] == _UNSATISFIED
    assert report["diagnostics"]["predicate"] == {
        "status": "unresolved",
        "reason": "incompatible_until_resolved",
    }


def test_a_binding_with_no_package_lowering_is_refused(tmp_path, capsys, store):
    report = _refused(tmp_path, capsys, store, "--target-binding", NODE_BINDING)
    assert report["typed_failure"].startswith("l9.semantic-compiler.error/")
    assert "status" in report and "generated" not in report


def test_output_inside_the_source_tree_is_refused(tmp_path, capsys, product, store):
    code, report = _package_build(capsys, product, store, product / "build")
    assert code == 2
    assert report["typed_failure"].endswith("OUTPUT_PATH_FORBIDDEN")
    assert not (product / "build").exists()


def test_a_refused_rebuild_leaves_no_earlier_evidence(tmp_path, capsys, product, store):
    out = tmp_path / "build"
    code, _ = _package_build(capsys, product, store, out)
    assert code == 0
    topology = yaml.safe_load((product / "product-topology.yaml").read_text("utf-8"))
    del topology["ports"]["inbound"][0]["implementation_ref"]
    (product / "product-topology.yaml").write_text(
        yaml.safe_dump(topology, sort_keys=False), "utf-8"
    )
    code, report = _package_build(capsys, product, store, out)
    assert code == 2 and report["status"] == "refused"
    for name in EVIDENCE:
        assert not (out / "package" / name).exists()


def test_a_refusal_before_the_inputs_resolve_leaves_no_earlier_evidence(
    tmp_path, capsys, product, store
):
    out = tmp_path / "build"
    code, _ = _package_build(capsys, product, store, out)
    assert code == 0
    code, report = _package_build(
        capsys, product, store, out, "--workflow-spec", "../workflow-spec.yaml"
    )
    assert code == 2 and "escapes --source-root" in report["message"]
    for name in EVIDENCE:
        assert not (out / "package" / name).exists()
    assert not (out / "implementation" / "implementation-ir.receipt.yaml").exists()


@pytest.mark.parametrize(
    ("command", "source", "met"),
    [
        ("package-build", "product", "product"),
        ("package-build", "implementation", "implementation"),
        ("package-build", "package/source", "package"),
        ("node-build", "product", "product"),
        ("node-build", "node", "node"),
        ("node-build", "conformance", "conformance"),
    ],
)
def test_an_output_subdirectory_that_meets_the_source_root_is_refused(
    tmp_path, capsys, store, command, source, met
):
    root = _product(tmp_path / source)
    _lock(capsys, root, store)
    before = _tree(root)
    # Evidence of an earlier run, in a stage directory that is not the source.
    stale = tmp_path / "implementation" / "implementation-ir.receipt.yaml"
    if met != "implementation":
        stale.parent.mkdir()
        stale.write_text("result: pass\n", "utf-8")
    code, report = _cli(
        capsys,
        command,
        "--source-root",
        str(root),
        "--authority-root",
        str(store),
        "--output-dir",
        str(tmp_path),
    )
    assert code == 2
    assert report["typed_failure"].endswith("OUTPUT_PATH_FORBIDDEN")
    assert report["diagnostics"]["meets_source_root"] == [met]
    assert _tree(root) == before
    assert not stale.exists()


def test_a_stray_entry_or_an_altered_artifact_is_refused(
    tmp_path, capsys, product, store
):
    out = tmp_path / "build"
    code, _ = _package_build(capsys, product, store, out)
    assert code == 0
    package = out / "package"
    (package / SURFACE_PATH).write_text("PUBLIC_PROGRAMMATIC_SURFACES = ()\n", "utf-8")
    with pytest.raises(RevisionMismatch):
        verify_package_build(package)
    (package / "src" / PACKAGE / "extra.py").write_text("X = 1\n", "utf-8")
    code, report = _package_build(capsys, product, store, out)
    assert code == 2
    assert report["typed_failure"].endswith("OUTPUT_PATH_FORBIDDEN")
    assert report["diagnostics"]["stray"] == [f"src/{PACKAGE}/extra.py"]


# ── Stage 13: the declared target bindings reach the manifest, and nothing else moves ──


def test_the_manifest_carries_declared_target_binding_refs_and_only_those(
    tmp_path, capsys, product, store
):
    code, _ = _package_build(capsys, product, store, tmp_path / "build")
    assert code == 0
    manifest = yaml.safe_load(
        (tmp_path / "build/product/product-manifest.yaml").read_text("utf-8")
    )
    assert manifest["build"] == {"target_binding_refs": [BINDING]}


def test_a_topology_that_declares_no_target_binding_keeps_its_manifest_shape(
    monkeypatch,
):
    monkeypatch.chdir(ROOT)
    topology = yaml.safe_load(Path("product-topology.yaml").read_text("utf-8"))
    assert "target_binding_refs" not in topology["build"]
    assert "build" not in compile_product().product_manifest


# ── a command and the product kind it does not build ─────────────────────────


def test_node_build_of_a_dependency_names_the_kind(tmp_path, capsys, product, store):
    """RC-8: the reason was that the input is a candidate and not admitted, which it is not."""
    code, report = _cli(
        capsys,
        "node-build",
        "--source-root",
        str(product),
        "--authority-root",
        str(store),
        "--output-dir",
        str(tmp_path / "build"),
    )
    assert code == 2 and report["status"] == "refused"
    assert report["typed_failure"] == _UNSATISFIED
    assert report["message"] == (
        "node-build does not apply to product kind 'dependency'"
    )
    assert report["diagnostics"] == {
        "field": "product.kind",
        "product_kind": "dependency",
        "command": "node-build",
        "use": "package-build",
    }
    assert not (tmp_path / "build" / "node").exists()


def test_a_blocker_that_only_follows_names_the_other(tmp_path, capsys, store):
    def unbind(topology: dict[str, Any]) -> None:
        del topology["ports"]["inbound"][0]["implementation_ref"]

    report = _refused(tmp_path, capsys, store, topology=unbind)
    port, action = report["blocker_diagnostics"]
    assert port["obligation_ref"] == PORT and "follows_from" not in port
    assert port["reason"] == "required port declares no implementation_ref"
    assert action["obligation_ref"] == "semantic.compile"
    assert action["follows_from"] == [PORT]

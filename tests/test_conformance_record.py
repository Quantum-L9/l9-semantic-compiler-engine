"""The product manifest records a conformance compilation only when there is one (CORE-COMPILATION).

Until then the status and the reasons of Stages 8 and 12 stand beside the manifest and in the output.
"""

from __future__ import annotations

import contextlib
import copy
import io
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
import synthetic_behavior_dependency as sbd
import synthetic_dependency_product as sdp
import synthetic_http_service as shs
import synthetic_register_service as srs
import yaml
from test_acceptance_l9_state import _specimen_args
from test_conformance_stages import _pin_test_lock
from test_consumed_package_commands import _node
from test_partial_build import _two_operations, _undecided
from test_product import _CANONICAL_AUTHORITY_REVISION, _canonical_authority_store
from test_static_site import _site

from l9_semantic_compiler.cli import main
from l9_semantic_compiler.engine.errors import StructuralValidationFailed
from l9_semantic_compiler.engine.partial_output import (
    PARTIAL_STAGES_FILE,
    PARTIAL_STAGES_SCHEMA,
)
from l9_semantic_compiler.passes.closure import (
    closure_digest,
    manifest_closure_violations,
    record_compilation,
)
from l9_semantic_compiler.passes.conformance import (
    COMPILED,
    REFUSED,
    SCHEMA_UNBOUND,
    STAGE_12_NOT_COMPILED,
    ConformanceCompilation,
    stage_12_status,
)
from l9_semantic_compiler.passes.implementation import manifest_self_digest
from l9_semantic_compiler.passes.validate import schema_violations
from l9_semantic_compiler.product import compiler
from l9_semantic_compiler.product.compiler import (
    CONFORMANCE_STAGES_FILE,
    compile_implementation,
    compile_product,
    write_product_build,
)

ROOT = Path(__file__).resolve().parents[1]
# The bytes of the pinned revision d0078430 are the ones of this specimen (v3.40.0).
SCHEMA = ROOT / (
    "tests/specimens/github-semantics-f1-v3.40.0/semantics/product_manifest.schema.yaml"
)
# The subtypes of ``product_kind`` in vocabulary.yaml of that revision.
KINDS = ["node", "dependency", "website", "service"]
NODE_BINDING = "l9.binding/python-gate-node@2"
FIXTURES, CONFORMANCE = "sha256:" + "a" * 64, "sha256:" + "b" * 64
DONE = {
    "fixtures": {"status": COMPILED, "fixture_ir_digest": FIXTURES},
    "conformance": {"status": COMPILED, "conformance_ir_digest": CONFORMANCE},
}


def _violations(value: Any, descriptor: Any, path: str = "$") -> list[str]:
    """Every violation, where ``schema_violations`` stops at the first. It does not know ``product_kind``."""
    if descriptor == "product_kind":
        return [] if value in KINDS else [f"{path}: no product kind"]
    if not isinstance(descriptor, dict):
        return schema_violations(value, descriptor, path)
    children = descriptor.get("fields") or descriptor.get("properties") or {}
    own = {k: v for k, v in descriptor.items() if k not in ("fields", "properties")}
    found = schema_violations(value, own, path)
    for key, child in children.items() if isinstance(value, dict) else ():
        if key in value:
            found += _violations(value[key], child, f"{path}.{key}")
    return found


@pytest.fixture(scope="module")
def schema() -> dict[str, Any]:
    return yaml.safe_load(SCHEMA.read_text())


def _website(root: Path, store: Path) -> Path:
    _site(root)
    lock = ["product-lock", "--topology", str(root / "product-topology.yaml")]
    lock += ["--repository-spec", str(root / "repository-spec.yaml")]
    lock += ["--workflow-spec", str(root / "workflow-spec.yaml")]
    lock += ["--authority-root", str(store)]
    lock += ["--authority-revision", _CANONICAL_AUTHORITY_REVISION]
    assert main([*lock, "--output", str(root / "semantics.lock.yaml")]) == 0
    return root


@pytest.fixture(scope="module")
def roots(tmp_path_factory) -> dict[str, Path]:
    base = tmp_path_factory.mktemp("record")
    store = _canonical_authority_store(base / "authority")
    with contextlib.redirect_stdout(io.StringIO()):
        return {
            "dependency": shs.write_provider(base / "dependency", store),
            "service": shs.write_service(base / "service", store),
            "service with stores": srs.write_register(base / "register", store),
            "node": _node(base / "node", store),
            "dependency with a suite": sdp.write_product(base / "closing", store).root,
            "website": _website(base / "website", store),
        }


def _product(root: Path) -> Any:
    return compile_product(
        topology_path=root / "product-topology.yaml",
        repository_path=root / "repository-spec.yaml",
        workflow_path=root / "workflow-spec.yaml",
        authority_lock_path=root / "semantics.lock.yaml",
        contract_catalog_path=root / "contracts/compiler-core.yaml",
    )


# ── the admitted schema ──────────────────────────────────────────────────────


@pytest.mark.parametrize(
    "kind",
    [
        "dependency",
        "service",
        "service with stores",
        "node",
        "website",
        "dependency with a suite",
    ],
)
def test_the_manifest_of_every_kind_meets_the_admitted_schema(roots, schema, kind):
    manifest = _product(roots[kind]).product_manifest
    assert "compilation" not in manifest["conformance"]
    assert "closure_digest" not in manifest
    assert _violations(manifest, schema) == []
    assert manifest_closure_violations(manifest) == []


def test_this_check_sees_every_type_of_the_schema(roots, schema):
    manifest = copy.deepcopy(_product(roots["service"]).product_manifest)
    manifest["product"] |= {"kind": "banana", "archetype_ref": 7}
    manifest["manifest_digest"] = "hello"
    manifest["compiler"]["profile_digest"] = "x"
    manifest["conformance"]["compilation"] = {"fixture_ir_digest": None}
    del manifest["ports"]
    assert _violations(manifest, schema) == [
        "$.ports: required field missing",
        "$.product.kind: no product kind",
        "$.product.archetype_ref: expected semantic_ref",
        "$.conformance.compilation.conformance_ir_digest: required field missing",
        "$.conformance.compilation.fixture_ir_digest: expected semantic_digest",
        "$.compiler.profile_digest: expected semantic_digest",
        "$.manifest_digest: expected semantic_digest",
    ]


# ── a compilation, when there is one ─────────────────────────────────────────


def test_two_compiled_stages_stand_in_the_manifest_as_the_schema_says(roots, schema):
    """No product build compiles them yet, so the record is made by hand."""
    manifest = copy.deepcopy(_product(roots["service"]).product_manifest)
    before = closure_digest(manifest)
    record_compilation(manifest, DONE)
    manifest["manifest_digest"] = manifest_self_digest(manifest)
    assert manifest["conformance"]["compilation"] == {
        "fixture_ir_digest": FIXTURES,
        "conformance_ir_digest": CONFORMANCE,
    }
    assert manifest["closure_digest"] == before == closure_digest(manifest)
    assert _violations(manifest, schema) == []
    assert manifest_closure_violations(manifest) == []


def test_the_product_build_records_a_compiled_pair(roots, schema, monkeypatch):
    done = ConformanceCompilation(copy.deepcopy(DONE))
    monkeypatch.setattr(compiler, "compile_conformance_stages", lambda **_: done)
    build = _product(roots["service"])
    manifest = build.product_manifest
    assert manifest["conformance"]["compilation"]["fixture_ir_digest"] == FIXTURES
    assert manifest["manifest_digest"] == manifest_self_digest(manifest)
    assert build.conformance_stages == DONE
    assert _violations(manifest, schema) == []
    assert manifest_closure_violations(manifest) == []


@pytest.mark.parametrize("stage", ["fixtures", "conformance"])
def test_one_compiled_stage_is_no_compilation(stage):
    stages = copy.deepcopy(DONE)
    stages[stage]["status"] = REFUSED
    manifest: dict[str, Any] = {"conformance": {}}
    record_compilation(manifest, stages)
    assert manifest == {"conformance": {}}


@pytest.mark.parametrize("digest", [None, ""])
def test_a_compiled_stage_without_a_digest_is_refused(digest):
    stages = copy.deepcopy(DONE)
    stages["conformance"]["conformance_ir_digest"] = digest
    with pytest.raises(StructuralValidationFailed) as refused:
        record_compilation({"conformance": {}}, stages)
    assert refused.value.diagnostics == {"missing": ["conformance_ir_digest"]}


# ── nothing is hidden ────────────────────────────────────────────────────────


def test_the_record_beside_the_manifest_names_every_reason(tmp_path):
    args = _specimen_args(tmp_path)
    _pin_test_lock(args, tamper=True)
    fixtures = Path(args["repository_path"]).parent / "fixtures"
    fixtures.mkdir()
    (fixtures / "case.yaml").write_text("case: one\n")
    build = compile_product(**args)
    paths = write_product_build(build, tmp_path / "out")
    assert tmp_path / "out" / CONFORMANCE_STAGES_FILE in paths
    record = yaml.safe_load((tmp_path / "out" / CONFORMANCE_STAGES_FILE).read_text())
    assert record == {
        "schema": "l9.semantic-compiler.conformance-stages/v1",
        "product_ref": "l9.state",
        "manifest_digest": build.product_manifest["manifest_digest"],
        "fixtures": {
            "status": REFUSED,
            "case_count": 0,
            "refusals": [
                "fixture_ir_schema:digest_mismatch",
                "conformance_ir_schema:digest_mismatch",
            ],
        },
        "conformance": {
            "status": STAGE_12_NOT_COMPILED,
            "cases": {"required": 0, "unresolved": 0},
            "unknowns": [],
        },
    }


@pytest.mark.parametrize(
    ("kind", "command", "where"),
    [
        ("dependency", "product-build", "."),
        ("dependency", "implementation-build", None),
        ("dependency", "package-build", "product"),
        ("service", "package-build", "product"),
        ("node", "node-build", "product"),
    ],
)
def test_every_build_prints_both_stages(roots, tmp_path, capsys, kind, command, where):
    argv = [command, "--source-root", str(roots[kind])]
    argv += ["--output-dir", str(tmp_path / "out")]
    if kind == "node":
        argv += ["--target-binding", NODE_BINDING]
    capsys.readouterr()
    main(argv)
    stages = yaml.safe_load(capsys.readouterr().out)["conformance_stages"]
    assert stages["fixtures"]["status"] == SCHEMA_UNBOUND
    assert stages["conformance"]["status"] == STAGE_12_NOT_COMPILED
    if where is not None:
        written = tmp_path / "out" / where / CONFORMANCE_STAGES_FILE
        assert stages.items() <= yaml.safe_load(written.read_text()).items()


@pytest.mark.parametrize(
    "stages", [{}, {"conformance": None}, {"conformance": {}}, {"fixtures": {}}]
)
def test_an_absent_record_means_not_compiled_by_name(stages):
    assert stage_12_status(stages) == STAGE_12_NOT_COMPILED
    assert stage_12_status(DONE) == COMPILED


# ── a refused build ──────────────────────────────────────────────────────────


@pytest.fixture(scope="module")
def half_refused(tmp_path_factory) -> dict[str, list[str]]:
    """The arguments for a dependency and a service with one refused behavior contract and one sound one."""
    base = tmp_path_factory.mktemp("half")
    store = _canonical_authority_store(base / "authority")
    contracts = {"coverage_judge": _undecided}
    core = sbd.write_product(base / "core", store, contracts=contracts).root
    service = _two_operations(base / "service", store)
    provider = shs.write_provider(base / "provider", store)
    argv = ["package-build", "--source-root", str(provider)]
    with contextlib.redirect_stdout(io.StringIO()):
        assert main([*argv, "--output-dir", str(base / "built")]) == 0
    package = ["--consumed-package", str(base / "built/package")]
    return {
        "dependency": ["--source-root", str(core)],
        "service": ["--source-root", str(service), *package],
    }


@pytest.mark.parametrize(
    ("kind", "command"),
    [
        ("service", "product-build"),
        ("service", "implementation-build"),
        ("service", "package-build"),
        ("dependency", "package-build"),
        ("dependency", "node-build"),
    ],
)
def test_a_partial_output_has_the_record_its_manifest_does_not_hold(
    half_refused, tmp_path, capsys, kind, command
):
    out = tmp_path / "out"
    capsys.readouterr()
    assert main([command, *half_refused[kind], "--output-dir", str(out)]) == 2
    report = yaml.safe_load(capsys.readouterr().out)
    stages = report["conformance_stages"]
    assert stages["fixtures"]["status"] == SCHEMA_UNBOUND
    assert "conformance_stages" not in report["partial"]
    written = yaml.safe_load((out / "partial" / PARTIAL_STAGES_FILE).read_text())
    assert (written["schema"], written["status"]) == (PARTIAL_STAGES_SCHEMA, "partial")
    model = yaml.safe_load((out / "partial/product-model.partial.yaml").read_text())
    manifest = model["model"]["product_manifest"]
    assert "compilation" not in manifest["conformance"]
    assert written["conformance_stages"] == {
        "product_ref": manifest["product"]["id"],
        "manifest_digest": manifest["manifest_digest"],
        **stages,
    }


@pytest.mark.parametrize(
    "command", ["implementation-build", "package-build", "node-build"]
)
def test_a_refusal_after_the_product_was_compiled_says_both_stages(
    roots, tmp_path, capsys, command
):
    """No partial output here: every contract is sound, and the target binding does not exist."""
    argv = [command, "--source-root", str(roots["dependency"])]
    argv += [
        "--output-dir",
        str(tmp_path / "out"),
        "--target-binding",
        "l9.binding/x@1",
    ]
    capsys.readouterr()
    assert main(argv) == 2
    report = yaml.safe_load(capsys.readouterr().out)
    assert "partial" not in report
    assert report["conformance_stages"]["fixtures"]["status"] == SCHEMA_UNBOUND


@pytest.mark.parametrize("command", ["product-build", "node-build"])
def test_nothing_but_both_stages_is_added_where_a_partial_output_is_obstructed(
    half_refused, tmp_path, capsys, command
):
    """product-build, and node-build that claims birth readiness, never reported the open declarations."""
    (tmp_path / "out").mkdir()
    (tmp_path / "out/partial").write_text("not a partial output")
    argv = [command, *half_refused["service"], "--output-dir", str(tmp_path / "out")]
    if command == "node-build":
        # A birth-ready claim takes no consumed package.
        at = argv.index("--consumed-package")
        argv[at : at + 2] = ["--birth-ready", "--source-revision", "a" * 40]
    capsys.readouterr()
    assert main(argv) == 2
    report = yaml.safe_load(capsys.readouterr().out)
    assert "behavior_contracts" in report["diagnostics"]
    assert set(report) == {
        "status",
        "typed_failure",
        "message",
        "diagnostics",
        "partial_obstacle",
        "conformance_stages",
    }
    assert report["conformance_stages"]["fixtures"]["status"] == SCHEMA_UNBOUND


@pytest.mark.parametrize("command", ["product-build", "package-build"])
def test_a_refusal_before_there_is_a_model_names_no_stage(
    roots, tmp_path, capsys, command
):
    lock = tmp_path / "elsewhere.yaml"
    lock.write_bytes((roots["dependency"] / "semantics.lock.yaml").read_bytes())
    argv = [command, "--source-root", str(roots["dependency"])]
    argv += ["--output-dir", str(tmp_path / "out"), "--authority-lock", str(lock)]
    capsys.readouterr()
    assert main(argv) == 2
    assert "conformance_stages" not in yaml.safe_load(capsys.readouterr().out)


# ── an older manifest ────────────────────────────────────────────────────────


def _older(manifest: dict[str, Any]) -> dict[str, Any]:
    """*manifest* as compilers up to 0.27.0 wrote it."""
    older = copy.deepcopy(manifest)
    older["conformance"]["compilation"] = {
        "fixtures": {
            "status": SCHEMA_UNBOUND,
            "fixture_ir_digest": None,
            "case_count": 0,
            "refusals": [],
        },
        "conformance": {
            "status": STAGE_12_NOT_COMPILED,
            "conformance_ir_digest": None,
            "cases": {"required": 0, "unresolved": 0},
            "unknowns": [],
        },
    }
    older["manifest_digest"] = manifest_self_digest(older)
    return older


def test_an_older_manifest_is_lowered_as_before_and_named_by_the_rules(roots):
    root = roots["dependency"]
    build = _product(root)
    older = _older(build.product_manifest)
    assert older["manifest_digest"] != build.product_manifest["manifest_digest"]
    assert closure_digest(older) == closure_digest(build.product_manifest)
    built = compile_implementation(
        replace(build, product_manifest=older),
        authority_lock_path=root / "semantics.lock.yaml",
        repository_path=root / "repository-spec.yaml",
        target_binding="l9.binding/python-dependency-package@2",
        binding_declared_ir=True,
    )
    assert built.realizable
    subject = built.implementation_ir["subject"]
    assert subject["manifest_digest"] == older["manifest_digest"]
    named = [v["detail"] for v in manifest_closure_violations(older)]
    assert named == [
        "$.closure_digest: absent although conformance.compilation is recorded",
        "$.conformance.compilation: records no fixture_ir_digest, conformance_ir_digest",
    ]

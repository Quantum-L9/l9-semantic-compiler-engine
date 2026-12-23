"""Birth closure (ADR-0007): conformance closure + birth requirements for every factory birth.

The positive path runs on the A10 State specimen (711da68: declared fixture cases, harness surface
and State-owned driver factory) with three test overlays on a temporary copy, never on the
specimen: the Gate registration coordinate (the modelled fix ``test_python_node`` uses), a
RepositorySpec ``repository_structure.conformance_driver`` declaration, and the ``deployment``
block State owns for the deploy artifacts (ADR-0009). The specimen bytes are evidence at 711da68
and stay immutable; the overlays are what State itself must declare. Nothing here executes State
code or the suite; the closure is input to l9-conformance, never a verdict.
"""

from __future__ import annotations

import copy
import hashlib
import json
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path

import pytest
import yaml
from locked_products import give_lock
from workflow_calculus_overlay import overlay_calculus_ref

from l9_semantic_compiler.engine.canonical import digest, digest_bytes
from l9_semantic_compiler.engine.errors import (
    InvalidSpec,
    OutputPathForbidden,
    UnsatisfiedPrecondition,
)
from l9_semantic_compiler.passes.birth_requirements import (
    NODE_BIRTH_CLASS,
    admission_candidates,
    birth_class,
    conformance_requirement,
)
from l9_semantic_compiler.product.birth_closure import (
    BINDING_REF,
    CLOSURE_SCHEMA,
    BirthClosureRefused,
    bound_schemas,
    clear_birth_closure,
    compile_birth_closure,
    write_birth_closure,
)

SPECIMEN_A10 = Path(__file__).parent / "specimens" / "l9-state-711da68"
F1 = Path(__file__).parent / "specimens" / "github-semantics-f1-v3.40.0" / "semantics"
DRIVER = "l9_state_conformance_harness.driver:create_driver"
BINDING = "l9.binding/python-gate-node@1"
REVISION = "711da68"
# State's own deploy declaration (ADR-0009): the database name is a product fact no other input
# determines, so State declares it rather than the compiler guessing it.
STATE_DEPLOYMENT = {
    "schema": "l9.node-deployment/v1",
    "owner_team": "l9-state",
    "secrets_project_slug": "l9-state",
    "environment": {"L9_STATE_MONGO_DATABASE": "l9_state"},
}
FACTORY_CLOSURE_KEYS = (
    "ir",
    "ir_digest",
    "fixture_ir",
    "suite_dir",
    "artifact_dir",
    "artifact_manifest",
    "artifact_manifest_digest",
    "source_revision",
)


def _state(
    tmp_path: Path, *, driver: str | None = DRIVER, final: bool | None = True
) -> dict:
    root = tmp_path / "l9-state"
    shutil.copytree(SPECIMEN_A10, root)
    give_lock(
        root, "state-711da68"
    )  # SCE-M2: the image installs what the product locks
    shutil.copytree(
        Path("authority/admitted/.github"), root / "authority/admitted/.github"
    )
    with tarfile.open(root / "source.tar.gz") as tar:
        tar.extractall(root, filter="data")
    overlay_calculus_ref(
        root / "workflow-spec.yaml"
    )  # G10: temporary copy only (tests/workflow_calculus_overlay.py)
    (root / "tests").mkdir(exist_ok=True)
    lock = yaml.safe_load(Path("semantics.lock.yaml").read_text())
    authority = {
        k: lock["authority"][k]
        for k in ("repository", "baseline_revision", "current_global_sources")
    }
    authority["effective_revision"] = (
        f"Quantum-L9/.github@{lock['authority']['baseline_revision']}"
    )
    (root / "semantics.lock.yaml").write_text(
        yaml.safe_dump(
            {"schema": lock["schema"], "authority": authority}, sort_keys=False
        )
    )
    topology_path, repository_path = (
        root / "product-topology.yaml",
        root / "repository-spec.yaml",
    )
    topology = yaml.safe_load(topology_path.read_text())
    topology["adapters"]["inbound"][0]["implementation_ref"] = (
        "src/l9_state/bindings/gate.py::bind_handlers"
    )
    if final is None:
        topology["conformance"].pop("final_conformance_required", None)
    else:
        topology["conformance"]["final_conformance_required"] = final
    raw = yaml.safe_dump(topology, sort_keys=False).encode()
    topology_path.write_bytes(raw)
    repository = yaml.safe_load(repository_path.read_text())
    repository["product_binding"]["topology"]["digest"] = (
        "sha256:" + hashlib.sha256(raw).hexdigest()
    )
    repository["deployment"] = copy.deepcopy(STATE_DEPLOYMENT)
    if driver is not None:
        repository["repository_structure"]["conformance_driver"] = driver
    repository_path.write_text(yaml.safe_dump(repository, sort_keys=False))
    return {
        "topology_path": topology_path,
        "repository_path": repository_path,
        "workflow_path": root / "workflow-spec.yaml",
        "authority_lock_path": root / "semantics.lock.yaml",
        "target_binding": BINDING,
    }


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    args = _state(tmp_path_factory.mktemp("bc"))
    return args, compile_birth_closure(source_revision=REVISION, **args)


# ── birth requirements (pure) ────────────────────────────────────────────────


def _topology(**conformance) -> dict:
    return {
        "product": {
            "id": "p",
            "kind": "node",
            "archetype_ref": "l9.node-archetype/authoritative-state@1",
        },
        "conformance": {"profile_refs": [], **conformance},
    }


def test_conformance_is_required_only_by_the_products_final_conformance_declaration():
    assert conformance_requirement(_topology(final_conformance_required=True))[
        "required"
    ]
    assert not conformance_requirement(_topology(final_conformance_required=False))[
        "required"
    ]
    assert not conformance_requirement(_topology())["required"]
    with pytest.raises(InvalidSpec):
        conformance_requirement(_topology(final_conformance_required="yes"))


def test_node_birth_class_defaults_to_org_seeded_self_governed_and_the_product_may_override():
    assert birth_class(_topology(), {}) == {
        "value": NODE_BIRTH_CLASS,
        "basis": "product-topology: product.kind=node",
    }
    assert (
        birth_class(_topology(), {"repository": {"birth_class": "self_governed"}})[
            "value"
        ]
        == "self_governed"
    )
    with pytest.raises(InvalidSpec):
        birth_class(_topology(), {"repository": {"birth_class": "Not A Class"}})


def test_a_non_node_product_without_a_declared_class_is_a_typed_unknown_never_a_default():
    topology = _topology()
    topology["product"]["kind"] = "dependency"
    result = birth_class(topology, {})
    assert result["value"] is None
    assert result["unknown"]["kind"] == "birth_class_undeclared"


def test_admission_candidates_name_a_profile_only_where_the_product_declares_one():
    topology = _topology(required_classes=["core", "adapter"])
    topology["unknowns"] = {
        "non_material": [
            {
                "id": "PROFILES",
                "decided_profile_identities": {
                    "by_class": {"core": "l9.fixture-profile/x-core@1"}
                },
            }
        ]
    }
    core, adapter = admission_candidates(topology)
    assert core["profile_ref"] == "l9.fixture-profile/x-core@1"
    assert core["unknown"] is None and not core["bound_in_profile_refs"]
    assert core["scope"] == {
        "product_kind": "node",
        "archetype_ref": "l9.node-archetype/authoritative-state@1",
    }
    assert adapter["profile_ref"] is None
    assert adapter["unknown"]["kind"] == "fixture_profile_identity_undeclared"


def test_conflicting_profile_decisions_for_one_class_are_refused():
    topology = _topology(required_classes=["core"])
    topology["unknowns"] = {
        "non_material": [
            {"id": "A", "decided_profile_identities": {"by_class": {"core": "a@1"}}},
            {"id": "B", "decided_profile_identities": {"by_class": {"core": "b@1"}}},
        ]
    }
    with pytest.raises(InvalidSpec):
        admission_candidates(topology)


# ── schema binding ───────────────────────────────────────────────────────────


def test_bound_schemas_are_the_v3_40_0_candidate_bytes_and_are_recorded_as_not_admitted():
    binding, schemas = bound_schemas()
    assert binding["binding_ref"] == BINDING_REF
    assert binding["authority_status"] == "candidate_not_admitted"
    base = Path("src/l9_semantic_compiler/resources/conformance")
    for key, schema in schemas.items():
        assert schema == yaml.safe_load((F1 / f"{key}.schema.yaml").read_text())
        raw = (base / binding["schemas"][key]["path"]).read_bytes()
        blob = hashlib.sha1(b"blob %d\0" % len(raw) + raw, usedforsecurity=False)
        assert blob.hexdigest() == binding["schemas"][key]["git_blob_sha1"], key


def test_altered_schema_bytes_are_refused(tmp_path, monkeypatch):
    from importlib import resources as importlib_resources

    package = tmp_path / "l9_semantic_compiler"
    shutil.copytree(Path("src/l9_semantic_compiler/resources"), package / "resources")
    target = package / "resources/conformance/fixture_ir.schema.yaml"
    target.write_bytes(target.read_bytes() + b"\n# altered\n")
    monkeypatch.setattr(importlib_resources, "files", lambda _name: package)
    with pytest.raises(UnsatisfiedPrecondition, match="do not match"):
        bound_schemas()


# ── the closure ──────────────────────────────────────────────────────────────


def test_a_required_closure_carries_every_input_the_factory_and_runner_bind(built):
    _, build = built
    closure = json.loads(build.files["closure.json"])
    assert closure["schema"] == CLOSURE_SCHEMA
    for key in FACTORY_CLOSURE_KEYS:
        assert isinstance(closure[key], str) and closure[key], key
    assert closure["source_revision"] == REVISION
    assert closure["ir_digest"] == digest_bytes(build.files[closure["ir"]])
    ir = json.loads(build.files[closure["ir"]])
    assert ir["schema"] == "l9.conformance-ir/v1"
    assert (
        digest(json.loads(build.files[closure["fixture_ir"]]))
        == closure["fixture_ir_digest"]
    )
    assert closure["fixture_ir_digest"] == ir["subject"]["fixture_ir_digest"]
    suite = {f"suite/{f['path']}": f["sha256"] for f in closure["suite_files"]}
    assert suite == {
        k: digest_bytes(v) for k, v in build.files.items() if k.startswith("suite/")
    }
    assert closure["artifact_manifest_digest"] == build.node.receipt["output"]["digest"]
    assert closure["artifact_manifest_digest"] == digest(build.node.manifest)
    assert closure["driver_factory"]["driver"] == DRIVER
    assert closure["authority_status"] == "candidate_not_admitted"
    assert closure["schema_binding"]["binding_ref"] == BINDING_REF


def test_the_requirements_record_class_requirement_and_one_candidate_per_required_class(
    built,
):
    _, build = built
    req = build.requirements
    assert req["birth_class"]["value"] == NODE_BIRTH_CLASS
    assert req["conformance"]["required"] is True
    assert [
        c["conformance_class"] for c in req["conformance"]["admission_candidates"]
    ] == req["conformance"]["required_classes"]
    assert req["conformance"]["closure"] == "conformance/closure.json"


def test_the_closure_is_byte_deterministic(built, tmp_path):
    args, build = built
    again = compile_birth_closure(source_revision=REVISION, **_state(tmp_path))
    assert again.files == build.files
    assert again.requirements == build.requirements


def test_written_closure_lays_out_the_node_artifact_the_manifest_names(built, tmp_path):
    args, build = built
    out = tmp_path / "out"
    write_birth_closure(build, out, product_root=Path(args["repository_path"]).parent)
    closure = json.loads((out / "conformance/closure.json").read_text())
    node = out / "conformance" / closure["artifact_dir"]
    assert (out / "conformance" / closure["artifact_manifest"]).is_file()
    assert (node / "evidence/compilation-receipt.yaml").is_file()
    for entry in build.node.manifest["generated"]:
        assert (node / entry["path"]).is_file()
    assert (
        json.loads((out / "birth-requirements.json").read_text()) == build.requirements
    )


def test_an_undeclared_driver_refuses_the_closure_and_names_the_field(tmp_path):
    with pytest.raises(BirthClosureRefused) as exc:
        compile_birth_closure(source_revision=REVISION, **_state(tmp_path, driver=None))
    codes = {r["code"] for r in exc.value.diagnostics["refusals"]}
    assert "conformance_driver_not_declared" in codes


def test_a_missing_source_revision_refuses_a_required_closure(tmp_path):
    with pytest.raises(BirthClosureRefused) as exc:
        compile_birth_closure(source_revision=None, **_state(tmp_path))
    codes = {r["code"] for r in exc.value.diagnostics["refusals"]}
    assert codes == {"source_revision_not_supplied"}


def test_an_unbuildable_node_artifact_refuses_the_closure(tmp_path):
    args = _state(tmp_path)
    topology = yaml.safe_load(args["topology_path"].read_text())
    topology["adapters"]["inbound"][0]["implementation_ref"] = (
        "src/l9_state/bindings/gate.py"
    )
    raw = yaml.safe_dump(topology, sort_keys=False).encode()
    args["topology_path"].write_bytes(raw)
    repository = yaml.safe_load(args["repository_path"].read_text())
    repository["product_binding"]["topology"]["digest"] = (
        "sha256:" + hashlib.sha256(raw).hexdigest()
    )
    args["repository_path"].write_text(yaml.safe_dump(repository, sort_keys=False))
    with pytest.raises(BirthClosureRefused) as exc:
        compile_birth_closure(source_revision=REVISION, **args)
    assert any(r["stage"] == "node" for r in exc.value.diagnostics["refusals"])


def test_a_product_that_does_not_require_conformance_gets_requirements_and_no_closure(
    tmp_path,
):
    build = compile_birth_closure(source_revision=None, **_state(tmp_path, final=False))
    assert build.files == {} and build.node is None
    assert build.requirements["conformance"]["required"] is False
    assert build.requirements["conformance"]["closure"] is None


def _cli(*argv: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-m", "l9_semantic_compiler", *argv],
        capture_output=True,
        text=True,
        check=False,
        env={"PYTHONPATH": str(Path("src").resolve()), "PATH": "/usr/bin:/bin"},
    )


def _cli_args(args: dict, out: Path) -> list[str]:
    return [
        "birth-closure",
        "--output-dir",
        str(out),
        "--topology",
        str(args["topology_path"]),
        "--repository-spec",
        str(args["repository_path"]),
        "--workflow-spec",
        str(args["workflow_path"]),
        "--authority-lock",
        str(args["authority_lock_path"]),
        "--target-binding",
        BINDING,
    ]


def test_cli_refusal_exits_2_and_removes_a_previous_closure(tmp_path):
    good = _state(tmp_path / "good")
    out = tmp_path / "out"
    ok = _cli(*_cli_args(good, out), "--source-revision", REVISION)
    assert ok.returncode == 0, ok.stdout + ok.stderr
    assert yaml.safe_load(ok.stdout)["status"] == "closure_compiled"
    assert (out / "conformance/closure.json").is_file()
    bad = _state(tmp_path / "bad", driver=None)
    refused = _cli(*_cli_args(bad, out), "--source-revision", REVISION)
    assert refused.returncode == 2
    assert yaml.safe_load(refused.stdout)["status"] == "refused"
    assert not (out / "conformance").exists()
    assert not (out / "birth-requirements.json").exists()


def test_cli_refuses_output_inside_the_product_source_tree(tmp_path):
    args = _state(tmp_path)
    inside = Path(args["repository_path"]).parent / "build"
    result = _cli(*_cli_args(args, inside), "--source-revision", REVISION)
    assert result.returncode == 2
    assert "OUTPUT_PATH_FORBIDDEN" in result.stdout


@pytest.mark.parametrize("command", ["birth-closure", "node-build"])
@pytest.mark.parametrize(
    "source",
    ["conformance", "conformance/node", "birth-package", "birth-requirements.json"],
)
def test_no_command_deletes_product_source_it_finds_in_its_output(
    tmp_path, command, source
):
    """Clearing earlier evidence removes whole directories; product source is never in one."""
    out = tmp_path / "out"
    root = out / source
    root.mkdir(parents=True)
    (root / "repository-spec.yaml").write_text("schema: any\n")
    (root / "src").mkdir()
    (root / "src/kept.py").write_text("KEPT = 1\n")
    # Evidence of an earlier run in an entry that does not meet the source is still cleared.
    entry = source.split("/")[0]
    stale = next(
        out / name / "stale.json"
        for name in ("conformance", "birth-package")
        if name != entry
    )
    stale.parent.mkdir()
    stale.write_text("{}\n")
    done = _cli(command, "--source-root", str(root), "--output-dir", str(out))
    assert done.returncode == 2, done.stdout + done.stderr
    report = yaml.safe_load(done.stdout)
    assert report["typed_failure"].endswith("OUTPUT_PATH_FORBIDDEN")
    assert report["diagnostics"]["meets_source_root"] == [entry]
    assert (root / "src/kept.py").read_text() == "KEPT = 1\n"
    assert (root / "repository-spec.yaml").is_file()
    assert not stale.exists()


def test_an_input_inside_a_cleared_directory_is_not_deleted(tmp_path):
    out = tmp_path / "out"
    held = out / "conformance/product-topology.yaml"
    held.parent.mkdir(parents=True)
    held.write_text("schema: any\n")
    product = tmp_path / "product"
    product.mkdir()
    done = _cli(
        "birth-closure",
        "--topology",
        str(held),
        "--repository-spec",
        str(product / "repository-spec.yaml"),
        "--output-dir",
        str(out),
    )
    assert done.returncode == 2
    assert "OUTPUT_PATH_FORBIDDEN" in done.stdout
    assert held.is_file()


@pytest.mark.parametrize("name", ["conformance", "birth-package"])
def test_the_writer_refuses_before_it_removes_anything(tmp_path, name):
    root = tmp_path / name
    root.mkdir()
    (root / "kept.py").write_text("KEPT = 1\n")
    with pytest.raises(OutputPathForbidden):
        clear_birth_closure(tmp_path, product_root=root)
    assert (root / "kept.py").is_file()

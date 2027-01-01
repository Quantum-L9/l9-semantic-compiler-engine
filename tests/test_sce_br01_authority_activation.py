"""SCE-BEHAVIORAL-REALIZATION-01 C1: pinned but inert authority becomes active (docs/adr/0015).

What these tests hold:

* a freshly generated product lock carries the two stage-profile catalogs, so every stage is judged
  under the solver the admitted profile projects, and a lock derived before the catalogs existed
  keeps verifying and compiling exactly as it did, with every stage ``profile_unresolved``;
* a partial, tampered or mixed-revision stage catalog is refused, never half-read;
* a mandatory stage ``fail`` blocks ``resolved`` on its own; an ``unknown`` never does;
* every prior pin replays the bytes it produced at 877e3758, before the activation;
* no emitted closure changes the authority status it carries, and the true admission state of the
  packaged schemas and of the assumed bundle is recorded where nothing emits it.
"""

from __future__ import annotations

import copy
import hashlib
import shutil
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
import synthetic_dependency_product as sdp
import test_birth_closure as tbc
import yaml
from test_authority_pin_move_v3_47 import _replay_lock, _semantics_blobs
from test_product import (
    _CANONICAL_AUTHORITY_REVISION,
    _CANONICAL_GIT_OBJECTS,
    _canonical_authority_store,
    _derived_state,
    _edit_derived_lock,
    _lock_failures,
)

from l9_semantic_compiler.cli import main
from l9_semantic_compiler.engine.canonical import digest
from l9_semantic_compiler.engine.errors import InvalidSpec
from l9_semantic_compiler.engine.solver_profile import (
    COMPILATION_PROFILES,
    COMPILATION_PROFILES_AT_1A98AA83,
    FAIL,
    PASS,
    PROFILE_UNRESOLVED,
    SOLVER_CATALOG,
    UNKNOWN,
    verdict,
)
from l9_semantic_compiler.product import birth_closure as bc
from l9_semantic_compiler.product import stage_validation
from l9_semantic_compiler.product.compiler import (
    _git_blob_sha,
    _pinned_catalog,
    compile_product,
)

ROOT = Path(__file__).resolve().parents[1]
STAGE_CATALOGS = (COMPILATION_PROFILES, SOLVER_CATALOG)
PRIOR_PIN = "88f6f96c2c1d7b61d7be3ede05df603f2174110b"
CONFORMANCE = ROOT / "src/l9_semantic_compiler/resources/conformance"
BUNDLE = ROOT / "authority/admitted/semantic-compiler-foundation"


def _drop_stage_catalogs(lock: dict[str, Any]) -> None:
    for name in STAGE_CATALOGS:
        del lock["authority"]["current_global_sources"][name]


def _source(lock: dict[str, Any], name: str) -> dict[str, Any]:
    source: dict[str, Any] = lock["authority"]["current_global_sources"][name]
    return source


def _without_authority_root(args: dict[str, Any]) -> dict[str, Any]:
    """The lock consumed directly, as a caller with no .github store consumes it."""
    return {k: v for k, v in args.items() if k != "authority_root"}


# ── a fresh product lock resolves the stage profile; an older one is unchanged ────────────────


def test_a_fresh_product_lock_resolves_the_stage_profile_and_an_older_lock_is_unchanged(
    tmp_path,
):
    args = _derived_state(tmp_path)
    lock = yaml.safe_load(Path(args["authority_lock_path"]).read_text())
    for name in STAGE_CATALOGS:
        # The derived entry shape: no sha256 field; the bytes are checked against the pinned one.
        assert set(_source(lock, name)) == {
            "blob_sha",
            "path",
            "semantic_digest",
            "source_revision",
        }
    assert _lock_failures(args) == []
    fresh = compile_product(**args)
    by_stage = {v.stage_id: v for v in fresh.stage_verdicts}
    assert fresh.stage_qualification["profile_resolved"] is True
    assert PROFILE_UNRESOLVED not in {v.unknown_reason for v in fresh.stage_verdicts}
    assert all(
        v.validator_or_solver_ref and v.validation_profile_or_ruleset_digest
        for v in fresh.stage_verdicts
    )
    assert by_stage["product_topology"].result == PASS
    assert by_stage["global_baseline"].result == PASS
    # Nothing decides these stages yet: explicit unknowns, so the build is not qualified.
    assert by_stage["laws"].result == by_stage["provider_bindings"].result == UNKNOWN
    assert fresh.stage_qualification["qualified"] is False

    _edit_derived_lock(args, _drop_stage_catalogs)
    assert _lock_failures(args) == []
    older = compile_product(**args)
    assert {(v.result, v.unknown_reason) for v in older.stage_verdicts} == {
        (UNKNOWN, PROFILE_UNRESOLVED)
    }
    assert older.stage_qualification["profile_resolved"] is False
    # The verdicts are evidence beside the build: both locks give the same product.
    assert older.product_manifest == fresh.product_manifest
    assert (older.resolved, older.unresolved) == (fresh.resolved, fresh.unresolved)


@pytest.mark.parametrize("name", STAGE_CATALOGS)
def test_half_a_stage_profile_is_refused(tmp_path, name):
    args = _derived_state(tmp_path)
    _edit_derived_lock(
        args, lambda lock: lock["authority"]["current_global_sources"].pop(name)
    )
    failure = f"optional_source_group_incomplete:{name}"
    assert _lock_failures(args) == [failure]
    build = compile_product(**args)
    assert build.resolved is False
    assert f"authority_lock:{failure}" in build.unresolved


def _tamper_bytes(args: dict[str, Any]) -> None:
    lock_path = Path(args["authority_lock_path"])
    source = _source(yaml.safe_load(lock_path.read_text()), SOLVER_CATALOG)
    path = lock_path.parent / source["path"]
    path.write_bytes(path.read_bytes() + b"\n# drift\n")


def _tamper_coordinate(args: dict[str, Any]) -> None:
    _edit_derived_lock(
        args, lambda lock: _source(lock, SOLVER_CATALOG).update(blob_sha="0" * 40)
    )


def _tamper_sha256(args: dict[str, Any]) -> None:
    _edit_derived_lock(
        args, lambda lock: _source(lock, SOLVER_CATALOG).update(sha256="0" * 64)
    )


def _replay_profiles(args: dict[str, Any], lock: dict[str, Any]) -> None:
    """Give the derived lock the compilation profiles of the replay revisions (docs/adr/0022)."""
    _, blob_sha, semantic_digest, _ = COMPILATION_PROFILES_AT_1A98AA83
    source = _source(lock, COMPILATION_PROFILES)
    source.update(blob_sha=blob_sha, semantic_digest=semantic_digest)
    kept = ROOT / "authority/replay/1a98aa83" / COMPILATION_PROFILES
    target = Path(args["authority_lock_path"]).parent / source["path"]
    target.write_bytes(kept.read_bytes())


def _mix_revisions(args: dict[str, Any]) -> None:
    # Both catalogs coherent at the prior pin, beside current siblings.
    def relabel(lock: dict[str, Any]) -> None:
        _replay_profiles(args, lock)
        for name in STAGE_CATALOGS:
            _source(lock, name)["source_revision"] = PRIOR_PIN

    _edit_derived_lock(args, relabel)


@pytest.mark.parametrize(
    ("tamper", "failure", "problem"),
    [
        (
            _tamper_bytes,
            f"source_not_admitted_canonical:{SOLVER_CATALOG}",
            "catalog_bytes_differ_from_the_pin",
        ),
        (
            _tamper_coordinate,
            f"source_coordinates:{SOLVER_CATALOG}",
            "catalog_coordinates_differ_from_the_compiler_pin",
        ),
        (
            _tamper_sha256,
            f"source_shape:{SOLVER_CATALOG}",
            "catalog_coordinates_differ_from_the_compiler_pin",
        ),
        (
            _mix_revisions,
            "source_revision_incoherent_or_not_current",
            "lock_sources_are_bound_at_mixed_revisions",
        ),
    ],
    ids=["bytes", "coordinate", "sha256", "mixed_revisions"],
)
def test_a_tampered_or_mixed_stage_catalog_is_refused_on_both_lock_paths(
    tmp_path,
    tamper: Callable[[dict[str, Any]], None],
    failure: str,
    problem: str,
):
    args = _derived_state(tmp_path)
    tamper(args)
    # With the authority store the lock itself is refused.
    assert failure in _lock_failures(args)
    assert compile_product(**args).resolved is False
    # Without it, no stage profile is taken from the lock and the build stays unresolved.
    build = compile_product(**_without_authority_root(args))
    assert build.resolved is False
    assert {v.unknown_reason for v in build.stage_verdicts} == {PROFILE_UNRESOLVED}
    # The loader itself names the reason (compile_product drops a mislabelled lock before it).
    lock_path = Path(args["authority_lock_path"])
    registry = stage_validation.registry_from_lock(
        yaml.safe_load(lock_path.read_text()), lock_path.parent
    )
    assert registry.profile is None
    assert registry.unresolved_reason["diagnostics"]["problem"] == problem


# ── a mandatory fail blocks; an unknown does not ──────────────────────────────────────────────


@pytest.fixture(scope="module")
def resolved_product(tmp_path_factory) -> dict[str, Any]:
    """A committed synthetic dependency whose own gates all pass, under a fresh derived lock."""
    base = tmp_path_factory.mktemp("resolved")
    (base / "store").mkdir()
    store = _canonical_authority_store(base / "store")
    product = sdp.write_product(base, store)
    return {
        "topology_path": product.root / "product-topology.yaml",
        "repository_path": product.root / "repository-spec.yaml",
        "workflow_path": product.root / "workflow-spec.yaml",
        "authority_lock_path": product.root / "semantics.lock.yaml",
        "contract_catalog_path": product.root / "contracts/compiler-core.yaml",
        "authority_root": store,
    }


def test_mandatory_unknown_stages_leave_a_product_resolved(resolved_product):
    build = compile_product(**resolved_product)
    assert build.resolved is True and build.unresolved == ()
    qualification = build.stage_qualification
    assert qualification["profile_resolved"] is True
    assert qualification["blocking_stages"] == []
    unknown = {entry["stage_id"] for entry in qualification["not_qualified"]}
    assert {"laws", "requirement_resolution"} <= unknown
    # The product states no provider: that stage is neither unknown nor a pass (docs/adr/0027).
    assert "provider_bindings" in qualification["not_applicable"]
    assert "provider_bindings" not in unknown
    assert qualification["qualified"] is False


def test_a_mandatory_stage_fail_alone_blocks_resolved(resolved_product, monkeypatch):
    # Every gate check still passes; only the Stage 10 validator reports fail.
    monkeypatch.setitem(
        stage_validation._VALIDATORS,
        "ports",
        lambda solver, subject: verdict(solver, FAIL, {"detail": "synthetic"}),
    )
    build = compile_product(**resolved_product)
    assert all(build.product_manifest["resolved_manifest_gate"].values())
    assert build.resolved is False
    assert build.unresolved == ("stage_verdict:ports",)
    assert build.stage_qualification["blocking_stages"] == ["ports"]


def _damage_bytes(path: Path, sources: dict[str, Any], name: str) -> None:
    file = path.parent / sources[name]["path"]
    file.write_bytes(file.read_bytes() + b"\n")


def _remove_file(path: Path, sources: dict[str, Any], name: str) -> None:
    (path.parent / sources[name]["path"]).unlink()


def _wrong_blob(path: Path, sources: dict[str, Any], name: str) -> None:
    sources[name]["blob_sha"] = "0" * 40


def _not_a_mapping(path: Path, sources: dict[str, Any], name: str) -> None:
    sources[name] = "authority/" + name


def _integer_path(path: Path, sources: dict[str, Any], name: str) -> None:
    sources[name]["path"] = 7


def _drop_entry(path: Path, sources: dict[str, Any], name: str) -> None:
    del sources[name]


def _damaged_product(
    resolved_product: dict[str, Any], base: Path, name: str, damage: Callable[..., None]
) -> dict[str, Any]:
    """A copy of the resolved product, read without an authority store, one stage catalog damaged."""
    source = Path(resolved_product["topology_path"]).parent
    root = base / "product"
    shutil.copytree(source, root)
    args = {
        key: root / Path(value).relative_to(source)
        for key, value in _without_authority_root(resolved_product).items()
    }
    lock_path = args["authority_lock_path"]
    lock = yaml.safe_load(lock_path.read_text())
    damage(lock_path, lock["authority"]["current_global_sources"], name)
    lock_path.write_text(yaml.safe_dump(lock, sort_keys=True))
    return args


@pytest.mark.parametrize("name", STAGE_CATALOGS)
@pytest.mark.parametrize(
    ("damage", "problem"),
    [
        (_damage_bytes, "catalog_bytes_differ_from_the_pin"),
        (_remove_file, "catalog_bytes_unreadable"),
        (_wrong_blob, "catalog_coordinates_differ_from_the_compiler_pin"),
        (_integer_path, "catalog_path_missing"),
        (_drop_entry, "catalog_not_pinned_in_lock"),
    ],
)
def test_a_named_stage_catalog_that_does_not_load_leaves_the_product_unresolved(
    resolved_product, tmp_path, name, damage, problem
):
    # Without a stage profile no stage is mandatory, so a damaged lock would switch enforcement off.
    args = _damaged_product(resolved_product, tmp_path, name, damage)
    build = compile_product(**args)
    assert build.resolved is False
    assert f"stage_profile:{name}:{problem}" in build.unresolved


def test_a_stage_catalog_entry_that_is_no_mapping_makes_the_lock_invalid(
    resolved_product, tmp_path
):
    args = _damaged_product(resolved_product, tmp_path, SOLVER_CATALOG, _not_a_mapping)
    with pytest.raises(InvalidSpec) as refused:
        compile_product(**args)
    assert refused.value.diagnostics["fields"] == [
        f"authority.current_global_sources.{SOLVER_CATALOG}"
    ]


def test_a_lock_that_names_no_stage_catalog_compiles_as_before(
    resolved_product, tmp_path
):
    def drop_both(path: Path, sources: dict[str, Any], name: str) -> None:
        for catalog in STAGE_CATALOGS:
            del sources[catalog]

    args = _damaged_product(resolved_product, tmp_path, SOLVER_CATALOG, drop_both)
    build = compile_product(**args)
    assert build.resolved is True and build.unresolved == ()
    assert build.stage_qualification["profile_resolved"] is False


@pytest.mark.parametrize(
    ("revision", "resolves"),
    [(PRIOR_PIN, True), ("575ed15e534530ae9f94af3b50fbdd37a12535dc", False)],
)
def test_the_stage_loader_replays_only_the_prior_pin_with_its_own_bytes(
    tmp_path, revision, resolves
):
    args = _derived_state(tmp_path)

    def relabel(lock: dict[str, Any]) -> None:
        _replay_profiles(args, lock)
        for source in lock["authority"]["current_global_sources"].values():
            source["source_revision"] = revision

    _edit_derived_lock(args, relabel)
    lock_path = Path(args["authority_lock_path"])
    lock = yaml.safe_load(lock_path.read_text())
    registry = stage_validation.registry_from_lock(lock, lock_path.parent)
    assert (registry.profile is not None) is resolves
    # The canonical reader resolves neither catalog at a replay revision.
    for name in STAGE_CATALOGS:
        assert _pinned_catalog(lock, lock_path.parent, name) is None


def test_product_build_reports_whether_the_build_is_qualified(
    resolved_product, tmp_path, capsys
):
    def drop_both(path: Path, sources: dict[str, Any], name: str) -> None:
        for catalog in STAGE_CATALOGS:
            del sources[catalog]

    def report(args: dict[str, Any], out: Path) -> dict[str, Any]:
        argv = ["product-build", "--output-dir", str(out)]
        for flag, key in (
            ("--topology", "topology_path"),
            ("--repository-spec", "repository_path"),
            ("--workflow-spec", "workflow_path"),
            ("--authority-lock", "authority_lock_path"),
            ("--contract-catalog", "contract_catalog_path"),
        ):
            argv += [flag, str(args[key])]
        assert main(argv) == 0
        printed: dict[str, Any] = yaml.safe_load(capsys.readouterr().out)
        return printed

    fresh = report(_without_authority_root(resolved_product), tmp_path / "fresh")
    assert fresh["resolved"] is True
    assert fresh["stage_qualification"]["profile_resolved"] is True
    assert fresh["stage_qualification"]["qualified"] is False
    assert fresh["stage_qualification"]["not_qualified"]
    older = _damaged_product(resolved_product, tmp_path, SOLVER_CATALOG, drop_both)
    without = report(older, tmp_path / "older")
    assert without["resolved"] is True
    assert without["stage_qualification"]["profile_resolved"] is False


def test_a_missing_hard_constraint_is_named_once(resolved_product, tmp_path):
    # Stage 4 reports hard_requirements_resolved under the narrower name
    # hard_requirements_declared, so the one failure used to be listed twice, the second time as
    # stage_verdict:requirement_resolution. Unreachable while every stage was profile_unresolved.
    root = tmp_path / "product"
    shutil.copytree(Path(resolved_product["topology_path"]).parent, root)
    topology_path = root / "product-topology.yaml"
    topology = yaml.safe_load(topology_path.read_text())
    topology["requirements"]["hard_constraints"] = []
    topology_path.write_text(yaml.safe_dump(topology, sort_keys=False))
    args = {
        key: root
        / Path(value).relative_to(Path(resolved_product["topology_path"]).parent)
        for key, value in resolved_product.items()
        if key != "authority_root"
    }
    build = compile_product(**args, authority_root=resolved_product["authority_root"])
    assert "requirement_resolution" in build.stage_qualification["blocking_stages"]
    named = [e for e in build.unresolved if "requirement" in str(e)]
    assert named == ["resolved_manifest_gate:hard_requirements_resolved"]


# ── every prior pin replays unchanged ─────────────────────────────────────────────────────────

# State specimen l9-state-711da68 compiled under a lock coherent at each prior pin. The value is the
# digest of the ProductManifest without its own digest and the compiler version, recorded by running
# `_replayed_manifest` on the tree of 877e3758, before this change.
REPLAYED_MANIFESTS = {
    "dcd9d0092740756c19ac681d399bd438409bdc52": "sha256:ee8ef079cf7eee1396c1108cd4af22211899008d5aa98c7b11c4f62de3a41d76",
    "acbd296b0714d83000e4262c737e4aa34ace32d3": "sha256:df7b098650ecd45ff4a1f919bb104764deb06f9ca11660363039317710fa8ebe",
    "95015fcb19fa5125073d38b1f706088676853598": "sha256:bfae7c9b9873b8540ccfa0beb8248ed401f10caa241c9e2fd1a0328a7d110b62",
    "575ed15e534530ae9f94af3b50fbdd37a12535dc": "sha256:7a8467418d1f8b838075bee2cf6185e52a510bb7dffc5a6a3794f7d3defa370b",
    PRIOR_PIN: "sha256:87fdfff33f0d5ed6827a8c04740896077014411cbd664cff25346cb56ff9007a",
}


def _replayed_manifest(base: Path, revision: str) -> tuple[Any, str]:
    args: dict[str, Any] = tbc._state(base)
    root = Path(args["topology_path"]).parent
    shutil.copytree("authority/replay", root / "authority/replay")
    replayed = _replay_lock(revision)
    lock = {
        "schema": replayed["schema"],
        "authority": {
            "repository": "Quantum-L9/.github",
            "baseline_revision": revision,
            "effective_revision": f"Quantum-L9/.github@{revision}",
            "current_global_sources": replayed["authority"]["current_global_sources"],
        },
    }
    Path(args["authority_lock_path"]).write_text(yaml.safe_dump(lock))
    del args["target_binding"]
    build = compile_product(**args)
    manifest = copy.deepcopy(build.product_manifest)
    del manifest["manifest_digest"]
    del manifest["compiler"]["compiler_version"]
    # The record stood in the manifest when these values were taken, with a null for each digest
    # (CORE-COMPILATION). It is put back, so they still show that nothing else of a replay changed.
    assert "compilation" not in manifest["conformance"]
    record = copy.deepcopy(dict(build.conformance_stages))
    record["fixtures"]["fixture_ir_digest"] = None
    record["conformance"]["conformance_ir_digest"] = None
    manifest["conformance"]["compilation"] = record
    return build, digest(manifest)


@pytest.mark.parametrize("revision", sorted(REPLAYED_MANIFESTS))
def test_a_prior_pin_replays_what_it_produced_before_the_activation(tmp_path, revision):
    build, observed = _replayed_manifest(tmp_path, revision)
    assert observed == REPLAYED_MANIFESTS[revision]
    # A lock at a prior pin names no stage catalog, and says so.
    assert {v.unknown_reason for v in build.stage_verdicts} == {PROFILE_UNRESOLVED}
    assert build.stage_qualification["blocking_stages"] == []


# ── closures keep their status; the admission state is recorded beside them ───────────────────


def test_every_emitted_closure_keeps_the_one_status_the_runner_interprets():
    # l9-conformance (l9_conformance/closure.py) maps exactly one value,
    # AUTHORITY_STATUS = {"candidate_not_admitted": False}, and raises ClosureRefused for any other,
    # and for a schema_binding.authority_status that differs from the closure's. "admitted" here
    # would make the runner refuse every Node and Dependency closure, although the three schemas are
    # admitted. The runner must accept a new value before this one can change.
    binding, _ = bc.bound_schemas()
    for v2 in (False, True):
        emitted = bc._schema_bindings(binding, fixture_ir_v2=v2, harness_surface_v2=v2)
        assert emitted["authority_status"] == "candidate_not_admitted"
        assert emitted["source"] == {
            "repository": "Quantum-L9/.github",
            "revision": "41df652bdbe6071feed06e8c21fdf1f4230bf38e",
            "release": "v3.40.0",
            "release_status": "ADDITIVE SUCCESSOR CANDIDATE",
        }
        for key in ("fixture_ir", "conformance_ir", "harness_surface"):
            # The runner reads these two; an entry may say more about its schema.
            assert {"ref", "digest"} <= set(emitted["schemas"][key])
        assert "schema_admission" not in yaml.safe_dump(emitted)
        assert "ADR-041" not in yaml.safe_dump(emitted)


def test_the_binding_records_the_admission_of_exactly_its_three_schemas():
    binding = yaml.safe_load((CONFORMANCE / "BINDING.yaml").read_text())
    record = binding["schema_admission"]
    assert record["authority_status"] == "admitted"
    assert (record["release"], record["pull_request"]) == ("v3.44.0", "275")
    assert "ADR-041" in record["decision_record"]["path"]
    assert record["schemas"] == sorted(binding["schemas"])
    at_pin = _semantics_blobs(_CANONICAL_GIT_OBJECTS, _CANONICAL_AUTHORITY_REVISION)
    for pin in binding["schemas"].values():
        raw = (CONFORMANCE / pin["path"]).read_bytes()
        assert _git_blob_sha(raw) == pin["git_blob_sha1"]
        assert f"sha256:{hashlib.sha256(raw).hexdigest()}" == pin["digest"]
        # The admitted revision still carries these exact bytes.
        assert at_pin[Path(pin["source_path"]).name] == pin["git_blob_sha1"]


def test_the_assumed_bundle_records_what_is_admitted_and_what_is_still_assumed():
    state = yaml.safe_load((BUNDLE / "ADMISSION_STATE.yaml").read_text())
    assert state["authority"]["revision"] == _CANONICAL_AUTHORITY_REVISION
    at_pin = _semantics_blobs(_CANONICAL_GIT_OBJECTS, _CANONICAL_AUTHORITY_REVISION)
    admitted = {Path(e["file"]).name: e for e in state["admitted_byte_identical"]}
    assumed = {
        Path(e["file"]).name: e for group in state["assumed"] for e in group["files"]
    }
    assert all(group["owner"] == "Quantum-L9/.github" for group in state["assumed"])
    files = {p.name for p in (BUNDLE / "semantics").glob("*.yaml")}
    assert set(admitted) | set(assumed) == files and not set(admitted) & set(assumed)
    for name, entry in {**admitted, **assumed}.items():
        raw = (BUNDLE / "semantics" / name).read_bytes()
        assert _git_blob_sha(raw) == entry["git_blob_sha1"], name
        assert yaml.safe_load(raw)["artifact_id"] == entry["artifact_id"], name
        assert at_pin.get(name) == (
            entry["git_blob_sha1"] if name in admitted else None
        )
    # The bindings the bundle still assumes are absent from the pinned catalog.
    catalog = yaml.safe_load(
        (ROOT / "authority/admitted/.github/binding_catalog.yaml").read_text()
    )
    ids = {binding["id"] for binding in catalog["bindings"]}
    for group in state["assumed"]:
        assert ids.isdisjoint(group["bindings"])
        patch = (BUNDLE / "patches/contracts.patch").read_text()
        assert [c for c in group["contracts"] if f"- id: {c}\n" not in patch] == []

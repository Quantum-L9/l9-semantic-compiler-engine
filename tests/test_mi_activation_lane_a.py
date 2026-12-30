"""MI-ACTIVATION Lane A (I0): profile-driven solver identity and honest stage verdicts.

Fixtures ``tests/fixtures/solver_profile/*.yaml`` are byte-exact copies of
``Quantum-L9/.github`` ``semantics/compilation_profiles.yaml`` and ``semantics/solver_catalog.yaml``
at the current pin d0078430 (blobs 514c816b and f6cb6670); the pins are checked below. The bytes the
first three replay revisions share are under ``authority/replay/1a98aa83``, those of bd9cf664 under its own.
"""

from __future__ import annotations

import ast
import hashlib
import inspect
from dataclasses import replace
from pathlib import Path

import pytest
import yaml

from l9_semantic_compiler.engine import stages as stages_module
from l9_semantic_compiler.engine.canonical import digest
from l9_semantic_compiler.engine.errors import InvalidRequest, UnresolvedReference
from l9_semantic_compiler.engine.models import PassObservation
from l9_semantic_compiler.engine.solver_profile import (
    COMPILATION_PROFILES,
    COMPILATION_PROFILES_AT_1A98AA83,
    COMPILATION_PROFILES_AT_BD9CF664,
    FAIL,
    INPUTS_UNRESOLVED,
    PASS,
    PRODUCT_BUILD_PROFILE,
    PROFILE_UNRESOLVED,
    SOLVER_CATALOG,
    SOLVER_PROFILE_AUTHORITY_REVISION,
    SOLVER_PROFILE_CATALOG_PINS,
    SOLVER_UNREGISTERED,
    STAGE_RESULTS,
    UNKNOWN,
    SolverRegistry,
    StageVerdict,
    load_pinned_catalogs,
    resolve_solver_profile,
    verdict,
)
from l9_semantic_compiler.engine.stages import (
    StageCheckpointSession,
    operation_verdict,
    receipt_is_genuine_pass,
)
from l9_semantic_compiler.passes import topology_inputs
from l9_semantic_compiler.product import stage_validation
from l9_semantic_compiler.product.stage_validation import (
    BLK_1,
    CANONICAL_STAGE_IDS,
    build_registry,
    judge_product_build,
    provider_bindings_verdict,
    registry_from_lock,
)

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures" / "solver_profile"
SRC = ROOT / "src" / "l9_semantic_compiler"
ADMITTED = ROOT / "authority" / "admitted" / ".github"


def _docs() -> tuple[dict, dict]:
    return (
        yaml.safe_load((FIXTURES / COMPILATION_PROFILES).read_text()),
        yaml.safe_load((FIXTURES / SOLVER_CATALOG).read_text()),
    )


def _profile_stage_solvers(profiles: dict) -> dict[str, str]:
    entry = next(p for p in profiles["profiles"] if p["id"] == PRODUCT_BUILD_PROFILE)
    return {s["id"]: s["validation"]["solver_ref"] for s in entry["stages"]}


def _git_blob(raw: bytes) -> str:
    return hashlib.sha1(
        b"blob %d\0" % len(raw) + raw, usedforsecurity=False
    ).hexdigest()


def _lock_for(root: Path, *, mutate=None) -> dict:
    sources = {}
    for name in (COMPILATION_PROFILES, SOLVER_CATALOG):
        artifact_id, blob_sha, semantic_digest, sha256 = SOLVER_PROFILE_CATALOG_PINS[
            name
        ]
        sources[name] = {
            "path": str(FIXTURES / name),
            "blob_sha": blob_sha,
            "sha256": sha256,
            "semantic_digest": semantic_digest,
            "source_revision": SOLVER_PROFILE_AUTHORITY_REVISION,
        }
    if mutate is not None:
        mutate(sources)
    return {"authority": {"current_global_sources": sources}}


def _all_true_gate() -> dict[str, bool]:
    names = {n for checks in stage_validation.STAGE_CHECKS.values() for n in checks}
    return {
        **{n: True for n in names},
        "hard_requirements_resolved": True,
        "provider_bindings_admissible": True,
    }


# --- pins -------------------------------------------------------------------------------------


def test_fixture_bytes_match_the_compiler_pins():
    for name, (
        artifact_id,
        blob_sha,
        semantic_digest,
        sha256,
    ) in SOLVER_PROFILE_CATALOG_PINS.items():
        raw = (FIXTURES / name).read_bytes()
        assert _git_blob(raw) == blob_sha
        assert hashlib.sha256(raw).hexdigest() == sha256
        doc = yaml.safe_load(raw)
        assert doc["artifact_id"] == artifact_id
        assert digest(doc) == semantic_digest


def test_pinned_catalogs_load_only_from_exact_lock_bound_bytes(tmp_path):
    profiles, catalog = load_pinned_catalogs(_lock_for(tmp_path), tmp_path)
    assert profiles["artifact_id"] == "l9.compilation-profiles/global@1"
    assert catalog["artifact_id"] == "l9.solver-catalog/global@1"

    def wrong_revision(sources):
        sources[SOLVER_CATALOG]["source_revision"] = "0" * 40

    def tampered(sources):
        bad = tmp_path / "solver_catalog.yaml"
        bad.write_bytes((FIXTURES / SOLVER_CATALOG).read_bytes() + b"\n# drift\n")
        sources[SOLVER_CATALOG]["path"] = str(bad)

    def absent(sources):
        del sources[COMPILATION_PROFILES]

    for mutate, problem in (
        (wrong_revision, "catalog_not_bound_at_the_admitted_authority_revision"),
        (tampered, "catalog_bytes_differ_from_the_pin"),
        (absent, "catalog_not_pinned_in_lock"),
    ):
        with pytest.raises(UnresolvedReference) as exc:
            load_pinned_catalogs(_lock_for(tmp_path, mutate=mutate), tmp_path)
        assert exc.value.diagnostics["problem"] == problem


def test_the_catalog_pin_revision_follows_the_canonical_pin_and_the_prior_pin_replays(
    tmp_path,
):
    """v3.62.0 pin (docs/adr/0012): the two catalogs are byte-identical at 88f6f96c and 218057b0.

    v3.63.0 pin (docs/adr/0021): and at 1a98aa83, so both earlier pins replay.
    v3.64.0 pin (docs/adr/0022): bd9cf664 changes compilation_profiles.yaml, so a replay loads the
    earlier bytes and only those. Its stage solvers are the same.
    v3.66.0 pin (docs/adr/0026): 6f4ab2cf changes it again, with the same stage solvers.
    v3.67.0 pin (docs/adr/0028): 4926bd02 changes neither, so a 6f4ab2cf lock replays the current bytes.
    v3.67.1 pin (docs/adr/0033): d0078430 changes no catalog, so neither does a 4926bd02 lock.

    The revision the pins are bound at moved with the canonical pin; a lock coherent at the prior
    pin still loads its own bytes as a historical replay, and no other revision does.
    """
    from l9_semantic_compiler.engine.solver_profile import (
        SOLVER_PROFILE_REPLAY_REVISIONS,
    )
    from l9_semantic_compiler.product.compiler import (
        _CANONICAL_AUTHORITY_REVISION,
        _HISTORICAL_REPLAY_CATALOG_PINS,
    )

    assert SOLVER_PROFILE_AUTHORITY_REVISION == _CANONICAL_AUTHORITY_REVISION
    assert SOLVER_PROFILE_REPLAY_REVISIONS == {
        "88f6f96c2c1d7b61d7be3ede05df603f2174110b",
        "218057b03a76f7af51cf51f5cc647831b1de772e",
        "1a98aa83a5c71492ea8a5746ebea63de0495783b",
        "bd9cf6641f8cd11837c5abce220381539e862227",
        "6f4ab2cfd6956353335612ba3ede6789233ff58d",
        "4926bd02f15716e07e472630a59b0eded081c198",
    }
    assert SOLVER_PROFILE_REPLAY_REVISIONS <= set(_HISTORICAL_REPLAY_CATALOG_PINS)
    current = load_pinned_catalogs(_lock_for(tmp_path), tmp_path)
    unchanged = {
        "6f4ab2cfd6956353335612ba3ede6789233ff58d",
        "4926bd02f15716e07e472630a59b0eded081c198",
    }
    for revision in SOLVER_PROFILE_REPLAY_REVISIONS - unchanged:
        own = revision.startswith("bd9cf664")
        _, blob_sha, semantic_digest, sha256 = (
            COMPILATION_PROFILES_AT_BD9CF664
            if own
            else COMPILATION_PROFILES_AT_1A98AA83
        )
        kept_at = "bd9cf664" if own else "1a98aa83"
        kept = ROOT / "authority" / "replay" / kept_at / COMPILATION_PROFILES

        def relabel(sources, revision=revision):
            for source in sources.values():
                source["source_revision"] = revision

        # The current bytes are not what that revision had.
        with pytest.raises(UnresolvedReference):
            load_pinned_catalogs(_lock_for(tmp_path, mutate=relabel), tmp_path)

        def replay(
            sources,
            relabel=relabel,
            kept=kept,
            pin=(blob_sha, semantic_digest, sha256),
        ):
            relabel(sources)
            sources[COMPILATION_PROFILES].update(
                path=str(kept),
                blob_sha=pin[0],
                semantic_digest=pin[1],
                sha256=pin[2],
            )

        profiles, catalog = load_pinned_catalogs(
            _lock_for(tmp_path, mutate=replay), tmp_path
        )
        assert catalog == current[1]
        assert _profile_stage_solvers(profiles) == _profile_stage_solvers(current[0])


# --- A1: profile-driven solver identity ------------------------------------------------------


def test_every_canonical_stage_takes_its_solver_from_the_profile():
    profiles, catalog = _docs()
    expected = _profile_stage_solvers(profiles)
    profile = resolve_solver_profile(profiles, catalog)
    assert profile.stage_ids == tuple(CANONICAL_STAGE_IDS)
    assert len(profile.stages) == 15
    assert [s.ordinal for s in profile.stages] == list(range(1, 16))
    for stage in profile.stages:
        assert stage.solver_ref == expected[stage.stage_id]
        assert stage.solver_version == stage.solver_ref.rsplit("/", 1)[1]
    assert profile.for_stage("laws").solver_ref == "logic-sat/v1"


def test_built_registry_binds_every_local_validator_under_the_profile_solver_id():
    profiles, catalog = _docs()
    registry = build_registry(profiles, catalog)
    expected = _profile_stage_solvers(profiles)
    assert set(registry.registered()) == set(expected.values()) - {"logic-sat/v1"}
    gate = _all_true_gate()
    verdicts = judge_product_build(registry, gate=gate, conformance_record={})
    assert [v.stage_id for v in verdicts] == list(CANONICAL_STAGE_IDS)
    for v in verdicts:
        assert v.validator_or_solver_ref == expected[v.stage_id]
        assert v.validator_or_solver_version == expected[v.stage_id].rsplit("/", 1)[1]
        assert v.validation_profile_or_ruleset_digest.startswith("sha256:")
        assert v.applicable_constraint_refs


def test_compiler_must_not_select_solver_ad_hoc():
    profiles, catalog = _docs()
    rules = profiles["global_rules"]
    assert rules["compiler_must_not_select_solver_ad_hoc"] is True
    registry = SolverRegistry(resolve_solver_profile(profiles, catalog))
    with pytest.raises(InvalidRequest):
        registry.register("z3-smt/v1", lambda s, subject: verdict(s, PASS))

    # Every solver id a stage verdict can carry comes from the catalog through the profile: no src
    # module (outside docstrings) spells a catalog solver id as a literal.
    solver_ids = {s["id"] for s in catalog["solvers"]}
    offenders = []
    for path in sorted(SRC.rglob("*.py")):
        tree = ast.parse(path.read_text())
        docstrings = {
            id(node.body[0].value)
            for node in ast.walk(tree)
            if isinstance(
                node, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
            )
            and node.body
            and isinstance(node.body[0], ast.Expr)
            and isinstance(node.body[0].value, ast.Constant)
        }
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.Constant)
                and isinstance(node.value, str)
                and id(node) not in docstrings
                and any(sid in node.value for sid in solver_ids)
            ):
                offenders.append(f"{path.relative_to(ROOT)}:{node.lineno}")
    assert offenders == []


@pytest.mark.parametrize(
    ("mutate", "message"),
    [
        (
            lambda p, c: p["global_rules"].pop(
                "compiler_must_not_select_solver_ad_hoc"
            ),
            "do not assert profile-projected solver selection",
        ),
        (
            lambda p, c: c["solvers"].__setitem__(
                slice(None), [s for s in c["solvers"] if s["id"] != "logic-sat/v1"]
            ),
            "not in the solver catalog",
        ),
        (
            lambda p, c: next(
                s for s in c["solvers"] if s["id"] == "logic-sat/v1"
            ).__setitem__("stage", "fixtures"),
            "binds the solver to a different stage",
        ),
        (
            lambda p, c: c["compatibility"].__setitem__("selection_source", "compiler"),
            "does not select from the canonical compilation profile",
        ),
    ],
)
def test_projection_refuses_what_it_cannot_establish(mutate, message):
    profiles, catalog = _docs()
    mutate(profiles, catalog)
    with pytest.raises(UnresolvedReference, match=message):
        resolve_solver_profile(profiles, catalog)


def test_unregistered_solver_yields_unknown_never_pass():
    profiles, catalog = _docs()
    registry = SolverRegistry(resolve_solver_profile(profiles, catalog))
    for stage_id in CANONICAL_STAGE_IDS:
        v = registry.judge(stage_id, {"gate": _all_true_gate()})
        assert v.result == UNKNOWN
        assert v.unknown_reason == SOLVER_UNREGISTERED
        assert not v.is_pass


def test_stage_7_is_an_explicit_unknown_naming_logic_sat():
    profiles, catalog = _docs()
    v = build_registry(profiles, catalog).judge("laws", {"gate": _all_true_gate()})
    assert v.result == UNKNOWN
    assert v.unknown_reason == SOLVER_UNREGISTERED
    assert v.validator_or_solver_ref == "logic-sat/v1"
    assert v.validator_or_solver_version == "v1"


def test_validator_cannot_report_another_solver_identity():
    profiles, catalog = _docs()
    profile = resolve_solver_profile(profiles, catalog)
    registry = SolverRegistry(profile)
    other = profile.for_stage("ports")
    registry.register(
        profile.for_stage("architecture").solver_ref,
        lambda s, subject: verdict(other, PASS),
    )
    with pytest.raises(InvalidRequest):
        registry.judge("architecture", {})


def test_unresolved_profile_reports_every_stage_unknown():
    registry = SolverRegistry(
        None, unresolved_reason={"problem": "catalog_not_pinned_in_lock"}
    )
    verdicts = judge_product_build(
        registry, gate=_all_true_gate(), conformance_record={}
    )
    assert len(verdicts) == 15
    assert {v.result for v in verdicts} == {UNKNOWN}
    assert {v.unknown_reason for v in verdicts} == {PROFILE_UNRESOLVED}


def test_registry_from_the_repository_lock_is_honest_about_admission():
    lock = yaml.safe_load((ROOT / "semantics.lock.yaml").read_text())
    # The repository lock pins both catalogs (docs/adr/0015); this branch used to be conditional.
    registry = registry_from_lock(lock, ROOT)
    assert registry.profile is not None
    assert registry.profile.stage_ids == tuple(CANONICAL_STAGE_IDS)
    # A lock that names neither still reports why it has no profile.
    for name in (COMPILATION_PROFILES, SOLVER_CATALOG):
        del lock["authority"]["current_global_sources"][name]
    registry = registry_from_lock(lock, ROOT)
    assert registry.profile is None
    assert registry.unresolved_reason["diagnostics"]["problem"] == (
        "catalog_not_pinned_in_lock"
    )


# --- A2: verdict domain and receipts --------------------------------------------------------


def test_verdict_result_stays_inside_the_admitted_domain():
    profiles, catalog = _docs()
    stage = resolve_solver_profile(profiles, catalog).for_stage("ports")
    for bad in ("unavailable", "unresolved", "PASS"):
        with pytest.raises(InvalidRequest):
            verdict(stage, bad)
    with pytest.raises(InvalidRequest):
        verdict(stage, UNKNOWN)  # unknown without a reason
    with pytest.raises(InvalidRequest):
        verdict(stage, PASS, unknown_reason=INPUTS_UNRESOLVED)


def test_receipt_fields_carry_the_foundation_validation_semantics():
    profiles, catalog = _docs()
    stage = resolve_solver_profile(profiles, catalog).for_stage("ports")
    fields = verdict(stage, PASS).receipt_fields()
    receipt_catalog_fields = {
        "validator_or_solver_ref",
        "validator_or_solver_version",
        "validation_profile_or_ruleset_digest",
        "applicable_constraint_refs",
        "result",
        "evidence",
    }
    assert receipt_catalog_fields <= set(fields)


def test_no_hard_coded_pass_remains_in_the_stage_receipt():
    source = inspect.getsource(stages_module.StageCheckpointSession._emit_stage_receipt)
    assert '"result": "pass"' not in source
    assert "receipt_is_genuine_pass" in inspect.getsource(
        stages_module.StageCheckpointSession._validate_reuse_candidate
    )


def _session(tmp_path: Path) -> StageCheckpointSession:
    session = StageCheckpointSession(
        profile={"enabled": True, "mode": "record_only", "store_root": str(tmp_path)},
        semantic_spec_ref="l9.example/hello",
        semantic_spec_revision="l9.revision/example-1",
        semantic_spec_digest="sha256:" + "b" * 64,
        compilation_profile={
            "ref": "l9.compilation/example@1",
            "revision": "version:1",
            "digest": "sha256:" + "a" * 64,
        },
        outputs=[],
        equivalence_mode="STRUCTURAL",
        target_observation_profile=None,
        authority_revision="r",
        compiler_version="0",
    )
    session.bind_source_coordinates((), "sha256:" + "c" * 64)
    return session


def test_a_compiler_stage_receipt_refuses_a_result_its_schema_does_not_have(tmp_path):
    payload = {"x": 1}
    observation = PassObservation(
        "P4.canonical_normalization", "normalized", digest({}), digest(payload)
    )
    profile = resolve_solver_profile(*_docs())
    nothing = replace(
        verdict(profile.for_stage("ports"), "not_applicable"),
        stage_id=observation.pass_id,
    )
    with pytest.raises(InvalidRequest, match="cannot state not_applicable"):
        _session(tmp_path).record(
            observation, payload, operation="normalized", verdict=nothing
        )


def test_stage_receipt_result_is_the_verdict_and_non_pass_is_never_reusable(tmp_path):
    payload = {"x": 1}
    observation = PassObservation(
        "P4.canonical_normalization", "normalized", digest({}), digest(payload)
    )
    session = _session(tmp_path)
    passed = session.record(observation, payload, operation="normalized")
    receipt = passed.stage_receipt
    assert receipt["result"] == PASS
    assert receipt["validation"]["validator_or_solver_ref"] is None
    assert receipt["validation"]["evidence"]["basis"] == "compiler_operation_checks"
    assert passed.reusable is True
    assert receipt_is_genuine_pass(receipt)

    unknown = StageVerdict(
        stage_id=observation.pass_id,
        result=UNKNOWN,
        validator_or_solver_ref=None,
        validator_or_solver_version=None,
        validation_profile_or_ruleset_digest=None,
        applicable_constraint_refs=(),
        unknown_reason=SOLVER_UNREGISTERED,
    )
    held = _session(tmp_path).record(
        observation, payload, operation="normalized", verdict=unknown
    )
    assert held.stage_receipt["result"] == UNKNOWN
    assert held.stage_receipt["validation"]["unknown_reason"] == SOLVER_UNREGISTERED
    assert held.reusable is False
    assert held.reuse_blocker == "stage_result_not_pass"
    assert not receipt_is_genuine_pass(held.stage_receipt)


@pytest.mark.parametrize(
    "mutate",
    [
        lambda r: r.__setitem__("result", UNKNOWN),
        lambda r: r["validation"].__setitem__("unknown_reason", SOLVER_UNREGISTERED),
        lambda r: r.pop("validation"),
    ],
)
def test_reuse_refuses_every_non_genuine_pass(mutate):
    receipt = {
        "result": PASS,
        "validation": operation_verdict(
            PassObservation("P3.type_and_dimension_checking", "typed", "a", "b"),
            operation="typed",
        ).receipt_fields(),
    }
    assert receipt_is_genuine_pass(receipt)
    mutate(receipt)
    assert not receipt_is_genuine_pass(receipt)


# --- A4: Stage 4 and Stage 11 ---------------------------------------------------------------


def test_stage_4_presence_only_check_is_reported_unresolved():
    profiles, catalog = _docs()
    registry = build_registry(profiles, catalog)
    v = registry.judge("requirement_resolution", {"gate": _all_true_gate()})
    assert v.result == UNKNOWN
    assert v.unknown_reason == INPUTS_UNRESOLVED
    assert "requirement_closure_solved" in v.evidence["unresolved_checks"]
    gate = {**_all_true_gate(), "product_kind_resolved": False}
    assert registry.judge("requirement_resolution", {"gate": gate}).result == FAIL


def test_decided_checks_pass_or_fail_their_stage():
    profiles, catalog = _docs()
    registry = build_registry(profiles, catalog)
    assert registry.judge("ports", {"gate": _all_true_gate()}).result == PASS
    gate = {**_all_true_gate(), "required_adapters_resolved": False}
    failed = registry.judge("ports", {"gate": gate})
    assert failed.result == FAIL
    assert failed.evidence["failed_checks"] == ["required_adapters_resolved"]


def _provider_record(*, required=("transactions",), **entry):
    """The provider record of a one-provider topology, as the gated product build computes it."""
    tech = yaml.safe_load((ADMITTED / "technology_capabilities.yaml").read_text())
    bindings = yaml.safe_load((ADMITTED / "binding_catalog.yaml").read_text())
    topology = {
        "ports": {
            "outbound": [{"port_ref": "p", "required_capabilities": list(required)}]
        },
        "adapters": {"provider": [{"adapter_ref": "a", "realizes_port": "p"}]},
        "bindings": {
            "provider_bindings": [
                {
                    "adapter_ref": "a",
                    "provider_binding_ref": "l9.binding/provider/mongodb@1",
                    "deployment_profile": "replica_set",
                    "server_version": "9.0",
                    **entry,
                }
            ]
        },
        "providers": {"allowed": ["mongodb"]},
    }
    authority = topology_inputs.ProviderAuthority.from_catalogs(tech, bindings)
    return topology_inputs.resolve_providers(topology, authority, resolved_contracts=())


def _stage_11():
    profiles, catalog = _docs()
    return resolve_solver_profile(profiles, catalog).for_stage("provider_bindings")


def test_stage_11_without_admitted_inputs_is_unresolved_blk_1():
    v = provider_bindings_verdict(_stage_11(), {"gate": _all_true_gate()})
    assert v.result == UNKNOWN
    assert v.unknown_reason == INPUTS_UNRESOLVED
    assert v.evidence["blocker"] == BLK_1
    assert v.validator_or_solver_ref == "capability-set-validator/v1"


def test_stage_11_runs_provider_compatibility(monkeypatch):
    calls = []
    real = topology_inputs.evaluate

    def spy(*args, **kwargs):
        calls.append(args)
        return real(*args, **kwargs)

    monkeypatch.setattr(topology_inputs, "evaluate", spy)
    stage = _stage_11()
    gate = {"provider_bindings_admissible": True}

    def judged(**entry):
        return provider_bindings_verdict(
            stage, {"gate": gate, "provider_compatibility": _provider_record(**entry)}
        )

    ok = judged()
    assert calls
    assert ok.result == PASS
    (entry,) = ok.evidence["provider_compatibility"]["entries"]
    assert entry["result"] == "semantically_compatible"
    assert judged(deployment_profile="standalone").result == FAIL
    out_of_range = judged(server_version="8.0")
    assert out_of_range.result == UNKNOWN
    assert out_of_range.unknown_reason == INPUTS_UNRESOLVED
    # An invalid declaration is a decided non-pass, not an unknown.
    assert judged(server_version=9.0).result == "invalid"


def test_stage_11_structural_independence_is_not_compatibility():
    v = provider_bindings_verdict(
        _stage_11(),
        {
            "gate": {"provider_bindings_admissible": False},
            "provider_compatibility": _provider_record(),
        },
    )
    assert v.result == FAIL


# --- A3: transport token --------------------------------------------------------------------


def test_python_node_transport_guard_is_pinned_to_the_admitted_binding():
    """The guard follows the admitted mirror, not Foundation main.

    Foundation renamed the token to ``gate-sdk-transport`` (.github 5a86419, F-M161). That reaches
    this engine only through a lock repin, which was outside Lane A; the v3.62.0 pin (218057b0,
    docs/adr/0012) is that repin, so the mirror and the guard now both name the renamed token.
    """
    from l9_semantic_compiler.passes import python_node

    bindings = yaml.safe_load((ADMITTED / "binding_catalog.yaml").read_text())
    gate_node = next(
        b for b in bindings["bindings"] if b["id"] == "l9.binding/python-gate-node@1"
    )
    assert (
        python_node.TRANSPORT_TECHNOLOGY == gate_node["target"]["transport_technology"]
    )


# --- wiring ---------------------------------------------------------------------------------


def test_compile_product_carries_15_stage_verdicts_and_leaves_the_manifest_unchanged():
    from l9_semantic_compiler.product.compiler import compile_product

    build = compile_product()
    assert [v.stage_id for v in build.stage_verdicts] == list(CANONICAL_STAGE_IDS)
    assert all(v.result in STAGE_RESULTS for v in build.stage_verdicts)
    # Verdicts are evidence beside the build, never manifest content.
    assert "stage_verdicts" not in build.product_manifest
    assert "validator_or_solver_ref" not in yaml.safe_dump(build.product_manifest)


_NOTHING = {
    "ports": 0,
    "adapters": 0,
    "selected_patterns": 0,
    "residual_obligations": 0,
}
_SEARCHED = {"architecture": True, "ports": True, "provider_bindings": True}


def _judged(counts, *, docs=None, **subject):
    from l9_semantic_compiler.product.stage_validation import judge_product_build

    registry = build_registry(*(docs or _docs()))
    subject = {"gate": _all_true_gate(), "conformance_record": {}, **subject}
    verdicts = judge_product_build(registry, counts=counts, **subject)
    return {v.stage_id: v for v in verdicts}


def _older_docs():
    kept = ROOT / "authority/replay/bd9cf664" / COMPILATION_PROFILES
    return yaml.safe_load(kept.read_text()), _docs()[1]


def test_a_complete_search_that_found_nothing_is_not_applicable_and_never_a_pass():
    """compilation_profiles.yaml#validation_result_semantics (v3.66.0, docs/adr/0027)."""
    empty = _judged(_NOTHING, search_complete=_SEARCHED)
    for stage in ("architecture", "ports"):
        found = empty[stage]
        assert (found.result, found.unknown_reason) == ("not_applicable", None)
        assert not found.is_pass
        assert found.evidence["obligations_found"] == 0
        assert found.evidence["obligations_applied"] == 0
        assert found.evidence["search"]["complete"] is True
    # A stage the topology gives no entries to count is judged on its checks as before.
    assert empty["product_contracts"].result == PASS


@pytest.mark.parametrize("search", [None, {}, {"ports": False, "architecture": None}])
def test_an_incomplete_search_that_found_nothing_is_unknown(search):
    empty = _judged(_NOTHING, search_complete=search)
    for stage in ("architecture", "ports"):
        assert empty[stage].result == UNKNOWN
        assert empty[stage].evidence["search"]["complete"] is False


def test_one_entry_makes_the_stage_pass_and_a_failed_check_makes_it_fail():
    one = _judged({**_NOTHING, "ports": 1, "selected_patterns": 1}, search_complete={})
    assert (one["ports"].result, one["architecture"].result) == (PASS, PASS)
    gate = {**_all_true_gate(), "required_ports_resolved": False}
    failed = _judged(_NOTHING, search_complete=_SEARCHED, gate=gate)
    assert failed["ports"].result == FAIL


def test_a_relationship_nothing_evaluates_keeps_the_ports_stage_unknown():
    found = _judged({**_NOTHING, "relationships": 2}, search_complete=_SEARCHED)
    assert found["ports"].result == UNKNOWN
    assert found["ports"].evidence["not_evaluated"] == {"relationships": 2}


def test_a_product_without_a_provider_is_not_applicable_only_when_all_was_read():
    record = {"applicability": "not_applicable", "entries": []}
    stage = "provider_bindings"
    for complete, result in ((True, "not_applicable"), (False, UNKNOWN)):
        found = _judged(
            None, provider_record=record, search_complete={stage: complete}
        )[stage]
        assert found.result == result
    refused = {**record, "refusals": [{"code": "provider_prohibited", "at": "a"}]}
    found = _judged(None, provider_record=refused, search_complete=_SEARCHED)[stage]
    assert found.result == "invalid"
    gate = {**_all_true_gate(), "provider_bindings_admissible": False}
    found = _judged(None, provider_record=record, search_complete=_SEARCHED, gate=gate)
    assert found[stage].result == FAIL


def test_a_topology_that_states_no_provider_needs_no_provider_record():
    stage = "provider_bindings"
    for statements, complete, result in (
        (0, True, "not_applicable"),
        (0, False, UNKNOWN),
        (1, True, UNKNOWN),
    ):
        counts = {"provider_statements": statements}
        found = _judged(counts, search_complete={stage: complete})[stage]
        assert found.result == result, (statements, complete)


@pytest.mark.parametrize(
    "adapters",
    [
        {"provider": [{"adapter_ref": "a", "provider": "postgresql"}]},
        {"provider": [{"provider": "postgresql"}]},
        {"storage": [{"adapter_ref": "a", "provider": "postgresql"}]},
    ],
)
def test_an_adapter_that_names_a_provider_is_found_wherever_it_stands(adapters):
    from l9_semantic_compiler.passes.topology_inputs import names_a_provider

    assert names_a_provider({"adapters": adapters}) is True
    assert names_a_provider({"adapters": {"provider": [{"adapter_ref": "a"}]}}) is False


def test_an_older_revision_keeps_its_result_domain():
    empty = _judged(
        _NOTHING,
        docs=_older_docs(),
        search_complete=_SEARCHED,
        provider_record={"applicability": "not_applicable", "entries": []},
    )
    assert (empty["architecture"].result, empty["ports"].result) == (PASS, PASS)
    assert empty["ports"].evidence["judged"] == {"ports": 0, "adapters": 0}
    assert empty["provider_bindings"].result == UNKNOWN


def test_not_applicable_does_not_stop_qualification_and_is_listed_on_its_own():
    from l9_semantic_compiler.product.stage_validation import resolve_stage_outcomes

    profile = resolve_solver_profile(*_docs())
    verdicts = [
        verdict(s, "not_applicable" if s.stage_id == "ports" else PASS)
        for s in profile.stages
    ]
    found = resolve_stage_outcomes(profile, verdicts)
    assert found.qualified and not found.blocking
    assert found.record()["not_applicable"] == ["ports"]
    all_pass = resolve_stage_outcomes(
        profile, [verdict(s, PASS) for s in profile.stages]
    )
    assert "not_applicable" not in all_pass.record()


@pytest.mark.parametrize(
    ("change", "stage"),
    [
        (lambda t: t.pop("adapters"), "provider_bindings"),
        (lambda t: t.pop("adapters"), "ports"),
        (lambda t: t["ports"].update(outbound=None), "ports"),
        (lambda t: t["providers"].pop("allowed"), "provider_bindings"),
        (lambda t: t.update(bindings={"provider_bindings": {}}), "provider_bindings"),
        (lambda t: t["relationships"].pop("products"), "ports"),
        (lambda t: t["architecture"].pop("required_pattern_refs"), "architecture"),
    ],
)
def test_a_section_left_out_is_not_a_statement_that_there_is_none(change, stage):
    from l9_semantic_compiler.product.topology_semantics import searched_stages

    topology = {
        "ports": {"inbound": [], "outbound": []},
        "adapters": {"inbound": [], "outbound": []},
        "providers": {"allowed": []},
        "relationships": {"products": []},
        "architecture": {"required_pattern_refs": [], "style": "any"},
    }
    assert searched_stages(topology) == _SEARCHED
    change(topology)
    assert searched_stages(topology)[stage] is False


def test_a_pass_over_nothing_says_that_nothing_was_judged():
    """At a revision without ``not_applicable`` the evidence tells the two passes apart."""
    empty = _judged(
        {"ports": 0, "adapters": 0, "selected_patterns": 0}, docs=_older_docs()
    )
    assert empty["ports"].result == PASS
    assert empty["ports"].evidence["judged"] == {"ports": 0, "adapters": 0}
    assert empty["architecture"].evidence["judged"] == {"selected_patterns": 0}
    assert "judged" not in empty["product_topology"].evidence
    assert "judged" not in _judged(None)["ports"].evidence


def test_a_build_counts_what_its_topology_gave_each_stage():
    from l9_semantic_compiler.product.compiler import compile_product

    build = compile_product()
    judged = {v.stage_id: v.evidence.get("judged") for v in build.stage_verdicts}
    topology = yaml.safe_load((ROOT / "product-topology.yaml").read_text())
    groups = topology["ports"]
    assert judged["ports"]["ports"] == sum(
        len(groups.get(g) or []) for g in ("inbound", "outbound", "extension")
    )
    residual = build.pattern_obligations["residual_obligations"]
    assert judged["architecture"]["residual_obligations"] == len(residual) > 0

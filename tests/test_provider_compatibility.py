"""B02a: the single provider compatibility evaluator against the canonical fixture set.

The 32 fixtures under ``tests/fixtures/datastore-capability-compatibility/`` are byte copies of
``Quantum-L9/.github@95015fcb19fa5125073d38b1f706088676853598``
``ops/fixtures/datastore-capability-compatibility/``. They are test inputs cited at that revision,
not lock entries. A fixture case may name canonical inputs instead of inline ones: ``'@ledger'``
means the admitted token definitions, ``'@ledger:<id>'`` means the admitted provider binding with
that id, the case's ``admission`` applies to every ledger-sourced item, and a receipt digest of
``'@binding'`` stands for the evaluated binding's digest. That resolution belongs to the fixture
convention, so it lives here in the test harness and not in the evaluator.
"""

from __future__ import annotations

import copy
import dataclasses
import hashlib
import inspect
import os
import subprocess
from pathlib import Path

import pytest
import yaml

from l9_semantic_compiler.engine.errors import UnresolvedReference
from l9_semantic_compiler.passes import implementation
from l9_semantic_compiler.passes import provider_compatibility as pc

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures" / "datastore-capability-compatibility"
ADMITTED = ROOT / "authority" / "admitted" / ".github"
CANONICAL_REPOSITORY = "Quantum-L9/.github"
CANONICAL_REVISION = "95015fcb19fa5125073d38b1f706088676853598"
CANONICAL_DIR = "ops/fixtures/datastore-capability-compatibility"

# The canonical fixture set at CANONICAL_REVISION, in `git ls-tree` order of fields:
# `<blob sha> <path>` per line, the path relative to CANONICAL_DIR.
CANONICAL_LS_TREE = """\
ecf50735c1c124a4e1c695ddbf848f608c093b35 negative/n01_undefined_token.yaml
2bbd1a4c760aae5da6bfa09fae97281bfeee85ad negative/n02_candidate_definition_is_not_admitted.yaml
d67112989bb08f64a349ec002db0593ab6f12bf4 negative/n03_provider_fact_missing.yaml
580746f560b75d1f739692e45aec0964b0f98cca negative/n04_candidate_fact_with_passing_receipt.yaml
f053d45b2cf69b5c9095cf46bbc9f14e65a0588e negative/n05_uncited_fact.yaml
79e873ff5aaf2121628682abba6b6f9182e3c162 negative/n06_deployment_unknown.yaml
186779c00d4efead653767b986f0db72b179eff9 negative/n07_standalone_deployment.yaml
cd740454d6315feec3ef62753e47de6183507b82 negative/n08_not_provided.yaml
18e1640b405f2c5e47e12bfc52cbd4eb520e68be negative/n09_receipt_for_another_binding_digest.yaml
eb37cabbdea113f32d29dea334b38cecc150a5f8 negative/n10_receipt_from_an_in_memory_subject.yaml
b5c24e89f2dd2511e52155ac17b0ac9a939ba010 negative/n11_receipt_from_another_deployment.yaml
b0409b98f67efc0e46073291e05a9fa479deb66c negative/n12_newer_failing_receipt.yaml
8568c0b39526b0fb0d14d9e15dc71c8c08bd5113 negative/n13_empty_requirements.yaml
b1d9807843a4624d08dbeb16479b01e964119669 negative/n14_server_version_outside_range.yaml
d82136d311eed8082323a5d2beee540095336f47 negative/n15_server_version_unknown.yaml
ae6310e7336abf33efaa217ba3d1635ee14223db negative/n16_ledger_mongodb_candidate_satisfies_nothing.yaml
b9d53e1975693500b555db94cdb1af753a0d5be6 negative/n17_ledger_mongodb_state_requirements_fail_closed_on_query_filters.yaml
39775a2f472335e8ecfbca097b8dca628ef1266e negative/n18_ledger_mongodb_standalone_transactions.yaml
a764fd3df11b328b6f2b19d3dd39921cbe72a2f5 negative/n19_ledger_mongodb_server_8_0.yaml
3fd18929b7ef93cc56d4e0b8545afe6a99d957d4 negative/n20_ledger_mongodb_serializable_is_unknown.yaml
57ca4c2ab7376bcfe9c070b8ab2a5999d51c5d80 negative/n21_receipt_from_another_server_version.yaml
5da1f37609c713b12cd6f5a7f3f0567590a3fe4a negative/n22_receipt_without_server_version.yaml
a21f6eac0021df058c312a35797bafef2a0beae4 negative/n23_receipt_of_another_family.yaml
cc4ee721e5793a37678b9fb966dcf5f685fcedca negative/n24_receipt_without_executor_identity.yaml
b6cc5827cd30e6cfde151f52127198d46e47b961 negative/n25_receipt_with_unparseable_execution_time.yaml
48cfb435b9d9b97afff2c35489e6ddbd6c8ac1d4 negative/n26_receipts_ordered_by_instant_not_text.yaml
7790e50892865cab02268b9a87cae157d745c7a7 positive/p01_admitted_facts_without_receipt_are_semantic_only.yaml
2f3ca0ca71ce4d4475dd24a3e0116c6370cfd696 positive/p02_passing_receipts_for_every_token_are_runtime_qualified.yaml
5dd6017c9f7f9b9fbf48cb1b2bb404b85b7fc294 positive/p03_partial_receipts_stay_semantic.yaml
85c64dc17bfb5d81dfbfc60894a90092611320fb positive/p04_ledger_mongodb_alias_resolves_to_unique_key.yaml
511c84b0f6d2af5c79e593be13f11f9aa965807f positive/p05_ledger_mongodb_replica_set_cited_tokens.yaml
e2ae738cb4979e57299e693288a825c739add15c positive/p06_ledger_mongodb_receipt_bound_to_canonical_digest.yaml
"""
CANONICAL_BLOBS = {
    path: blob
    for blob, path in (line.split(" ", 1) for line in CANONICAL_LS_TREE.splitlines())
}

# The two catalogs the evaluator reads, at CANONICAL_REVISION (v3.47.0).
CANONICAL_CATALOG_BLOBS = {
    "technology_capabilities.yaml": "153ae7e7af5a89965990e061e5d94180b6d3a9b6",
    "binding_catalog.yaml": "55ba048ed5b6cb827e1c2f3ff2bc0acda84caea1",
}


def _git_blob(data: bytes) -> str:
    # A git object id, used for byte identity only.
    return hashlib.sha1(
        b"blob %d\0" % len(data) + data, usedforsecurity=False
    ).hexdigest()


def _load(path: Path):
    return yaml.safe_load(path.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def technology_capabilities():
    return _load(ADMITTED / "technology_capabilities.yaml")


@pytest.fixture(scope="module")
def ledger_bindings():
    return pc.provider_bindings(_load(ADMITTED / "binding_catalog.yaml"))


def _vendored() -> dict[str, Path]:
    return {
        p.relative_to(FIXTURES).as_posix(): p for p in sorted(FIXTURES.rglob("*.yaml"))
    }


def _run(doc: dict, technology_capabilities, ledger_bindings) -> dict:
    """Resolve one fixture case by the fixture convention and evaluate it."""
    case = doc["case"]
    admission = case.get("admission", pc.ADMITTED)
    semantics = pc.admitted_semantics(technology_capabilities, admission=admission)
    if case.get("token_definitions") != "@ledger":
        semantics = dataclasses.replace(
            semantics, definitions=case.get("token_definitions") or {}
        )
    ref = case.get("provider_binding")
    if isinstance(ref, str) and ref.startswith("@ledger:"):
        binding = copy.deepcopy(ledger_bindings[ref.split(":", 1)[1]])
        binding_admission = admission
    else:
        binding = case.get("provider_binding") or {}
        binding_admission = pc.ADMITTED
    binding_digest = pc.digest(binding)
    receipts = []
    for receipt in case.get("receipts") or []:
        receipt = dict(receipt)
        if receipt.get("provider_binding_digest_sha256") == "@binding":
            receipt["provider_binding_digest_sha256"] = binding_digest
        receipts.append(receipt)
    return pc.evaluate(
        case.get("required_capabilities") or [],
        semantics=semantics,
        binding=binding,
        binding_admission=binding_admission,
        deployment_profile=case.get("deployment_profile"),
        server_version=case.get("server_version"),
        receipts=receipts,
    )


def _evidences(rule: str, got: dict) -> bool:
    """True when the evaluation shows the named rule doing its work."""
    tokens = got["tokens"].values()
    if rule == pc.EMPTY_RULE:
        return got["decided_by"] == pc.EMPTY_RULE and not got["tokens"]
    if rule == pc.RECEIPT_RULE:
        return any(t["receipts_ignored"] and t["result"] != pc.RUNTIME for t in tokens)
    if rule == "D2-EVAL-01":
        # Falsified two ways: a token without an admitted definition is stopped by 01
        # (negative), and an admitted alias resolves instead of being stopped (positive).
        return any(t["rule"] == rule for t in tokens) or any(
            t["canonical"] != token and t["rule"] != rule
            for token, t in got["tokens"].items()
        )
    return any(t["rule"] == rule for t in tokens)


# ---------------------------------------------------------------------------
# (iii) parity with the canonical fixture set
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("name", sorted(CANONICAL_BLOBS))
def test_every_canonical_fixture_holds(name, technology_capabilities, ledger_bindings):
    doc = _load(FIXTURES / name)
    got = _run(doc, technology_capabilities, ledger_bindings)
    expect = doc["expect"]
    assert got["overall"] == expect["overall"]
    for token, result in (expect.get("tokens") or {}).items():
        assert got["tokens"][token]["result"] == result, token
    assert (
        got["outcome"]
        == technology_capabilities["binding_rules"]["provider_compatibility_tiers"][
            "technology_binding_outcomes"
        ][expect["overall"]]
    )
    if doc["polarity"] == "negative":
        assert expect["overall"] != pc.RUNTIME
    falsified = doc["falsifies"]
    assert falsified
    for rule in falsified:
        assert _evidences(rule, got), f"{name} does not evidence {rule}"


def test_the_fixture_set_falsifies_every_rule():
    tiers_rules = {f"D2-EVAL-{n:02d}" for n in range(1, 11)}
    seen = set()
    for name in CANONICAL_BLOBS:
        seen.update(_load(FIXTURES / name)["falsifies"])
    assert seen == tiers_rules | {pc.EMPTY_RULE}


def test_the_vendored_set_is_the_canonical_set():
    vendored = _vendored()
    assert sorted(vendored) == sorted(CANONICAL_BLOBS)
    for name, path in vendored.items():
        assert _git_blob(path.read_bytes()) == CANONICAL_BLOBS[name], name


def _authority_checkout() -> Path | None:
    for candidate in (
        os.environ.get("L9_AUTHORITY_ROOT"),
        str(Path.home() / ".l9" / "authority" / ".github"),
    ):
        if not candidate or not Path(candidate, ".git").exists():
            continue
        probe = subprocess.run(
            [
                "git",
                "-C",
                candidate,
                "cat-file",
                "-e",
                f"{CANONICAL_REVISION}^{{commit}}",
            ],
            capture_output=True,
        )
        if probe.returncode == 0:
            return Path(candidate)
    return None


def test_the_recorded_canonical_set_matches_the_authority_revision():
    root = _authority_checkout()
    if root is None:
        pytest.skip(
            f"no {CANONICAL_REPOSITORY} checkout holding {CANONICAL_REVISION} "
            "(set L9_AUTHORITY_ROOT); the recorded listing is still enforced by "
            "test_the_vendored_set_is_the_canonical_set"
        )
    listing = subprocess.run(
        ["git", "-C", str(root), "ls-tree", "-r", CANONICAL_REVISION, CANONICAL_DIR],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.splitlines()
    live = {
        line.split("\t")[1].removeprefix(CANONICAL_DIR + "/"): line.split()[2]
        for line in listing
    }
    assert live == CANONICAL_BLOBS
    for name, blob in CANONICAL_CATALOG_BLOBS.items():
        got = subprocess.run(
            [
                "git",
                "-C",
                str(root),
                "rev-parse",
                f"{CANONICAL_REVISION}:semantics/{name}",
            ],
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
        assert got == blob, name


# ---------------------------------------------------------------------------
# (ii) the catalogs the evaluator reads are byte-identical at the pin and at v3.47.0
# ---------------------------------------------------------------------------


def _split(read, added):
    """What the evaluator reads, without and only the entries *added* names."""
    if not added:
        return read, {}
    return (
        {ref: entry for ref, entry in read.items() if ref not in added},
        {ref: entry for ref, entry in read.items() if ref in added},
    )


def test_the_read_catalogs_are_identical_at_the_pin_and_at_v3_47_0():
    # Neither catalog is byte-identical to v3.47.0 at the current pin, so the claim is about what
    # the evaluator reads from each, compared against the preserved v3.47.0 bytes.
    # * binding_catalog.yaml changed at 88f6f96c (v3.50.0 adds python-dependency-package@1) and at
    #   218057b0 (a transport id rename in python-gate-node@1, one added validation binding). The
    #   evaluator reads its provider bindings only; the v3.47.0 bytes are the 575ed15e replay copy
    #   (byte-identical at 95015fcb, tests/test_authority_pin_move_v3_48.py).
    # * technology_capabilities.yaml changed at 218057b0: one technology id renamed
    #   (tests/test_authority_pin_move_v3_62.py). The evaluator reads binding_rules and
    #   capability_definitions only (pc.admitted_semantics); the v3.47.0 bytes are the 88f6f96c
    #   replay copy (byte-identical from acbd296b through 88f6f96c).
    sources = _load(ROOT / "semantics.lock.yaml")["authority"]["current_global_sources"]
    read = {
        "binding_catalog.yaml": ("575ed15e", pc.provider_bindings),
        "technology_capabilities.yaml": ("88f6f96c", pc.admitted_semantics),
    }
    assert set(read) == set(CANONICAL_CATALOG_BLOBS)
    for name, canonical_blob in CANONICAL_CATALOG_BLOBS.items():
        entry = sources[name]
        assert _git_blob((ROOT / entry["path"]).read_bytes()) == entry["blob_sha"], name
        revision, reader = read[name]
        replay = ROOT / "authority/replay" / revision / name
        assert _git_blob(replay.read_bytes()) == canonical_blob, name
        assert entry["blob_sha"] != canonical_blob, name
        at_v3_47 = reader(_load(replay))
        at_pin = reader(_load(ROOT / entry["path"]))
        # v3.66.0 (docs/adr/0026) adds one provider binding and changes none.
        added = (
            {"l9.binding/provider/postgresql@1"} if name.startswith("bind") else set()
        )
        kept, new = _split(at_pin, added)
        assert set(new) == added, name
        assert at_v3_47 and kept == at_v3_47, name


# ---------------------------------------------------------------------------
# The acceptance items, named
# ---------------------------------------------------------------------------


def test_known_bad_n17_refuses_the_aggregate_with_six_compatible_tokens(
    technology_capabilities, ledger_bindings
):
    doc = _load(
        FIXTURES
        / "negative/n17_ledger_mongodb_state_requirements_fail_closed_on_query_filters.yaml"
    )
    got = _run(doc, technology_capabilities, ledger_bindings)
    results = [t["result"] for t in got["tokens"].values()]
    assert results.count(pc.SEMANTIC) == 6
    assert got["tokens"]["server_authoritative_time_in_query_filters"] == {
        "canonical": "server_authoritative_time_in_query_filters",
        "result": pc.UNTIL_RESOLVED,
        "rule": "D2-EVAL-02",
        "receipts_ignored": 0,
    }
    assert got["overall"] == pc.UNTIL_RESOLVED
    assert got["outcome"] == "unresolved"
    assert got["binding_id"] == "l9.binding/provider/mongodb@1"
    assert got["binding_digest"] == pc.digest(
        ledger_bindings["l9.binding/provider/mongodb@1"]
    )


def test_independence_is_not_an_input_and_never_compatibility_evidence():
    params = set(inspect.signature(pc.evaluate).parameters)
    assert not any("independ" in p for p in params)
    assert "provider_independence_required" not in inspect.getsource(pc)


def test_known_good_p05_resolves(technology_capabilities, ledger_bindings):
    doc = _load(FIXTURES / "positive/p05_ledger_mongodb_replica_set_cited_tokens.yaml")
    got = _run(doc, technology_capabilities, ledger_bindings)
    assert got["overall"] == pc.SEMANTIC
    assert got["outcome"] == pc.RESOLVED
    assert {t["rule"] for t in got["tokens"].values()} == {"D2-EVAL-07"}


@pytest.mark.parametrize(
    ("name", "overall"),
    [
        ("negative/n14_server_version_outside_range.yaml", pc.UNTIL_RESOLVED),
        ("negative/n15_server_version_unknown.yaml", pc.UNTIL_RESOLVED),
        ("negative/n19_ledger_mongodb_server_8_0.yaml", pc.UNTIL_RESOLVED),
        ("negative/n07_standalone_deployment.yaml", pc.INCOMPATIBLE),
        ("negative/n18_ledger_mongodb_standalone_transactions.yaml", pc.INCOMPATIBLE),
        ("negative/n03_provider_fact_missing.yaml", pc.UNTIL_RESOLVED),
        ("negative/n13_empty_requirements.yaml", pc.UNTIL_RESOLVED),
        (
            "negative/n16_ledger_mongodb_candidate_satisfies_nothing.yaml",
            pc.UNTIL_RESOLVED,
        ),
    ],
    ids=[
        "unsupported_version",
        "unknown_version",
        "server_8_0",
        "standalone",
        "ledger_standalone",
        "missing_fact",
        "empty_set",
        "unadmitted_provider",
    ],
)
def test_fails_closed(name, overall, technology_capabilities, ledger_bindings):
    got = _run(_load(FIXTURES / name), technology_capabilities, ledger_bindings)
    assert got["overall"] == overall
    assert got["outcome"] != pc.RESOLVED


# ---------------------------------------------------------------------------
# (iv) one evaluator, admitted semantics only, the existing algebra
# ---------------------------------------------------------------------------


def test_outcomes_use_the_existing_unresolved_algebra(technology_capabilities):
    assert pc.UNRESOLVED_RESULTS is implementation.UNRESOLVED_RESULTS
    semantics = pc.admitted_semantics(technology_capabilities)
    assert set(semantics.outcomes.values()) <= {
        pc.RESOLVED,
        *implementation.UNRESOLVED_RESULTS,
    }


def test_there_is_exactly_one_provider_compatibility_evaluator():
    src = ROOT / "src" / "l9_semantic_compiler"
    evaluator = src / "passes" / "provider_compatibility.py"
    markers = ("provider_compatibility_tiers", "D2-EVAL-", "capability_definitions")
    others = [
        path.relative_to(ROOT).as_posix()
        for path in sorted(src.rglob("*.py"))
        if path != evaluator
        and any(m in path.read_text(encoding="utf-8") for m in markers)
    ]
    assert others == []


def test_the_evaluator_has_no_product_or_provider_branch():
    text = (
        ROOT / "src" / "l9_semantic_compiler" / "passes" / "provider_compatibility.py"
    ).read_text(encoding="utf-8")
    lowered = text.lower()
    for literal in (
        "mongodb",
        "postgres",
        "l9-state",
        "l9_state",
        "stateStorePort".lower(),
    ):
        assert literal not in lowered, literal


@pytest.mark.parametrize(
    "mutate",
    [
        lambda tiers: tiers["rule_order"].append("D2-EVAL-99"),
        lambda tiers: tiers["rule_order"].remove("D2-EVAL-06"),
        lambda tiers: tiers["rule_order"].reverse(),
        lambda tiers: tiers["overall"].append("otherwise_runtime_qualified"),
        lambda tiers: tiers["technology_binding_outcomes"].update(
            incompatible_until_resolved="resolved_later"
        ),
        lambda tiers: tiers.update(empty_required_capabilities="semantically_okay"),
    ],
    ids=[
        "unknown_rule",
        "missing_rule",
        "rule_07_not_last",
        "unknown_aggregate",
        "outcome_outside_algebra",
        "empty_result_not_a_result",
    ],
)
def test_unimplemented_admitted_semantics_are_refused(mutate, technology_capabilities):
    mutated = copy.deepcopy(technology_capabilities)
    mutate(mutated["binding_rules"]["provider_compatibility_tiers"])
    with pytest.raises(UnresolvedReference):
        pc.admitted_semantics(mutated)


def test_the_binding_digest_is_the_canonical_registered_entry(ledger_bindings):
    # p06 binds a live receipt to this exact digest of the binding as registered.
    assert (
        pc.digest(ledger_bindings["l9.binding/provider/mongodb@1"])
        == "sha256:02e256c0f406552a503e19fbf155f12e8579a3d3b375bf1d138b236af133c8ca"
    )


# ---------------------------------------------------------------------------
# Review finding (#87): a receipt binds an explicit, declared deployment profile
# ---------------------------------------------------------------------------


def _p01_case_with_receipt(deployment, receipt_deployment):
    doc = copy.deepcopy(
        _load(
            FIXTURES
            / "positive/p01_admitted_facts_without_receipt_are_semantic_only.yaml"
        )
    )
    case = doc["case"]
    case["required_capabilities"] = ["conditional_updates"]
    case["deployment_profile"] = deployment
    receipt = {
        "family": "l9.receipt/conformance@1",
        "provider_binding_id": case["provider_binding"]["id"],
        "provider_binding_digest_sha256": "@binding",
        "token": "conditional_updates",
        "probe_id": "l9.probe/datastore/conditional-updates@1",
        "provider_server_version": case["server_version"],
        "verdict": "pass",
        "executed_at": "2026-11-11T00:00:00Z",
        "executor_identity": "l9.actor-registry/global@1#claude-code",
        "subject_kind": "live_deployment",
    }
    if receipt_deployment is not None:
        receipt["deployment_profile"] = receipt_deployment
    case["receipts"] = [receipt]
    return doc


@pytest.mark.parametrize(
    ("deployment", "receipt_deployment"),
    [(None, None), ("unknown", "unknown"), ("replica_set", None)],
    ids=["both_missing", "both_unknown", "receipt_missing"],
)
def test_a_receipt_without_an_explicit_deployment_never_qualifies(
    deployment, receipt_deployment, technology_capabilities, ledger_bindings
):
    # conditional_updates declares no requires_deployment, so only the receipt can tie the
    # qualification to a deployment; a missing or unknown one leaves the token semantic.
    doc = _p01_case_with_receipt(deployment, receipt_deployment)
    token = _run(doc, technology_capabilities, ledger_bindings)["tokens"][
        "conditional_updates"
    ]
    assert token["result"] == pc.SEMANTIC
    assert token["receipts_ignored"] == 1


def test_a_receipt_with_the_declared_deployment_still_qualifies(
    technology_capabilities, ledger_bindings
):
    doc = _p01_case_with_receipt("replica_set", "replica_set")
    token = _run(doc, technology_capabilities, ledger_bindings)["tokens"][
        "conditional_updates"
    ]
    assert token == {
        "canonical": "conditional_updates",
        "result": pc.RUNTIME,
        "rule": "D2-EVAL-08",
        "receipts_ignored": 0,
    }


# -- auditor findings (PR #87 audit at 94d6f68) -----------------------------
# capability_definitions.runtime_receipt.additional_bound_coordinates lists deployment_profile:
# a receipt binds the deployment it tested. A receipt with no deployment_profile, evaluated with
# no (or an unknown) deployment, must not runtime-qualify a token, even one whose fact declares
# no requires_deployment (None == None is not a binding). Builder: do not edit, move or delete.


def _audit_receipt(semantics, binding, token, version, **overrides):
    receipt = {
        "family": semantics.receipt_family,
        "executor_identity": "ci",
        "executed_at": "2026-12-01T00:00:00Z",
        "provider_server_version": version,
        "provider_binding_id": binding["id"],
        "provider_binding_digest_sha256": pc.digest(binding),
        "token": token,
        "probe_id": semantics.definitions[token]["probe_id"],
        "verdict": "pass",
    }
    receipt.update(overrides)
    return receipt


@pytest.mark.parametrize(
    ("deployment", "receipt_deployment"),
    [(None, None), ("unknown", "unknown"), (None, "absent")],
    ids=["both_missing", "both_unknown", "receipt_missing"],
)
def test_audit_receipt_without_a_bound_deployment_never_runtime_qualifies(
    technology_capabilities, ledger_bindings, deployment, receipt_deployment
):
    semantics = pc.admitted_semantics(technology_capabilities)
    binding = ledger_bindings["l9.binding/provider/mongodb@1"]
    token = "conditional_updates"
    assert not binding["facts"][token].get("requires_deployment")
    version = binding["server_version_range"]["min_inclusive"]
    receipt = _audit_receipt(semantics, binding, token, version)
    if receipt_deployment != "absent":
        receipt["deployment_profile"] = receipt_deployment
    got = pc.evaluate(
        [token],
        semantics=semantics,
        binding=binding,
        binding_admission=pc.ADMITTED,
        deployment_profile=deployment,
        server_version=version,
        receipts=[receipt],
    )
    assert got["tokens"][token]["result"] != pc.RUNTIME, got["tokens"][token]


# ---------------------------------------------------------------------------
# B03a: runtime qualification carried as separate evidence
# ---------------------------------------------------------------------------

BOUND = {
    "family",
    "provider_binding_id",
    "provider_binding_digest_sha256",
    "token",
    "probe_id",
    "deployment_profile",
    "provider_server_version",
    "verdict",
    "executed_at",
    "executor_identity",
    "executed_at_instant",
}


def _evidence(name, technology_capabilities, ledger_bindings):
    return _run(_load(FIXTURES / name), technology_capabilities, ledger_bindings)


@pytest.mark.parametrize("name", sorted(CANONICAL_BLOBS))
def test_runtime_evidence_is_separate_and_agrees_with_the_result(
    name, technology_capabilities, ledger_bindings
):
    got = _evidence(name, technology_capabilities, ledger_bindings)
    assert set(got["runtime_evidence"]) == set(got["tokens"])
    for token, decided in got["tokens"].items():
        evidence = got["runtime_evidence"][token]
        assert (evidence["status"] == "qualified") == (decided["result"] == pc.RUNTIME)
        if evidence["status"] == "not_reached":
            assert decided["rule"] not in {"D2-EVAL-07", "D2-EVAL-08"}
        else:
            assert len(evidence["rejected"]) == decided["receipts_ignored"]


@pytest.mark.parametrize(
    ("name", "token", "gap", "reasons"),
    [
        (
            "positive/p01_admitted_facts_without_receipt_are_semantic_only.yaml",
            "transactions",
            "no_receipt",
            [],
        ),
        (
            "negative/n09_receipt_for_another_binding_digest.yaml",
            "transactions",
            "all_receipts_rejected",
            ["provider_binding_digest_sha256"],
        ),
        (
            "negative/n10_receipt_from_an_in_memory_subject.yaml",
            "transactions",
            "all_receipts_rejected",
            ["non_live_subject"],
        ),
        (
            "negative/n11_receipt_from_another_deployment.yaml",
            "transactions",
            "all_receipts_rejected",
            ["deployment_profile"],
        ),
        (
            "negative/n21_receipt_from_another_server_version.yaml",
            "transactions",
            "all_receipts_rejected",
            ["server_version"],
        ),
        (
            "negative/n22_receipt_without_server_version.yaml",
            "transactions",
            "all_receipts_rejected",
            ["missing:provider_server_version"],
        ),
        (
            "negative/n23_receipt_of_another_family.yaml",
            "transactions",
            "all_receipts_rejected",
            ["family"],
        ),
        (
            "negative/n24_receipt_without_executor_identity.yaml",
            "transactions",
            "all_receipts_rejected",
            ["missing:executor_identity"],
        ),
        (
            "negative/n25_receipt_with_unparseable_execution_time.yaml",
            "transactions",
            "all_receipts_rejected",
            ["executed_at"],
        ),
        (
            "negative/n12_newer_failing_receipt.yaml",
            "transactions",
            "newest_qualifying_verdict_negative",
            [],
        ),
        (
            "negative/n26_receipts_ordered_by_instant_not_text.yaml",
            "transactions",
            "newest_qualifying_verdict_negative",
            [],
        ),
    ],
    ids=[
        "no_receipt",
        "wrong_digest",
        "fake_subject",
        "wrong_deployment",
        "wrong_version",
        "absent_version",
        "wrong_family",
        "no_executor",
        "naive_time",
        "newer_fail",
        "newer_fail_by_instant",
    ],
)
def test_the_proof_gap_names_why_a_token_is_not_runtime_qualified(
    name, token, gap, reasons, technology_capabilities, ledger_bindings
):
    got = _evidence(name, technology_capabilities, ledger_bindings)
    assert got["tokens"][token]["result"] == pc.SEMANTIC
    evidence = got["runtime_evidence"][token]
    assert evidence["status"] == "gap"
    assert evidence["gap"] == gap
    assert [r["reason"] for r in evidence["rejected"]] == reasons
    if gap == "newest_qualifying_verdict_negative":
        assert set(evidence["receipt"]) == BOUND
        assert evidence["receipt"]["verdict"] == "fail"


def test_a_token_decided_before_d2_eval_08_considers_no_receipt(
    technology_capabilities, ledger_bindings
):
    got = _evidence(
        "negative/n17_ledger_mongodb_state_requirements_fail_closed_on_query_filters.yaml",
        technology_capabilities,
        ledger_bindings,
    )
    assert got["runtime_evidence"]["server_authoritative_time_in_query_filters"] == {
        "status": "not_reached",
        "decided_by": "D2-EVAL-02",
    }


def test_the_qualifying_receipt_is_bound_by_every_coordinate(
    technology_capabilities, ledger_bindings
):
    name = "positive/p06_ledger_mongodb_receipt_bound_to_canonical_digest.yaml"
    doc = _load(FIXTURES / name)
    got = _run(doc, technology_capabilities, ledger_bindings)
    evidence = got["runtime_evidence"]["transactions"]
    assert evidence["status"] == "qualified"
    assert set(evidence["receipt"]) == BOUND
    source = doc["case"]["receipts"][0]
    for key in BOUND - {"executed_at_instant"}:
        assert evidence["receipt"][key] == source[key], key
    assert evidence["receipt"]["executed_at_instant"] == "2026-11-11T00:00:00+00:00"
    assert (
        evidence["receipt"]["provider_binding_digest_sha256"] == got["binding_digest"]
    )


def test_a_newer_nonqualifying_receipt_does_not_supersede_an_older_pass(
    technology_capabilities, ledger_bindings
):
    doc = copy.deepcopy(
        _load(
            FIXTURES
            / "positive/p02_passing_receipts_for_every_token_are_runtime_qualified.yaml"
        )
    )
    older_pass = next(
        r for r in doc["case"]["receipts"] if r["token"] == "transactions"
    )
    newer_fail = dict(
        older_pass,
        verdict="fail",
        executed_at="2026-11-12T00:00:00Z",
        subject_kind="in_memory",
    )
    doc["case"]["receipts"].append(newer_fail)
    got = _run(doc, technology_capabilities, ledger_bindings)
    assert got["tokens"]["transactions"]["result"] == pc.RUNTIME
    evidence = got["runtime_evidence"]["transactions"]
    assert evidence["status"] == "qualified"
    assert evidence["receipt"]["verdict"] == "pass"
    assert evidence["receipt"]["executed_at"] == older_pass["executed_at"]
    assert evidence["rejected"] == [
        {"executed_at": "2026-11-12T00:00:00Z", "reason": "non_live_subject"}
    ]


def test_a_newer_qualifying_failure_does_supersede_an_older_pass(
    technology_capabilities, ledger_bindings
):
    # The other side of the distinction: the same newer fail, but from a live subject.
    doc = copy.deepcopy(
        _load(
            FIXTURES
            / "positive/p02_passing_receipts_for_every_token_are_runtime_qualified.yaml"
        )
    )
    older_pass = next(
        r for r in doc["case"]["receipts"] if r["token"] == "transactions"
    )
    doc["case"]["receipts"].append(
        dict(older_pass, verdict="fail", executed_at="2026-11-12T00:00:00Z")
    )
    got = _run(doc, technology_capabilities, ledger_bindings)
    assert got["tokens"]["transactions"]["result"] == pc.SEMANTIC
    evidence = got["runtime_evidence"]["transactions"]
    assert evidence["gap"] == "newest_qualifying_verdict_negative"
    assert evidence["receipt"]["executed_at"] == "2026-11-12T00:00:00Z"
    assert evidence["rejected"] == []


def test_no_receipt_never_blocks_the_build(technology_capabilities, ledger_bindings):
    # Runtime qualification is not an admission precondition: zero receipts leave the
    # admitted, cited tokens semantically_compatible, which resolves.
    got = _evidence(
        "positive/p05_ledger_mongodb_replica_set_cited_tokens.yaml",
        technology_capabilities,
        ledger_bindings,
    )
    assert got["outcome"] == pc.RESOLVED
    assert {e["gap"] for e in got["runtime_evidence"].values()} == {"no_receipt"}


def test_currentness_is_binding_identity_only_and_no_expiry_is_invented(
    technology_capabilities, ledger_bindings
):
    got = _evidence(
        "positive/p02_passing_receipts_for_every_token_are_runtime_qualified.yaml",
        technology_capabilities,
        ledger_bindings,
    )
    for evidence in got["runtime_evidence"].values():
        assert evidence["currentness_basis"] == [
            "provider_binding_id",
            "provider_binding_digest_sha256",
        ]
    source = inspect.getsource(pc).lower()
    for invented in ("max_age", "expires", "timedelta", "ttl"):
        assert invented not in source, invented


def test_a_repeated_required_token_is_reported_once(
    technology_capabilities, ledger_bindings
):
    # Review finding (#89): deciding a repeated token must not re-append its receipts.
    doc = copy.deepcopy(
        _load(FIXTURES / "negative/n10_receipt_from_an_in_memory_subject.yaml")
    )
    single = _run(doc, technology_capabilities, ledger_bindings)
    doc["case"]["required_capabilities"] = ["transactions", "transactions"]
    repeated = _run(doc, technology_capabilities, ledger_bindings)
    assert repeated["tokens"]["transactions"] == single["tokens"]["transactions"]
    assert repeated["tokens"]["transactions"]["receipts_ignored"] == 1
    assert (
        repeated["runtime_evidence"]["transactions"]
        == single["runtime_evidence"]["transactions"]
    )

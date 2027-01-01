"""Pattern obligations and provider compatibility in a product build (ADR-0017).

The subject is the l9-state specimen: one Node with two adapters on its store port. Without the gate
the candidate fields are descriptive. With it they are read from the candidate schema carried under
``tests/fixtures/topology-provider-inputs/candidate/``, served from a git object store as any candidate
revision is. That file is not admitted and not the v3.66.0 schema: it also holds the behavior-contract
fields of v3.67.0, which nothing here reads.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path

import pytest
import yaml
from test_authority_pin_move_v3_47 import _catalog_bytes
from test_implementation import _BINDING, _compile, _rewrite_topology, _state
from test_python_node import _bind_at

from l9_semantic_compiler.cli import main
from l9_semantic_compiler.engine.canonical import digest
from l9_semantic_compiler.engine.errors import (
    InvalidRequest,
    InvalidSpec,
    UnsatisfiedPrecondition,
)
from l9_semantic_compiler.engine.loader import require_unrepeated_keys
from l9_semantic_compiler.engine.solver_profile import (
    FAIL,
    INVALID,
    PASS,
    SOLVER_PROFILE_CATALOG_PINS,
    UNKNOWN,
)
from l9_semantic_compiler.passes.declared_shapes import TOPOLOGY, shape_problems
from l9_semantic_compiler.passes.pattern_port_obligations import (
    IR_SCHEMA_CATALOG,
    PATTERN_DERIVATION_CATALOG_PINS,
    REPLAY_REVISIONS,
)
from l9_semantic_compiler.passes.topology_inputs import _READ_LISTS, unreadable_inputs
from l9_semantic_compiler.passes.topology_inputs import (
    TOPOLOGY_INPUTS_PENDING_ADMISSION_GATE as GATE,
)
from l9_semantic_compiler.product.compiler import (
    _HISTORICAL_REPLAY_CATALOG_PINS,
    _catalog_pins_for_revision,
    _pinned_catalog,
    compile_implementation,
    compile_product,
    refuse_pending_admission,
    verify_implementation_build,
    write_implementation_build,
)
from l9_semantic_compiler.product.stage_validation import BLK_1
from l9_semantic_compiler.product.topology_inputs_candidate import (
    candidate_topology_inputs,
)
from l9_semantic_compiler.product.topology_semantics import topology_semantics

FIXTURES = Path("tests/fixtures/topology-provider-inputs")
SCHEMA = FIXTURES / "candidate/product_topology.schema.yaml"
STORE = "urn:l9:state:port:StateStore:1.0"
PROVIDER_ADAPTER = "urn:l9:state:adapter:MongoStateStore:1.0"
LOCAL_ADAPTER = "urn:l9:state:adapter:MemoryStateStore:1.0"
PATTERN = "l9.pattern/provider-neutral-persistence@1"
ROLE = {"pattern_ref": PATTERN, "source_field": "structure.nodes"}
PORT_ROLE = {**ROLE, "item": "storage_port"}
ADAPTER_ROLE = {**ROLE, "item": "storage_adapter"}
PORT_OBLIGATION = f"{PATTERN}#structural_requirement/role:storage_port"
ADAPTER_OBLIGATION = f"{PATTERN}#structural_requirement/role:storage_adapter"
ENTRY = {
    "adapter_ref": PROVIDER_ADAPTER,
    "provider_binding_ref": "l9.binding/provider/mongodb@1",
    "deployment_profile": "replica_set",
    "server_version": "9.0",
}


DERIVATION_GROUP = sorted([*PATTERN_DERIVATION_CATALOG_PINS, IR_SCHEMA_CATALOG])


def _git(root: Path, *argv: str) -> str:
    return subprocess.run(
        ["git", "-C", str(root), *argv], check=True, capture_output=True, text=True
    ).stdout.strip()


def _store(root: Path, schema: bytes) -> tuple[Path, str]:
    (root / "semantics").mkdir(parents=True)
    (root / "semantics/product_topology.schema.yaml").write_bytes(schema)
    _git(root, "init", "-q")
    _git(root, "add", "--", "semantics")
    identity = ["-c", "user.name=t", "-c", "user.email=t@example.invalid"]
    _git(root, *identity, "commit", "-q", "-m", "candidate")
    return root / ".git", _git(root, "rev-parse", "HEAD")


@pytest.fixture(scope="module")
def store(tmp_path_factory) -> tuple[Path, str]:
    return _store(tmp_path_factory.mktemp("candidate"), SCHEMA.read_bytes())


@pytest.fixture(scope="module")
def candidate(store):
    root, revision = store
    return candidate_topology_inputs(
        gate=GATE, authority_root=root, candidate_revision=revision
    )


def _port(topology: dict, ref: str) -> dict:
    return next(p for p in topology["ports"]["outbound"] if p["port_ref"] == ref)


def _adapter(topology: dict, ref: str) -> dict:
    return next(a for a in topology["adapters"]["provider"] if a["adapter_ref"] == ref)


def _declare(args: dict, *, entry=None, required=("transactions",), **extra) -> None:
    def mutate(topology):
        port = _port(topology, STORE)
        port["required_capabilities"] = list(required)
        port["pattern_role_refs"] = [dict(PORT_ROLE)]
        if "optional" in extra:
            port["optional_capabilities"] = list(extra["optional"])
        _adapter(topology, PROVIDER_ADAPTER)["pattern_role_refs"] = [dict(ADAPTER_ROLE)]
        topology["bindings"] = {"provider_bindings": [{**ENTRY, **(entry or {})}]}
        if "mutate" in extra:
            extra["mutate"](topology)

    _rewrite_topology(args, mutate)


def _without_roles(topology: dict) -> None:
    for entry in (_port(topology, STORE), _adapter(topology, PROVIDER_ADAPTER)):
        del entry["pattern_role_refs"]


def _stage(build, stage_id="provider_bindings"):
    return next(v for v in build.stage_verdicts if v.stage_id == stage_id)


def _implement(args, build):
    return compile_implementation(
        build,
        authority_lock_path=args["authority_lock_path"],
        repository_path=args["repository_path"],
        target_binding=_BINDING,
    )


# ── Without the gate ─────────────────────────────────────────────────────────


def test_every_selected_pattern_obligation_is_derived_once_and_visible(tmp_path):
    build = compile_product(**_state(tmp_path))
    record = build.pattern_obligations
    assert record["derivation"]["status"] == "derived"
    ir = record["port_obligation_ir"]
    assert (
        ir["subject"]["topology_digest"] == build.product_topology_ir["source_digest"]
    )
    assert record["placements"] == []
    # Every obligation is listed, none is reported as realized, and none blocks the build.
    assert [r["id"] for r in record["residual_obligations"]] == [
        o["obligation_id"] for o in ir["obligations"]
    ]
    assert {r["result"] for r in record["residual_obligations"]} == {"unresolved"}
    assert record["realization"]["status"] == "not_claimed"
    assert not any("pattern" in str(u) for u in build.unresolved)
    assert "port_obligation_ir" not in build.product_manifest
    # Foundation RC-035: no stage claims to consume the IR.
    assert "port_obligation" not in json.dumps(
        [v.receipt_fields() for v in build.stage_verdicts]
    )


def test_the_fields_are_descriptive_at_a_revision_that_has_none(tmp_path):
    """A lock at v3.62.0 keeps the output it had, whatever its topology declares beside it."""
    args = _state(tmp_path)
    lock_path = Path(args["authority_lock_path"])
    lock = yaml.safe_load(lock_path.read_text())
    _bind_at(lock, "218057b0")
    lock_path.write_text(yaml.safe_dump(lock, sort_keys=False))
    _declare(args, entry={"deployment_profile": "standalone"})
    product, built = _compile(args)
    assert product.provider_compatibility == {}
    assert product.topology_inputs_label is None
    assert product.pattern_obligations["placements"] == []
    assert not any(str(u).startswith("topology_input:") for u in product.unresolved)
    assert "pattern/" not in yaml.safe_dump(built.implementation_ir["conformance"])
    assert "pending_admission" not in built.receipt["governing_coordinates"]
    verdict = _stage(product)
    assert (verdict.result, verdict.evidence["blocker"]) == (UNKNOWN, BLK_1)


# ── With the gate: placement ─────────────────────────────────────────────────


def test_a_declared_role_becomes_a_conformance_obligation_of_its_port_or_adapter(
    tmp_path, candidate
):
    args = _state(tmp_path)
    _declare(args)
    default = compile_product(**args)
    product = compile_product(**args, topology_inputs=candidate)
    # The manifest is the same document: nothing candidate enters it.
    assert product.product_manifest == default.product_manifest
    built = _implement(args, product).implementation_ir
    # The pinned schema and the candidate one decide the same.
    assert _implement(args, default).implementation_ir == built
    assert built["conformance"][-2:] == [
        {"obligation_ref": ADAPTER_OBLIGATION, "applies_to": [PROVIDER_ADAPTER]},
        {"obligation_ref": PORT_OBLIGATION, "applies_to": [STORE]},
    ]
    _declare(args, mutate=_without_roles)
    plain = _implement(args, compile_product(**args)).implementation_ir
    assert plain["conformance"] == built["conformance"][:-2]
    # Placed obligations leave the residual list; every other one stays there.
    record = product.pattern_obligations
    residual = {r["id"] for r in record["residual_obligations"]}
    assert residual.isdisjoint({PORT_OBLIGATION, ADAPTER_OBLIGATION})
    assert record["summary"]["placed"] + record["summary"]["residual"] == len(
        record["port_obligation_ir"]["obligations"]
    )


def test_output_that_read_candidate_fields_is_labelled_and_refused_by_consumers(
    tmp_path, candidate
):
    args = _state(tmp_path)
    _declare(args)
    built = _implement(args, compile_product(**args, topology_inputs=candidate))
    label = built.receipt["governing_coordinates"]["pending_admission"]
    assert label["gate"] == GATE
    assert label["admitted"] is False
    with pytest.raises(UnsatisfiedPrecondition):
        refuse_pending_admission(built.implementation_ir, built.receipt)
    write_implementation_build(built, tmp_path / "out")
    with pytest.raises(UnsatisfiedPrecondition):
        verify_implementation_build(tmp_path / "out")


@pytest.mark.parametrize(
    ("declared", "named"),
    [
        (
            {"entry": {"deployment_profile": "standalone"}},
            "stage_verdict:provider_bindings",
        ),
        (
            {"entry": {"server_version": 9.0}},
            f"topology_input:server_version_invalid:{PROVIDER_ADAPTER}",
        ),
        (
            {"mutate": lambda t: _port(t, STORE).update(pattern_role_refs=["junk"])},
            f"topology_input:pattern_role_ref_invalid:{STORE}",
        ),
        (
            {"without": True},
            "pattern_role_refs_undecided:optional_source_group_absent:"
            + ",".join(DERIVATION_GROUP),
        ),
    ],
    ids=["incompatible", "invalid_input", "invalid_role", "undecided_role"],
)
def test_a_manifest_that_names_a_candidate_decision_is_labelled(
    tmp_path, candidate, declared, named
):
    args = _state(tmp_path)
    if declared.pop("without", False):
        _without(args, DERIVATION_GROUP)
    _declare(args, **declared)
    default = compile_product(**args).product_manifest
    manifest = compile_product(**args, topology_inputs=candidate).product_manifest
    assert "pending_admission" not in default
    assert named in manifest["unresolved"]
    assert manifest["pending_admission"] == candidate.label
    # The label is content: the digest covers it. Nothing else moves but what the candidate named.
    unsealed = {k: v for k, v in manifest.items() if k != "manifest_digest"}
    assert manifest["manifest_digest"] == digest(unsealed)
    added = ("pending_admission", "manifest_digest", "unresolved")
    assert {k: v for k, v in manifest.items() if k not in added} == {
        k: v for k, v in default.items() if k not in added
    }


@pytest.mark.parametrize("declared", ["placed", "refused", "undecided"])
def test_a_pattern_record_that_read_roles_is_labelled(tmp_path, candidate, declared):
    """F-235-3: the placements, and what stays residual, are decisions from candidate fields."""
    args = _state(tmp_path)
    if declared == "undecided":
        _without(args, DERIVATION_GROUP)
    roles = [{**ROLE, "item": "no_such_role"}] if declared == "refused" else [PORT_ROLE]
    _declare(args, mutate=lambda t: _port(t, STORE).update(pattern_role_refs=roles))
    record = compile_product(**args, topology_inputs=candidate).pattern_obligations
    assert record["pending_admission"] == candidate.label
    unsealed = {k: v for k, v in record.items() if k != "document_digest"}
    assert record["document_digest"] == digest(unsealed)
    assert "pending_admission" not in compile_product(**args).pattern_obligations


def test_a_pattern_record_that_read_no_role_is_the_record_without_the_gate(
    tmp_path, candidate
):
    args = _state(tmp_path)
    _declare(args, mutate=_without_roles)
    gated = compile_product(**args, topology_inputs=candidate)
    assert gated.topology_inputs_label is not None  # the provider inputs were read
    assert gated.pattern_obligations == compile_product(**args).pattern_obligations


def test_the_gate_changes_nothing_for_a_topology_that_declares_no_candidate_field(
    tmp_path, candidate
):
    args = _state(tmp_path)
    default, plain = _compile(args)
    gated = compile_product(**args, topology_inputs=candidate)
    built = _implement(args, gated)
    assert built.implementation_ir == plain.implementation_ir
    assert built.receipt == plain.receipt
    assert gated.unresolved == default.unresolved
    # It names a provider and gives none of its inputs: said so, and never a pass.
    assert gated.provider_compatibility["applicability"] == "inputs_undeclared"
    assert _stage(gated).result == UNKNOWN


@pytest.mark.parametrize(
    ("role", "code"),
    [
        ({**ROLE, "item": "no_such_role"}, "pattern_item_unknown"),
        (
            {
                "pattern_ref": "l9.pattern/semantic-core-provider-adapter@1",
                "source_field": "structure.nodes",
                "item": "semantic_port",
            },
            "pattern_not_selected",
        ),
        ({**PORT_ROLE, "source_field": "forbidden"}, "pattern_source_field_invalid"),
        ({**PORT_ROLE, "status": "satisfied"}, "pattern_role_ref_invalid"),
    ],
)
def test_an_invalid_role_refuses_the_topology_by_code_and_place(
    tmp_path, candidate, role, code
):
    args = _state(tmp_path)
    _declare(
        args,
        mutate=lambda t: _port(t, STORE).update(pattern_role_refs=[role]),
    )
    product = compile_product(**args, topology_inputs=candidate)
    assert f"topology_input:{code}:{STORE}" in product.unresolved
    assert product.resolved is False
    assert PORT_OBLIGATION not in {
        p["obligation_ref"] for p in product.pattern_obligations["placements"]
    }
    with pytest.raises(UnsatisfiedPrecondition):
        _implement(args, product)


# ── With the gate: Stage 11 ──────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("declared", "result", "outcome", "codes"),
    [
        ({}, PASS, "resolved", []),
        ({"entry": {"deployment_profile": "standalone"}}, FAIL, "incompatible", []),
        ({"entry": {"server_version": "8.0"}}, UNKNOWN, "unresolved", []),
        ({"required": ["no_such_token"]}, UNKNOWN, "unresolved", []),
        (
            {"entry": {"provider_binding_ref": "unknown"}},
            UNKNOWN,
            "unresolved",
            ["provider_binding_undeclared"],
        ),
        (
            {"optional": ["serializable_isolation"]},
            UNKNOWN,
            "unresolved",
            ["optional_capability_unresolved"],
        ),
    ],
)
def test_stage_11_aggregates_what_the_entry_decides(
    tmp_path, candidate, declared, result, outcome, codes
):
    args = _state(tmp_path)
    _declare(args, **declared)
    product = compile_product(**args, topology_inputs=candidate)
    record = product.provider_compatibility
    (entry,) = record["entries"]
    assert (entry["outcome"], entry["unresolved"]) == (outcome, codes)
    # The in-memory adapter claims no provider: named, and never evidence for the port.
    assert record["not_applicable"] == [
        {"adapter_ref": LOCAL_ADAPTER, "port_ref": STORE}
    ]
    verdict = _stage(product)
    assert verdict.result == result
    assert verdict.evidence["provider_compatibility"] == record
    # A decided incompatibility blocks through the mandatory-stage rule; an unknown never does.
    assert ("stage_verdict:provider_bindings" in product.unresolved) is (result == FAIL)
    if result == FAIL:
        assert product.resolved is False
        assert "provider_bindings" in product.stage_qualification["blocking_stages"]
        with pytest.raises(UnsatisfiedPrecondition):
            _implement(args, product)


STAGE_GROUP = tuple(SOLVER_PROFILE_CATALOG_PINS)


@pytest.mark.parametrize("absent", [(), STAGE_GROUP], ids=["whole", "no_stage_group"])
def test_an_incompatible_provider_is_named_and_never_lowered_with_any_valid_lock(
    tmp_path, candidate, absent
):
    """F-235-1: without the stage group no stage is mandatory, and the decision still stands."""
    args = _without(_state(tmp_path), absent)
    _declare(args, entry={"deployment_profile": "standalone"})
    product = compile_product(**args, topology_inputs=candidate)
    assert product.stage_qualification["profile_resolved"] is (absent == ())
    assert f"provider_incompatible:{PROVIDER_ADAPTER}:{STORE}" in product.unresolved
    assert product.resolved is False
    assert product.product_manifest["pending_admission"] == candidate.label
    with pytest.raises(UnsatisfiedPrecondition):
        _implement(args, product)
    # A compatible provider under the same lock lowers.
    _declare(args)
    assert _implement(args, compile_product(**args, topology_inputs=candidate))


@pytest.mark.parametrize(
    "catalog", ["technology_capabilities.yaml", "binding_catalog.yaml"]
)
def test_provider_inputs_no_catalog_can_judge_leave_the_product_unresolved(
    tmp_path, candidate, catalog
):
    args = _state(tmp_path)
    _declare(args, entry={"deployment_profile": "standalone"})
    path = Path(args["authority_lock_path"])
    lock = yaml.safe_load(path.read_text())
    lock["authority"]["current_global_sources"][catalog]["blob_sha"] = "0" * 40
    path.write_text(yaml.safe_dump(lock, sort_keys=False))
    product = compile_product(**args, topology_inputs=candidate)
    assert product.provider_compatibility["applicability"] == "authority_unresolved"
    assert product.unresolved[-1] == (
        f"provider_inputs_undecided:{catalog}:"
        "catalog_coordinates_differ_from_the_compiler_pin"
    )
    assert product.resolved is False


def test_a_contradictory_provider_name_is_invalid_not_unknown(tmp_path, candidate):
    args = _state(tmp_path)
    _declare(args, entry={"technology_ref": "postgresql"})
    product = compile_product(**args, topology_inputs=candidate)
    assert _stage(product).result == INVALID
    code = f"topology_input:provider_name_contradicted:{PROVIDER_ADAPTER}"
    assert code in product.unresolved
    assert product.resolved is False


def test_a_version_given_as_a_number_is_invalid_and_its_entry_says_nothing_else(
    tmp_path, candidate
):
    args = _state(tmp_path)
    _declare(args, entry={"server_version": 9.0})
    product = compile_product(**args, topology_inputs=candidate)
    code = f"topology_input:server_version_invalid:{PROVIDER_ADAPTER}"
    assert code in product.unresolved
    assert _stage(product).result == INVALID
    (entry,) = product.provider_compatibility["entries"]
    assert entry["invalid"] == ["server_version_invalid"]
    assert (entry["result"], entry["outcome"]) == (None, None)


def test_a_missing_optional_capability_degrades_only_under_a_resolved_contract(
    tmp_path, candidate
):
    """Transactions need a replicated deployment, so a standalone one lacks them."""

    def compiled(where: Path, contract: str | None):
        args = _state(where)
        _declare(
            args,
            required=["conditional_updates"],
            optional=["transactions"],
            entry={"deployment_profile": "standalone"},
            mutate=lambda t: (
                t.setdefault("runtime", {}).update(degradation_contract_refs=[contract])
                if contract
                else None
            ),
        )
        return compile_product(**args, topology_inputs=candidate)

    # A contract the product's own declared sources resolve.
    contract = "urn:l9:state:contract:StateStorePort:1.0"
    accepted = compiled(tmp_path / "accepted", contract)
    assert _stage(accepted).result == PASS
    assert accepted.provider_compatibility["degradations"] == [
        {
            "port_ref": STORE,
            "adapter_ref": PROVIDER_ADAPTER,
            "capability": "transactions",
            "contract_refs": [contract],
        }
    ]
    for name, ref in (("none", None), ("foreign", "urn:example:contract:Absent:1.0")):
        refused = compiled(tmp_path / name, ref)
        assert _stage(refused).result == UNKNOWN
        assert refused.provider_compatibility["degradations"] == []
        (entry,) = refused.provider_compatibility["entries"]
        assert entry["unresolved"] == [
            "optional_capability_missing_without_degradation_contract"
        ]


def test_two_providers_on_one_port_are_judged_apart_and_never_chosen_between(
    tmp_path, candidate
):
    second = "urn:l9:state:adapter:SecondStateStore:1.0"

    def two(entry):
        def mutate(topology):
            twin = {**_adapter(topology, PROVIDER_ADAPTER), "adapter_ref": second}
            twin.pop("pattern_role_refs")
            topology["adapters"]["provider"].append(twin)
            topology["bindings"]["provider_bindings"].append(
                {**ENTRY, "adapter_ref": second, **entry}
            )

        return mutate

    args = _state(tmp_path / "both")
    _declare(args, mutate=two({}))
    both = compile_product(**args, topology_inputs=candidate)
    assert _stage(both).result == PASS
    record = both.provider_compatibility
    assert [e["adapter_ref"] for e in record["entries"]] == [PROVIDER_ADAPTER, second]
    # No substitution contract is named, so none is implied by both being compatible.
    assert record["substitutable"] == []
    assert not {"selected", "primary", "fallback"} & set(record)

    args = _state(tmp_path / "one")
    _declare(args, mutate=two({"deployment_profile": "standalone"}))
    one = compile_product(**args, topology_inputs=candidate)
    assert [e["outcome"] for e in one.provider_compatibility["entries"]] == [
        "resolved",
        "incompatible",
    ]
    assert _stage(one).result == FAIL


SECOND = "urn:l9:state:adapter:SecondStore:1.0"
PLAIN_PORT = "urn:l9:state:port:ScopeAuthorization:1.0"  # declares no capability list


def _second(*, entry=None, group="provider", **adapter):
    """A second provider adapter on a port that declares no capability, with an optional entry."""

    def mutate(topology):
        topology["adapters"].setdefault(group, []).append(
            {"adapter_ref": SECOND, "realizes_port": PLAIN_PORT, **adapter}
        )
        if entry is not None:
            topology["bindings"]["provider_bindings"].append(entry)

    return mutate


@pytest.mark.parametrize(
    ("mutate", "unjudged"),
    [
        (
            _second(
                entry={
                    "adapter_ref": SECOND,
                    "provider_binding_reff": "l9.binding/provider/mongodb@1",
                    "deployment_profil": "standalone",
                },
                provider="MongoDB",
            ),
            {"adapter_ref": SECOND, "entry": 1, "reason": "entry_declares_no_input"},
        ),
        (
            _second(entry={"adapter_ref": SECOND, "target_state": "active"}),
            {"adapter_ref": SECOND, "entry": 1, "reason": "entry_declares_no_input"},
        ),
        (
            _second(provider="MongoDB"),
            {"adapter_ref": SECOND, "reason": "provider_adapter_has_no_entry"},
        ),
        (
            _second(provider_ref="l9.binding/provider/mongodb@1"),
            {"adapter_ref": SECOND, "reason": "provider_adapter_has_no_entry"},
        ),
        (
            _second(provider="MongoDB", group="providers"),
            {"adapter_ref": SECOND, "reason": "provider_adapter_in_no_adapter_group"},
        ),
        (
            lambda t: t["adapters"]["outbound"].append({"port_ref": STORE}),
            {
                "adapter_ref": None,
                "at": "outbound[0]",
                "reason": "adapter_unidentified",
            },
        ),
    ],
    ids=[
        "misspelt_entry",
        "descriptive_entry",
        "provider_without_entry",
        "provider_ref_without_entry",
        "misspelt_group",
        "adapter_without_identity",
    ],
)
def test_one_judged_provider_never_answers_for_one_nothing_judged(
    tmp_path, candidate, mutate, unjudged
):
    """F-235-2 (ruling A4): the first entry is compatible, and the stage is still unknown."""
    args = _state(tmp_path)
    _declare(args, mutate=mutate)
    product = compile_product(**args, topology_inputs=candidate)
    record = product.provider_compatibility
    assert [e["outcome"] for e in record["entries"]] == ["resolved"]
    assert record["unjudged"] == [unjudged]
    assert _stage(product).result == UNKNOWN
    assert _stage(product).evidence["provider_compatibility"]["unjudged"] == [unjudged]


def _put(path: str, value):
    """Set *path* of the topology; ``+`` as the last name appends to the list."""

    def mutate(topology):
        *parents, last = path.split(".")
        for key in parents:
            topology = topology.setdefault(key, {})
        if last == "+":
            topology.append(value)
        else:
            topology[last] = value

    return mutate


# (path, value, the field the refusal names). The first is the serious one: the text prohibits the
# provider the entry binds, and the entry used to read compatible with Stage 11 pass.
MALFORMED = [
    ("providers.prohibited", "MongoDB", "providers.prohibited is not a list"),
    (
        "providers.prohibited",
        {"provider": "MongoDB"},
        "providers.prohibited is not a list",
    ),
    ("providers.prohibited", True, "providers.prohibited is not a list"),
    (
        "providers.prohibited",
        [["MongoDB"]],
        "providers.prohibited[0] names no provider",
    ),
    (
        "providers.prohibited",
        [{"name": "MongoDB"}],
        "providers.prohibited[0] names no provider",
    ),
    (
        "providers.prohibited",
        [{"provider": ["MongoDB"]}],
        "providers.prohibited[0] names no provider",
    ),
    ("providers.prohibited", [""], "providers.prohibited[0] names no provider"),
    (
        "providers.prohibited",
        ["postgresql", " \t"],
        "providers.prohibited[1] names no provider",
    ),
    (
        "providers.prohibited",
        [{"provider": ""}],
        "providers.prohibited[0] names no provider",
    ),
    ("providers.allowed.+", " ", "providers.allowed[1] names no provider"),
    ("providers.allowed", "MongoDB", "providers.allowed is not a list"),
    ("providers.allowed.+", 7, "providers.allowed[1] names no provider"),
    (
        "providers.substitution_contract_refs",
        "x",
        "providers.substitution_contract_refs is not a list",
    ),
    ("bindings", True, "bindings is not a mapping"),
    ("bindings.provider_bindings", {}, "bindings.provider_bindings is not a list"),
    ("bindings.provider_bindings", True, "bindings.provider_bindings is not a list"),
    (
        "bindings.provider_bindings.+",
        "x",
        "bindings.provider_bindings[1] is not a mapping",
    ),
    (
        "bindings.provider_bindings.+",
        None,
        "bindings.provider_bindings[1] is not a mapping",
    ),
    ("adapters.outbound", True, "adapters.outbound is not a list"),
    ("adapters.integration", "x", "adapters.integration is not a list"),
    ("adapters.provider.+", "x", "adapters.provider[2] is not a mapping"),
    ("adapters.forbidden", PROVIDER_ADAPTER, "adapters.forbidden is not a list"),
    ("ports.extension", True, "ports.extension is not a list"),
    ("runtime", True, "runtime is not a mapping"),
    (
        "runtime.degradation_contract_refs",
        "x",
        "runtime.degradation_contract_refs is not a list",
    ),
    (
        "runtime.degradation_contract_refs",
        [7],
        "runtime.degradation_contract_refs[0] is not a text",
    ),
    (
        "architecture.required_pattern_refs",
        "x",
        "architecture.required_pattern_refs is not a list",
    ),
]


@pytest.mark.parametrize(
    ("path", "value", "problem"), MALFORMED, ids=[str(c[:2]) for c in MALFORMED]
)
def test_a_malformed_section_is_refused_by_field_and_never_read_as_absent(
    tmp_path, candidate, path, value, problem
):
    args = _state(tmp_path)
    _declare(args, mutate=_put(path, value))
    with pytest.raises(InvalidSpec) as refused:
        compile_product(**args, topology_inputs=candidate)
    assert problem in refused.value.diagnostics["problems"]
    topology = yaml.safe_load(Path(args["topology_path"]).read_text())
    if named := shape_problems(TOPOLOGY, topology):
        # Without the gate the table of declared shapes says the same of the same field.
        with pytest.raises(InvalidSpec) as plainly:
            compile_product(**args)
        assert plainly.value.diagnostics["problems"] == named
        assert named == [f"{TOPOLOGY}: {problem}"]
        return
    # Without the gate the same check reads the pinned schema's fields and names the same field.
    with pytest.raises(InvalidSpec) as admitted:
        compile_product(**args)
    assert admitted.value.diagnostics == refused.value.diagnostics


@pytest.mark.parametrize(
    ("path", "problem"),
    [
        ("ports", "ports is not a mapping"),
        ("adapters", "adapters is not a mapping"),
        ("providers", "providers is not a mapping"),
        ("architecture", "architecture is not a mapping"),
        ("ports.inbound", "ports.inbound is not a list"),
        (
            "architecture.required_pattern_refs",
            "architecture.required_pattern_refs is not a list",
        ),
    ],
)
def test_the_gated_check_comes_before_any_reader_that_would_crash(
    tmp_path, candidate, path, problem
):
    """The gates of compile_product read these with no typed failure of their own."""
    args = _state(tmp_path)
    _declare(args, mutate=_put(path, True))
    with pytest.raises(InvalidSpec) as refused:
        compile_product(**args, topology_inputs=candidate)
    assert problem in refused.value.diagnostics["problems"]


@pytest.mark.parametrize(
    ("field", "entry"),
    [
        ("port_ref", {"port_ref": 7, "required_capabilities": ["transactions"]}),
        ("adapter_ref", {"adapter_ref": ["x"], "provider": "MongoDB"}),
        ("realizes_port", {"adapter_ref": "a", "realizes_port": {"x": 1}}),
    ],
)
def test_an_identity_of_another_type_is_named_and_not_dropped(field, entry):
    section, group = (
        ("ports", "outbound") if field == "port_ref" else ("adapters", "provider")
    )
    assert unreadable_inputs({section: {group: [entry]}}) == [
        f"{section}.{group}[0].{field} is not a text"
    ]


def test_the_gated_check_speaks_before_the_table_of_declared_shapes(
    tmp_path, candidate
):
    """One document, two faults: the first is known to both checks, the second only to the table."""

    def mutate(topology):
        topology["providers"]["prohibited"] = "MongoDB"
        topology["purpose"]["non_goals"] = 7

    args = _state(tmp_path)
    _declare(args, mutate=mutate)
    with pytest.raises(InvalidSpec) as gated:
        compile_product(**args, topology_inputs=candidate)
    assert gated.value.diagnostics["problems"] == ["providers.prohibited is not a list"]
    with pytest.raises(InvalidSpec) as plain:
        compile_product(**args)
    assert plain.value.diagnostics["problems"] == [
        "product-topology: providers.prohibited is not a list",
        "product-topology: purpose.non_goals is not a list",
    ]


@pytest.mark.parametrize(
    "value", ["x", 7, True, [7], ["x"], [["x"]], [{"x": 1}], {"x": 1}], ids=repr
)
def test_both_checks_say_the_same_of_one_field(value):
    """Of each field and entry that both name, for every declaration the gated reader needs."""

    def named(problems):
        found = {}
        for problem in problems:
            where, _, said = problem.partition(" ")
            found[where] = said
        return found

    compared = 0
    for path in (*_READ_LISTS, *sorted({p.split(".")[0] for p in _READ_LISTS})):
        topology: dict = {}
        _put(path, value)(topology)
        gated = named(unreadable_inputs(topology))
        table = named(
            p.removeprefix(f"{TOPOLOGY}: ") for p in shape_problems(TOPOLOGY, topology)
        )
        for where in gated.keys() & table.keys():
            assert gated[where] == table[where], where
            compared += 1
    assert compared or value == ["x"]


def test_a_blank_name_in_an_allowed_mapping_is_refused(tmp_path, candidate):
    """The pinned schema's own shape does not see this one; the check of its reader does."""
    args = _state(tmp_path)
    _declare(args, mutate=_put("providers.allowed.+", {"provider": " "}))
    for inputs in ({"topology_inputs": candidate}, {}):
        with pytest.raises(InvalidSpec) as refused:
            compile_product(**args, **inputs)
        assert refused.value.diagnostics["problems"] == [
            "providers.allowed[1] names no provider"
        ]


def test_absent_null_and_empty_declarations_stay_absent(tmp_path, candidate):
    paths = ("providers.prohibited", "adapters.outbound", "ports.extension", "runtime")
    args = _state(tmp_path)
    _declare(args)
    default = compile_product(**args, topology_inputs=candidate)
    assert _stage(default).result == PASS
    for index, path in enumerate(paths):
        args = _state(tmp_path / str(index))
        _declare(args, mutate=_put(path, None))
        product = compile_product(**args, topology_inputs=candidate)
        assert (
            product.provider_compatibility["entries"]
            == (default.provider_compatibility["entries"])
        )
    assert unreadable_inputs({}) == []
    assert unreadable_inputs({"providers": {"allowed": [{"role": "x"}]}}) == []


def _rewrite_text(args: dict, change) -> None:
    """Change the topology as text, and keep its exact RepositorySpec binding current."""
    path = Path(args["topology_path"])
    raw = change(path.read_text())
    assert raw != path.read_text()
    path.write_text(raw)
    repository = Path(args["repository_path"])
    document = yaml.safe_load(repository.read_text())
    document["product_binding"]["topology"]["digest"] = (
        "sha256:" + hashlib.sha256(raw.encode()).hexdigest()
    )
    repository.write_text(yaml.safe_dump(document, sort_keys=False))


@pytest.mark.parametrize(
    ("change", "key"),
    [
        (
            lambda s: s.replace(
                "  prohibited:\n", "  prohibited: [mongodb]\n  prohibited:\n", 1
            ),
            "prohibited",
        ),
        (lambda s: "providers: {prohibited: [mongodb]}\n" + s, "providers"),
        (
            lambda s: s.replace(
                "    server_version: '9.0'\n",
                "    server_version: '8.0'\n    server_version: '9.0'\n",
                1,
            ),
            "server_version",
        ),
        (lambda s: s + "x-note:\n- [{a: 1, 'a': 2}]\n", "a"),
        (lambda s: s + "x-note: {<<: {a: 1, a: 2}}\n", "a"),
        (lambda s: s + "x-note: {<<: [{b: 1}, {a: 1, a: 2}]}\n", "a"),
        (lambda s: s + "x-note:\n  <<: &here\n    a: 1\n    a: 2\n", "a"),
        (lambda s: s + "x-note: {=: 1, =: 2}\n", "="),
        (lambda s: s + "x-note: {<<: {a: 1}, <<: {b: 1}}\n", "<<"),
    ],
    ids=[
        "field",
        "section",
        "entry_in_a_list",
        "descriptive_at_depth",
        "under_a_merge",
        "in_a_list_under_a_merge",
        "in_an_anchor_under_a_merge",
        "value_key",
        "two_merges",
    ],
)
def test_a_repeated_key_is_refused_with_and_without_the_gate_and_named(
    tmp_path, candidate, change, key
):
    """The parser keeps the last one, so the first `prohibited` used to vanish."""
    args = _state(tmp_path)
    _declare(args)
    _rewrite_text(args, change)
    with pytest.raises(InvalidSpec) as refused:
        compile_product(**args, topology_inputs=candidate)
    assert refused.value.diagnostics["repeated_key"] == key
    # The line of the second statement of the key.
    line = (
        args["topology_path"]
        .read_text()
        .splitlines()[refused.value.diagnostics["line"] - 1]
    )
    assert key in line
    with pytest.raises(InvalidSpec) as ungated:
        compile_product(**args)
    assert ungated.value.diagnostics == refused.value.diagnostics


def test_aliases_and_merge_keys_are_no_repeated_keys(tmp_path, candidate):
    args = _state(tmp_path)
    _declare(args)
    expected = compile_product(**args, topology_inputs=candidate)
    notes = (
        "x-notes:\n- &entry {a: 1, b: 2}\n- *entry\n- <<: *entry\n  a: other\n"
        "- <<: [*entry, {c: 1}]\n- =: 1\n"
    )
    _rewrite_text(args, lambda s: s + notes)
    product = compile_product(**args, topology_inputs=candidate)
    assert _stage(product).result == PASS
    assert product.unresolved == expected.unresolved
    assert product.product_topology_ir["payload"]["x-notes"][2] == {
        "a": "other",
        "b": 2,
    }


@pytest.mark.parametrize(
    "text",
    ["x: !!omap [? [a, b] : 1]", "x: !!pairs [? {a: 1} : 1]", "{<<: {a: 1}, '<<': 2}"],
)
def test_what_the_parser_keeps_apart_is_no_repeated_key(tmp_path, text):
    path = tmp_path / "product-topology.yaml"
    path.write_text(text)
    yaml.safe_load(text)
    require_unrepeated_keys(path)


def test_json_nested_deeper_than_the_check_reaches_is_refused_typed(tmp_path):
    path = tmp_path / "product-topology.json"
    path.write_text('{"a":' * 100_000 + "1" + "}" * 100_000)
    with pytest.raises(InvalidSpec, match="nested too deeply"):
        require_unrepeated_keys(path)


@pytest.mark.parametrize("levels", [100, 280, 400])
@pytest.mark.parametrize("shape", ["{a: %s}", "[%s]"], ids=["mappings", "lists"])
def test_the_check_reaches_every_depth_the_parse_accepts(tmp_path, levels, shape):
    """It walks without recursion: the parse is the only limit of a nested document."""
    path = tmp_path / "product-topology.yaml"
    before, after = shape.split("%s")
    for inner, repeated in (("{b: 1, c: 1}", False), ("{b: 1, b: 1}", True)):
        path.write_text(f"x: {before * levels}{inner}{after * levels}\n")
        yaml.safe_load(path.read_text())
        if not repeated:
            require_unrepeated_keys(path)
            continue
        with pytest.raises(InvalidSpec) as refused:
            require_unrepeated_keys(path)
        assert refused.value.diagnostics == {"repeated_key": "b", "line": 1}


@pytest.mark.parametrize("text", ['{"a": {"b": 1, "b": 2}}', '{"b": 1, "b": 1}'])
def test_a_repeated_key_of_a_json_topology_is_named_too(tmp_path, text):
    path = tmp_path / "product-topology.json"
    path.write_text(text)
    with pytest.raises(InvalidSpec) as refused:
        require_unrepeated_keys(path)
    assert refused.value.diagnostics["repeated_key"] == "b"
    path.write_text('{\t"a": {"b": 1}, "b": 1}')
    require_unrepeated_keys(path)


def test_every_committed_topology_is_readable():
    found = [
        Path("product-topology.yaml"),
        *Path("tests/specimens").glob("*/product-topology.yaml"),
        *Path("docs/evidence").rglob("product-topology.yaml"),
    ]
    assert len(found) > 10
    for path in found:
        assert unreadable_inputs(yaml.safe_load(path.read_text())) == [], path
        require_unrepeated_keys(path)


def test_a_field_the_candidate_does_not_list_is_permitted_and_recorded(
    tmp_path, candidate
):
    """entry_shapes.purpose: such a field is permitted and can never make a binding resolve."""
    args = _state(tmp_path)
    _declare(
        args,
        entry={"server_versoin": "8.0"},
        mutate=lambda t: (
            _port(t, STORE).update(optional_capabilites=["serializable_isolation"]),
            t["ports"].update(outbounds=[]),
            t["providers"].update(prohibitd=["mongodb"]),
            t.setdefault("runtime", {}).update(degradation_contracts=["x"]),
        ),
    )
    product = compile_product(**args, topology_inputs=candidate)
    assert not any(str(u).startswith("topology_input:") for u in product.unresolved)
    assert _stage(product).result == PASS
    recorded = {
        d["at"]: d["fields"]
        for d in product.provider_compatibility["descriptive_fields"]
    }
    assert recorded["bindings.provider_bindings[0]"] == ["server_versoin"]
    assert "optional_capabilites" in recorded[STORE]
    assert recorded["ports"] == ["outbounds"]
    assert recorded["providers"] == ["prohibitd"]
    assert recorded["runtime"] == ["degradation_contracts"]
    # Every field the candidate lists is read, so none of them is called descriptive.
    listed = {*ENTRY, "required_capabilities", "pattern_role_refs", "provider"}
    assert not listed & {field for fields in recorded.values() for field in fields}


@pytest.mark.parametrize(
    ("prohibited", "result", "named"),
    [
        (["postgresql"], PASS, []),
        # The provider the topology uses, by either name: refused since v3.66.0 (docs/adr/0026).
        (["MongoDB"], INVALID, []),
        (["l9.binding/provider/mongodb@1"], INVALID, []),
        (["MongoDB Atlas", "postgresql"], PASS, ["MongoDB Atlas"]),
        (["mongodb@1"], PASS, ["mongodb@1"]),
        (
            [
                "l9.binding/provider/mongodb@2",
                "provider_becomes_state_semantic_owner",
            ],
            PASS,
            [
                "l9.binding/provider/mongodb@2",
                "provider_becomes_state_semantic_owner",
            ],
        ),
    ],
)
def test_a_listed_text_that_names_no_registered_provider_is_recorded(
    tmp_path, candidate, prohibited, result, named
):
    """Recorded, and no verdict: every committed product prohibits roles in this list too."""
    args = _state(tmp_path)

    def mutate(topology):
        topology["providers"]["prohibited"] = prohibited
        topology["providers"]["allowed"].append("Some Cloud")

    _declare(args, mutate=mutate)
    product = compile_product(**args, topology_inputs=candidate)
    assert product.provider_compatibility["unregistered_names"] == {
        "allowed": ["Some Cloud"],
        "prohibited": named,
    }
    assert _stage(product).result == result


def test_a_product_without_a_provider_is_not_applicable_and_not_blocked(
    tmp_path, candidate
):
    args = _state(tmp_path)

    def provider_free(topology):
        topology["providers"]["allowed"] = []
        _adapter(topology, PROVIDER_ADAPTER).pop("provider")

    _rewrite_topology(args, provider_free)
    default = compile_product(**args)
    product = compile_product(**args, topology_inputs=candidate)
    assert product.provider_compatibility["applicability"] == "not_applicable"
    assert product.provider_compatibility["entries"] == []
    # Every section was read and none states a provider: not_applicable, and never blocking.
    assert _stage(product).result == "not_applicable"
    assert product.stage_qualification["not_applicable"] == ["provider_bindings"]
    assert product.unresolved == default.unresolved


@pytest.mark.parametrize("replay", sorted(REPLAY_REVISIONS))
def test_a_replay_lock_derives_and_judges_under_its_own_revision(
    tmp_path, candidate, replay
):
    """Byte-identical derivation inputs; each revision's own binding and technology catalogs."""
    pins = _catalog_pins_for_revision(replay)
    lock = yaml.safe_load(Path("semantics.lock.yaml").read_text())
    sources = lock["authority"]["current_global_sources"]
    for name in list(sources):
        if name not in {*pins, *PATTERN_DERIVATION_CATALOG_PINS}:
            del sources[name]
            continue
        sources[name]["source_revision"] = replay
        if name in _HISTORICAL_REPLAY_CATALOG_PINS[replay]:
            _, blob, semantic = pins[name]
            carried, _ = _catalog_bytes(name, blob)
            sources[name].update(
                path=str(carried), blob_sha=blob, semantic_digest=semantic
            )
    args = _state(tmp_path)
    _declare(args)
    found = topology_semantics(
        yaml.safe_load(Path(args["topology_path"]).read_text()),
        topology_digest="sha256:" + "0" * 64,
        lock=lock,
        lock_root=Path.cwd(),
        catalog=lambda name: _pinned_catalog(lock, Path.cwd(), name),
        resolved_contracts=set(),
        candidate=candidate,
    )
    ir = found.pattern_obligations["port_obligation_ir"]
    assert ir["provenance"]["authority_revision"] == replay
    assert found.pattern_obligations["summary"]["placed"] == 2
    (entry,) = found.provider_compatibility["entries"]
    assert entry["result"] == "semantically_compatible"


def test_an_ir_the_pinned_schema_rejects_is_never_placed(tmp_path, candidate):
    """The schema stands in for any pin: whichever one the lock names is the one that decides."""
    args = _state(tmp_path)
    _declare(args)
    lock = yaml.safe_load(Path("semantics.lock.yaml").read_text())

    def catalog(name):
        if name == "port_obligation_ir.schema.yaml":
            return {"type": "object", "required": ["absent"], "properties": {}}
        return _pinned_catalog(lock, Path.cwd(), name)

    found = topology_semantics(
        yaml.safe_load(Path(args["topology_path"]).read_text()),
        topology_digest="sha256:" + "0" * 64,
        lock=lock,
        lock_root=Path.cwd(),
        catalog=catalog,
        resolved_contracts=set(),
        candidate=candidate,
    ).pattern_obligations
    assert found["derivation"]["status"] == "unresolved"
    assert len(found["derivation"]["undecided_roles"]) == 2
    assert found["placements"] == []


def _without(args: dict, names) -> dict:
    """The product with *names* taken out of its lock."""
    path = Path(args["authority_lock_path"])
    lock = yaml.safe_load(path.read_text())
    for name in names:
        lock["authority"]["current_global_sources"].pop(name, None)
    path.write_text(yaml.safe_dump(lock, sort_keys=False))
    return args


@pytest.mark.parametrize(
    ("roles", "code"),
    [
        (["junk"], "pattern_role_ref_invalid"),
        ("junk", "pattern_role_ref_invalid"),
        ([PORT_ROLE, PORT_ROLE], "pattern_role_ref_invalid"),
        (
            [{**PORT_ROLE, "pattern_ref": "l9.pattern/runnable-node@9"}],
            "pattern_not_selected",
        ),
        (
            [{**PORT_ROLE, "source_field": "forbidden"}],
            "pattern_source_field_invalid",
        ),
    ],
)
def test_what_the_topology_alone_decides_is_refused_without_the_derivation_group(
    tmp_path, candidate, roles, code
):
    args = _without(_state(tmp_path), DERIVATION_GROUP)
    _declare(args, mutate=lambda t: _port(t, STORE).update(pattern_role_refs=roles))
    product = compile_product(**args, topology_inputs=candidate)
    assert f"topology_input:{code}:{STORE}" in product.unresolved
    assert product.resolved is False
    with pytest.raises(UnsatisfiedPrecondition):
        _implement(args, product)


def test_a_role_the_lock_cannot_judge_leaves_the_product_unresolved_and_names_the_group(
    tmp_path, candidate
):
    args = _without(_state(tmp_path), DERIVATION_GROUP)
    _declare(args)
    default = compile_product(**args)
    product = compile_product(**args, topology_inputs=candidate)
    reason = "pattern_role_refs_undecided:optional_source_group_absent:" + ",".join(
        DERIVATION_GROUP
    )
    assert product.unresolved == default.unresolved
    assert product.unresolved[-1] == reason
    assert product.resolved is False
    derivation = product.pattern_obligations["derivation"]
    assert derivation["undecided_roles"] == [
        {**ADAPTER_ROLE, "applies_to": [PROVIDER_ADAPTER]},
        {**PORT_ROLE, "applies_to": [STORE]},
    ]
    for build in (product, default):
        with pytest.raises(UnsatisfiedPrecondition):
            _implement(args, build)


def test_a_product_without_roles_resolves_under_the_gate_without_the_derivation_group(
    tmp_path, candidate
):
    def no_roles(topology):
        for entry in (_port(topology, STORE), _adapter(topology, PROVIDER_ADAPTER)):
            del entry["pattern_role_refs"]

    args = _without(_state(tmp_path), DERIVATION_GROUP)
    _declare(args, mutate=no_roles)
    product = compile_product(**args, topology_inputs=candidate)
    assert product.unresolved == compile_product(**args).unresolved
    assert _implement(args, product).realizable is True
    assert product.pattern_obligations["derivation"]["status"] == "unresolved"
    assert "undecided_roles" not in product.pattern_obligations["derivation"]


def test_a_role_no_derived_obligation_answers_is_undecided_for_any_other_cause(
    tmp_path, candidate
):
    """The catalog is there, but a selected pattern it does not admit stops the derivation."""
    args = _state(tmp_path)

    def select_unadmitted(topology):
        refs = topology["architecture"]["required_pattern_refs"]
        topology["architecture"]["required_pattern_refs"] = [*refs, "l9.pattern/none@1"]

    _declare(args, mutate=select_unadmitted)
    product = compile_product(**args, topology_inputs=candidate)
    assert (
        "pattern_role_refs_undecided:l9.semantic-compiler.error/UNRESOLVED_REFERENCE"
        in product.unresolved
    )
    # The catalog itself still refuses an item it does not hold.
    _declare(
        args,
        mutate=lambda t: _port(t, STORE).update(
            pattern_role_refs=[{**ROLE, "item": "no_such_role"}]
        ),
    )
    product = compile_product(**args, topology_inputs=candidate)
    assert f"topology_input:pattern_item_unknown:{STORE}" in product.unresolved


def test_a_lock_without_the_derivation_catalogs_says_so_and_builds(tmp_path):
    args = _without(_state(tmp_path), DERIVATION_GROUP)
    build = compile_product(**args)
    derivation = build.pattern_obligations["derivation"]
    assert derivation["status"] == "unresolved"
    assert derivation["diagnostics"]["reason"] == "catalog_not_pinned_in_lock"
    assert build.pattern_obligations["port_obligation_ir"] is None
    assert not any("pattern" in str(u) for u in build.unresolved)


# ── The candidate loader ─────────────────────────────────────────────────────


def test_the_candidate_is_read_only_under_the_exact_gate_and_revision(store):
    root, revision = store
    for changed in (
        {"gate": None},
        {"gate": "admitted"},
        {"authority_root": None},
        {"candidate_revision": "HEAD"},
    ):
        with pytest.raises(InvalidRequest):
            candidate_topology_inputs(
                **{
                    "gate": GATE,
                    "authority_root": root,
                    "candidate_revision": revision,
                    **changed,
                }
            )


def _load_schema(where: Path, mutate) -> list[str]:
    """The parts the loader refuses in the mutated candidate; empty when it accepts it."""
    schema = yaml.safe_load(SCHEMA.read_text())
    mutate(schema)
    root, revision = _store(where, yaml.safe_dump(schema).encode())
    try:
        candidate_topology_inputs(
            gate=GATE, authority_root=root, candidate_revision=revision
        )
    except InvalidSpec as refused:
        return refused.diagnostics["differs_at"]
    return []


def _invert_optional_rule(schema):
    block = schema["provider_input_resolution"]
    said = "An optional capability never makes an entry"
    assert said in block["optional_capabilities"]
    block["optional_capabilities"] = block["optional_capabilities"].replace(
        said, "An optional capability always makes an entry"
    )


@pytest.mark.parametrize(
    ("mutate", "at"),
    [
        (_invert_optional_rule, "provider_input_resolution"),
        (
            lambda s: s["provider_input_resolution"]["refusals"].update(
                server_version_invalid="server_version is a number."
            ),
            "provider_input_resolution",
        ),
        (
            lambda s: s["provider_input_resolution"]["refusals"].pop(
                "server_version_invalid"
            ),
            "provider_input_resolution",
        ),
        (
            lambda s: s["entry_shapes"]["port_binding_list"]["fields"].pop(
                "pattern_role_refs"
            ),
            "entry_shapes.port_binding_list",
        ),
        (
            lambda s: s["entry_shapes"]["port_binding_list"]["resolution"].append(
                "required_capabilities_are_advisory"
            ),
            "entry_shapes.port_binding_list",
        ),
        (
            lambda s: s["pattern_role_resolution"]["source_fields"].update(
                forbidden="forbidden_surface"
            ),
            "pattern_role_resolution",
        ),
        (
            lambda s: s["provider_input_resolution"].update(evaluation="other"),
            "provider_input_resolution",
        ),
        (
            lambda s: s["semantic_rules"].append(
                "the_first_compatible_provider_binding_entry_is_selected"
            ),
            "semantic_rules",
        ),
        (
            lambda s: s.update(
                entry_order={"rule": "Provider entries are tried in order."}
            ),
            "entry_order",
        ),
        (
            lambda s: s["properties"]["providers"]["fields"].update(
                allowed="semantic_ref_list"
            ),
            "properties.providers",
        ),
        (
            lambda s: s["properties"]["bindings"]["fields"].update(
                provider_defaults={"rule": "An entry without a version has defaults."}
            ),
            "properties.bindings",
        ),
        (
            lambda s: s["properties"]["bindings"].update(
                defaults="An entry without a version is judged with defaults."
            ),
            "properties.bindings",
        ),
        (
            lambda s: s["properties"].update(
                provider_inputs={"type": "object", "fields": {"order": "string"}}
            ),
            "properties.provider_inputs",
        ),
        (
            lambda s: s["properties"]["deployment"]["fields"].update(
                server_version="server_version_line"
            ),
            "properties.deployment.fields.server_version",
        ),
        (
            lambda s: s["properties"]["runtime"].update(
                rule="A missing capability is a degradation without a contract."
            ),
            "properties.runtime.rule",
        ),
        (
            lambda s: s["properties"]["observability"]["fields"].update(
                provider_metrics="provider_input_list"
            ),
            "properties.observability.fields.provider_metrics",
        ),
        (
            lambda s: s["properties"].update(selection="The first provider wins."),
            "properties.selection",
        ),
        (lambda s: s["required"].append("providers"), "required"),
    ],
)
def test_a_candidate_part_with_another_meaning_is_refused_by_name(tmp_path, mutate, at):
    assert _load_schema(tmp_path / "x", mutate) == [at]


def _without_behavior(schema):
    """The behavior-contract fields the carried file also holds are no part of these inputs."""
    del schema["interface_behavior"]
    del schema["properties"]["contracts"]["fields"]["behavior"]
    schema["semantic_rules"] = [
        r for r in schema["semantic_rules"] if "behavior" not in r
    ]


def _with_unrelated(schema):
    schema["properties"]["contracts"]["fields"]["other"] = "semantic_ref_list"
    schema["properties"]["runtime"]["fields"]["other_refs"] = "semantic_ref_list"
    schema["properties"]["other"] = {"type": "object", "fields": {"a": "string"}}
    schema["required"].append("other")
    schema["entry_shapes"]["port_binding_list"]["fields"]["other_ref"] = "semantic_ref"
    schema["entry_shapes"]["other_list"] = {"item_type": "string"}
    schema["semantic_rules"].append("other_refs_resolve_through_their_owner")
    schema["other_resolution"] = {"rule": "Another subject."}


@pytest.mark.parametrize("mutate", [_without_behavior, _with_unrelated])
def test_what_the_compiler_does_not_consume_never_refuses_a_candidate(tmp_path, mutate):
    assert _load_schema(tmp_path / "x", mutate) == []


def test_the_v3_62_0_schema_is_no_candidate(tmp_path):
    """It has none of the fields this compiler reads."""
    prior = Path("authority/replay/218057b0/product_topology.schema.yaml")
    root, revision = _store(tmp_path / "x", prior.read_bytes())
    with pytest.raises(InvalidSpec):
        candidate_topology_inputs(
            gate=GATE, authority_root=root, candidate_revision=revision
        )


# ── The commands ─────────────────────────────────────────────────────────────


def _argv(command: str, args: dict, out: Path, *extra: str) -> list[str]:
    return [
        command,
        "--topology",
        str(args["topology_path"]),
        "--repository-spec",
        str(args["repository_path"]),
        "--workflow-spec",
        str(args["workflow_path"]),
        "--authority-lock",
        str(args["authority_lock_path"]),
        "--contract-catalog",
        str(args["contract_catalog_path"]),
        "--output-dir",
        str(out),
        *extra,
    ]


def test_the_commands_report_the_provider_result_only_under_the_gate(
    tmp_path, capsys, store
):
    root, revision = store
    args = _state(tmp_path)
    _declare(args)
    gate = [
        "--pending-admission-gate",
        GATE,
        "--candidate-authority-root",
        str(root),
        "--candidate-authority-revision",
        revision,
    ]
    main(_argv("product-build", args, tmp_path / "plain"))
    plain = yaml.safe_load(capsys.readouterr().out)
    assert set(plain) <= {
        "compiler_source",
        "resolved",
        "unresolved",
        "unresolved_detail",
        "files",
        "stage_qualification",
        "conformance_stages",
    }
    written = sorted(p.name for p in (tmp_path / "plain").iterdir())
    record = tmp_path / "pattern-obligations.yaml"
    out = ["--pattern-obligations-out", str(record)]
    main(_argv("product-build", args, tmp_path / "again", *out))
    capsys.readouterr()
    # The record is written only where it is asked for; the build's own files do not change.
    assert sorted(p.name for p in (tmp_path / "again").iterdir()) == written
    document = yaml.safe_load(record.read_text())
    assert document["port_obligation_ir"]["schema"] == "l9.port-obligation-ir/v1"
    assert document["summary"]["residual"] == len(document["residual_obligations"])
    main(_argv("product-build", args, tmp_path / "gated", *gate))
    gated = yaml.safe_load(capsys.readouterr().out)
    (entry,) = gated["provider_compatibility"]["entries"]
    assert entry["result"] == "semantically_compatible"
    assert gated["stage_11"]["evidence"]["provider_compatibility"]["entries"] == [entry]
    assert gated["pattern_obligations"]["placed"] == 2
    assert gated["pattern_obligations"]["pending_admission"]["gate"] == GATE
    main(_argv("product-build", args, tmp_path / "gated-out", *gate, *out))
    capsys.readouterr()
    labelled = yaml.safe_load(record.read_text())
    assert labelled["pending_admission"]["candidate_authority_revision"] == revision
    assert "pending_admission" not in document
    assert {k: v for k, v in gated.items() if k in ("resolved", "unresolved")} == {
        k: v for k, v in plain.items() if k in ("resolved", "unresolved")
    }
    binding = ["--target-binding", _BINDING]
    main(_argv("implementation-build", args, tmp_path / "ir", *binding, *gate))
    report = yaml.safe_load(capsys.readouterr().out)
    assert report["status"].startswith("pending_admission")
    assert report["pending_admission"]["gate"] == GATE


@pytest.mark.parametrize("command", ["product-build", "implementation-build"])
def test_the_commands_refuse_an_unknown_gate_and_an_ungated_candidate(
    tmp_path, capsys, command, store
):
    args = _state(tmp_path)
    for extra in (
        ["--pending-admission-gate", "admitted"],
        ["--candidate-authority-revision", store[1]],
    ):
        assert main(_argv(command, args, tmp_path / "out", *extra)) == 2
        assert "INVALID_REQUEST" in capsys.readouterr().out

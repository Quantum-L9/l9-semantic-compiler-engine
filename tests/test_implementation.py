"""Compilation Stage 14: resolved ProductManifest -> validated l9.implementation-ir/v1 (R4-B).

The canonical contract is l9.schema/implementation-ir@1 at the pinned candidate authority
(Quantum-L9/.github#218, not admitted). State acceptance uses the real l9-state topology specimen
plus the byte-exact implementation files its implementation_ref coordinates name
(tests/specimens/l9-state-implementation). A second, materially different Node (l9.ledger) is
derived from the specimen with every identity changed, to detect State coupling.
"""

from __future__ import annotations

import copy
import hashlib
import inspect
import tarfile
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
import yaml
from test_acceptance_l9_state import _specimen_args

from l9_semantic_compiler.cli import main
from l9_semantic_compiler.engine.canonical import digest
from l9_semantic_compiler.engine.errors import (
    AmbiguousSemantics,
    InvalidRequest,
    InvalidSpec,
    InvalidTargetBinding,
    RevisionMismatch,
    StructuralValidationFailed,
    TargetBindingMissing,
    TargetCapabilityInsufficient,
    UnresolvedReference,
    UnsatisfiedPrecondition,
)
from l9_semantic_compiler.passes import implementation as stage14
from l9_semantic_compiler.passes.implementation import (
    RULE_CHECKS,
    capabilities_without_operation,
    implementation_ir_violations,
    lower_implementation_ir,
    manifest_self_digest,
    verify_source_coordinate,
)
from l9_semantic_compiler.passes.realized_source import ONLY_RAISES, only_raises
from l9_semantic_compiler.passes.validate import schema_violations
from l9_semantic_compiler.product.compiler import (
    _target_contract_index,
    compile_implementation,
    compile_product,
    implementation_authority,
    verify_implementation_build,
    write_implementation_build,
)

REALIZATION_GAP = "resolved_manifest_gate:repository_structure_realized"
_BINDING = "l9.binding/python-gate-node@1"
_IMPLEMENTATION_EVIDENCE = Path("tests/specimens/l9-state-implementation")
_SCOPE_PORT = "urn:l9:state:port:ScopeAuthorization:1.0"


# ─────────────────────────────────────────────────────────────────────────────
# Fixtures
# ─────────────────────────────────────────────────────────────────────────────


def _carry_implementation(root: Path) -> None:
    """Extract the State implementation evidence into *root*, every member verified first."""
    record = yaml.safe_load((_IMPLEMENTATION_EVIDENCE / "SPECIMEN.yaml").read_text())
    archive = _IMPLEMENTATION_EVIDENCE / record["archive"]["path"]
    assert record["archive"]["sha256"] == (
        "sha256:" + hashlib.sha256(archive.read_bytes()).hexdigest()
    )
    with tarfile.open(archive, "r:gz") as tar:
        members = tar.getmembers()
        assert sorted(m.name for m in members) == sorted(record["files"])
        for member in members:
            assert member.isfile() and not member.name.startswith(("/", ".."))
            data = tar.extractfile(member).read()
            assert record["files"][member.name] == (
                "sha256:" + hashlib.sha256(data).hexdigest()
            )
            target = root / member.name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)


def _state(tmp_path, *, implementation=True):
    args = _specimen_args(tmp_path)
    if implementation:
        _carry_implementation(Path(args["repository_path"]).parent)
    return args


def _compile(args, binding=_BINDING):
    product = compile_product(**args)
    return product, compile_implementation(
        product,
        authority_lock_path=args["authority_lock_path"],
        repository_path=args["repository_path"],
        target_binding=binding,
    )


def _rewrite_topology(args, mutate):
    """Rewrite the topology through *mutate* and keep its exact RepositorySpec binding current."""
    topology_path, repository_path = (
        Path(args["topology_path"]),
        Path(args["repository_path"]),
    )
    topology = yaml.safe_load(topology_path.read_text())
    mutate(topology)
    raw = yaml.safe_dump(topology, sort_keys=False).encode()
    topology_path.write_bytes(raw)
    repository = yaml.safe_load(repository_path.read_text())
    repository["product_binding"]["topology"]["digest"] = (
        "sha256:" + hashlib.sha256(raw).hexdigest()
    )
    if repository["product_binding"].get("product_ref"):
        repository["product_binding"]["product_ref"] = topology["product"]["id"]
    repository_path.write_text(yaml.safe_dump(repository, sort_keys=False))


def _context(tmp_path):
    args = _state(tmp_path)
    product, built = _compile(args)
    return {
        "ir": built.implementation_ir,
        "manifest": product.product_manifest,
        "resolved": product.resolved,
        "authority": implementation_authority(args["authority_lock_path"]),
        "repo_root": Path(args["repository_path"]).parent,
    }


def _violated(ctx, ir):
    return {
        v["rule"]
        for v in implementation_ir_violations(
            ir,
            manifest=ctx["manifest"],
            resolved=ctx["resolved"],
            authority=ctx["authority"],
            repo_root=ctx["repo_root"],
        )
    }


def _ledger(tmp_path):
    """A materially different Node: new identities, 6 actions, a realized scope port, no catalog adapter."""
    args = _specimen_args(tmp_path)
    root = Path(args["repository_path"]).parent
    for path in root.rglob("*"):
        if (
            path.is_file()
            and ".github" not in path.parts
            and path.suffix
            in {
                ".yaml",
                ".json",
            }
        ):
            path.write_text(path.read_text().replace("urn:l9:state:", "urn:l9:ledger:"))
    pairs = {
        "ledger.append": ("Create", "Receipt"),
        "ledger.read": ("Read", "ReadResult"),
        "ledger.amend": ("Transition", "Receipt"),
        "ledger.list": ("List", "ListPage"),
        "ledger.watch": ("EventRead", "EventPage"),
        "ledger.inspect": ("OperationInspect", "OperationInspectResult"),
    }

    def mutate(t):
        t["product"]["id"] = "l9.ledger"
        effect = {
            "Create": "state_mutation",
            "Transition": "state_mutation",
        }
        t["interfaces"]["actions"] = [
            {
                "id": action,
                "capability_ref": "l9.capability/state",
                "contract_ref": f"urn:l9:ledger:State{request}Request:1.0",
                "result_contract_ref": f"urn:l9:ledger:State{result}:1.0",
                "effect_class": effect.get(request, "read_observation"),
            }
            for action, (request, result) in pairs.items()
        ]
        t["interfaces"]["forbidden_actions"] = ["ledger.purge"]
        t["effects"]["consequential_operations"] = ["ledger.append", "ledger.amend"]
        inbound = t["ports"]["inbound"][0]
        inbound["contract_refs"] = [
            a["contract_ref"] for a in t["interfaces"]["actions"]
        ]
        inbound["implementation_ref"] = "src/ledger/service.py::LedgerService"
        outbound = {p["port_ref"].split(":")[-2]: p for p in t["ports"]["outbound"]}
        outbound["StateStore"]["implementation_ref"] = (
            "src/ledger/ports.py::LedgerStore"
        )
        outbound["ContractCatalog"]["implementation_ref"] = (
            "src/ledger/ports.py::Catalog"
        )
        outbound["ScopeAuthorization"]["implementation_ref"] = (
            "src/ledger/ports.py::Scope"
        )
        t["adapters"]["inbound"][0]["implementation_ref"] = "src/ledger/gate.py"
        t["adapters"]["provider"] = [
            {
                **t["adapters"]["provider"][0],
                "implementation_ref": "src/ledger/mongo.py",
            }
        ]
        t["adapters"]["integration"] = [
            {
                "adapter_ref": "urn:l9:ledger:adapter:PolicyScope:1.0",
                "name": "PolicyScope",
                "realizes_port": "urn:l9:ledger:port:ScopeAuthorization:1.0",
                "implementation_ref": "src/ledger/policy.py::PolicyScope",
            }
        ]

    _rewrite_topology(args, mutate)
    sources = {
        "service.py": "class LedgerService:\n    pass\n",
        "ports.py": "class LedgerStore:\n    pass\n\n\nclass Catalog:\n    pass\n\n\nScope = object\n",
        "gate.py": "def create_app():\n    return None\n",
        "mongo.py": "STORE = None\n",
        "policy.py": "class PolicyScope:\n    pass\n",
    }
    for name, text in sources.items():
        path = root / "src" / "ledger" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    return args


# ─────────────────────────────────────────────────────────────────────────────
# Rule coverage
# ─────────────────────────────────────────────────────────────────────────────


def test_validator_implements_exactly_the_canonical_semantic_rules():
    authority = implementation_authority("semantics.lock.yaml")
    assert len(authority.rules) == 19
    assert set(RULE_CHECKS) == set(authority.rules)
    assert authority.schema["artifact_id"] == "l9.schema/implementation-ir@1"
    assert authority.revision_ref == (
        "Quantum-L9/.github@d00784301547a2e3fd97ff2fbb36b22093d7deff"
    )


def test_a_declared_rule_without_a_check_is_a_violation(tmp_path):
    ctx = _context(tmp_path)
    schema = copy.deepcopy(dict(ctx["authority"].schema))
    schema["semantic_rules"] = [*schema["semantic_rules"], "a_rule_nobody_implements"]
    ctx["authority"] = replace(ctx["authority"], schema=schema)
    found = _violated(ctx, ctx["ir"])
    assert found == {"a_rule_nobody_implements"}


def test_stage14_code_names_no_product_identity():
    source = inspect.getsource(stage14)
    topology = yaml.safe_load(
        Path("tests/specimens/l9-state/product-topology.yaml").read_text()
    )
    identities = {topology["product"]["id"]}
    identities |= {a["id"] for a in topology["interfaces"]["actions"]}
    identities |= set(topology["interfaces"]["forbidden_actions"])
    identities |= {p["port_ref"] for group in topology["ports"].values() for p in group}
    identities |= {
        a["adapter_ref"]
        for group in topology["adapters"].values()
        if isinstance(group, list)
        for a in group
        if isinstance(a, dict)
    }
    assert not {i for i in identities if i in source}
    assert "urn:l9:" not in source


# ─────────────────────────────────────────────────────────────────────────────
# State acceptance
# ─────────────────────────────────────────────────────────────────────────────


def test_l9_state_lowers_to_a_realizable_validated_implementation_ir(tmp_path):
    args = _state(tmp_path)
    product, built = _compile(args)
    ir = built.implementation_ir
    topology = yaml.safe_load(Path(args["topology_path"]).read_text())
    # W2-3: the specimen's declared roots are unrealized; that named gap is its only one.
    assert product.unresolved == (REALIZATION_GAP,) and built.realizable
    assert built.receipt["result"] == "pass"
    assert ir["subject"] == {
        "product_ref": "l9.state",
        "product_kind": "node",
        "archetype_ref": "l9.node-archetype/authoritative-state@1",
        "manifest_digest": product.product_manifest["manifest_digest"],
    }
    actions = ir["interfaces"]["actions"]
    assert [a["action_ref"] for a in actions] == [
        a["id"] for a in topology["interfaces"]["actions"]
    ]
    assert len(actions) == 13
    assert {a["action_ref"] for a in actions if a["consequential"]} == set(
        topology["effects"]["consequential_operations"]
    )
    assert sum(a["consequential"] for a in actions) == 8
    assert ir["interfaces"]["forbidden_actions"] == [
        "state.hard_erase",
        "state.hard_delete",
    ]
    assert {a["behavior"]["disposition"] for a in actions} == {"bound"}
    assert {a["behavior"]["implementation_ref"] for a in actions} == {
        "src/l9_state/service.py::StateService"
    }
    ports = {p["port_ref"]: p for p in ir["ports"]}
    assert len(ports) == 4 and len(ir["adapters"]) == 4
    assert ports[_SCOPE_PORT]["required"] is False
    assert ports[_SCOPE_PORT]["disposition"] == "unresolved"
    assert "implementation_ref" not in ports[_SCOPE_PORT]
    assert all(
        p["disposition"] == "bound" for ref, p in ports.items() if ref != _SCOPE_PORT
    )
    assert {a["disposition"] for a in ir["adapters"]} == {"bound"}
    assert ir["unresolved"] == [
        {
            "obligation_ref": _SCOPE_PORT,
            "result": "unresolved",
            "reason": "optional port declares no adapter and no inbound action",
        }
    ]
    assert ir["composition"]["root"] == {
        "binding_map": "composition_root",
        "disposition": "generable",
    }
    assert _SCOPE_PORT not in {d["port_ref"] for d in ir["composition"]["dependencies"]}
    assert ir["provenance"]["behavior_contracts"] == []
    # 27 State contract identities remain the resolved closure; the IR names only members of it.
    index = _target_contract_index(
        yaml.safe_load(Path(args["repository_path"]).read_text()),
        Path(args["repository_path"]).parent,
    )
    assert index is not None and len(index) == 27
    named = {a["request_contract_ref"] for a in actions}
    named |= {a["result_contract_ref"] for a in actions}
    named |= {c for p in ir["ports"] for c in p["contract_refs"]}
    assert named <= set(index) and len(named) == 24
    assert not schema_violations(
        ir, implementation_authority(args["authority_lock_path"]).schema
    )


def test_l9_state_manifest_carries_interfaces_and_effects_exactly(tmp_path):
    args = _state(tmp_path)
    product = compile_product(**args)
    topology = yaml.safe_load(Path(args["topology_path"]).read_text())
    assert product.unresolved == (REALIZATION_GAP,)  # W2-3
    assert product.product_manifest["interfaces"] == topology["interfaces"]
    assert product.product_manifest["effects"] == topology["effects"]


def test_l9_state_without_implementation_code_is_valid_but_not_realizable(tmp_path):
    product, built = _compile(_state(tmp_path, implementation=False))
    assert product.unresolved == (REALIZATION_GAP,) and not built.realizable  # W2-3
    assert built.receipt["result"] == "unresolved"
    blockers = {b["obligation_ref"] for b in built.blockers}
    assert _SCOPE_PORT not in blockers and len(blockers) == 3 + 4 + 13
    assert {b["result"] for b in built.blockers} == {"unresolved"}


def test_second_node_is_lowered_by_the_same_generic_code(tmp_path):
    args = _ledger(tmp_path)
    product, built = _compile(args)
    assert product.unresolved == (REALIZATION_GAP,), product.unresolved  # W2-3
    ir = built.implementation_ir
    assert built.realizable and ir["subject"]["product_ref"] == "l9.ledger"
    assert [a["action_ref"] for a in ir["interfaces"]["actions"]] == [
        "ledger.append",
        "ledger.read",
        "ledger.amend",
        "ledger.list",
        "ledger.watch",
        "ledger.inspect",
    ]
    assert [
        a["action_ref"] for a in ir["interfaces"]["actions"] if a["consequential"]
    ] == [
        "ledger.append",
        "ledger.amend",
    ]
    assert ir["interfaces"]["forbidden_actions"] == ["ledger.purge"]
    ports = {p["port_ref"].split(":")[-2]: p for p in ir["ports"]}
    # Discriminating against State: the scope port is realized and required; the catalog port is not.
    assert ports["ScopeAuthorization"]["required"] is True
    assert ports["ScopeAuthorization"]["disposition"] == "bound"
    assert ports["ContractCatalog"]["required"] is False
    assert ports["ContractCatalog"]["disposition"] == "unresolved"
    assert [a["adapter_ref"].split(":")[-2] for a in ir["adapters"]] == [
        "GateSDK",
        "MongoStateStore",
        "PolicyScope",
    ]
    assert [u["obligation_ref"] for u in ir["unresolved"]] == [
        "urn:l9:ledger:port:ContractCatalog:1.0"
    ]
    assert "state" not in str([a["action_ref"] for a in ir["interfaces"]["actions"]])


def test_implementation_ir_is_byte_deterministic_across_checkouts(tmp_path):
    outputs = []
    for name in ("one", "two"):
        args = _state(tmp_path / name)
        _, built = _compile(args)
        out = tmp_path / name / "out"
        paths = write_implementation_build(built, out)
        outputs.append(tuple(p.read_bytes() for p in paths))
    assert outputs[0] == outputs[1]


def test_receipt_binds_exact_inputs_and_output(tmp_path):
    args = _state(tmp_path)
    product, built = _compile(args)
    receipt = built.receipt
    assert receipt["operation"] == "implementation"
    assert receipt["output"] == {
        "ref": "l9.implementation-ir/v1",
        "digest": digest(built.implementation_ir),
    }
    assert receipt["inputs"][0] == {
        "ref": "l9.product-manifest/v1",
        "digest": product.product_manifest["manifest_digest"],
    }
    assert {i["ref"] for i in receipt["inputs"][1:]} == {
        "l9.binding-catalog/global@1",
        "l9.schema/implementation-ir@1",
        "l9.technology-capabilities/global@1",
    }
    assert (
        receipt["governing_coordinates"]["authority_status"] == "candidate_not_admitted"
    )
    assert receipt["verification_basis"]["semantic_rules_checked"] == 19


# ─────────────────────────────────────────────────────────────────────────────
# Negative acceptance: typed refusal, no successful receipt
# ─────────────────────────────────────────────────────────────────────────────


def _lower(
    product, args, *, manifest=None, binding=_BINDING, authority=None, resolved=None
):
    return lower_implementation_ir(
        manifest=manifest if manifest is not None else product.product_manifest,
        topology_ir=product.product_topology_ir,
        resolved=product.resolved if resolved is None else resolved,
        authority=authority or implementation_authority(args["authority_lock_path"]),
        binding_ref=binding,
        repo_root=Path(args["repository_path"]).parent,
        compiler_version="test",
    )


def _resealed(manifest, mutate):
    tampered = copy.deepcopy(manifest)
    mutate(tampered)
    tampered["manifest_digest"] = manifest_self_digest(tampered)
    return tampered


def test_unresolved_manifest_is_refused(tmp_path):
    args = _state(tmp_path)
    product = compile_product(**args)
    # The original case: an unresolved claim with nothing in the manifest to explain it. The
    # specimen's only gap is now the post-build realization gate (W2-3), so the manifest is
    # resealed without it to reproduce exactly that case.
    unexplained = _resealed(
        product.product_manifest,
        lambda m: (
            m["resolved_manifest_gate"].update(repository_structure_realized=True),
            m.update(unresolved=[]),
        ),
    )
    with pytest.raises(UnsatisfiedPrecondition):
        compile_implementation(
            replace(product, product_manifest=unexplained, resolved=False),
            authority_lock_path=args["authority_lock_path"],
            repository_path=args["repository_path"],
            target_binding=_BINDING,
        )
    # W2-3: a `resolved` claim beside the failing post-build gate is a contradiction.
    with pytest.raises(UnsatisfiedPrecondition):
        compile_implementation(
            replace(product, resolved=True),
            authority_lock_path=args["authority_lock_path"],
            repository_path=args["repository_path"],
            target_binding=_BINDING,
        )
    failed_gate = _resealed(
        product.product_manifest,
        lambda m: m["resolved_manifest_gate"].update(required_ports_resolved=False),
    )
    with pytest.raises(UnsatisfiedPrecondition):
        _lower(product, args, manifest=failed_gate)


def test_forged_or_stale_manifest_digest_is_refused(tmp_path):
    args = _state(tmp_path)
    product = compile_product(**args)
    forged = copy.deepcopy(product.product_manifest)
    forged["interfaces"]["forbidden_actions"] = []
    with pytest.raises(RevisionMismatch):
        _lower(product, args, manifest=forged)
    # A resealed manifest whose interfaces no longer preserve its source topology is stale.
    resealed = _resealed(
        product.product_manifest,
        lambda m: m["interfaces"]["actions"].pop(),
    )
    with pytest.raises(RevisionMismatch):
        _lower(product, args, manifest=resealed)


def test_wrong_product_kind_or_binding_is_refused(tmp_path):
    args = _state(tmp_path)
    product = compile_product(**args)
    dependency = _resealed(
        product.product_manifest, lambda m: m["product"].update(kind="dependency")
    )
    with pytest.raises(TargetCapabilityInsufficient):
        _lower(product, args, manifest=dependency)
    with pytest.raises(InvalidTargetBinding):
        _lower(product, args, binding="l9.binding/json-schema-2020-12@1")
    with pytest.raises(TargetBindingMissing):
        _lower(product, args, binding="l9.binding/python-gate-node@9")
    authority = implementation_authority(args["authority_lock_path"])
    catalog = copy.deepcopy(dict(authority.technology_catalog))
    catalog["technologies"] = [
        t for t in catalog["technologies"] if t["id"] != "gate-sdk-transport"
    ]
    with pytest.raises(TargetCapabilityInsufficient):
        _lower(product, args, authority=replace(authority, technology_catalog=catalog))


def test_contradictory_interface_declarations_are_refused(tmp_path):
    args = _state(tmp_path)
    product = compile_product(**args)
    topology_ir = product.product_topology_ir

    def lowered(mutate):
        manifest = _resealed(product.product_manifest, mutate)
        payload = copy.deepcopy(topology_ir["payload"])
        payload["interfaces"], payload["effects"] = (
            manifest["interfaces"],
            manifest["effects"],
        )
        return lower_implementation_ir(
            manifest=manifest,
            topology_ir={**topology_ir, "payload": payload},
            resolved=product.resolved,  # W2-3: unrealized roots only, judged after the build
            authority=implementation_authority(args["authority_lock_path"]),
            binding_ref=_BINDING,
            repo_root=Path(args["repository_path"]).parent,
            compiler_version="test",
        )

    with pytest.raises(InvalidSpec):
        lowered(lambda m: m["interfaces"]["forbidden_actions"].append("state.get"))
    with pytest.raises(InvalidSpec):
        lowered(lambda m: m["effects"]["consequential_operations"].append("state.nope"))
    with pytest.raises(InvalidSpec):
        lowered(
            lambda m: m["interfaces"]["actions"].append(m["interfaces"]["actions"][0])
        )
    with pytest.raises(AmbiguousSemantics):
        lowered(
            lambda m: m["interfaces"]["actions"][0].update(contract_ref="urn:x:y:1.0")
        )


def test_cross_field_rule_violations_are_named(tmp_path):
    ctx = _context(tmp_path)
    ir = ctx["ir"]
    found = _violated(ctx, ir)
    assert found == set()

    def violated(mutate):
        tampered = copy.deepcopy(ir)
        mutate(tampered)
        return _violated(ctx, tampered)

    actions = "interface_actions_are_exactly_the_manifest_interfaces_actions_with_no_addition_omission_or_reordering_of_identity"
    found = violated(lambda i: i["interfaces"]["actions"].pop())
    assert actions in found
    found = violated(
        lambda i: i["interfaces"]["actions"].append(
            {**i["interfaces"]["actions"][0], "action_ref": "state.extra"}
        )
    )
    assert actions in found
    found = violated(lambda i: i["interfaces"]["actions"].reverse())
    assert actions in found
    found = violated(lambda i: i["interfaces"]["actions"][1].update(consequential=True))
    assert (
        "consequential_is_true_exactly_for_the_manifest_effects_consequential_operations"
        in found
    )
    found = violated(
        lambda i: i["interfaces"]["actions"][0].update(action_ref="state.hard_erase")
    )
    assert (
        "forbidden_actions_are_exactly_the_manifest_interfaces_forbidden_actions_and_none_is_an_interface_action"
        in found
    )
    bound = "bound_requires_an_admitted_implementation_ref_preserved_exactly_from_the_manifest"
    found = violated(
        lambda i: i["ports"][1].update(implementation_ref="src/l9_state/catalog.py")
    )
    assert bound in found
    found = violated(lambda i: i["ports"][1].pop("implementation_ref"))
    assert bound in found
    invented = "no_optional_port_receives_an_invented_adapter_or_provider"
    found = violated(
        lambda i: i["adapters"].append(
            {
                "adapter_ref": "urn:x:adapter:Invented:1.0",
                "realizes_port_ref": _SCOPE_PORT,
                "disposition": "bound",
                "implementation_ref": "src/l9_state/catalog.py",
            }
        )
    )
    assert invented in found
    found = violated(lambda i: i["adapters"][1].update(provider_ref="Cassandra"))
    assert invented in found
    found = violated(lambda i: i["ports"][3].update(disposition="bound"))
    assert invented in found
    contradictory = (
        "unresolved_obligations_are_listed_in_unresolved_and_are_never_realized"
    )
    found = violated(
        lambda i: i["unresolved"].append(
            {
                "obligation_ref": i["ports"][0]["port_ref"],
                "result": "unresolved",
                "reason": "x",
            }
        )
    )
    assert contradictory in found
    found = violated(lambda i: i["unresolved"].clear())
    assert contradictory in found
    found = violated(
        lambda i: i["subject"].update(manifest_digest="sha256:" + "0" * 64)
    )
    assert (
        "subject_and_provenance_manifest_digest_are_the_consumed_manifest_digest"
        in found
    )
    found = violated(
        lambda i: i["provenance"].update(workflow_spec_digest="sha256:" + "0" * 64)
    )
    assert "provenance_digests_equal_the_manifest_provenance_digests" in found
    found = violated(lambda i: i["subject"].update(product_ref="l9.other"))
    assert "subject_product_kind_and_archetype_equal_the_manifest_product" in found
    found = violated(lambda i: i["target"].update(technology="cobol"))
    assert (
        "target_binding_is_admitted_and_its_applies_to_and_source_ir_admit_the_subject"
        in found
    )
    found = violated(lambda i: i["ports"][3].update(required=True))
    assert (
        "a_port_is_required_unless_the_manifest_declares_no_adapter_and_no_inbound_action_for_it"
        in found
    )
    found = violated(
        lambda i: i["interfaces"]["actions"][0]["behavior"].update(
            operation_ref="state.create"
        )
    )
    assert (
        "implementation_ir_adds_no_product_meaning_and_is_never_semantic_authority"
        in found
    )
    found = violated(lambda i: i["unresolved"][0].update(result="resolved"))
    assert found == {"shape"}


def test_behavior_contract_coordinates_never_support_unadmitted_generation(tmp_path):
    ctx = _context(tmp_path)

    def violated(mutate, authority=None):
        tampered = copy.deepcopy(ctx["ir"])
        mutate(tampered)
        return _violated({**ctx, "authority": authority or ctx["authority"]}, tampered)

    generable = "generable_requires_a_behavior_contract_ref_or_a_target_binding_map_that_determines_the_obligation"
    admitted = "a_behavior_contract_ref_supports_generable_only_when_it_resolves_to_an_admitted_behavior_contract_listed_exactly_once_in_provenance_behavior_contracts_and_every_listed_entry_is_so_referenced"
    stale = "each_provenance_behavior_contract_digest_is_the_semantic_digest_of_that_contracts_resolved_content_and_a_mismatch_makes_the_implementation_ir_and_its_target_artifacts_stale"
    found = violated(
        lambda i: i["interfaces"]["actions"][0].update(
            behavior={"disposition": "generable"}
        )
    )
    assert generable in found
    # A generable claim the manifest does not declare is refused even with a contract admitted.
    v1 = {"outcomes": [{"when": "otherwise", "result": "ok"}]}
    v2 = {"outcomes": [{"when": "otherwise", "result": "changed"}]}
    ref = "example.behavior/x@1"
    with_v1 = replace(ctx["authority"], behavior_contracts={ref: v1})
    undeclared = violated(
        lambda i: (
            i["interfaces"]["actions"][0].update(
                behavior={"disposition": "generable", "behavior_contract_ref": ref}
            ),
            i["provenance"]["behavior_contracts"].append(
                {"ref": ref, "digest": digest(v1)}
            ),
        ),
        with_v1,
    )
    assert (
        "interface_actions_are_exactly_the_manifest_interfaces_actions_with_no_addition_omission_or_reordering_of_identity"
        in undeclared
    )

    # Structural fixture proof (no behavior-contract kind is admitted anywhere): the manifest
    # declares the ref; with no admitted kind it is unresolved; with fixture content admitted the
    # producer binds it to that content's digest; changed content under the same ref is stale.
    args = _state(tmp_path / "declared")
    _rewrite_topology(
        args,
        lambda t: t["interfaces"]["actions"][0].update(behavior_contract_ref=ref),
    )
    product = compile_product(**args)
    authority = implementation_authority(args["authority_lock_path"])
    declared_ctx = {
        "manifest": product.product_manifest,
        "resolved": product.resolved,
        "repo_root": Path(args["repository_path"]).parent,
    }
    unadmitted = _lower(product, args)
    assert (
        unadmitted["interfaces"]["actions"][0]["behavior"]["disposition"]
        == "unresolved"
    )
    assert unadmitted["provenance"]["behavior_contracts"] == []
    ir = _lower(
        product, args, authority=replace(authority, behavior_contracts={ref: v1})
    )
    assert ir["interfaces"]["actions"][0]["behavior"] == {
        "disposition": "generable",
        "behavior_contract_ref": ref,
    }
    assert ir["provenance"]["behavior_contracts"] == [
        {"ref": ref, "digest": digest(v1)}
    ]

    def judged(document, contents):
        return _violated(
            {
                **declared_ctx,
                "authority": replace(authority, behavior_contracts=contents),
            },
            document,
        )

    found = judged(ir, {ref: v1})
    assert found == set()
    found = judged(ir, {ref: v2})
    assert stale in found
    found = judged(ir, {})
    assert admitted in found
    duplicated = copy.deepcopy(ir)
    duplicated["provenance"]["behavior_contracts"].append(
        duplicated["provenance"]["behavior_contracts"][0]
    )
    found = judged(duplicated, {ref: v1})
    assert admitted in found


def test_declared_behavior_contract_coordinate_is_recorded_unresolved(tmp_path):
    args = _state(tmp_path)
    _rewrite_topology(
        args,
        lambda t: t["interfaces"]["actions"][0].update(
            behavior_contract_ref="example.behavior/state-create@1"
        ),
    )
    product, built = _compile(args)
    behavior = built.implementation_ir["interfaces"]["actions"][0]["behavior"]
    assert behavior == {
        "disposition": "unresolved",
        "behavior_contract_ref": "example.behavior/state-create@1",
    }
    assert not built.realizable and built.receipt["result"] == "unresolved"
    assert {
        "obligation_ref": "state.create",
        "result": "unresolved",
        "reason": "behavior-contract coordinate kind is not admitted",
    } in built.implementation_ir["unresolved"]


@pytest.mark.parametrize(
    ("coordinate", "expected"),
    [
        ("src/l9_state/service.py::StateService", None),
        ("src/l9_state/catalog.py", None),
        ("/etc/passwd", "incompatible"),
        ("../outside.py", "incompatible"),
        ("src/../../outside.py", "incompatible"),
        ("src/l9_state/service.py::A::B", "incompatible"),
        ("src/l9_state/service.py::not-an-identifier", "incompatible"),
        ("", "incompatible"),
        (None, "incompatible"),
        ("src/l9_state/missing.py", "unresolved"),
        ("src/l9_state/service.py::NoSuchSymbol", "unresolved"),
        ("SPECIMEN.yaml::Anything", "unresolved"),
        ("src/dup.py::Twice", "ambiguous"),
    ],
)
def test_implementation_reference_coordinates_are_verified(
    tmp_path, coordinate, expected
):
    root = tmp_path / "repo"
    _carry_implementation(root)
    (root / "SPECIMEN.yaml").write_text("schema: x\n")
    (root / "src" / "dup.py").write_text("def Twice():\n    pass\n\n\nTwice = 1\n")
    result = verify_source_coordinate(coordinate, root)
    assert (result[0] if result else None) == expected


def test_symlink_escaping_the_repository_is_refused(tmp_path):
    root = tmp_path / "repo"
    root.mkdir()
    (tmp_path / "outside.py").write_text("class X:\n    pass\n")
    (root / "link.py").symlink_to(tmp_path / "outside.py")
    assert verify_source_coordinate("link.py::X", root)[0] == "incompatible"


def test_invalid_implementation_reference_is_recorded_not_bound(tmp_path):
    args = _state(tmp_path)
    _rewrite_topology(
        args,
        lambda t: t["adapters"]["provider"][0].update(
            implementation_ref="../escape.py"
        ),
    )
    _, built = _compile(args)
    adapter = built.implementation_ir["adapters"][1]
    assert (
        adapter["disposition"] == "unresolved" and "implementation_ref" not in adapter
    )
    assert {
        "obligation_ref": adapter["adapter_ref"],
        "result": "incompatible",
        "reason": "implementation_ref path is absolute or escapes the repository",
    } in built.implementation_ir["unresolved"]
    assert not built.realizable


def test_incompatible_provider_is_recorded_not_bound(tmp_path):
    args = _state(tmp_path)
    product = compile_product(**args)
    manifest = _resealed(
        product.product_manifest,
        lambda m: m["adapters"]["provider"][0].update(provider="Cassandra"),
    )
    ir = _lower(product, args, manifest=manifest)
    assert ir["adapters"][1]["disposition"] == "unresolved"
    assert ir["adapters"][1]["provider_ref"] == "Cassandra"
    assert {
        u["result"]
        for u in ir["unresolved"]
        if u["obligation_ref"] == ir["adapters"][1]["adapter_ref"]
    } == {"incompatible"}


def test_missing_implementation_authority_is_refused(tmp_path):
    args = _state(tmp_path)
    lock = yaml.safe_load(Path(args["authority_lock_path"]).read_text())
    del lock["authority"]["current_global_sources"]["binding_catalog.yaml"]
    Path(args["authority_lock_path"]).write_text(yaml.safe_dump(lock))
    with pytest.raises(UnresolvedReference):
        implementation_authority(args["authority_lock_path"])


def test_produced_ir_that_violates_its_contract_is_refused_without_a_receipt(
    tmp_path, monkeypatch
):
    args = _state(tmp_path)
    product = compile_product(**args)
    # Inject a producer fault past admission: the emitted forbidden list now names an interface
    # action. Post-production validation must refuse it before any receipt exists.
    monkeypatch.setattr(stage14, "_admit_interfaces", lambda manifest, **_: None)
    monkeypatch.setattr(stage14, "manifest_forbidden", lambda manifest: ["state.get"])
    with pytest.raises(StructuralValidationFailed):
        compile_implementation(
            product,
            authority_lock_path=args["authority_lock_path"],
            repository_path=args["repository_path"],
            target_binding=_BINDING,
        )


def test_altered_output_cannot_retain_its_receipt(tmp_path):
    args = _state(tmp_path)
    _, built = _compile(args)
    out = tmp_path / "out"
    ir_path, receipt_path = write_implementation_build(built, out)
    assert verify_implementation_build(out) == built.implementation_ir
    ir = yaml.safe_load(ir_path.read_text())
    ir["interfaces"]["actions"][0]["behavior"]["disposition"] = "generable"
    ir_path.write_text(yaml.safe_dump(ir, sort_keys=True))
    with pytest.raises(RevisionMismatch):
        verify_implementation_build(out)
    receipt = yaml.safe_load(receipt_path.read_text())
    receipt["output"]["digest"] = digest(ir)
    receipt_path.write_text(yaml.safe_dump(receipt, sort_keys=True))
    with pytest.raises(InvalidRequest):
        verify_implementation_build(out)


# ─────────────────────────────────────────────────────────────────────────────
# Entrypoint
# ─────────────────────────────────────────────────────────────────────────────


def _cli(args, out, binding=_BINDING):
    return main(
        [
            "implementation-build",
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
            "--target-binding",
            binding,
            "--output-dir",
            str(out),
        ]
    )


def test_cli_implementation_build(tmp_path, capsys):
    args = _state(tmp_path / "bound")
    code = _cli(args, tmp_path / "bound" / "out")
    assert code == 0
    report = yaml.safe_load(capsys.readouterr().out)
    assert report["status"] == "realizable" and report["realization_blockers"] == []
    assert verify_implementation_build(tmp_path / "bound" / "out")["schema"] == (
        "l9.implementation-ir/v1"
    )
    args = _state(tmp_path / "bare", implementation=False)
    code = _cli(args, tmp_path / "bare" / "out")
    assert code == 2
    assert yaml.safe_load(capsys.readouterr().out)["status"] == "unresolved"
    refused = tmp_path / "refused" / "out"
    code = _cli(_state(tmp_path / "refused"), refused, binding="l9.binding/nope@1")
    assert code == 2
    report = yaml.safe_load(capsys.readouterr().out)
    assert report["status"] == "refused"
    assert report["typed_failure"].endswith("TARGET_BINDING_MISSING")
    assert not refused.exists()


# ─────────────────────────────────────────────────────────────────────────────
# Regressions from independent review of the first R4-B draft
# ─────────────────────────────────────────────────────────────────────────────


def test_composition_wiring_must_be_complete(tmp_path):
    ctx = _context(tmp_path)
    rule = "ports_and_adapters_are_exactly_the_manifest_ports_and_adapters"

    def violated(mutate):
        tampered = copy.deepcopy(ctx["ir"])
        mutate(tampered)
        return _violated(ctx, tampered)

    found = violated(lambda i: i["composition"].update(dependencies=[]))
    assert rule in found
    found = violated(
        lambda i: [d.update(satisfied_by=[]) for d in i["composition"]["dependencies"]]
    )
    assert rule in found
    found = violated(lambda i: i["composition"]["dependencies"].pop())
    assert rule in found


def test_dispositions_and_results_must_be_the_canonical_classification(tmp_path):
    ctx = _context(tmp_path)
    dispositions = (
        "no_disposition_named_or_implied_other_than_generable_bound_or_unresolved"
    )
    results = "each_unresolved_entry_result_is_the_resolution_model_result_for_that_obligation_and_never_resolved_and_its_reason_only_explains_it"

    def violated(mutate):
        tampered = copy.deepcopy(ctx["ir"])
        mutate(tampered)
        return _violated(ctx, tampered)

    found = violated(lambda i: i["unresolved"][0].update(result="ambiguous"))
    assert results in found

    def downgrade_inbound(i):
        port = i["ports"][0]
        port.pop("implementation_ref")
        port["disposition"] = "unresolved"
        i["unresolved"].append(
            {"obligation_ref": port["port_ref"], "result": "unsat", "reason": "made up"}
        )
        i["composition"]["dependencies"][0]["satisfied_by"] = list(
            i["composition"]["dependencies"][0]["satisfied_by"]
        )

    found = violated(downgrade_inbound)
    assert dispositions in found and results in found

    def downgrade_root(i):
        i["composition"]["root"]["disposition"] = "unresolved"
        i["unresolved"].append(
            {
                "obligation_ref": f"{i['target']['binding_ref']}#composition_root",
                "result": "incompatible",
                "reason": "made up",
            }
        )

    found = violated(downgrade_root)
    assert {dispositions, results} <= found


def test_behavior_contract_ref_must_match_the_manifest(tmp_path):
    ctx = _context(tmp_path)
    actions = "interface_actions_are_exactly_the_manifest_interfaces_actions_with_no_addition_omission_or_reordering_of_identity"
    tampered = copy.deepcopy(ctx["ir"])
    tampered["interfaces"]["actions"][0]["behavior"]["behavior_contract_ref"] = (
        "x.behavior/y@1"
    )
    found = _violated(ctx, tampered)
    assert actions in found

    args = _state(tmp_path / "declared")
    _rewrite_topology(
        args,
        lambda t: t["interfaces"]["actions"][0].update(
            behavior_contract_ref="x.behavior/y@1"
        ),
    )
    product, built = _compile(args)
    declared = {
        **ctx,
        "manifest": product.product_manifest,
        "repo_root": Path(args["repository_path"]).parent,
    }
    dropped = copy.deepcopy(built.implementation_ir)
    dropped["interfaces"]["actions"][0]["behavior"] = {
        "disposition": "bound",
        "implementation_ref": "src/l9_state/service.py::StateService",
    }
    dropped["unresolved"] = [
        u for u in dropped["unresolved"] if u["obligation_ref"] != "state.create"
    ]
    found = _violated(declared, dropped)
    assert actions in found
    assert (
        "no_disposition_named_or_implied_other_than_generable_bound_or_unresolved"
        in found
    )


def test_refused_rebuild_does_not_leave_a_prior_pass_receipt(tmp_path, capsys):
    args = _state(tmp_path)
    out = tmp_path / "out"
    code = _cli(args, out)
    assert code == 0
    capsys.readouterr()
    assert verify_implementation_build(out)
    code = _cli(args, out, binding="l9.binding/nope@1")
    assert code == 2
    assert yaml.safe_load(capsys.readouterr().out)["status"] == "refused"
    assert not (out / "implementation-ir.receipt.yaml").exists()
    assert not (out / "implementation-ir.yaml").exists()


def test_coordinate_edge_cases(tmp_path):
    root = tmp_path / "repo"
    root.mkdir()
    (root / "o.py").write_text(
        "from typing import overload\n\n\n@overload\ndef f(x: int) -> int: ...\n\n\n"
        "@overload\ndef f(x: str) -> str: ...\n\n\ndef f(x):\n    return x\n\n\nX: int\n"
    )
    assert verify_source_coordinate("o.py::f", root) is None
    assert verify_source_coordinate("o.py::X", root)[0] == "unresolved"
    assert verify_source_coordinate("a\x00b.py::X", root)[0] == "incompatible"


def test_conflicting_adapter_links_are_refused(tmp_path):
    base = _state(tmp_path / "base")
    product = compile_product(**base)
    for name, keys, topology_refusal in (
        # Both links name declared ports, so the manifest gate resolves it: Stage 14 alone refuses.
        (
            "port",
            {"port_ref": "urn:l9:state:port:ContractCatalog:1.0"},
            AmbiguousSemantics,
        ),
        # An unadmitted provider already fails the manifest's adapter resolution.
        ("provider", {"provider_ref": "Cassandra"}, UnsatisfiedPrecondition),
    ):
        args = _state(tmp_path / name)
        _rewrite_topology(
            args, lambda t, k=keys: t["adapters"]["provider"][0].update(k)
        )
        with pytest.raises(topology_refusal):
            _lower(compile_product(**args), args)
        # ... and Stage 14 refuses it on its own, never choosing one link silently.
        conflicting = _resealed(
            product.product_manifest,
            lambda m, k=keys: m["adapters"]["provider"][0].update(k),
        )
        with pytest.raises(AmbiguousSemantics):
            _lower(product, base, manifest=conflicting)


# ─────────────────────────────────────────────────────────────────────────────
# Code that only raises, and capabilities nothing reaches (docs/adr/0039)
# ─────────────────────────────────────────────────────────────────────────────

_RAISES = "    def read(self):\n        raise NotImplementedError\n"
_PROTOCOL = (
    "from typing import Protocol\n\n\nclass Port(Protocol):\n    def read(self): ...\n"
)


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        (f"class A:\n{_RAISES}", True),
        ("class A:\n    async def read(self):\n        raise OSError('off')\n", True),
        (f"class A:\n    def __init__(self):\n        self.x = 1\n\n{_RAISES}", True),
        (
            "class A:\n    def read(self):\n        x = 1\n        raise ValueError(x)\n",
            True,
        ),
        (f"{_PROTOCOL}\n\nclass A(Port):\n{_RAISES}", True),
        (f"from .ports import Port\n\n\nclass A(Port):\n{_RAISES}", True),
        (f"from pkg.ports import Port\n\n\nclass A(Port):\n{_RAISES}", True),
        (f"class B:\n{_RAISES}\n\nclass A(B):\n    pass\n", True),
        ("def A():\n    raise NotImplementedError\n", True),
        # Something of these can answer, or nothing says that it cannot.
        ("class A:\n    pass\n", False),
        (f"class A:\n    def write(self):\n        return 1\n\n{_RAISES}", False),
        (
            "class A:\n    def read(self, x):\n        if x:\n            return 1\n        raise KeyError(x)\n",
            False,
        ),
        (
            "class A:\n    def read(self):\n        yield 1\n        raise KeyError\n",
            False,
        ),
        (f"from .real import Real\n\n\nclass A(Real):\n{_RAISES}", False),
        (f"from elsewhere import Real\n\n\nclass A(Real):\n{_RAISES}", False),
        (f"import elsewhere\n\n\nclass A(elsewhere.Real):\n{_RAISES}", False),
        (_PROTOCOL.replace("Port", "A", 1).replace("Port", "A"), False),
        ("A = object\n", False),
    ],
)
def test_only_raises_reads_the_structure_and_nothing_else(tmp_path, source, expected):
    package = tmp_path / "src/pkg"
    package.mkdir(parents=True)
    (package / "ports.py").write_text(_PROTOCOL)
    (package / "real.py").write_text(
        "class Real:\n    def list(self):\n        return []\n"
    )
    (package / "a.py").write_text(source)
    assert only_raises("src/pkg/a.py::A", tmp_path) is expected


def test_a_module_is_judged_by_everything_it_defines(tmp_path):
    (tmp_path / "stub.py").write_text(
        f"class A:\n{_RAISES}\n\ndef make():\n    raise OSError\n"
    )
    (tmp_path / "part.py").write_text(
        f"class A:\n{_RAISES}\n\ndef make():\n    return A()\n"
    )
    (tmp_path / "data.py").write_text("TABLE = {}\n")
    found = [only_raises(f"{n}.py", tmp_path) for n in ("stub", "part", "data")]
    assert found == [True, False, False]


def test_a_bound_implementation_that_only_raises_is_a_blocker(tmp_path):
    """The inbound implementation and an adapter are judged; an outbound port names an interface."""
    args = _ledger(tmp_path)
    source = Path(args["repository_path"]).parent / "src/ledger"
    (source / "service.py").write_text(f"class LedgerService:\n{_RAISES}")
    (source / "policy.py").write_text(f"class PolicyScope:\n{_RAISES}")
    (source / "ports.py").write_text(
        f"class LedgerStore:\n{_RAISES}\n\nclass Catalog:\n    pass\n\n\nScope = object\n"
    )
    _, built = _compile(args)
    unresolved = {
        u["obligation_ref"]: u["reason"] for u in built.implementation_ir["unresolved"]
    }
    judged = {ref for ref, reason in unresolved.items() if reason == ONLY_RAISES}
    dispositions = {
        p["port_ref"]: p["disposition"] for p in built.implementation_ir["ports"]
    }
    assert "urn:l9:ledger:adapter:PolicyScope:1.0" in judged
    assert [ref for ref in judged if ref in dispositions] == [
        "urn:l9:ledger:port:GateActions:1.0"
    ]
    assert dispositions["urn:l9:ledger:port:StateStore:1.0"] == "bound"
    assert not built.realizable


def _manifest(**interfaces: Any) -> dict[str, Any]:
    provided = {
        "capability_ref": "x.capability/draft",
        "contract_refs": ["x.contract/draft@1"],
    }
    return {
        "product": {"id": "x"},
        "boundary": {"owns": ["drafts"]},
        "capabilities": {"provides": [provided]},
        "interfaces": interfaces,
    }


@pytest.mark.parametrize(
    ("manifest", "covered"),
    [
        (_manifest(), False),
        (
            _manifest(actions=[{"id": "a", "capability_ref": "x.capability/other"}]),
            False,
        ),
        (
            _manifest(actions=[{"id": "a", "capability_ref": "x.capability/draft"}]),
            True,
        ),
        (_manifest(actions=[{"id": "a", "contract_ref": "x.contract/draft@1"}]), True),
        (
            _manifest(
                public_programmatic_surfaces=[
                    {"id": "a", "result_contract_ref": "x.contract/draft@1"}
                ]
            ),
            True,
        ),
        (
            {
                **_manifest(),
                "ports": {
                    "inbound": [
                        {"port_ref": "p", "contract_refs": ["x.contract/draft@1"]}
                    ]
                },
            },
            True,
        ),
        (
            {
                **_manifest(),
                "ports": {
                    "outbound": [
                        {"port_ref": "p", "contract_refs": ["x.contract/draft@1"]}
                    ]
                },
            },
            False,
        ),
    ],
)
def test_a_provided_capability_nothing_reaches_is_named(manifest, covered):
    found = [e["capability_ref"] for e in capabilities_without_operation(manifest)]
    assert found == ([] if covered else ["x.capability/draft"])


@pytest.mark.parametrize(
    "source",
    [
        pytest.param(
            "class A:\n    def __init__(self, client):\n        self.read = client.read\n\n"
            "    def write(self):\n        raise PermissionError('read only')\n",
            id="an operation given in the constructor",
        ),
        pytest.param(
            "from .real import read_it\n\n\nclass A:\n    read = read_it\n\n"
            "    def write(self):\n        raise PermissionError\n",
            id="an operation that is another function",
        ),
        pytest.param(
            "class A:\n    def __init__(self, client):\n        self.client = client\n\n"
            "    def __getattr__(self, name):\n        return getattr(self.client, name)\n\n"
            "    def write(self):\n        raise PermissionError\n",
            id="every other call is passed on",
        ),
        pytest.param(
            "from functools import singledispatch\n\n\n@singledispatch\ndef A(call):\n"
            "    raise NotImplementedError\n\n\n@A.register\ndef _(call: dict):\n    return call\n",
            id="the cases are registered beside it",
        ),
        pytest.param(
            f"from .rpc import remote\n\n\n@remote\nclass A:\n{_RAISES}",
            id="a decorator this pass does not know",
        ),
    ],
)
def test_code_that_can_answer_is_no_placeholder(tmp_path, source):
    """Audit of #285 (F285-1). Addendum 4 of ADR-0039: what the source does not decide is accepted as before."""
    package = tmp_path / "src/pkg"
    package.mkdir(parents=True)
    (package / "a.py").write_text(source)
    assert only_raises("src/pkg/a.py::A", tmp_path) is False


def test_a_node_whose_service_passes_calls_on_is_realizable_as_before(tmp_path):
    """The same through the whole Stage 14: the base of #285 binds this product."""
    args = _ledger(tmp_path)
    source = Path(args["repository_path"]).parent / "src/ledger/service.py"
    source.write_text(
        "class LedgerService:\n    def __init__(self, store):\n        self.append = store.append\n\n"
        "    def erase(self):\n        raise PermissionError('a ledger keeps everything')\n"
    )
    _, built = _compile(args)
    assert built.realizable, [
        (u["obligation_ref"], u["reason"])
        for u in built.implementation_ir["unresolved"]
    ]

"""Compilation Stage 15: validated ImplementationIR -> Python Gate Node package (R4-C).

Target binding l9.binding/python-gate-node@1 at the pinned candidate authority
(Quantum-L9/.github#218, not admitted). State acceptance runs on the real l9-state specimen and its
byte-exact implementation evidence. As declared, State's inbound Gate adapter coordinate names a
module, not the callable that registers its handlers, so Stage 15 refuses it with the exact
missing coordinate. ``_state_with_registration_symbol`` models the one source-owned change that
would close that gap (the coordinate naming ``bind_handlers``); it is a test overlay on a temporary
copy, never a change to State. The materially different ``l9.ledger`` Node is synthetic.

Runtime smoke tests need an interpreter carrying constellation-node-sdk and the bound product
packages, which are not compiler dependencies; they run when L9_GATE_RUNTIME_PYTHON names one
(see tests/runtime/gate_node_smoke.py) and are skipped otherwise.
"""

from __future__ import annotations

import ast
import copy
import json
import os
import subprocess
from dataclasses import replace
from pathlib import Path

import pytest
import yaml
from test_implementation import _BINDING, _ledger, _rewrite_topology, _state

from l9_semantic_compiler.cli import main
from l9_semantic_compiler.engine.canonical import digest, digest_bytes
from l9_semantic_compiler.engine.errors import (
    AmbiguousSemantics,
    InvalidRequest,
    LoweringUnavailable,
    OutputPathForbidden,
    RenderFailed,
    RevisionMismatch,
    StructuralValidationFailed,
    TargetBindingMissing,
    UnresolvedReference,
    UnsatisfiedPrecondition,
)
from l9_semantic_compiler.engine.models import TargetIR
from l9_semantic_compiler.passes import python_node
from l9_semantic_compiler.passes.packaging import INCLUDE_VERIFIED_BOUND_SOURCE
from l9_semantic_compiler.passes.plan import construct_artifact_plan
from l9_semantic_compiler.passes.python_node import lower_python_node, module_for_source
from l9_semantic_compiler.product import compiler as product_compiler
from l9_semantic_compiler.product.compiler import (
    compile_implementation,
    compile_node,
    compile_product,
    implementation_authority,
    verify_implementation_build,
    verify_node_build,
    write_node_build,
)

_STATE_REGISTRATION = "src/l9_state/bindings/gate.py::bind_handlers"
_STATE_ACTIONS = (
    "state.create",
    "state.get",
    "state.transition",
    "state.tombstone",
    "state.restore",
    "state.claim",
    "state.renew",
    "state.release",
    "state.list",
    "state.events",
    "state.ack",
    "state.history",
    "state.operation.inspect",
)
_LEDGER_ACTIONS = (
    "ledger.append",
    "ledger.read",
    "ledger.amend",
    "ledger.list",
    "ledger.watch",
    "ledger.inspect",
)


# ─────────────────────────────────────────────────────────────────────────────
# Fixtures
# ─────────────────────────────────────────────────────────────────────────────

REALIZATION_GAP = "resolved_manifest_gate:repository_structure_realized"  # W2-3


def _state_with_registration_symbol(tmp_path):
    """State with its Gate adapter coordinate naming the registration callable (modelled fix)."""
    args = _state(tmp_path)
    _rewrite_topology(
        args,
        lambda t: t["adapters"]["inbound"][0].update(
            implementation_ref=_STATE_REGISTRATION
        ),
    )
    return args


def _ledger_gate(actions=_LEDGER_ACTIONS, extra_lines=""):
    handlers = "".join(
        f'    @register_handler("{action}")\n'
        f"    async def handler_{i}(_tenant, payload, packet):\n"
        f'        return await service.handle("{action}", payload)\n\n'
        for i, action in enumerate(actions)
    )
    return (
        "from constellation_node_sdk import register_handler\n\n\n"
        f"def register(service):\n{handlers}{extra_lines}"
    )


_LEDGER_SERVICE = '''class LedgerService:
    """Synthetic second-Node implementation for compiler acceptance only."""

    def __init__(self):
        self.entries = []

    async def handle(self, action, payload):
        if action == "ledger.append":
            self.entries.append(payload["entry"])
            return {"status": "committed", "index": len(self.entries) - 1}
        if action == "ledger.read":
            return {"status": "completed", "entry": self.entries[payload["index"]]}
        return {"status": "completed", "action": action}
'''


def _ledger_node(tmp_path, *, gate=None):
    args = _ledger(tmp_path)
    _rewrite_topology(
        args,
        lambda t: t["adapters"]["inbound"][0].update(
            implementation_ref="src/ledger/gate.py::register"
        ),
    )
    src = Path(args["repository_path"]).parent / "src" / "ledger"
    (src / "__init__.py").write_text("")
    (src / "service.py").write_text(_LEDGER_SERVICE)
    (src / "gate.py").write_text(gate if gate is not None else _ledger_gate())
    return args


def _assert_bound_source_included_unchanged(args, build, prefix):
    """Every plan artifact under the product namespace is an unchanged, digested source copy."""
    repo = Path(args["repository_path"]).parent
    recorded = {
        e["path"]: e["digest"]
        for e in build.manifest["packaging"]["included_bound_sources"]
    }
    assert build.manifest["packaging"]["mode"] == INCLUDE_VERIFIED_BOUND_SOURCE
    assert not any(g["path"].startswith(prefix) for g in build.manifest["generated"])
    product = [a for a in build.plan.artifacts if a.relative_path.startswith(prefix)]
    assert product and {a.relative_path for a in product} == set(recorded)
    for artifact in product:
        assert artifact.target == "bound-source"
        source = (repo / artifact.relative_path).read_bytes()
        assert artifact.content == source
        assert digest_bytes(source) == recorded[artifact.relative_path]
    return set(recorded)


def _stages(args):
    product = compile_product(**args)
    implementation = compile_implementation(
        product,
        authority_lock_path=args["authority_lock_path"],
        repository_path=args["repository_path"],
        target_binding=_BINDING,
    )
    return product, implementation


def _node(args):
    product, implementation = _stages(args)
    return compile_node(
        product,
        implementation,
        authority_lock_path=args["authority_lock_path"],
        repository_path=args["repository_path"],
        packaging_mode=INCLUDE_VERIFIED_BOUND_SOURCE,
    )


def _node_from(args, product, implementation):
    return compile_node(
        product,
        implementation,
        authority_lock_path=args["authority_lock_path"],
        repository_path=args["repository_path"],
        packaging_mode=INCLUDE_VERIFIED_BOUND_SOURCE,
    )


def _module(build, name):
    path = f"src/{build.manifest['package']}/{name}.py"
    return next(
        a.content for a in build.plan.artifacts if a.relative_path == path
    ).decode()


def _constants(source):
    tree = ast.parse(source)
    return {
        node.targets[0].id: ast.literal_eval(node.value)
        for node in tree.body
        if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name)
    }


def _imports(source):
    return sorted(
        (node.module, alias.name)
        for node in ast.parse(source).body
        if isinstance(node, ast.ImportFrom)
        for alias in node.names
    )


def _resealed(implementation, mutate):
    """A self-consistent forgery: the IR is changed and its receipt re-digested to match."""
    ir = copy.deepcopy(implementation.implementation_ir)
    mutate(ir)
    receipt = copy.deepcopy(implementation.receipt)
    receipt["output"]["digest"] = digest(ir)
    receipt["receipt_digest"] = digest(
        {k: v for k, v in receipt.items() if k != "receipt_digest"}
    )
    return replace(implementation, implementation_ir=ir, receipt=receipt)


# ─────────────────────────────────────────────────────────────────────────────
# State acceptance
# ─────────────────────────────────────────────────────────────────────────────


def test_state_as_declared_is_refused_with_the_exact_missing_coordinate(tmp_path):
    with pytest.raises(UnresolvedReference) as raised:
        _node(_state(tmp_path))
    diagnostics = raised.value.diagnostics
    assert diagnostics["adapter_ref"] == "urn:l9:state:adapter:GateSDK:1.0"
    assert diagnostics["implementation_ref"] == "src/l9_state/bindings/gate.py"
    assert diagnostics["required_form"] == "<path>::<registration callable>"
    # Observed fact, not a guess: only bind_handlers registers handlers; nothing at import.
    assert diagnostics["observed_registering_functions"] == ["bind_handlers"]
    assert diagnostics["module_level_registrations"] == 0


def test_state_node_is_generated_with_bound_behavior(tmp_path):
    args = _state_with_registration_symbol(tmp_path)
    product, implementation = _stages(args)
    build = _node_from(args, product, implementation)
    ir = implementation.implementation_ir
    # W2-3: the fixture's declared roots are unrealized; that named gap is its only one.
    assert product.unresolved == (REALIZATION_GAP,) and implementation.realizable
    assert build.manifest["product_ref"] == "l9.state"
    assert build.manifest["package"] == "l9_state_node"
    assert build.manifest["authority_status"] == "candidate_not_admitted"
    assert build.manifest["implementation_ir_digest"] == digest(ir)
    assert [g["path"] for g in build.manifest["generated"]] == [
        "src/l9_state_node/__init__.py",
        "src/l9_state_node/composition.py",
        "src/l9_state_node/py.typed",
    ]
    assert build.manifest["bound"] == [
        {
            "port_ref": "urn:l9:state:port:GateActions:1.0",
            "implementation_ref": "src/l9_state/service.py::StateService",
            "implementation": "l9_state.service.StateService",
            "adapter_ref": "urn:l9:state:adapter:GateSDK:1.0",
            "registration_ref": _STATE_REGISTRATION,
            "registration": "l9_state.bindings.gate.bind_handlers",
            "actions": list(_STATE_ACTIONS),
        }
    ]
    composition = _module(build, "composition")
    constants = _constants(composition)
    assert constants["ACTIONS"] == _STATE_ACTIONS
    assert len(constants["CONSEQUENTIAL_ACTIONS"]) == 8
    assert set(constants["CONSEQUENTIAL_ACTIONS"]) == {
        a["action_ref"] for a in ir["interfaces"]["actions"] if a["consequential"]
    }
    assert constants["FORBIDDEN_ACTIONS"] == ("state.hard_erase", "state.hard_delete")
    assert not set(constants["FORBIDDEN_ACTIONS"]) & set(constants["ACTIONS"])
    assert _imports(composition) == [
        ("__future__", "annotations"),
        ("constellation_node_sdk", "LifecycleHook"),
        ("constellation_node_sdk", "NodeRuntimeConfig"),
        ("constellation_node_sdk", "clear_handlers"),
        ("constellation_node_sdk", "create_node_app"),
        ("constellation_node_sdk", "registered_actions"),
        ("l9_state.bindings.gate", "bind_handlers"),
        ("l9_state.service", "StateService"),
    ]
    # Independent of the renderer: the standard compiler accepts every generated module.
    for artifact in build.plan.artifacts:
        if artifact.relative_path.endswith(".py"):
            compile(artifact.content, artifact.relative_path, "exec", dont_inherit=True)
    # Bound product code is imported, never regenerated or shadowed. Under the operator-chosen
    # INCLUDE_VERIFIED_BOUND_SOURCE packaging it is carried byte for byte in its own namespace:
    # nothing generated lands there, and every included file is the product's exact bytes.
    _assert_bound_source_included_unchanged(args, build, "src/l9_state/")
    assert build.manifest["obligations"]["unresolved_optional"] == [
        "urn:l9:state:port:ScopeAuthorization:1.0"
    ]


def test_node_output_is_byte_deterministic_and_replay_rewrites_nothing(tmp_path):
    outputs = []
    for name in ("one", "two"):
        build = _node(_state_with_registration_symbol(tmp_path / name))
        out = tmp_path / name / "node"
        assert write_node_build(build, out) == [
            a.relative_path for a in build.plan.artifacts
        ]
        outputs.append(
            {
                p.relative_to(out).as_posix(): p.read_bytes()
                for p in out.rglob("*")
                if p.is_file()
            }
        )
        # N23: an identical replay leaves every byte in place and rewrites nothing.
        assert write_node_build(build, out) == []
    assert outputs[0] == outputs[1]


@pytest.mark.parametrize(
    "revision", ["current", "1a98aa83", "218057b0", "88f6f96c", "575ed15e"]
)
def test_the_node_receipt_names_the_binding_catalog_of_the_locks_revision(
    tmp_path, revision
):
    """F-229-3: a replayed node names the catalog its lock binds, never the current pin's."""
    args = _state_with_registration_symbol(tmp_path)
    lock_path = Path(args["authority_lock_path"])
    lock = yaml.safe_load(lock_path.read_text())
    if revision != "current":
        _bind_at(lock, revision)
        lock_path.write_text(yaml.safe_dump(lock, sort_keys=False))
    product, implementation = _stages(args)
    build = _node_from(args, product, implementation)
    bound = lock["authority"]["current_global_sources"]["binding_catalog.yaml"]
    for receipt in (implementation.receipt, build.receipt):
        assert [
            i["digest"]
            for i in receipt["inputs"]
            if i["ref"] == "l9.binding-catalog/global@1"
        ] == [bound["semantic_digest"]]
        assert (
            receipt["governing_coordinates"]["authority_revision"]
            .split("@")[1]
            .startswith("d0078430" if revision == "current" else revision)
        )


def _bind_at(lock, prefix):
    """Rebind *lock* coherently at the historical replay revision named by *prefix*."""
    pins = product_compiler._HISTORICAL_REPLAY_CATALOG_PINS
    (revision,) = [r for r in pins if r.startswith(prefix)]
    sources = lock["authority"]["current_global_sources"]
    # A lock of that revision never named a catalog the compiler first pinned later.
    for name in product_compiler._REPLAY_UNPINNED_CATALOGS[revision]:
        sources.pop(name, None)
    for source in sources.values():
        if "source_revision" in source:
            source["source_revision"] = revision
    for name, (_, blob, semantic) in pins[revision].items():
        replayed = [
            p
            for p in Path("authority/replay").resolve().glob(f"*/{name}")
            if product_compiler._git_blob_sha(p.read_bytes()) == blob
        ]
        raw = replayed[0].read_bytes()
        sources[name].update(
            path=str(replayed[0]), blob_sha=blob, semantic_digest=semantic
        )
        if "sha256" in sources[name]:
            sources[name]["sha256"] = digest_bytes(raw).removeprefix("sha256:")
    lock["authority"]["baseline_revision"] = revision
    lock["authority"]["effective_revision"] = f"Quantum-L9/.github@{revision}"


def test_altered_output_fails_verification(tmp_path):
    build = _node(_state_with_registration_symbol(tmp_path))
    out = tmp_path / "node"
    write_node_build(build, out)
    assert verify_node_build(out)["package"] == "l9_state_node"
    composition = out / "src/l9_state_node/composition.py"
    original = composition.read_text()
    altered = original.replace('    "state.get",\n', "", 1)
    assert altered != original  # the alteration really removes an allowed action
    composition.write_text(altered)
    with pytest.raises(RevisionMismatch):  # N22
        verify_node_build(out)


# ─────────────────────────────────────────────────────────────────────────────
# Second, materially different Node
# ─────────────────────────────────────────────────────────────────────────────


def test_second_node_is_generated_by_the_same_generic_code(tmp_path):
    build = _node(_ledger_node(tmp_path))
    composition = _module(build, "composition")
    constants = _constants(composition)
    assert build.manifest["product_ref"] == "l9.ledger"
    assert build.manifest["package"] == "l9_ledger_node"
    assert constants["ACTIONS"] == _LEDGER_ACTIONS
    assert constants["CONSEQUENTIAL_ACTIONS"] == ("ledger.append", "ledger.amend")
    assert constants["FORBIDDEN_ACTIONS"] == ("ledger.purge",)
    assert ("ledger.gate", "register") in _imports(composition)
    assert ("ledger.service", "LedgerService") in _imports(composition)
    assert "l9_state" not in composition and "state." not in composition
    assert "StateService" not in composition


# ─────────────────────────────────────────────────────────────────────────────
# Runtime smoke (real constellation-node-sdk; skipped without a runtime interpreter)
# ─────────────────────────────────────────────────────────────────────────────

_RUNTIME = os.environ.get("L9_GATE_RUNTIME_PYTHON")
_SMOKE = Path(__file__).parent / "runtime" / "gate_node_smoke.py"


def _smoke(product, package, paths):
    result = subprocess.run(
        [_RUNTIME, str(_SMOKE.resolve()), product, package],
        capture_output=True,
        text=True,
        env={**os.environ, "PYTHONPATH": os.pathsep.join(str(p) for p in paths)},
        cwd=paths[0],
        timeout=120,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    return json.loads(result.stdout)


@pytest.mark.skipif(
    not _RUNTIME,
    reason="L9_GATE_RUNTIME_PYTHON unset: needs an interpreter with constellation-node-sdk and "
    "l9-state (l9-wip#27@ce0c4973) installed; neither is a compiler dependency",
)
def test_state_node_runtime_smoke_on_the_real_gate_sdk(tmp_path):
    out = tmp_path / "node"
    write_node_build(_node(_state_with_registration_symbol(tmp_path / "state")), out)
    result = _smoke("state", "l9_state_node", [out / "src"])
    assert result["app_type"] == "fastapi.applications.FastAPI"
    assert result["registered_actions"] == sorted(_STATE_ACTIONS)
    assert result["idempotency_actions"] == result["consequential_actions"]
    assert len(result["idempotency_actions"]) == 8
    assert result["forbidden_registered"] == []
    assert result["mutation_status"] == "committed" and result["read_value"] == 1
    assert result["identity_mismatch_code"] == "INVALID_REQUEST"
    assert result["missing_idempotency_refused"] and result["forbidden_refused"]
    assert result["wrong_injection_refused"] == "TypeError"


@pytest.mark.skipif(
    not _RUNTIME,
    reason="L9_GATE_RUNTIME_PYTHON unset: needs an interpreter with constellation-node-sdk",
)
def test_second_node_runtime_smoke_on_the_real_gate_sdk(tmp_path):
    args = _ledger_node(tmp_path / "ledger")
    out = tmp_path / "node"
    write_node_build(_node(args), out)
    result = _smoke(
        "ledger",
        "l9_ledger_node",
        [out / "src", Path(args["repository_path"]).parent / "src"],
    )
    assert result["registered_actions"] == sorted(_LEDGER_ACTIONS)
    assert result["idempotency_actions"] == ["ledger.amend", "ledger.append"]
    assert result["mutation_status"] == "committed" and result["read_value"] == "a"
    assert result["missing_idempotency_refused"] and result["forbidden_refused"]


# ─────────────────────────────────────────────────────────────────────────────
# Negative controls N01-N27
# ─────────────────────────────────────────────────────────────────────────────


@pytest.fixture
def ledger(tmp_path):
    args = _ledger_node(tmp_path / "ledger")
    product, implementation = _stages(args)
    return args, product, implementation


def test_n01_forged_implementation_ir_digest(ledger):
    args, product, implementation = ledger
    forged = copy.deepcopy(implementation.implementation_ir)
    forged["interfaces"]["forbidden_actions"] = []
    with pytest.raises(RevisionMismatch):
        _node_from(args, product, replace(implementation, implementation_ir=forged))


def test_n02_unresolved_product_manifest(ledger):
    args, product, implementation = ledger
    # W2-3: an unrealized root alone no longer refuses a build, so the unresolved product is
    # witnessed by the claim its manifest does not support: `resolved` beside a failing gate.
    assert product.unresolved == (REALIZATION_GAP,)
    with pytest.raises(StructuralValidationFailed):
        _node_from(args, replace(product, resolved=True), implementation)


def test_n03_unsupported_product_kind(ledger, monkeypatch):
    args, product, implementation = ledger
    authority = implementation_authority(args["authority_lock_path"])
    catalog = copy.deepcopy(dict(authority.binding_catalog))
    for entry in catalog["bindings"]:
        if entry["id"] == _BINDING:
            entry["applies_to"] = {"product_kind": "dependency"}
    monkeypatch.setattr(
        product_compiler,
        "implementation_authority",
        lambda _lock, **_: replace(authority, binding_catalog=catalog),
    )
    with pytest.raises(StructuralValidationFailed):
        _node_from(args, product, implementation)


def test_n04_unknown_target_binding(ledger, tmp_path, capsys):
    args, _, _ = ledger
    assert _cli(args, tmp_path / "build", binding="l9.binding/python-gate-node@9") == 2
    report = yaml.safe_load(capsys.readouterr().out)
    assert report["typed_failure"].endswith(TargetBindingMissing.code)


def test_n05_wrong_target_technology(ledger):
    args, product, implementation = ledger
    binding = implementation_authority(args["authority_lock_path"]).binding(_BINDING)
    wrong = {**binding, "target": {**binding["target"], "technology": "go"}}
    with pytest.raises(LoweringUnavailable):
        lower_python_node(
            implementation.implementation_ir,
            binding=wrong,
            repo_root=Path(args["repository_path"]).parent,
            implementation_roots=["src/"],
            ir_digest="sha256:" + "0" * 64,
            compiler_version="test",
        )


@pytest.mark.parametrize(
    ("transport", "lowers"),
    [
        ("gate-sdk-transport", True),
        # The id the same technology carried before Quantum-L9/.github 5a86419 renamed it. Only a
        # historical-replay binding catalog names it (every catalog is byte-pinned per revision).
        ("gate-sdk", True),
        ("gate-sdk-other", False),
        (None, False),
    ],
)
def test_n05_transport_technology_is_the_renamed_id_or_its_replay_id(
    ledger, transport, lowers
):
    args, product, implementation = ledger
    binding = implementation_authority(args["authority_lock_path"]).binding(_BINDING)
    assert binding["target"]["transport_technology"] == "gate-sdk-transport"
    named = {**binding, "target": {**binding["target"]}}
    if transport is None:
        del named["target"]["transport_technology"]
    else:
        named["target"]["transport_technology"] = transport

    def lower():
        return lower_python_node(
            implementation.implementation_ir,
            binding=named,
            repo_root=Path(args["repository_path"]).parent,
            implementation_roots=["src/"],
            ir_digest="sha256:" + "0" * 64,
            compiler_version="test",
        )

    if lowers:
        assert lower()["actions"]
    else:
        with pytest.raises(LoweringUnavailable):
            lower()


@pytest.mark.parametrize(
    ("label", "actions", "extra", "problem"),
    [
        ("n06_missing_action", _LEDGER_ACTIONS[:-1], "", "missing"),
        ("n07_extra_action", (*_LEDGER_ACTIONS, "ledger.secret"), "", "extra"),
        ("n08_forbidden_action", (*_LEDGER_ACTIONS, "ledger.purge"), "", "forbidden"),
        (
            "n26_registered_twice",
            (*_LEDGER_ACTIONS, "ledger.read"),
            "",
            "registered_twice",
        ),
    ],
)
def test_registration_surface_must_equal_the_ir(
    tmp_path, label, actions, extra, problem
):
    args = _ledger_node(tmp_path / label, gate=_ledger_gate(actions, extra))
    with pytest.raises(UnsatisfiedPrecondition) as raised:
        _node(args)
    assert raised.value.diagnostics[problem]


def test_non_literal_registration_is_refused(tmp_path):
    gate = _ledger_gate(extra_lines="    register_handler(service.name)(None)\n")
    with pytest.raises(UnresolvedReference):
        _node(_ledger_node(tmp_path, gate=gate))


def test_n09_consequential_without_idempotency(ledger):
    args, product, implementation = ledger
    forged = _resealed(
        implementation,
        lambda ir: ir["interfaces"]["actions"][0].update(consequential=False),
    )
    with pytest.raises(StructuralValidationFailed) as raised:
        _node_from(args, product, forged)
    assert any(
        v["rule"]
        == "consequential_is_true_exactly_for_the_manifest_effects_consequential_operations"
        for v in raised.value.diagnostics["violations"]
    )


def test_n10_unbound_mandatory_port(tmp_path):
    args = _state(tmp_path, implementation=False)
    with pytest.raises(UnsatisfiedPrecondition):
        _node(args)


def test_n11_ambiguous_inbound_adapter(tmp_path):
    args = _ledger_node(tmp_path)
    _rewrite_topology(
        args,
        lambda t: t["adapters"]["inbound"].append(
            {
                "adapter_ref": "urn:l9:ledger:adapter:SecondGate:1.0",
                "realizes_port": t["ports"]["inbound"][0]["port_ref"],
                "implementation_ref": "src/ledger/gate.py::register",
            }
        ),
    )
    with pytest.raises(AmbiguousSemantics):
        _node(args)


def test_n12_coordinate_escaping_the_source_root(tmp_path):
    args = _ledger_node(tmp_path)
    _rewrite_topology(
        args,
        lambda t: t["adapters"]["inbound"][0].update(
            implementation_ref="../gate.py::register"
        ),
    )
    with pytest.raises(UnsatisfiedPrecondition):
        _node(args)


def test_n13_optional_port_given_an_invented_adapter(ledger):
    args, product, implementation = ledger

    def invent(ir):
        optional = next(p for p in ir["ports"] if not p["required"])
        ir["adapters"].append(
            {
                "adapter_ref": "urn:x:adapter:Invented:1.0",
                "realizes_port_ref": optional["port_ref"],
                "disposition": "bound",
                "implementation_ref": "src/ledger/gate.py::register",
            }
        )

    with pytest.raises(StructuralValidationFailed):
        _node_from(args, product, _resealed(implementation, invent))


def test_n14_generable_claim_without_a_behavior_contract(ledger):
    args, product, implementation = ledger
    forged = _resealed(
        implementation,
        lambda ir: ir["interfaces"]["actions"][0].update(
            behavior={"disposition": "generable"}
        ),
    )
    with pytest.raises(StructuralValidationFailed):
        _node_from(args, product, forged)


def test_n15_unadmitted_behavior_contract_coordinate(tmp_path):
    args = _ledger_node(tmp_path)
    _rewrite_topology(
        args,
        lambda t: t["interfaces"]["actions"][0].update(
            behavior_contract_ref="x.behavior/y@1"
        ),
    )
    with pytest.raises(UnsatisfiedPrecondition):
        _node(args)


def test_n16_stale_behavior_contract_digest(ledger):
    args, product, implementation = ledger
    forged = _resealed(
        implementation,
        lambda ir: ir["provenance"]["behavior_contracts"].append(
            {"ref": "x.behavior/y@1", "digest": "sha256:" + "0" * 64}
        ),
    )
    with pytest.raises(StructuralValidationFailed):
        _node_from(args, product, forged)


def test_n17_semantic_strings_never_become_code(tmp_path):
    hostile = "ledger.x'); import os; os.system('id'); ('"
    actions = (*_LEDGER_ACTIONS[:-1], hostile)

    def mutate(t):
        t["interfaces"]["actions"][-1]["id"] = hostile

    args = _ledger_node(
        tmp_path, gate=_ledger_gate(actions).replace('"' + hostile + '"', repr(hostile))
    )
    _rewrite_topology(args, mutate)
    composition = _module(_node(args), "composition")
    tree = ast.parse(composition)
    assert not any(
        isinstance(n, ast.Import) and n.names[0].name == "os" for n in ast.walk(tree)
    )
    assert hostile in _constants(composition)["ACTIONS"]
    # Import paths come only from validated identifiers; a hostile path is never rendered.
    with pytest.raises(UnresolvedReference):
        module_for_source("src/ledger/gate;import os.py", tmp_path, ["src/"])
    with pytest.raises(RenderFailed):
        python_node._dotted("ledger.gate; import os")


def test_n18_generated_source_syntax_error_fails(ledger, monkeypatch):
    args, product, implementation = ledger
    # The emitter (SCE-G8-NODE-LINT) replaced ast.unparse; break the text it produces instead.
    monkeypatch.setattr(python_node, "_emit_module", lambda tree, first_party: "def (:")
    with pytest.raises(RenderFailed):
        _node_from(args, product, implementation)


def test_n19_import_of_a_nonexistent_symbol_or_module(tmp_path):
    args = _ledger_node(tmp_path / "symbol")
    _rewrite_topology(
        args,
        lambda t: t["ports"]["inbound"][0].update(
            implementation_ref="src/ledger/service.py"
        ),
    )
    with pytest.raises(
        UnresolvedReference
    ):  # no class named: nothing to import or type-check
        _node(args)
    args = _ledger_node(tmp_path / "package")
    (Path(args["repository_path"]).parent / "src" / "ledger" / "__init__.py").unlink()
    with pytest.raises(
        UnresolvedReference
    ):  # not a package: the module is not importable
        _node(args)


def test_n20_output_traversal_and_symlink_escape(ledger, tmp_path):
    args, product, implementation = ledger
    tir = TargetIR("l9.target-ir/v1", "l9.ledger", "d", (_BINDING,), "yaml", {})
    with pytest.raises(OutputPathForbidden):
        construct_artifact_plan((tir,), [{"id": "x", "path": "../escape.py"}])
    outside = tmp_path / "outside"
    outside.mkdir()
    out = tmp_path / "node"
    out.mkdir()
    (out / "src").symlink_to(outside, target_is_directory=True)
    # Refused before any write: a symlink in the node directory is a stray entry (F-NB-1), which
    # pre-empts the renderer's own escape check.
    with pytest.raises(OutputPathForbidden) as exc:
        write_node_build(_node_from(args, product, implementation), out)
    assert exc.value.diagnostics["stray"] == ["src"]
    assert list(outside.iterdir()) == []


def test_n21_duplicate_artifact_path():
    tir = TargetIR("l9.target-ir/v1", "l9.ledger", "d", (_BINDING,), "yaml", {})
    with pytest.raises(InvalidRequest):
        construct_artifact_plan(
            (tir, tir), [{"id": "a", "path": "x.py"}, {"id": "b", "path": "x.py"}]
        )


def test_n24_failed_generation_leaves_no_stale_receipt(tmp_path, capsys):
    args = _ledger_node(tmp_path / "ledger")
    out = tmp_path / "build"
    assert _cli(args, out) == 0
    report = yaml.safe_load(capsys.readouterr().out)
    # No compiled conformance under the production lock: built, never realized (D-NODE-NOCONF).
    assert report["status"] == "built_unrealized"
    assert report["package"] == "l9_ledger_node"
    assert report["conformance"] == {"status": "stage_12_not_compiled"}
    assert verify_node_build(out / "node")
    (Path(args["repository_path"]).parent / "src" / "ledger" / "gate.py").write_text(
        _ledger_gate(_LEDGER_ACTIONS[:-1])
    )
    assert _cli(args, out) == 2
    assert yaml.safe_load(capsys.readouterr().out)["status"] == "refused"
    # Stage 15 refused: its receipt and manifest from the earlier success are gone ...
    assert not (out / "node/evidence/compilation-receipt.yaml").exists()
    assert not (out / "node/evidence/artifact-manifest.yaml").exists()
    # ... while Stage 14, which still passed on this input, keeps its own fresh evidence.
    assert verify_implementation_build(out / "implementation")
    with pytest.raises(OSError):
        verify_node_build(out / "node")


def test_n25_bound_implementation_is_never_regenerated(tmp_path, capsys):
    args = _state_with_registration_symbol(tmp_path / "state")
    build = _node(args)
    bound_paths = {
        ref.partition("::")[0]
        for entry in build.manifest["bound"]
        for ref in (entry["implementation_ref"], entry["registration_ref"])
    }
    # Never regenerated: no generated module sits at a bound path; each bound path is included
    # only as the product's unchanged bytes (INCLUDE_VERIFIED_BOUND_SOURCE).
    generated = {g["path"] for g in build.manifest["generated"]}
    assert not bound_paths & generated
    included = _assert_bound_source_included_unchanged(args, build, "src/l9_state/")
    assert bound_paths <= included
    # Writing into the product source tree, where generated files could shadow bound code, is refused.
    inside = Path(args["repository_path"]).parent / "build"
    assert _cli(args, inside) == 2
    assert (
        yaml.safe_load(capsys.readouterr().out)["typed_failure"]
        == OutputPathForbidden.code
    )
    assert not inside.exists()


def test_n27_source_importable_under_two_declared_roots(tmp_path):
    root = tmp_path / "repo"
    (root / "src" / "pkg").mkdir(parents=True)
    (root / "src" / "__init__.py").write_text("")
    (root / "src" / "pkg" / "__init__.py").write_text("")
    (root / "src" / "pkg" / "mod.py").write_text("class C:\n    pass\n")
    assert module_for_source("src/pkg/mod.py", root, ["src/"]) == "pkg.mod"
    with pytest.raises(AmbiguousSemantics):
        module_for_source("src/pkg/mod.py", root, ["src/", "."])


# ─────────────────────────────────────────────────────────────────────────────
# Entrypoint
# ─────────────────────────────────────────────────────────────────────────────


def _cli(args, out, binding=_BINDING):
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
            str(args["contract_catalog_path"]),
            "--target-binding",
            binding,
            "--output-dir",
            str(out),
        ]
    )


def test_cli_node_build_reports_generated_bound_and_unresolved(tmp_path, capsys):
    args = _state_with_registration_symbol(tmp_path / "state")
    out = tmp_path / "build"
    assert _cli(args, out) == 0
    report = yaml.safe_load(capsys.readouterr().out)
    assert report["status"] == "built_unrealized"
    assert report["conformance"] == {"status": "stage_12_not_compiled"}
    node_manifest = verify_node_build(out / "node")
    assert node_manifest["realized"] is False
    assert node_manifest["conformance"] == {"status": "stage_12_not_compiled"}
    assert report["generated"] == [
        "src/l9_state_node/__init__.py",
        "src/l9_state_node/composition.py",
        "src/l9_state_node/py.typed",
    ]
    assert report["bound"] == [
        "l9_state.service.StateService",
        "l9_state.bindings.gate.bind_handlers",
    ]
    # Generated files are composition only: no action behavior is generated (R5-B §13.5).
    assert report["generated_behavior"] == []
    assert report["behavior_contracts"] == []
    assert report["unresolved"] == [
        {
            "obligation_ref": "urn:l9:state:port:ScopeAuthorization:1.0",
            "result": "unresolved",
        }
    ]
    for stage, name in (
        ("product", "product-manifest.yaml"),
        ("implementation", "implementation-ir.yaml"),
        ("node", "evidence/compilation-receipt.yaml"),
    ):
        assert (out / stage / name).is_file()
    assert verify_node_build(out / "node")["product_ref"] == "l9.state"
    declared = _state(tmp_path / "declared")
    assert _cli(declared, tmp_path / "declared-build") == 2
    report = yaml.safe_load(capsys.readouterr().out)
    assert report["status"] == "refused"
    assert (
        report["diagnostics"]["implementation_ref"] == "src/l9_state/bindings/gate.py"
    )


# ─────────────────────────────────────────────────────────────────────────────
# R5-B: behavior-aware Stage 15 (contract L9-SCE-R5-AB-001)
#
# No behavior-contract kind is admitted at any revision this compiler pins (Quantum-L9/.github
# v3.30.0 is a candidate; ADR-027), and l9.binding/python-gate-node@1 maps no behavior construct.
# ``example.behavior/x@1`` below is SYNTHETIC: it exercises refusal mechanics only and establishes
# nothing about admitted end-to-end behavior compilation.
# ─────────────────────────────────────────────────────────────────────────────

_SYNTHETIC_BEHAVIOR = "example.behavior/x@1"


def _direct_lowering(args, product, ir):
    """Stage 15 lowering on *ir* as given, bypassing the Stage 14 validator by design."""
    authority = implementation_authority(args["authority_lock_path"])
    structure = (product.repository_ir.get("payload") or {}).get(
        "repository_structure"
    ) or {}
    return lower_python_node(
        ir,
        binding=authority.binding(ir["target"]["binding_ref"]) or {},
        repo_root=Path(args["repository_path"]).resolve().parent,
        implementation_roots=structure.get("implementation_roots") or [],
        ir_digest=digest(ir),
        compiler_version="test",
    )


_ADMITTED_KINDS = {"l9.behavior-contract/v1": "l9.binding/python-behavior@1"}


def test_r5_the_node_binding_v1_maps_no_generated_behavior(ledger):
    """v3.63.0 admits a behavior-contract kind; only a binding that maps it reaches it."""
    args, _, _ = ledger
    authority = implementation_authority(args["authority_lock_path"])
    assert authority.behavior_contracts == {}
    assert authority.behavior_schema is None
    assert python_node.SUPPORTED_BEHAVIOR_KINDS == _ADMITTED_KINDS
    maps = (authority.binding(_BINDING) or {}).get("maps") or {}
    # Canary: python-gate-node@2 is the binding that maps a behavior construct. A map here must be
    # revisited together with SUPPORTED_BEHAVIOR_KINDS, never silently widened.
    assert not [key for key in maps if "behavior" in key]


def test_r5_generable_behavior_is_refused_typed_never_bound(ledger):
    args, product, implementation = ledger
    ir = copy.deepcopy(implementation.implementation_ir)
    action = ir["interfaces"]["actions"][0]
    action["behavior"] = {
        "disposition": "generable",
        "behavior_contract_ref": _SYNTHETIC_BEHAVIOR,
    }
    contract_digest = digest({"synthetic": True})
    ir["provenance"]["behavior_contracts"] = [
        {"ref": _SYNTHETIC_BEHAVIOR, "digest": contract_digest}
    ]
    with pytest.raises(LoweringUnavailable) as caught:
        _direct_lowering(args, product, ir)
    diagnostics = caught.value.diagnostics
    assert diagnostics["binding_ref"] == _BINDING
    assert diagnostics["binding_semantic_profile"] == "gate_node_shell"
    assert diagnostics["supported_behavior_kinds"] == list(_ADMITTED_KINDS)
    assert diagnostics["actions"] == [
        {
            "action_ref": action["action_ref"],
            "behavior_contract_ref": _SYNTHETIC_BEHAVIOR,
            "behavior_contract_digest": contract_digest,
            "missing": ["admitted behavior-contract kind with a Python lowering"],
        }
    ]


def test_r5_generable_behavior_without_provenance_is_named(ledger):
    args, product, implementation = ledger
    ir = copy.deepcopy(implementation.implementation_ir)
    ir["interfaces"]["actions"][0]["behavior"] = {
        "disposition": "generable",
        "behavior_contract_ref": _SYNTHETIC_BEHAVIOR,
    }
    with pytest.raises(LoweringUnavailable) as caught:
        _direct_lowering(args, product, ir)
    (refused,) = caught.value.diagnostics["actions"]
    assert refused["behavior_contract_digest"] is None
    assert refused["missing"][0] == "provenance.behavior_contracts entry"


def test_r5_action_routed_to_a_bound_port_must_itself_be_bound(ledger):
    args, product, implementation = ledger
    ir = copy.deepcopy(implementation.implementation_ir)
    behavior = ir["interfaces"]["actions"][0]["behavior"]
    behavior["disposition"] = "unresolved"  # keeps the port's implementation_ref
    with pytest.raises(UnsatisfiedPrecondition):
        _direct_lowering(args, product, ir)


def test_r5_node_evidence_binds_behavior_dependencies_and_ownership(ledger):
    args, product, implementation = ledger
    build = _node_from(args, product, implementation)
    ir = implementation.implementation_ir
    assert (
        build.manifest["behavior_contracts"] == ir["provenance"]["behavior_contracts"]
    )
    assert build.manifest["obligations"]["generated_behavior"] == []
    assert build.manifest["obligations"]["bound"] == list(_LEDGER_ACTIONS)
    # Inputs: the IR, its Stage 14 receipt, the binding catalog, then each behavior contract.
    assert [i["ref"] for i in build.receipt["inputs"]] == [
        "l9.implementation-ir/v1",
        "l9.receipt/compilation@1",
        product_compiler._CANONICAL_CATALOG_PINS[product_compiler._BINDING_CATALOG][0],
    ]
    assert build.manifest["authority_status"] == "candidate_not_admitted"


def test_r5_generated_package_never_shadows_a_bound_product_package(ledger):
    args, product, implementation = ledger
    src = Path(args["repository_path"]).parent / "src"
    shadow = src / "ledger_node"
    shadow.mkdir()
    for path in (src / "ledger").iterdir():
        if path.is_file():
            (shadow / path.name).write_bytes(path.read_bytes())
    ir = json.loads(
        json.dumps(implementation.implementation_ir).replace(
            "src/ledger/", "src/ledger_node/"
        )
    )
    ir["subject"]["product_ref"] = "ledger"  # package_name("ledger") == "ledger_node"
    with pytest.raises(AmbiguousSemantics) as caught:
        _direct_lowering(args, product, ir)
    assert caught.value.diagnostics == {"package": "ledger_node"}


def test_package_build_of_a_node_names_the_kind(tmp_path, capsys):
    """RC-8, the other way round."""
    args = _state_with_registration_symbol(tmp_path / "state")
    inputs = {
        "--topology": args["topology_path"],
        "--repository-spec": args["repository_path"],
        "--workflow-spec": args["workflow_path"],
        "--authority-lock": args["authority_lock_path"],
        "--contract-catalog": args["contract_catalog_path"],
        "--target-binding": _BINDING,
        "--output-dir": tmp_path / "build",
    }
    argv = [str(part) for pair in inputs.items() for part in pair]
    assert main(["package-build", *argv]) == 2
    report = yaml.safe_load(capsys.readouterr().out)
    assert report["message"] == "package-build does not apply to product kind 'node'"
    assert report["diagnostics"]["field"] == "product.kind"
    assert report["diagnostics"]["use"] == "node-build"

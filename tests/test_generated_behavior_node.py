"""``l9.binding/python-gate-node@2``: Gate Nodes whose behavior is generated (docs/adr/0019).

Two synthetic products (``tests/synthetic_behavior_node.py``) are compiled end to end from their
contracts under the named pending-admission gate. Without the gate every output is what it was before
behavior contracts existed. The generated composition is executed here against a small double of the
Gate SDK's registry, and against the real SDK when ``L9_GATE_RUNTIME_PYTHON`` names an interpreter that
carries it.
"""

from __future__ import annotations

import ast
import asyncio
import copy
import importlib
import json
import os
import subprocess
import sys
import types
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
import synthetic_behavior_node as sbn
import synthetic_dependency_product as sdp
import yaml
from jsonschema import Draft202012Validator
from test_http_service_package import _assert_strict
from test_product import _canonical_authority_store
from test_python_node_lint import _assert_core_preset_accepts, _lay_out

from l9_semantic_compiler.cli import main
from l9_semantic_compiler.engine.canonical import digest
from l9_semantic_compiler.engine.errors import (
    AmbiguousSemantics,
    InvalidRequest,
    InvalidSpec,
    LoweringUnavailable,
    RevisionMismatch,
    SemanticCompilerError,
    StructuralValidationFailed,
    TargetCapabilityInsufficient,
    UnresolvedReference,
    UnsatisfiedPrecondition,
)
from l9_semantic_compiler.passes.binding_selection import (
    applicable_bindings,
    select_target_binding,
)
from l9_semantic_compiler.passes.enforcement_witness import holds
from l9_semantic_compiler.passes.enforcing_json_schema import (
    JSON_SCHEMA_2_BINDING,
    lower_structural_requirements,
)
from l9_semantic_compiler.passes.implementation import (
    IMPLEMENTATION_IR_V2_PENDING_ADMISSION_GATE,
    bind_behavior_contracts,
    implementation_ir_violations,
)
from l9_semantic_compiler.passes.packaging import INCLUDE_VERIFIED_BOUND_SOURCE
from l9_semantic_compiler.passes.port_realization import (
    compile_port_realizations,
    write_port_realizations,
)
from l9_semantic_compiler.passes.python_behavior import (
    invalid_input_value,
    lower_node_behaviors,
)
from l9_semantic_compiler.passes.python_node import lower_python_node
from l9_semantic_compiler.passes.realized_source import ONLY_RAISES
from l9_semantic_compiler.passes.structural_requirements import (
    normal_form,
    require_document,
)
from l9_semantic_compiler.product import birth_closure
from l9_semantic_compiler.product.behavior_candidate import candidate_behavior_authority
from l9_semantic_compiler.product.compiler import (
    compile_node,
    implementation_authority,
    verify_implementation_build,
    verify_node_build,
    write_implementation_build,
    write_node_build,
)

NOT_ADMITTED = "behavior-contract coordinate kind is not admitted"
STALE = "each_provenance_behavior_contract_digest_is_the_semantic_digest_of_that_contracts_resolved_content_and_a_mismatch_makes_the_implementation_ir_and_its_target_artifacts_stale"


@pytest.fixture(scope="module")
def store(tmp_path_factory) -> tuple[Path, str]:
    return sbn.candidate_store(tmp_path_factory.mktemp("candidate"))


def _node(args, product, implementation, candidate):
    return compile_node(
        product,
        implementation,
        authority_lock_path=args["authority_lock_path"],
        repository_path=args["repository_path"],
        packaging_mode=INCLUDE_VERIFIED_BOUND_SOURCE,
        topology_path=args["topology_path"],
        workflow_path=args["workflow_path"],
        candidate=candidate,
    )


@pytest.fixture(scope="module")
def built(tmp_path_factory, store) -> dict[str, SimpleNamespace]:
    out = {}
    for name in sbn.PRODUCTS:
        args = sbn.write_product(tmp_path_factory.mktemp("products") / name, name)
        candidate = sbn.candidate(args, store)
        product, implementation = sbn.stages(args, candidate)
        node = _node(args, product, implementation, candidate)
        root = tmp_path_factory.mktemp("nodes") / name
        write_node_build(node, root)
        out[name] = SimpleNamespace(
            args=args,
            candidate=candidate,
            product=product,
            implementation=implementation,
            node=node,
            root=root,
        )
    return out


def _dispositions(ir: dict[str, Any]) -> dict[str, str]:
    found = {
        a["action_ref"]: a["behavior"]["disposition"]
        for a in ir["interfaces"]["actions"]
    }
    found.update({p["port_ref"]: p["disposition"] for p in ir["ports"]})
    found.update({a["adapter_ref"]: a["disposition"] for a in ir["adapters"]})
    return found


def _unresolved(ir: dict[str, Any]) -> dict[str, tuple[str, str]]:
    return {u["obligation_ref"]: (u["result"], u["reason"]) for u in ir["unresolved"]}


def _module_text(b: SimpleNamespace, module: str) -> str:
    return (b.root / f"src/{b.node.manifest['package']}/{module}.py").read_text()


def _constants(source: str) -> dict[str, Any]:
    return {
        node.targets[0].id: ast.literal_eval(node.value)
        for node in ast.parse(source).body
        if isinstance(node, ast.Assign)
    }


# ── end to end ───────────────────────────────────────────────────────────────


@pytest.mark.parametrize("name", sbn.PRODUCTS)
def test_every_action_port_and_adapter_has_its_disposition(built, name):
    ir = built[name].implementation.implementation_ir
    product = sbn.PRODUCTS[name]
    assert ir["schema"] == "l9.implementation-ir/v1" and ir["unresolved"] == []
    found = _dispositions(ir)
    assert {found[a] for a in product["actions"]} == {"generable"}
    assert found[sbn.INBOUND] == found[sbn.INBOUND_ADAPTER] == "generable"
    for ref in product["ports"]:
        assert found[ref] == found[sbn.adapter_ref(ref)] == "bound"
    dependencies = ir["composition"]["dependencies"]
    wired = {d["port_ref"]: d["satisfied_by"] for d in dependencies}
    assert wired[sbn.INBOUND] == [sbn.INBOUND_ADAPTER]


@pytest.mark.parametrize("name", sbn.PRODUCTS)
def test_the_contract_digests_bind_every_record(built, name):
    """Provenance, both receipts, the node manifest and the generated source."""
    b = built[name]
    contracts = [sbn.document(action) for action in sbn.PRODUCTS[name]["actions"]]
    digests = {d["contract"]["ref"]: digest(d) for d in contracts}
    expected = [{"ref": ref, "digest": digests[ref]} for ref in sorted(digests)]
    ir = b.implementation.implementation_ir
    assert ir["provenance"]["behavior_contracts"] == expected
    assert b.implementation.receipt["inputs"][-len(expected) :] == expected
    assert b.node.receipt["inputs"][-len(expected) :] == expected
    assert b.node.manifest["behavior_contracts"] == expected
    generated = _constants(_module_text(b, "composition"))["GENERATED_BEHAVIOR"]
    assert {ref: value for _, ref, value in generated} == digests
    for action, ref, value in generated:
        constants = {
            node.targets[0].id: node.value.value
            for node in ast.parse(
                _module_text(b, f"behavior_{action.replace('.', '_')}")
            ).body
            if isinstance(node, ast.Assign) and isinstance(node.value, ast.Constant)
        }
        assert constants["BEHAVIOR_CONTRACT"] == ref
        assert constants["BEHAVIOR_CONTRACT_DIGEST"] == value


@pytest.mark.parametrize("name", sbn.PRODUCTS)
def test_the_node_is_labelled_linted_and_never_realized(built, tmp_path, name):
    b = built[name]
    manifest = verify_node_build(b.root)
    actions = list(sbn.PRODUCTS[name]["actions"])
    modules = {Path(g["path"]).stem for g in manifest["generated"]}
    behaviors = {f"behavior_{a.replace('.', '_')}" for a in actions}
    assert modules == {
        "__init__",
        "composition",
        "asgi",
        "request_contracts",
        "py",
        *behaviors,
    }
    assert manifest["obligations"]["generated_behavior"] == actions
    assert manifest["obligations"]["bound"] == [] and manifest["bound"] == []
    assert manifest["realized"] is False
    assert manifest["target_binding"] == sbn.BINDING
    for label in (
        manifest["pending_admission"],
        b.node.receipt["governing_coordinates"]["pending_admission"],
        b.implementation.receipt["governing_coordinates"]["pending_admission"],
    ):
        assert label == b.candidate.label
        assert label["gate"] == sbn.GATE and label["admitted"] is False
        assert label["operational_realization"] == "not_claimed"
        statuses = {c["authority_status"] for c in label["candidate_catalogs"]}
        assert statuses == {"candidate"}
    sources = (b.root / "src").rglob("*.py")
    artifacts = {p.relative_to(b.root).as_posix(): p.read_bytes() for p in sources}
    root = _lay_out(tmp_path, artifacts)
    _assert_core_preset_accepts(root, manifest["package"])


def test_the_largest_documents_are_built_through_the_command(tmp_path, store, capsys):
    """No untyped error leaves node-build for a document the check accepts, however wide or deep."""
    one = {"const": 1}

    def wide(found):
        value = {
            "op": "add",
            "args": [{"var": "input.expected_revision"}, *[one] * 24_000],
        }
        guard = {
            "require": {"op": "gt", "args": [value, one]},
            "otherwise": {"outcome": "invalid_request"},
        }
        found["steps"].insert(0, {"guard": guard})

    def deep(found):
        value = {"var": "input.operation_id"}
        for _ in range(123):
            value = {"record": {"r": value}}
        (decided,) = [o for o in found["outcomes"] if o["id"] == "decided"]
        decided["result"]["record"]["deep"] = value

    args = sbn.write_product(
        tmp_path / "p", "slots", contracts={"slot.revise": wide, "slot.reconcile": deep}
    )
    code, report = _cli(capsys, "node-build", args, tmp_path / "out", *_flags(store))
    assert code == 0, report
    manifest = verify_node_build(tmp_path / "out/node")
    assert manifest["obligations"]["generated_behavior"] == [
        "slot.revise",
        "slot.reconcile",
    ]


def test_two_builds_are_identical(built, tmp_path, store):
    b = built["orders"]
    args = sbn.write_product(tmp_path / "orders", "orders")
    candidate = sbn.candidate(args, store)
    write_node_build(
        _node(args, *sbn.stages(args, candidate), candidate), tmp_path / "node"
    )

    def tree(root: Path) -> dict[str, bytes]:
        return {
            p.relative_to(root).as_posix(): p.read_bytes()
            for p in root.rglob("*")
            if p.is_file()
        }

    assert tree(b.root) == tree(tmp_path / "node")


@pytest.mark.parametrize("name", sbn.PRODUCTS)
def test_the_composition_emits_no_route_authentication_or_peer_address(built, name):
    for module in ("composition", "asgi"):
        nodes = list(ast.walk(ast.parse(_module_text(built[name], module))))
        attributes = {n.attr for n in nodes if isinstance(n, ast.Attribute)}
        assert not attributes & {"get", "post", "put", "add_api_route", "route"} - {
            "get"
        }
        texts = {n.value for n in nodes if isinstance(n, ast.Constant)}
        assert not any("://" in t for t in texts if isinstance(t, str))


# ── the generated composition, executed ──────────────────────────────────────


def _sdk_double() -> dict[str, types.ModuleType]:
    """The registry half of the Gate SDK's public surface, as constellation-node-sdk 1.3.4 has it."""
    sdk = types.ModuleType("constellation_node_sdk")
    registry: dict[str, Any] = {}

    class NodeRuntimeConfig(dict):
        def model_dump(self) -> dict:
            return dict(self)

        @classmethod
        def model_validate(cls, value: dict) -> NodeRuntimeConfig:
            return cls(value)

    def create_node_app(*, config: Any, lifecycle_hook: Any) -> SimpleNamespace:
        return SimpleNamespace(config=config, lifecycle_hook=lifecycle_hook)

    def register_handler(action: str, fn: Any) -> None:
        registry[action] = fn

    sdk.handlers = registry
    sdk.LifecycleHook = sdk.TransportPacket = object
    sdk.NodeRuntimeConfig = sdk.get_runtime_config = NodeRuntimeConfig
    sdk.clear_handlers = registry.clear
    sdk.registered_actions = lambda: tuple(sorted(registry))
    sdk.register_handler = register_handler
    sdk.create_node_app = create_node_app
    fastapi = types.ModuleType("fastapi")
    fastapi.FastAPI = object
    return {"constellation_node_sdk": sdk, "fastapi": fastapi}


def _forget() -> None:
    for name in [n for n in sys.modules if n.startswith("example_")]:
        del sys.modules[name]


@pytest.fixture
def composed(monkeypatch):
    """Import a built package with the SDK double in place: (import by module name, sdk)."""

    def load(b: SimpleNamespace):
        doubles = _sdk_double()
        for name, module in doubles.items():
            monkeypatch.setitem(sys.modules, name, module)
        monkeypatch.syspath_prepend(str(b.root / "src"))
        _forget()
        package = b.node.manifest["package"]
        return (
            lambda module: importlib.import_module(f"{package}.{module}"),
            doubles["constellation_node_sdk"],
        )

    yield load
    _forget()


def _packet(payload: dict, key: str | None = None) -> SimpleNamespace:
    return SimpleNamespace(
        payload=payload,
        tenant=SimpleNamespace(org_id="tenant-a", actor="user-1"),
        header=SimpleNamespace(timeout_ms=1500, idempotency_key=key),
    )


def _send(sdk: Any, action: str, payload: dict, key: str | None = None) -> Any:
    return asyncio.run(sdk.handlers[action](_packet(payload, key)))


@pytest.mark.parametrize(
    ("actor", "named"),
    [("user-1", {"principal_ref": "user-1"}), ("tenant-a", {}), (None, {})],
    ids=["named", "filled-in-by-the-sdk", "without-a-value"],
)
def test_a_principal_the_caller_did_not_name_is_absent(built, composed, actor, named):
    """The Gate SDK writes the organization as the actor when the caller named none."""
    module, _ = composed(built["slots"])
    packet = _packet({}, "k")
    packet.tenant.actor = actor
    context = module("composition")._behavior_context(packet)
    assert {k: v for k, v in context.items() if k == "principal_ref"} == named
    assert context["tenant_ref"] == "tenant-a" and context["budget_ms"] == 1500


def test_a_node_runs_prepare_perform_and_settle(built, composed):
    module, sdk = composed(built["orders"])
    create_app = module("composition").create_app
    adapters = importlib.import_module("example_orders.adapters")
    store, fulfiller = adapters.MemoryOrderStore(), adapters.MemoryFulfiller()
    account = {"used": 1, "limit": 10, "generation": 1}
    store.accounts[("tenant-a", "account-1")] = account
    ports = {
        "example.port/order-store": store,
        "example.port/order-authority": adapters.StaticAuthority(),
        "example.port/caller-verifier": adapters.SharedProofVerifier(),
        "example.port/fulfiller": fulfiller,
    }
    app = create_app(ports=ports, config=sdk.NodeRuntimeConfig(x=1))
    actions = ("order.prepare", "order.perform", "order.settle")
    assert app.config == {
        "x": 1,
        "allowed_actions": actions,
        "require_idempotency_for_actions": actions,
    }
    order = {"order_id": "order-1"}
    assert _send(sdk, "order.perform", order) == {"code": "NOT_PREPARED", **order}
    prepare = {
        **order,
        "account_id": "account-1",
        "units": 4,
        "session": {"generation": 1},
    }
    prepared = _send(sdk, "order.prepare", prepare)
    assert prepared == {**order, "state": "prepared", "units": 4}
    assert account["used"] == 5
    first = _send(sdk, "order.perform", order)
    assert first == {**order, "reference": "ref-1", "first_call": True}
    again = _send(sdk, "order.perform", order)
    assert again == {**order, "reference": "ref-1", "first_call": False}
    assert list(fulfiller.performed) == ["order-1"]
    settle = {**order, "event_id": "event-1", "proof": "wrong"}
    assert _send(sdk, "order.settle", settle) == {"code": "CALLER_NOT_AUTHENTIC"}
    settled = _send(sdk, "order.settle", {**settle, "proof": "proof"})
    assert settled == {**order, "verdict": "fulfilled", "reference": "ref-1"}


def test_a_node_revises_replays_and_reconciles(built, composed):
    module, sdk = composed(built["slots"])
    create_app = module("composition").create_app
    adapters = importlib.import_module("example_slots.adapters")
    store = adapters.MemorySlotStore()
    store.slots[("tenant-a", "slot-1")] = {"revision": 3, "state": "open"}
    ports = {
        "example.port/slot-store": store,
        "example.port/clock": adapters.FixedClock("T"),
    }
    create_app(ports=ports, config=sdk.NodeRuntimeConfig())
    revise = {
        "operation_id": "op-1",
        "slot_id": "slot-1",
        "expected_revision": 3,
        "content": {"n": 1.0},
    }
    receipt = {
        "operation_id": "op-1",
        "status": "committed",
        "slot_id": "slot-1",
        "revision": 4,
        "reason_codes": [],
        "at": "T",
    }
    assert _send(sdk, "slot.revise", revise, "op-1") == receipt
    # The stored receipt comes back whole, and nothing is written twice.
    stored = store.receipts[("tenant-a", "op-1")]["body"]
    assert _send(sdk, "slot.revise", revise, "op-1") is stored
    assert len(store.events) == 1
    # The transport key of the packet is the operation identity.
    assert _send(sdk, "slot.revise", revise, "op-2")["code"] == "KEY_MISMATCH"
    assert _send(sdk, "slot.revise", revise, None)["code"] == "INVALID_REQUEST"
    # A refused revision is recorded.
    stale = _send(sdk, "slot.revise", {**revise, "operation_id": "op-3"}, "op-3")
    assert stale["reason_codes"] == ["REVISION_STALE"]
    assert store.receipts[("tenant-a", "op-3")]["body"] == stale
    known = _send(sdk, "slot.reconcile", {"operation_id": "op-1"})
    assert known == {"operation_id": "op-1", "decided": True, "receipt": receipt}
    unknown = _send(sdk, "slot.reconcile", {"operation_id": "op-9"})
    assert unknown == {"operation_id": "op-9", "decided": False}


def _held_store(adapters: Any, stage: str) -> Any:
    """The slot store of the product, stopped at one *stage* until its caller is cancelled."""

    class Held(adapters.MemorySlotStore):
        def __init__(self) -> None:
            super().__init__()
            self.slots[("tenant-a", "slot-1")] = {"revision": 3, "state": "open"}
            self.calls: list[str] = []
            self.reached = asyncio.Event()

        async def _stop(self, at: str) -> None:
            if stage == at:
                self.reached.set()
                await asyncio.Event().wait()

        async def read_receipt(self, **arguments: Any) -> tuple:
            self.calls.append("read_receipt")
            return await super().read_receipt(**arguments)

        async def read_slot(self, **arguments: Any) -> tuple:
            self.calls.append("read_slot")
            await self._stop("reading")
            return await super().read_slot(**arguments)

        async def commit_revision(self, **arguments: Any) -> tuple:
            self.calls.append("commit_revision")
            await self._stop("commit not applied")
            answer = await super().commit_revision(**arguments)
            await self._stop("commit applied, not answered")
            if stage == "commit answered":
                # Nothing is awaited between this and the handler's own return.
                task = asyncio.current_task()
                assert task is not None and task.cancel()
                self.reached.set()
            return answer

    return Held()


READS = ["read_receipt", "read_slot"]
COMMIT = [*READS, "commit_revision"]


@pytest.mark.parametrize(
    ("stage", "calls", "applied"),
    [
        ("reading", READS, False),
        ("commit not applied", COMMIT, False),
        ("commit applied, not answered", COMMIT, True),
        ("commit answered", COMMIT, True),
    ],
)
def test_a_cancelled_task_gets_no_outcome_and_no_call_is_repeated(
    built, composed, stage, calls, applied
):
    """port_call.not_caught: the cancellation passes, and the effect is unknown to the caller.

    What happened is learned from the reconciling action and never from the cancelled call.
    """
    module, sdk = composed(built["slots"])
    create_app = module("composition").create_app
    adapters = importlib.import_module("example_slots.adapters")
    revise = {
        "operation_id": "op-1",
        "slot_id": "slot-1",
        "expected_revision": 3,
        "content": {"n": 1},
    }

    async def scenario() -> tuple[Any, Any]:
        store = _held_store(adapters, stage)
        clock = adapters.FixedClock("T")
        ports = {"example.port/slot-store": store, "example.port/clock": clock}
        create_app(ports=ports, config=sdk.NodeRuntimeConfig())
        packet = _packet(revise, "op-1")
        task = asyncio.create_task(sdk.handlers["slot.revise"](packet))
        await store.reached.wait()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert task.cancelled()
        # Later turns of the loop show that nothing was left running.
        for _ in range(5):
            await asyncio.sleep(0)
        assert asyncio.all_tasks() == {asyncio.current_task()}
        assert store.calls == calls
        found = await sdk.handlers["slot.reconcile"](_packet({"operation_id": "op-1"}))
        return store, found

    store, found = asyncio.run(scenario())
    assert found["decided"] is applied
    assert len(store.receipts) == len(store.events) == int(applied)
    revision = store.slots[("tenant-a", "slot-1")]["revision"]
    assert revision == (4 if applied else 3)


def test_a_cancellation_after_the_handler_returned_changes_nothing(built, composed):
    module, sdk = composed(built["slots"])
    create_app = module("composition").create_app
    adapters = importlib.import_module("example_slots.adapters")
    revise = {
        "operation_id": "op-1",
        "slot_id": "slot-1",
        "expected_revision": 3,
        "content": {"n": 1},
    }

    async def scenario() -> tuple[Any, Any]:
        store = _held_store(adapters, "never")
        clock = adapters.FixedClock("T")
        ports = {"example.port/slot-store": store, "example.port/clock": clock}
        create_app(ports=ports, config=sdk.NodeRuntimeConfig())
        task = asyncio.create_task(sdk.handlers["slot.revise"](_packet(revise, "op-1")))
        await asyncio.wait([task])
        assert task.cancel() is False
        return store, await task

    store, receipt = asyncio.run(scenario())
    assert receipt["status"] == "committed" and receipt["revision"] == 4
    assert store.calls == COMMIT


@pytest.mark.parametrize("ports", [{}, {"example.port/slot-store": object()}])
def test_the_composition_root_refuses_a_port_without_its_methods(
    built, composed, ports
):
    module, sdk = composed(built["slots"])
    with pytest.raises(TypeError):
        module("composition").create_app(ports=ports, config=sdk.NodeRuntimeConfig())
    assert sdk.handlers == {}


def test_the_server_entrypoint_injects_the_declared_adapters(built, composed):
    module, sdk = composed(built["orders"])
    app = module("asgi").build_app()
    assert sorted(sdk.handlers) == ["order.perform", "order.prepare", "order.settle"]
    assert app.lifecycle_hook is None
    assert _send(sdk, "order.perform", {"order_id": "o"})["code"] == "NOT_PREPARED"


_RUNTIME = os.environ.get("L9_GATE_RUNTIME_PYTHON")


@pytest.mark.skipif(
    not _RUNTIME,
    reason="L9_GATE_RUNTIME_PYTHON unset: needs an interpreter with constellation-node-sdk, "
    "which is no compiler dependency",
)
@pytest.mark.parametrize("name", sbn.PRODUCTS)
def test_the_node_runs_on_the_real_gate_sdk(built, name):
    b = built[name]
    smoke = Path(__file__).parent / "runtime/behavior_node_smoke.py"
    result = subprocess.run(
        [str(_RUNTIME), str(smoke.resolve()), name, b.node.manifest["package"]],
        capture_output=True,
        text=True,
        env={**os.environ, "PYTHONPATH": str(b.root / "src")},
        timeout=300,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    found = json.loads(result.stdout)
    actions = sorted(sbn.PRODUCTS[name]["actions"])
    assert found["registered_actions"] == found["served_actions"] == actions
    assert found["app_type"] == "fastapi.applications.FastAPI"
    assert found["served_app_type"] == "fastapi.applications.FastAPI"
    assert found["missing_port"] == "TypeError" and found["forbidden_registered"] == []
    packets = found["packets"]
    assert packets["no_key"] == {"refused": "TransportValidationError"}
    assert packets["forbidden"] == {"refused": "TransportAuthorizationError"}
    if name == "slots":
        assert found["idempotency_actions"] == ["slot.revise"]
        assert packets["revised"]["revision"] == 4
        assert packets["replayed"] == packets["revised"]
        assert packets["reused"]["code"] == "KEY_REUSED"
        assert packets["stale"]["reason_codes"] == ["REVISION_STALE"]
        assert packets["reconciled"]["decided"] is True
        assert packets["undecided"]["decided"] is False
        assert packets["other_key"]["code"] == "KEY_MISMATCH"
    else:
        assert found["idempotency_actions"] == actions
        assert packets["unprepared"]["code"] == "NOT_PREPARED"
        assert packets["unnamed"]["code"] == "INVALID_REQUEST"
        assert packets["prepared"]["state"] == "prepared"
        assert packets["over_limit"]["code"] == "LIMIT_EXCEEDED"
        assert packets["performed"]["first_call"] is True
        assert packets["performed_again"]["first_call"] is False
        assert packets["not_authentic"]["code"] == "CALLER_NOT_AUTHENTIC"
        assert packets["settled"]["verdict"] == "fulfilled"
        assert packets["unknown_field"] == {"code": "INVALID_REQUEST"}


# ── the request contract, before the behavior (docs/adr/0039) ────────────────


class _Watched:
    """An injected port that names each operation called on it."""

    def __init__(self, port: Any, calls: list[str]) -> None:
        self._port, self._calls = port, calls

    def __getattr__(self, name: str) -> Any:
        found = getattr(self._port, name)

        def called(**arguments: Any) -> Any:
            self._calls.append(name)
            return found(**arguments)

        return called if callable(found) else found


def _watched_orders(module: Any, sdk: Any) -> tuple[Any, list[str]]:
    adapters = importlib.import_module("example_orders.adapters")
    store, calls = adapters.MemoryOrderStore(), []
    account = {"used": 1, "limit": 10, "generation": 1}
    store.accounts[("tenant-a", "account-1")] = account
    ports = {
        "example.port/order-store": store,
        "example.port/order-authority": adapters.StaticAuthority(),
        "example.port/caller-verifier": adapters.SharedProofVerifier(),
        "example.port/fulfiller": adapters.MemoryFulfiller(),
    }
    watched = {ref: _Watched(port, calls) for ref, port in ports.items()}
    module("composition").create_app(ports=watched, config=sdk.NodeRuntimeConfig())
    return account, calls


_PREPARE = {
    "order_id": "order-1",
    "account_id": "account-1",
    "units": 4,
    "session": {"generation": 1},
}


@pytest.mark.parametrize(
    "wrong",
    [
        {"unnamed": 1},
        {"order_id": ""},
        {"order_id": "o" * 65},
        {"session": {"generation": 1, "unnamed": 1}},
        {"session": {"generation": -1}},
    ],
    ids=["unknown-field", "empty-id", "long-id", "unknown-nested-field", "bound"],
)
def test_a_request_its_contract_refuses_reaches_no_port(built, composed, wrong):
    """The behavior alone would carry out each of these: it reads no member it does not name and bounds no text.

    The answer is the one its contract names for an input it does not accept, in the form of that contract.
    """
    module, sdk = composed(built["orders"])
    account, calls = _watched_orders(module, sdk)
    answer = _send(sdk, "order.prepare", {**_PREPARE, **wrong})
    assert answer == {"code": "INVALID_REQUEST"}
    assert calls == [] and account["used"] == 1
    answer["code"] = "changed"
    again = _send(sdk, "order.prepare", {**_PREPARE, **wrong})
    assert again == {"code": "INVALID_REQUEST"}, "an answer belongs to its caller"
    prepared = _send(sdk, "order.prepare", {**_PREPARE, "order_id": "o" * 64})
    assert prepared == {"order_id": "o" * 64, "state": "prepared", "units": 4}
    assert calls and account["used"] == 5


@pytest.mark.parametrize(
    ("result", "value"),
    [
        (
            {"record": {"b": {"const": 1}, "a": {"list": [{"const": None}]}}},
            {"a": [None], "b": 1},
        ),
        ({"record": {"kind": {"sym": "open", "sort": "state"}}}, {"kind": "open"}),
        (
            {
                "record": {
                    "n": {
                        "op": "ite",
                        "args": [
                            {"op": "lt", "args": [{"const": 1}, {"const": 2}]},
                            {"op": "add", "args": [{"const": 3}, {"const": 4}]},
                            {"const": 0},
                        ],
                    }
                }
            },
            {"n": 7},
        ),
    ],
    ids=["members", "symbol", "operators"],
)
def test_the_answer_to_an_invalid_input_is_known_at_compile_time(result, value):
    document = sbn.document("slot.reconcile")
    (outcome,) = (o for o in document["outcomes"] if o["id"] == "invalid_request")
    outcome["result"] = result
    assert invalid_input_value(document) == value
    outcome["result"] = {"record": {"id": {"var": "input.operation_id"}}}
    with pytest.raises(LoweringUnavailable):
        invalid_input_value(document)


@pytest.mark.parametrize("name", sbn.PRODUCTS)
def test_every_generated_handler_checks_its_request_first(built, composed, name):
    b = built[name]
    module, _ = composed(b)
    actions = sbn.PRODUCTS[name]["actions"]
    tree = ast.parse(_module_text(b, "composition"))
    handlers = [n for n in tree.body if isinstance(n, ast.AsyncFunctionDef)]
    first = [[ast.unparse(s) for s in n.body[1:3]] for n in handlers]
    assert first == [
        [
            f"refusal = request_refusal({a!r}, packet.payload)",
            "if refusal is not None:\n    return refusal",
        ]
        for a in actions
    ]
    contracts = module("request_contracts")
    stated = {
        a: yaml.safe_load(
            (b.args["topology_path"].parent / sbn.structure_file(a)).read_text()
        )
        for a in actions
    }
    assert contracts.REQUEST_CONTRACTS == tuple(
        (a, d["contract"]["ref"], d["structural_requirements_digest"])
        for a, d in stated.items()
    )
    for action, document in stated.items():
        comment = contracts._SCHEMAS[action]["$comment"]
        assert comment.endswith(document["structural_requirements_digest"])


def _unresolved_entry(found: dict[str, Any]) -> None:
    found["unresolved"] = [
        {
            "id": "OPEN",
            "reason": "contract_silent",
            "statement": "how long an id is",
            "locator": "$.properties.operation_id",
        }
    ]
    sbn.restated(found)


def _of_another_contract(found: dict[str, Any]) -> None:
    found["contract"]["ref"] = "example.contract/another@1"
    sbn.restated(found)


def _of_the_other_action(found: dict[str, Any]) -> None:
    found["contract"]["ref"] = "example.contract/slot-revise-request@1"
    sbn.restated(found)


def _with_a_stale_digest(found: dict[str, Any]) -> None:
    found["root"]["additional_properties"] = True


@pytest.mark.parametrize(
    ("edit", "action", "reason"),
    [
        (_of_another_contract, "slot.reconcile", "no authoritative source"),
        (_of_the_other_action, "slot.revise", "several authoritative sources"),
        (_unresolved_entry, "slot.reconcile", "unresolved"),
        (_with_a_stale_digest, "slot.reconcile", "not a valid"),
    ],
    ids=["not-declared", "declared-twice", "incomplete", "invalid"],
)
def test_a_request_contract_without_a_schema_refuses_the_node(
    tmp_path, store, edit, action, reason
):
    args = sbn.write_product(
        tmp_path / "p", "slots", structures={"slot.reconcile": edit}
    )
    with pytest.raises(LoweringUnavailable) as refused:
        _build_node(args, store)
    found = {a["action_ref"]: a for a in refused.value.diagnostics["actions"]}
    assert reason in found[action]["reason"]
    assert found[action]["request_contract_ref"].startswith("example.contract/slot-")


def test_an_undeclared_structure_file_is_not_read(tmp_path, store):
    """A file the RepositorySpec does not declare states nothing, however it is named."""

    def undeclared(repository: dict[str, Any]) -> None:
        domain = repository["source_surfaces"]["authoritative"]["domain"]
        path = sbn.structure_file("slot.revise")
        domain[:] = [entry for entry in domain if entry["path"] != path]

    args = sbn.write_product(tmp_path / "p", "slots", repository=undeclared)
    with pytest.raises(LoweringUnavailable) as refused:
        _build_node(args, store)
    (found,) = refused.value.diagnostics["actions"]
    assert found["action_ref"] == "slot.revise" and found["sources"] == []


def test_the_lowering_never_writes_a_handler_without_its_schema(built):
    b = built["slots"]
    ir = b.implementation.implementation_ir
    authority = bind_behavior_contracts(
        b.candidate.authority,
        binding_ref=sbn.BINDING,
        topology=b.product.product_topology_ir["payload"],
        repository=b.product.repository_ir["payload"],
        repo_root=b.args["repository_path"].parent,
    )
    behaviors, _ = lower_node_behaviors(ir, authority.behavior_contracts)
    with pytest.raises(LoweringUnavailable) as refused:
        lower_python_node(
            ir,
            binding=authority.binding(sbn.BINDING),
            repo_root=b.args["repository_path"].parent,
            implementation_roots=["src/"],
            ir_digest=digest(ir),
            compiler_version="test",
            behaviors=behaviors,
        )
    found = [a["action_ref"] for a in refused.value.diagnostics["actions"]]
    assert found == list(sbn.PRODUCTS["slots"]["actions"])


_TEXTS = ("", "a", "ab", "abc", "abcd", "abc\n", "é" * 3, "sha256:" + "0" * 64)
_TIMES = ("2024-02-29T23:59:59Z", "2023-02-29T23:59:59Z", "2024-02-29T23:59:59Z\n")
_NUMBERS = (-1, 0, 1, 1.0, 1.5, 2, 3, True, False)
_LISTS = ([], [1], [1, 1.0], [1, True], [{"a": 1}, {"a": 1.0}], [[1], [1]], ["a"] * 4)
_RECORDS = ({}, {"a": 1}, {"a": "x"}, {"b": 1}, {"a": 1, "b": 1}, {"a": 1, "c": 1})
_TREES = ({"next": None}, {"next": {"next": None}}, {"next": {"next": 1}})
_VALUES = (None, *_TEXTS, *_TIMES, *_NUMBERS, *_LISTS, *_RECORDS, *_TREES)
_TEXT, _WHOLE = {"type": "string"}, {"type": "integer"}
_OPEN = {"type": "object", "properties": {}, "required": []}
_SHAPES: dict[str, dict[str, Any]] = {
    "any": {"type": "any"},
    "null": {"type": "null"},
    "boolean": {"type": "boolean"},
    "digest": {"type": "semantic_digest"},
    "reference": {"type": "reference"},
    "length": {**_TEXT, "min_length": 2, "max_length": 3},
    "pattern": {**_TEXT, "pattern": "^[a-c]+$"},
    "date-time": {**_TEXT, "format": "rfc3339_date_time_no_leap_second"},
    "integer": {**_WHOLE, "minimum": 0, "maximum": 2},
    "number": {"type": "number", "exclusive_minimum": 0, "exclusive_maximum": 2},
    "array": {"type": "array", "items": _WHOLE, "min_items": 1, "max_items": 3},
    "unique": {"type": "array", "items": {"type": "any"}, "unique_items": True},
    "closed": {
        "type": "object",
        "properties": {"a": _WHOLE, "b": {"type": "any"}},
        "required": ["a"],
        "additional_properties": False,
    },
    "typed-rest": {**_OPEN, "additional_properties": _WHOLE},
    "names": {
        **_OPEN,
        "additional_properties": True,
        "property_names": {"enum": ["a", "b"]},
        "min_properties": 1,
        "max_properties": 1,
    },
    "const": {"const": 1},
    "enum": {"enum": ["a", 1, None, False]},
    "all": {"all_of": [_TEXT, {"not": {"const": "ab"}}]},
    "any-of": {"any_of": [_WHOLE, {"type": "null"}]},
    "one-of": {"one_of": [_WHOLE, {"type": "number", "minimum": 1}]},
    "when": {"when": _TEXT, "then": {**_TEXT, "min_length": 3}, "else": _WHOLE},
    "definition": {"definition": "tree"},
}
_TREE = {
    "type": "object",
    "properties": {"next": {"any_of": [{"type": "null"}, {"definition": "tree"}]}},
    "required": ["next"],
    "additional_properties": False,
}


@pytest.mark.parametrize("shape", _SHAPES)
def test_the_generated_judge_decides_like_the_contract_and_jsonschema(
    built, composed, shape
):
    """Three judges of one contract: the document's own, ``jsonschema`` on its schema, and the node's."""
    document = sbn.structure("example.contract/one@1", _SHAPES[shape])
    if shape == "definition":
        document["definitions"] = {"tree": _TREE}
        sbn.restated(document)
    catalog = yaml.safe_load((sbn.ADMITTED / "binding_catalog.yaml").read_text())
    grammar = yaml.safe_load(
        (sbn.ADMITTED / "structural_requirements_ir.schema.yaml").read_text()
    )
    (binding,) = [b for b in catalog["bindings"] if b["id"] == JSON_SCHEMA_2_BINDING]
    require_document(document, grammar)
    schema = lower_structural_requirements(document, binding)
    validator = Draft202012Validator(schema)
    module, _ = composed(built["slots"])
    accepts = module("request_contracts")._accepts
    normal = normal_form(document)
    verdicts = set()
    for value in _VALUES:
        expected = holds(normal["root"], value, normal["definitions"])
        observed = accepts(schema, value, schema.get("$defs", {}))
        assert observed is expected is validator.is_valid(value), value
        verdicts.add(expected)
    assert verdicts == ({True} if shape == "any" else {True, False})


def test_a_request_as_deep_as_its_contract_is_judged(built, composed, tmp_path, store):
    """The deepest contract the grammar allows is written, imported and enforced."""
    deep: dict[str, Any] = {"type": "null"}
    value: Any = None
    for _ in range(100):
        deep = sbn._record({"n": deep})
        value = {"n": value}

    def nested(found: dict[str, Any]) -> None:
        found["root"]["properties"]["deep"] = deep
        sbn.restated(found)

    args = sbn.write_product(
        tmp_path / "p", "slots", structures={"slot.reconcile": nested}
    )
    node = _build_node(args, store)
    write_node_build(node, tmp_path / "n")
    module, _ = composed(SimpleNamespace(root=tmp_path / "n", node=node))
    refusal = module("request_contracts").request_refusal
    given = {"operation_id": "op-1", "deep": value}
    assert refusal("slot.reconcile", given) is None
    given["deep"] = {"n": value}
    assert refusal("slot.reconcile", given) == {"code": "INVALID_REQUEST"}


@pytest.mark.parametrize("name", sbn.PRODUCTS)
def test_the_request_contracts_pass_a_strict_type_check(built, name):
    b = built[name]
    path = b.root / f"src/{b.node.manifest['package']}/request_contracts.py"
    _assert_strict(path)


# ── code that only raises is no realization (docs/adr/0039) ──────────────────

_CLOCK = "class FixedClock:"


def _clock(body: str) -> Any:
    """Replace the one method of the clock adapter; everything else stays the working fixture."""

    def write(root: Path) -> None:
        path = root / "src/example_slots/adapters.py"
        kept, _, _ = path.read_text().partition(_CLOCK)
        path.write_text(f"{kept}{_CLOCK}\n{body}")

    return write


_NO_CLOCK = "src/example_slots/no_clock.py"


def _no_provider(root: Path) -> Any:
    """The product states that nothing stands behind the clock."""
    document = {
        "schema": "l9.unbound-port/v1",
        "port_ref": "example.port/clock",
        "implementation_ref": f"{_NO_CLOCK}::NoClock",
        "reason": "this deployment has no clock",
    }
    (root / "stores").mkdir(parents=True)
    (root / "stores/clock.yaml").write_text(yaml.safe_dump(document))

    def declare(repository: dict[str, Any]) -> None:
        repository["port_realizations"] = {
            "schema": "l9.port-realizations/v1",
            "documents": ["stores/clock.yaml"],
        }
        for item in repository["node_runtime"]["objects"]:
            if item["adapter_ref"] == "example.adapter/clock":
                item["call"] = f"{_NO_CLOCK}::NoClock"

    return declare


def _bind_no_clock(topology: dict[str, Any]) -> None:
    for adapter in topology["adapters"]["integration"]:
        if adapter["realizes_port"] == "example.port/clock":
            adapter["implementation_ref"] = f"{_NO_CLOCK}::NoClock"


def _declared(root: Path) -> tuple[dict[str, Path], list[str]]:
    """The product with a declared clock, and the files ``port-realize`` wrote for it."""
    root.mkdir()
    args = sbn.write_product(
        root, "slots", topology=_bind_no_clock, repository=_no_provider(root)
    )
    declarations = [
        yaml.safe_load(args[name].read_text())
        for name in ("topology_path", "repository_path")
    ]
    return args, write_port_realizations(
        compile_port_realizations(*declarations, root), root
    )


_STUB = "    def now(self):\n        raise NotImplementedError\n"
_REASONED = (
    '    def now(self):\n        raise ConnectionError("no clock is connected")\n'
)
_CLOSES = f"    def close(self):\n        pass\n\n{_STUB}"


@pytest.mark.parametrize(
    "body", [_STUB, _REASONED, _CLOSES], ids=["bare", "reasoned", "closes"]
)
def test_an_adapter_that_only_raises_leaves_its_action_open(tmp_path, store, body):
    """Which exception it raises and what it says make no difference: nobody declared it."""
    args = sbn.write_product(tmp_path / "p", "slots")
    _clock(body)(tmp_path / "p")
    candidate = sbn.candidate(args, store)
    product, implementation = sbn.stages(args, candidate)
    ir = implementation.implementation_ir
    assert not implementation.realizable
    # Only the action that calls the clock waits for it.
    actions = {a["action_ref"]: a["behavior"] for a in ir["interfaces"]["actions"]}
    assert actions["slot.revise"]["disposition"] == "unresolved"
    assert actions["slot.reconcile"]["disposition"] == "generable"
    assert any(ONLY_RAISES in reason for _, reason in _unresolved(ir).values())
    with pytest.raises(UnsatisfiedPrecondition):
        _node(args, product, implementation, candidate)


def test_a_port_the_product_declares_unavailable_is_built_as_before(tmp_path, store):
    args, written = _declared(tmp_path / "p")
    assert written == [_NO_CLOCK]
    node = _build_node(args, store)
    assert node.manifest["obligations"]["generated_behavior"] == [
        "slot.revise",
        "slot.reconcile",
    ]
    # The product binds the adapter, and the manifest says that nobody wrote it.
    (record,) = node.manifest["port_realizations"]
    assert record["port_ref"] == "example.port/clock"
    assert record["unbound_operations"] == ["now"]
    assert [f["path"] for f in record["files"]] == [_NO_CLOCK]


def _edit_adapter(root: Path) -> None:
    path = root / _NO_CLOCK
    path.write_text(path.read_text().replace("has no clock", "has a clock", 1))


def _edit_document(root: Path) -> None:
    path = root / "stores/clock.yaml"
    path.write_text(path.read_text().replace("has no clock", "lost its clock"))


@pytest.mark.parametrize("edit", [_edit_adapter, _edit_document])
def test_a_node_refuses_an_adapter_that_is_not_what_its_declaration_generates(
    tmp_path, store, edit
):
    """The check ``package-build`` makes: an edited adapter, and a declaration that went on without it."""
    args, _ = _declared(tmp_path / "p")
    edit(tmp_path / "p")
    with pytest.raises(RevisionMismatch) as refused:
        _build_node(args, store)
    assert refused.value.diagnostics == {"files": [_NO_CLOCK]}


def test_a_declaration_for_another_implementation_covers_nothing(tmp_path, store):
    """It names a class the topology does not bind, so the bound one is an undeclared placeholder."""
    args, _ = _declared(tmp_path / "p")
    path = tmp_path / "p/stores/clock.yaml"
    path.write_text(path.read_text().replace("::NoClock", "::OtherClock"))
    with pytest.raises(UnsatisfiedPrecondition, match="realization is refused"):
        _build_node(args, store)


def test_a_node_without_a_declared_realization_says_nothing_of_one(built):
    assert all("port_realizations" not in b.node.manifest for b in built.values())


def test_one_operation_that_raises_does_not_unmake_an_adapter(tmp_path, store):
    """A read always has a declared outcome for no answer; the other operations are realized."""
    args = sbn.write_product(tmp_path / "p", "slots")
    path = tmp_path / "p/src/example_slots/adapters.py"
    text = path.read_text()
    start = text.index("        receipt = self.receipts.get((tenant, operation_id))\n")
    end = text.index("    async def read_slot")
    path.write_text(f"{text[:start]}        raise TimeoutError\n\n{text[end:]}")
    assert _build_node(args, store).manifest["realized"] is False


# ── the gate ─────────────────────────────────────────────────────────────────


def test_the_admitted_route_lowers_the_same_ir_without_a_label(built):
    """Only the authority differs: the revision each one was read at."""
    b = built["slots"]
    implementation = sbn.stages(b.args, None)[1]
    assert "pending_admission" not in implementation.receipt["governing_coordinates"]
    ir, gated = implementation.implementation_ir, b.implementation.implementation_ir
    assert ir["authority"] != gated["authority"]
    assert {**ir, "authority": None} == {**gated, "authority": None}


def test_under_the_first_binding_a_behavior_contract_stays_unresolved_and_is_never_bound(
    built,
):
    b = built["slots"]
    _, implementation = sbn.stages(b.args, None, sbn.ADMITTED_BINDING)
    ir = implementation.implementation_ir
    assert "pending_admission" not in implementation.receipt["governing_coordinates"]
    assert ir["provenance"]["behavior_contracts"] == []
    for action in sbn.PRODUCTS["slots"]["actions"]:
        assert _unresolved(ir)[action] == ("unresolved", NOT_ADMITTED)


def test_under_the_gate_the_admitted_binding_is_unchanged(built):
    b = built["slots"]
    admitted = sbn.stages(b.args, None, sbn.ADMITTED_BINDING)[1].implementation_ir
    gated = sbn.stages(b.args, b.candidate, sbn.ADMITTED_BINDING)[1].implementation_ir
    assert gated["authority"] != admitted["authority"]
    assert {**gated, "authority": None} == {**admitted, "authority": None}


@pytest.mark.parametrize(
    "gate",
    [
        None,
        "",
        sbn.GATE + " ",
        "l9.semantic-compiler.gate/implementation-ir-v2-pending-foundation-admission@1",
    ],
)
def test_another_gate_reads_nothing(built, store, gate):
    with pytest.raises(InvalidRequest):
        candidate_behavior_authority(
            built["slots"].args["authority_lock_path"],
            gate=gate,
            authority_root=store[0],
            candidate_revision=store[1],
        )


def test_the_candidate_needs_an_exact_existing_revision(built, store):
    lock = built["slots"].args["authority_lock_path"]
    root, revision = store
    for bad_root, bad_revision in (
        (None, revision),
        (root, None),
        (root, "HEAD"),
        (root, revision[:12]),
        (root, revision.upper()),
    ):
        with pytest.raises(InvalidRequest):
            candidate_behavior_authority(
                lock,
                gate=sbn.GATE,
                authority_root=bad_root,
                candidate_revision=bad_revision,
            )
    with pytest.raises(SemanticCompilerError):
        candidate_behavior_authority(
            lock, gate=sbn.GATE, authority_root=root, candidate_revision="0" * 40
        )


def _replaced(old: bytes, new: bytes):
    def edit(raw: bytes) -> bytes:
        assert old in raw
        return raw.replace(old, new)

    return edit


@pytest.mark.parametrize(
    ("catalog", "edit", "error"),
    [
        pytest.param(
            "technology_capabilities.yaml",
            lambda raw: raw + b"# changed\n",
            RevisionMismatch,
            id="admitted-technology-catalog-changed",
        ),
        pytest.param(
            "implementation_ir.schema.yaml",
            lambda raw: raw + b"# changed\n",
            RevisionMismatch,
            id="admitted-ir-contract-changed",
        ),
        pytest.param(
            "behavior_contract.schema.yaml",
            _replaced(b"semantic_rules:\n", b"semantic_rules:\n- a_rule_of_tomorrow\n"),
            InvalidSpec,
            id="schema-with-a-rule-not-implemented",
        ),
        pytest.param(
            "behavior_contract.schema.yaml",
            _replaced(
                b"const: l9.behavior-contract/v1", b"const: l9.behavior-contract/v2"
            ),
            InvalidSpec,
            id="another-kind",
        ),
        pytest.param(
            "product_topology.schema.yaml",
            _replaced(b"  - properties.contracts.fields.behavior\n", b""),
            InvalidSpec,
            id="topology-schema-without-the-file-rule",
        ),
        pytest.param(
            "binding_catalog.yaml",
            _replaced(b"      sub: a - b.\n", b"      sub: b - a.\n"),
            LoweringUnavailable,
            id="behavior-binding-text-changed",
        ),
    ],
)
def test_a_candidate_this_compiler_does_not_implement_is_refused(
    built, tmp_path, catalog, edit, error
):
    changed = sbn.candidate_store(tmp_path, {catalog: edit})
    with pytest.raises(error):
        sbn.candidate(built["slots"].args, changed)


def test_a_changed_target_binding_text_generates_nothing(built, tmp_path):
    edit = _replaced(b"budget_ms: header.timeout_ms", b"budget_ms: header.priority")
    args = built["slots"].args
    changed = sbn.candidate(
        args, sbn.candidate_store(tmp_path, {"binding_catalog.yaml": edit})
    )
    with pytest.raises(LoweringUnavailable) as refused:
        _node(args, *sbn.stages(args, changed), changed)
    assert refused.value.diagnostics["binding_ref"] == sbn.BINDING


def test_no_admitted_consumer_reads_a_gated_output(built, tmp_path):
    b = built["slots"]
    write_implementation_build(b.implementation, tmp_path)
    with pytest.raises(UnsatisfiedPrecondition):
        verify_implementation_build(tmp_path)
    with pytest.raises(UnsatisfiedPrecondition):
        _node(b.args, b.product, b.implementation, None)
    # Nor does another candidate revision.
    label = {**b.candidate.label, "candidate_authority_revision": "1" * 40}
    with pytest.raises(RevisionMismatch):
        _node(b.args, b.product, b.implementation, replace(b.candidate, label=label))


def test_the_admitted_pin_and_the_implied_selection_are_unchanged(built):
    b = built["slots"]
    admitted = implementation_authority(b.args["authority_lock_path"])
    assert admitted.behavior_schema is None and admitted.behavior_contracts == {}
    assert b.candidate.label["manifest_authority_revision"] == admitted.revision
    # The candidate catalog holds both bindings; the new one is never the implied choice.
    for authority in (admitted, b.candidate.authority):
        found = [e["id"] for e in applicable_bindings(authority, "node")]
        assert found == [sbn.ADMITTED_BINDING]
        chosen = select_target_binding(authority, "node")
        assert chosen["binding"] == sbn.ADMITTED_BINDING
    assert b.candidate.authority.binding(sbn.BINDING) is not None


def test_a_binding_that_lowers_only_a_later_ir_is_refused(built):
    """python-dependency-package@2 maps generated behavior but consumes l9.implementation-ir/v3."""
    b = built["slots"]
    with pytest.raises(TargetCapabilityInsufficient):
        bind_behavior_contracts(
            b.candidate.authority,
            binding_ref="l9.binding/python-dependency-package@2",
            topology={},
            repository={},
            repo_root=b.root,
        )


# ── a changed contract makes everything stale ────────────────────────────────


def test_a_contract_changed_after_stage_14_refuses_stage_15(tmp_path, store):
    args = sbn.write_product(tmp_path / "p", "slots")
    candidate = sbn.candidate(args, store)
    product, implementation = sbn.stages(args, candidate)
    path = args["repository_path"].parent / sbn.contract_file("slot.revise")
    path.write_bytes(path.read_bytes() + b"# one more byte\n")
    with pytest.raises(StructuralValidationFailed) as refused:
        _node(args, product, implementation, candidate)
    assert STALE in {v["rule"] for v in refused.value.diagnostics["violations"]}


def test_a_changed_contract_digest_makes_the_ir_stale(built):
    """The same ref with other content, resolved consistently, is still another contract."""
    b = built["slots"]
    ref = "example.behavior/slot-revise@1"
    changed = sbn.document("slot.revise")
    changed["steps"][0], changed["steps"][1] = changed["steps"][1], changed["steps"][0]
    contracts = {
        ref: sbn.document("slot.revise"),
        "example.behavior/slot-reconcile@1": sbn.document("slot.reconcile"),
    }

    def violated(contracts: dict[str, Any]) -> set[str]:
        found = implementation_ir_violations(
            b.implementation.implementation_ir,
            manifest=b.product.product_manifest,
            resolved=b.product.resolved,
            authority=replace(b.candidate.authority, behavior_contracts=contracts),
            repo_root=b.args["repository_path"].parent,
        )
        return {v["rule"] for v in found}

    assert violated(contracts) == set()
    assert violated({**contracts, ref: changed}) == {STALE}


# ── what stays unresolved ────────────────────────────────────────────────────


def _ir(root: Path, store, *, source=None, **edits: Any) -> dict[str, Any]:
    args = sbn.write_product(root / "p", "slots", **edits)
    if source is not None:
        path = args["repository_path"].parent / "src/example_slots/adapters.py"
        path.write_text(source(path.read_text()))
    _, implementation = sbn.stages(args, sbn.candidate(args, store))
    assert not implementation.realizable
    return implementation.implementation_ir


def _clock_adapter(topology: dict[str, Any]) -> dict[str, Any]:
    adapters = topology["adapters"]["integration"]
    return next(a for a in adapters if a["realizes_port"] == "example.port/clock")


def _clock_port_not_bound(topology: dict[str, Any]) -> None:
    for port in topology["ports"]["outbound"]:
        if port["port_ref"] == "example.port/clock":
            del port["implementation_ref"]


def _second_clock_adapter(topology: dict[str, Any]) -> None:
    second = {**_clock_adapter(topology), "adapter_ref": "example.adapter/clock-2"}
    topology["adapters"]["integration"].append(second)


def _clock_adapter_names_a_file(topology: dict[str, Any]) -> None:
    path = "src/example_slots/adapters.py"
    _clock_adapter(topology)["implementation_ref"] = path


@pytest.mark.parametrize(
    ("edits", "reason"),
    [
        pytest.param(
            {"topology": _clock_port_not_bound},
            "example.port/clock: an outbound port that generated behavior calls is not bound",
            id="port-not-bound",
        ),
        pytest.param(
            {"topology": _second_clock_adapter},
            "example.port/clock: 2 bound adapters",
            id="two-adapters",
        ),
        pytest.param(
            {"topology": _clock_adapter_names_a_file},
            "names no top-level class",
            id="adapter-is-no-class",
        ),
        pytest.param(
            {"source": lambda s: s.replace("def now(self)", "def now(self, zone)")},
            "method now takes ['zone']",
            id="method-does-not-fit",
        ),
        pytest.param(
            {
                "contracts": {
                    "slot.revise": lambda d: d["contract"].update(status="candidate")
                }
            },
            "status is candidate",
            id="candidate-contract",
        ),
        pytest.param(
            {
                "contracts": {
                    "slot.revise": lambda d: d["outcomes"][-1].update(
                        result={"list": [{"const": "INVALID"}]}
                    )
                }
            },
            "neither a record nor a replay",
            id="result-is-no-record",
        ),
    ],
)
def test_an_action_whose_behavior_is_not_determined_is_unresolved(
    tmp_path, store, edits, reason
):
    ir = _ir(tmp_path, store, **edits)
    found = _dispositions(ir)
    assert found["slot.revise"] == "unresolved"
    # The other action is generable, but its port serves both, so nothing generates the port.
    assert found["slot.reconcile"] == "generable"
    assert found[sbn.INBOUND] == found[sbn.INBOUND_ADAPTER] == "unresolved"
    assert reason in _unresolved(ir)["slot.revise"][1]
    listed = [e["ref"] for e in ir["provenance"]["behavior_contracts"]]
    assert listed == ["example.behavior/slot-reconcile@1"]


@pytest.mark.parametrize("which", ["ports", "adapters"])
def test_a_generated_inbound_obligation_with_an_implementation_is_ambiguous(
    tmp_path, store, which
):
    def bound(topology):
        (entry,) = topology[which]["inbound"]
        entry["implementation_ref"] = "src/example_slots/adapters.py::MemorySlotStore"

    ir = _ir(tmp_path, store, topology=bound)
    refs = [sbn.INBOUND, sbn.INBOUND_ADAPTER]
    ambiguous, generated = refs if which == "ports" else refs[::-1]
    assert _unresolved(ir)[ambiguous][0] == "ambiguous"
    assert _dispositions(ir)[generated] == "generable"


def test_a_node_without_behavior_contracts_generates_none(tmp_path, store):
    def none(topology):
        del topology["contracts"]["behavior"]
        for action in topology["interfaces"]["actions"]:
            del action["behavior_contract_ref"]

    ir = _ir(tmp_path, store, topology=none)
    assert set(_dispositions(ir).values()) == {"unresolved", "bound"}


# ── a port that serves a bound and a generated action ────────────────────────

_BOUND_SERVICE = '''"""The bound half of a mixed node."""

from constellation_node_sdk import register_handler


class SlotService:
    async def describe(self, payload):
        return {"slot_id": payload["slot_id"]}


def register(service):
    @register_handler("slot.describe")
    async def describe(_tenant, payload, _packet):
        return await service.describe(payload)
'''
_DESCRIBE = "example.contract/slot-describe-request@1"


def _mixed(root: Path, *, registered: str = "slot.describe") -> dict[str, Path]:
    def bound(topology):
        topology["contracts"]["public"].append(_DESCRIBE)
        topology["capabilities"]["provides"][0]["contract_refs"].append(_DESCRIBE)
        topology["interfaces"]["actions"].append(
            {
                "id": "slot.describe",
                "capability_ref": "example.slots.capability/behavior",
                "contract_ref": _DESCRIBE,
                "effect_class": "read_observation",
            }
        )
        (port,), (adapter,) = (
            topology["ports"]["inbound"],
            topology["adapters"]["inbound"],
        )
        port["contract_refs"].append(_DESCRIBE)
        port["implementation_ref"] = "src/example_slots/service.py::SlotService"
        adapter["implementation_ref"] = "src/example_slots/service.py::register"

    def constructed(repository):
        runtime = repository["node_runtime"]
        service = {
            "id": "service",
            "call": "src/example_slots/service.py::SlotService",
        }
        runtime["objects"].append(service)
        runtime["inbound"] = {sbn.INBOUND: "service"}

    args = sbn.write_product(root, "slots", topology=bound, repository=constructed)
    schema = {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$id": _DESCRIBE,
        "type": "object",
    }
    (root / "contracts/schemas/describe.schema.json").write_text(json.dumps(schema))
    source = _BOUND_SERVICE.replace('"slot.describe")', f'"{registered}")')
    (root / "src/example_slots/service.py").write_text(source)
    return args


def test_a_mixed_port_keeps_its_bound_implementation_for_the_bound_action_only(
    tmp_path, store
):
    args = _mixed(tmp_path / "p")
    candidate = sbn.candidate(args, store)
    product, implementation = sbn.stages(args, candidate)
    found = _dispositions(implementation.implementation_ir)
    assert found["slot.describe"] == found[sbn.INBOUND] == "bound"
    assert found[sbn.INBOUND_ADAPTER] == "bound"
    assert found["slot.revise"] == found["slot.reconcile"] == "generable"
    node = _node(args, product, implementation, candidate)
    assert [e["actions"] for e in node.manifest["bound"]] == [["slot.describe"]]
    assert node.manifest["generated_inbound"] == []
    source = next(
        a.content.decode()
        for a in node.plan.artifacts
        if a.relative_path.endswith("/composition.py")
    )
    assert "_register_inbound_0(inbound_0)" in source
    assert 'register_handler("slot.revise"' in source
    assert 'register_handler("slot.describe"' not in source


def test_a_bound_adapter_never_registers_a_generated_action(tmp_path, store):
    args = _mixed(tmp_path / "p", registered="slot.revise")
    candidate = sbn.candidate(args, store)
    with pytest.raises(UnsatisfiedPrecondition) as refused:
        _node(args, *sbn.stages(args, candidate), candidate)
    assert refused.value.diagnostics["extra"] == ["slot.revise"]


# ── the construction graph ───────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("edit", "error"),
    [
        pytest.param(lambda o: o.pop(), UnresolvedReference, id="missing"),
        pytest.param(
            lambda o: o.append({**o[0], "id": "again"}), AmbiguousSemantics, id="twice"
        ),
    ],
)
def test_each_called_port_needs_exactly_one_constructed_adapter(
    tmp_path, store, edit, error
):
    args = sbn.write_product(
        tmp_path / "p",
        "slots",
        repository=lambda r: edit(r["node_runtime"]["objects"]),
    )
    candidate = sbn.candidate(args, store)
    with pytest.raises(error) as refused:
        _node(args, *sbn.stages(args, candidate), candidate)
    assert refused.value.diagnostics["port_ref"] in sbn.PRODUCTS["slots"]["ports"]


# ── the commands ─────────────────────────────────────────────────────────────


def _cli(capsys, command: str, args, out: Path, *extra: str) -> tuple[int, dict]:
    argv = [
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
        "--target-binding",
        sbn.BINDING,
        "--output-dir",
        str(out),
        *extra,
    ]
    capsys.readouterr()
    code = main(argv)
    return code, yaml.safe_load(capsys.readouterr().out)


def _flags(store: tuple[Path, str], gate: str = sbn.GATE) -> tuple[str, ...]:
    return (
        "--pending-admission-gate",
        gate,
        "--candidate-authority-root",
        str(store[0]),
        "--candidate-authority-revision",
        store[1],
    )


def test_the_commands_build_under_the_gate(built, tmp_path, store, capsys):
    b = built["slots"]
    out = tmp_path / "nb"
    code, report = _cli(capsys, "node-build", b.args, out, *_flags(store))
    assert code == 0, report
    assert report["status"] == "built_unrealized"
    assert report["pending_admission"] == b.candidate.label
    assert report["generated_behavior"] == ["slot.revise", "slot.reconcile"]
    assert verify_node_build(out / "node") == verify_node_build(b.root)
    out = tmp_path / "ib"
    code, report = _cli(capsys, "implementation-build", b.args, out, *_flags(store))
    assert code == 0 and report["status"] == "pending_admission"
    assert report["pending_admission"]["gate"] == sbn.GATE


@pytest.mark.parametrize("command", ["node-build", "implementation-build"])
def test_the_commands_refuse_everything_else(built, tmp_path, store, capsys, command):
    refusals = {
        _flags(store, "l9.semantic-compiler.gate/other@1"): "INVALID_REQUEST",
        ("--candidate-authority-revision", store[1]): "INVALID_REQUEST",
        ("--candidate-authority-root", str(store[0])): "INVALID_REQUEST",
    }
    if command == "node-build":
        refusals[(*_flags(store), "--birth-ready")] = "INVALID_REQUEST"
    for extra, code in refusals.items():
        out = tmp_path / "out"
        status, report = _cli(capsys, command, built["slots"].args, out, *extra)
        assert status == 2
        assert report["typed_failure"] == f"l9.semantic-compiler.error/{code}"
        assert not list(out.rglob("*receipt*"))


# ── the birth closure ────────────────────────────────────────────────────────


def _conforming(root: Path) -> dict[str, Path]:
    """The slots product with a declared harness driver and a required final conformance."""

    def required(topology):
        topology["conformance"]["final_conformance_required"] = True

    def driven(repository):
        repository["repository_structure"].update(
            conformance_harness_roots=["src/example_slots_conformance/"],
            conformance_driver="example_slots_conformance.driver:create_driver",
        )

    args = sbn.write_product(root, "slots", topology=required, repository=driven)
    harness = root / "src/example_slots_conformance"
    harness.mkdir()
    (harness / "__init__.py").write_text("")
    (harness / "driver.py").write_text("def create_driver():\n    return object()\n")
    return args


def test_the_birth_closure_builds_the_same_generated_node(tmp_path, store, monkeypatch):
    """Only the rehearsal of the fixture suite is replaced: this product declares no fixture case."""
    args = _conforming(tmp_path / "p")
    candidate = sbn.candidate(args, store)
    fixture_ir = {"schema": "l9.fixture-ir/v1"}
    subject = {"product_ref": "example.slots", "fixture_ir_digest": digest(fixture_ir)}
    record = {
        "refusals": [],
        "artifacts": {
            "fixture_ir": fixture_ir,
            "conformance_ir": {"subject": subject},
            "suite": {"test_x.py": b""},
        },
        "digests": {"product_manifest_closure": "sha256:" + "0" * 64},
    }
    monkeypatch.setattr(birth_closure, "rehearse", lambda **_: copy.deepcopy(record))

    def closure(**more: Any):
        return birth_closure.compile_birth_closure(
            topology_path=args["topology_path"],
            repository_path=args["repository_path"],
            workflow_path=args["workflow_path"],
            authority_lock_path=args["authority_lock_path"],
            contract_catalog_path=args["contract_catalog_path"],
            target_binding=sbn.BINDING,
            source_revision="example@1",
            **more,
        )

    found = closure(candidate=candidate)
    actions = ["slot.revise", "slot.reconcile"]
    assert found.node.manifest["obligations"]["generated_behavior"] == actions
    assert found.requirements["pending_admission"] == candidate.label
    direct = _node(args, *sbn.stages(args, candidate), candidate)
    assert found.node.manifest == direct.manifest
    admitted = closure()
    assert admitted.node.manifest["obligations"]["generated_behavior"] == actions
    assert "pending_admission" not in admitted.requirements
    assert "pending_admission" not in admitted.node.manifest
    with pytest.raises(InvalidRequest):
        closure(candidate=candidate, strict=True)


# ── names that Python reads as another ───────────────────────────────────────


def _build_node(args, store) -> Any:
    candidate = sbn.candidate(args, store)
    return _node(args, *sbn.stages(args, candidate), candidate)


def _swap_ids(objects: list[dict[str, Any]]) -> None:
    """Two ids that Python binds to one name: the later object would serve both ports."""
    objects[0]["id"], objects[1]["id"] = "\ufb01rst", "first"


@pytest.mark.parametrize(
    ("edit", "named", "read_as"),
    [
        (_swap_ids, "\ufb01rst", "first"),
        (lambda o: o[0].update(id="\uff43lock"), "\uff43lock", "clock"),
        (
            lambda o: o[1].update(kwargs={"\ufb01le": {"value": "T"}}),
            "\ufb01le",
            "file",
        ),
    ],
    ids=["two-ids-one-name", "one-id", "keyword-argument"],
)
def test_a_declared_name_python_would_read_as_another_is_refused(
    tmp_path, store, edit, named, read_as
):
    """Python normalizes identifiers to NFKC, so the emitted name would not be the declared one."""
    args = sbn.write_product(
        tmp_path / "p",
        "slots",
        repository=lambda r: edit(r["node_runtime"]["objects"]),
    )
    with pytest.raises(UnresolvedReference) as refused:
        _build_node(args, store)
    assert refused.value.diagnostics["read_as"] == {named: read_as}


@pytest.mark.parametrize("name", ["class", "async", "None", "a-b", "1st", ""])
def test_a_declared_name_that_is_no_name_in_python_is_refused(tmp_path, store, name):
    """Keywords and constants of the language too: ``str.isidentifier`` accepts them."""
    edits = (
        lambda o: o[0].update(id=name),
        lambda o: o[1].update(kwargs={name: {"value": "T"}}),
    )
    for number, edit in enumerate(edits):
        args = sbn.write_product(
            tmp_path / str(number),
            "slots",
            repository=lambda r, edit=edit: edit(r["node_runtime"]["objects"]),
        )
        with pytest.raises(UnresolvedReference) as refused:
            _build_node(args, store)
        assert "identifier" in str(refused.value)


def test_an_object_of_another_package_is_annotated_as_the_formatter_lays_it_out(
    tmp_path, store
):
    """The type of an external call is not known here, so its local is declared ``Any``."""

    def repository(r: dict[str, Any]) -> None:
        objects = r["node_runtime"]["objects"]
        (clock,) = [o for o in objects if o["call"].endswith("::FixedClock")]
        clock["kwargs"] = {"instant": {"ref": "options_of_the_clock"}}
        objects.insert(
            0,
            {
                "id": "options_of_the_clock",
                "call": "collections:OrderedDict",
                "kwargs": {f"a_long_option_{i}": {"value": "x" * 20} for i in range(4)},
            },
        )

    args = sbn.write_product(tmp_path / "p", "slots", repository=repository)
    node = _build_node(args, store)
    write_node_build(node, tmp_path / "node")
    package = node.manifest["package"]
    source = (tmp_path / f"node/src/{package}/asgi.py").read_text()
    declared = "obj_options_of_the_clock: Any = _Construct_options_of_the_clock("
    assert f"    {declared}\n" in source
    artifacts = {
        p.relative_to(tmp_path / "node").as_posix(): p.read_bytes()
        for p in (tmp_path / "node/src").rglob("*.py")
    }
    _assert_core_preset_accepts(_lay_out(tmp_path, artifacts), package)


def _two_clocks(root: Path, first: str, second: str) -> dict[str, Path]:
    """The slots product with a second port whose adapter has exactly the methods of the first.

    No method check can tell the two adapters apart, so only their construction says which is which.
    """
    clock, other = "example.port/clock", "example.port/second-clock"

    def contract(d: dict[str, Any]) -> None:
        (declared,) = [p for p in d["ports"] if p["port_ref"] == clock]
        d["ports"].append({**copy.deepcopy(declared), "port_ref": other})
        (at, read) = next(
            (i, s["read"])
            for i, s in enumerate(d["steps"])
            if s.get("read", {}).get("port_ref") == clock
        )
        again = {**copy.deepcopy(read), "port_ref": other, "name": "second_time"}
        d["steps"].insert(at, {"read": again})

    def topology(t: dict[str, Any]) -> None:
        for group in t["ports"].values():
            group += [{**e, "port_ref": other} for e in group if e["port_ref"] == clock]
        more = {"realizes_port": other, "adapter_ref": "example.adapter/second-clock"}
        for group in t["adapters"].values():
            group += [{**e, **more} for e in group if e.get("realizes_port") == clock]

    def repository(r: dict[str, Any]) -> None:
        objects = r["node_runtime"]["objects"]
        (one,) = [o for o in objects if o["call"].endswith("::FixedClock")]
        one.update(id=first, kwargs={"instant": {"value": "one"}})
        objects.append(
            {
                **one,
                "id": second,
                "adapter_ref": "example.adapter/second-clock",
                "kwargs": {"instant": {"value": "two"}},
            }
        )

    return sbn.write_product(
        root,
        "slots",
        contracts={"slot.revise": contract},
        topology=topology,
        repository=repository,
    )


def test_two_adapters_with_the_same_methods_never_share_a_name(
    tmp_path, store, composed
):
    """The silent case: the entrypoint starts, and one adapter answers for both ports."""
    args = _two_clocks(tmp_path / "folded", "\ufb01ller", "filler")
    with pytest.raises(UnresolvedReference) as refused:
        _build_node(args, store)
    assert refused.value.diagnostics["read_as"] == {"\ufb01ller": "filler"}

    node = _build_node(_two_clocks(tmp_path / "plain", "filler", "other"), store)
    root = tmp_path / "node"
    write_node_build(node, root)
    module, _ = composed(SimpleNamespace(root=root, node=node))
    given: dict[str, Any] = {}
    asgi = module("asgi")
    asgi.create_app = lambda **arguments: given.update(arguments["ports"])
    asgi.build_app()
    assert given["example.port/clock"].instant == "one"
    assert given["example.port/second-clock"].instant == "two"


def test_a_bound_source_file_python_would_not_import_is_refused(tmp_path, store):
    """``import ﬁles`` looks for ``files``, so the file is no importable module."""

    def moved(t: dict[str, Any]) -> None:
        adapters = [
            a
            for group in t["adapters"].values()
            for a in group
            if "implementation_ref" in a
        ]
        assert len(adapters) == 2
        for adapter in adapters:
            adapter["implementation_ref"] = adapter["implementation_ref"].replace(
                "adapters.py", "\ufb01les.py"
            )

    def repository(r: dict[str, Any]) -> None:
        for declared in r["node_runtime"]["objects"]:
            declared["call"] = declared["call"].replace("adapters.py", "\ufb01les.py")

    args = sbn.write_product(
        tmp_path / "p", "slots", topology=moved, repository=repository
    )
    package = tmp_path / "p/src/example_slots"
    (package / "adapters.py").rename(package / "\ufb01les.py")
    with pytest.raises(UnresolvedReference) as refused:
        _build_node(args, store)
    assert "\ufb01les.py" in str(refused.value.diagnostics["path"])


def test_a_generated_module_name_is_lower_case_ascii_whatever_the_id():
    """No two generated files differ only in case or in a form Python or a file system folds."""
    ids = ["find", "Find", "FIND", "\ufb01nd", "find_2", "f\u00efnd", "\u00e9", "\u4e16", "a.b", "a-b"]  # fmt: skip
    document = sbn.document("slot.reconcile")
    generable = {"disposition": "generable", "behavior_contract_ref": "ref"}
    ir = {
        "subject": {"product_ref": "example.slots"},
        "provenance": {"behavior_contracts": []},
        "interfaces": {
            "actions": [{"action_ref": i, "behavior": generable} for i in ids]
        },
    }
    described, modules = lower_node_behaviors(ir, {"ref": document})
    assert list(described) == ids and len(modules) == len(ids)
    for name in modules:
        assert name.isascii() and name == name.lower()


@pytest.mark.parametrize("value", [[], {}, [[]], {"a": 1}, 7], ids=repr)
@pytest.mark.parametrize(
    ("document", "field"),
    [
        ("topology", ("interfaces", "actions", 0, "id")),
        ("topology", ("interfaces", "actions", 0, "behavior_contract_ref")),
        ("topology", ("ports", "outbound", 0, "port_ref")),
        ("topology", ("contracts", "behavior")),
        ("topology", ("contracts", "behavior", 0, "ref")),
        ("topology", ("effects", "consequential_operations")),
        ("topology", ("effects", "consequential_operations", 0)),
        ("topology", ("interfaces", "forbidden_actions", 0)),
        ("repository", ("node_runtime", "objects", 0, "adapter_ref")),
        ("repository", ("node_runtime", "objects", 0, "id")),
        ("repository", ("node_runtime", "objects", 0, "kwargs")),
    ],
    ids=lambda v: ".".join(map(str, v)) if isinstance(v, tuple) else v,
)
def test_a_malformed_field_never_ends_in_an_untyped_error(
    tmp_path, store, document, field, value
):
    """A list or mapping where a text belongs is refused, or leaves its operation unresolved."""

    def edit(d: dict[str, Any]) -> None:
        for step in field[:-1]:
            d = d[step]
        d[field[-1]] = value

    args = sbn.write_product(tmp_path / "p", "slots", **{document: edit})
    try:
        _build_node(args, store)
    except SemanticCompilerError:
        return
    assert field[-1] == "kwargs" and not value  # no keyword arguments, either way


# ── the gate and the ImplementationIR a binding consumes ─────────────────────


@pytest.fixture(scope="module")
def dependency(tmp_path_factory) -> tuple[Any, Path, tuple[Path, str]]:
    """A dependency, its admitted authority, and a store both pending-admission gates can read."""
    base = tmp_path_factory.mktemp("dependency")
    for name in ("authority", "store"):
        (base / name).mkdir()
    authority = _canonical_authority_store(base / "authority")

    def unnamed(t: dict[str, Any]) -> None:
        del t["build"]["target_binding_refs"]

    product = sdp.write_product(base / "p", authority, topology=unnamed)
    held = sbn.candidate_store(
        base / "store", also=("implementation_ir_v2.schema.yaml",)
    )
    return product, authority, held


@pytest.mark.parametrize(
    ("gate", "binding", "emitted"),
    [
        (IMPLEMENTATION_IR_V2_PENDING_ADMISSION_GATE, 1, "l9.implementation-ir/v2"),
        (IMPLEMENTATION_IR_V2_PENDING_ADMISSION_GATE, 2, None),
        (sbn.GATE, 1, None),
        (sbn.GATE, 2, "l9.implementation-ir/v3"),
    ],
    ids=["v2-gate-v2", "v2-gate-v3", "behavior-gate-v2", "behavior-gate-v3"],
)
def test_a_gate_emits_only_the_implementation_ir_the_binding_consumes(
    capsys, tmp_path, dependency, gate, binding, emitted
):
    """The binding's own rules name the contract; a gate never writes another one for it."""
    product, authority, (store, revision) = dependency
    capsys.readouterr()
    code = main(
        [
            "implementation-build",
            *product.inputs(),
            "--authority-lock",
            str(product.root / "semantics.lock.yaml"),
            "--contract-catalog",
            str(product.root / "contracts/compiler-core.yaml"),
            "--authority-root",
            str(authority),
            "--output-dir",
            str(tmp_path),
            "--target-binding",
            f"l9.binding/python-dependency-package@{binding}",
            "--pending-admission-gate",
            gate,
            "--candidate-authority-root",
            str(store),
            "--candidate-authority-revision",
            revision,
        ]
    )
    report = yaml.safe_load(capsys.readouterr().out)
    written = tmp_path / "implementation-ir.yaml"
    if emitted is None:
        assert code == 2 and report["typed_failure"], report
        assert not written.exists()
    else:
        assert code == 0, report
        assert yaml.safe_load(written.read_text())["schema"] == emitted

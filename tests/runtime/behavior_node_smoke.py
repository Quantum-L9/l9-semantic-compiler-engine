"""Runtime smoke for a Gate Node with generated behavior, run under a real constellation-node-sdk.

Invoked by tests/test_generated_behavior_node.py in a separate interpreter (L9_GATE_RUNTIME_PYTHON)
that carries the Gate SDK; the compiler's own environment does not. Every packet goes through the SDK's
own registry and its real execute_transport_packet validation path.

Usage: python behavior_node_smoke.py <slots|orders> <generated package name>
Prints one JSON object: what each packet returned, or the name of the SDK's refusal.
"""

from __future__ import annotations

import asyncio
import importlib
import json
import os
import sys

from constellation_node_sdk import (
    NodeRuntimeConfig,
    create_transport_packet,
    execute_transport_packet,
    get_handler,
    registered_actions,
)

NODE = "smoke-node"
NAMED = {
    "actor": "user-1",
    "on_behalf_of": "tenant-a",
    "originator": "tenant-a",
    "org_id": "tenant-a",
}
# The SDK writes this name as the actor too, so the packet names no principal.
UNNAMED = "tenant-a"


def _config() -> NodeRuntimeConfig:
    return NodeRuntimeConfig(
        environment="dev",
        node_name=NODE,
        service_name=NODE,
        service_version="0.0.0",
        dev_mode=True,
    )


async def _execute(
    effective, action: str, payload: dict, key: str | None, tenant=NAMED
):
    packet = create_transport_packet(
        action=action,
        payload=payload,
        tenant=tenant,
        destination_node=NODE,
        idempotency_key=key,
    )
    try:
        result = await execute_transport_packet(
            packet,
            node_name=NODE,
            allowed_actions=effective.allowed_actions,
            required_idempotency_actions=effective.require_idempotency_for_actions,
            dev_mode=True,
        )
    except Exception as exc:  # the SDK's typed refusal is an expected outcome
        return {"refused": type(exc).__name__}
    return result.payload


def _slots_ports() -> dict:
    from example_slots.adapters import FixedClock, MemorySlotStore

    store = MemorySlotStore()
    store.slots[("tenant-a", "slot-1")] = {"revision": 3, "state": "open"}
    return {"example.port/slot-store": store, "example.port/clock": FixedClock()}


def _orders_ports() -> dict:
    from example_orders.adapters import (
        MemoryFulfiller,
        MemoryOrderStore,
        SharedProofVerifier,
        StaticAuthority,
    )

    store = MemoryOrderStore()
    store.accounts[("tenant-a", "account-1")] = {
        "used": 1,
        "limit": 10,
        "generation": 1,
    }
    return {
        "example.port/order-store": store,
        "example.port/order-authority": StaticAuthority(),
        "example.port/caller-verifier": SharedProofVerifier(),
        "example.port/fulfiller": MemoryFulfiller(),
    }


def _revise(key: str, content: object, revision: int = 3) -> dict:
    return {
        "operation_id": key,
        "slot_id": "slot-1",
        "expected_revision": revision,
        "content": content,
    }


def _prepare(order_id: str, units: int) -> dict:
    return {
        "order_id": order_id,
        "account_id": "account-1",
        "units": units,
        "session": {"generation": 1},
    }


PACKETS = {
    "slots": [
        ("revised", "slot.revise", _revise("op-1", {"n": 1.0}), "op-1"),
        ("replayed", "slot.revise", _revise("op-1", {"n": 1.0}), "op-1"),
        ("reused", "slot.revise", _revise("op-1", {"n": 2.0}), "op-1"),
        ("stale", "slot.revise", _revise("op-2", {"n": 2.0}), "op-2"),
        ("reconciled", "slot.reconcile", {"operation_id": "op-1"}, None),
        ("undecided", "slot.reconcile", {"operation_id": "op-9"}, None),
        ("other_key", "slot.revise", _revise("op-3", {}), "op-4"),
        ("no_key", "slot.revise", _revise("op-3", {}), None),
        ("forbidden", "slot.erase", {}, "op-5"),
    ],
    "orders": [
        ("unprepared", "order.perform", {"order_id": "order-1"}, "k-0"),
        ("unnamed", "order.perform", {"order_id": "order-1"}, "k-9", UNNAMED),
        (
            "prepared",
            "order.prepare",
            _prepare("order-1", 4),
            "k-1",
        ),
        (
            "over_limit",
            "order.prepare",
            _prepare("order-2", 6),
            "k-2",
        ),
        ("performed", "order.perform", {"order_id": "order-1"}, "k-3"),
        ("performed_again", "order.perform", {"order_id": "order-1"}, "k-4"),
        (
            "not_authentic",
            "order.settle",
            {"order_id": "order-1", "event_id": "event-1", "proof": "wrong"},
            "k-5",
        ),
        (
            "settled",
            "order.settle",
            {"order_id": "order-1", "event_id": "event-1", "proof": "proof"},
            "k-6",
        ),
        ("no_key", "order.perform", {"order_id": "order-1"}, None),
        ("unknown_field", "order.perform", {"order_id": "order-1", "x": 1}, "k-8"),
        ("forbidden", "order.erase", {}, "k-7"),
    ],
}


def main() -> int:
    product, package = sys.argv[1], sys.argv[2]
    composition = importlib.import_module(f"{package}.composition")
    try:
        composition.create_app(ports={}, config=_config())
        missing_port = ""
    except TypeError as exc:
        missing_port = type(exc).__name__
    ports = {"slots": _slots_ports, "orders": _orders_ports}[product]()
    app = composition.create_app(ports=ports, config=_config())
    effective = composition.runtime_config(_config())

    async def run() -> dict:
        return {
            name: await _execute(effective, *packet)
            for name, *packet in PACKETS[product]
        }

    result = {
        "app_type": f"{type(app).__module__}.{type(app).__name__}",
        "registered_actions": list(registered_actions()),
        "idempotency_actions": sorted(effective.require_idempotency_for_actions),
        "forbidden_registered": [
            a for a in composition.FORBIDDEN_ACTIONS if get_handler(a)
        ],
        "missing_port": missing_port,
        "packets": asyncio.run(run()),
    }
    # The server entrypoint constructs the declared adapters and composes the same node.
    os.environ.update(L9_ENVIRONMENT="dev", L9_NODE_NAME=NODE)
    served = importlib.import_module(f"{package}.asgi").build_app()
    result["served_app_type"] = f"{type(served).__module__}.{type(served).__name__}"
    result["served_actions"] = list(registered_actions())
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

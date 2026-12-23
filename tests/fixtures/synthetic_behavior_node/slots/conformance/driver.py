"""The conformance driver of the synthetic slots node (pytest/v2 driver contract).

It composes the generated node as a consumer does, with the product's own in-memory adapters, and sends
every interface action as a transport packet through the Gate SDK's execution path. No behavior is here.
"""

from __future__ import annotations

import asyncio
from typing import Any

from constellation_node_sdk import (
    NodeRuntimeConfig,
    create_transport_packet,
    execute_transport_packet,
)
from example_slots.adapters import FixedClock, MemorySlotStore
from example_slots_node import composition

NODE = "conformance-node"
_CONTRACTS = {
    "slot.revise": "example.contract/slot-receipt@1",
    "slot.reconcile": "example.contract/slot-reconcile-result@1",
}


class Driver:
    def __init__(self) -> None:
        self.fresh_subject()

    def fresh_subject(self) -> None:
        store = MemorySlotStore()
        store.slots[("tenant-a", "slot-1")] = {"revision": 3, "state": "open"}
        config = NodeRuntimeConfig(
            environment="dev",
            node_name=NODE,
            service_name=NODE,
            service_version="0.0.0",
            dev_mode=True,
        )
        ports = {
            "example.port/slot-store": store,
            "example.port/clock": FixedClock(),
        }
        composition.create_app(ports=ports, config=config)
        self.config = composition.runtime_config(config)

    def interface_action(self, action_ref: str, request: Any, context: Any) -> Any:
        context = context or {}
        packet = create_transport_packet(
            action=action_ref,
            payload=request,
            tenant=context.get("tenant_ref", "tenant-a"),
            destination_node=NODE,
            # l9.fixture-ir/v1 states no key: this product's callers send the operation's own id.
            idempotency_key=request["operation_id"],
        )
        result = asyncio.run(
            execute_transport_packet(
                packet,
                node_name=NODE,
                allowed_actions=self.config.allowed_actions,
                required_idempotency_actions=self.config.require_idempotency_for_actions,
                dev_mode=True,
            )
        )
        return result.payload

    def port_fixture(self, contract_ref: str, request: Any) -> Any:
        raise LookupError(contract_ref)

    def harness_control(self, ref: str, request: Any) -> Any:
        raise LookupError(ref)

    def harness_observation(self, ref: str, request: Any) -> Any:
        raise LookupError(ref)

    def result_contract(self, operation: str, result: Any) -> str:
        return (
            "example.contract/slot-problem@1"
            if "code" in result
            else _CONTRACTS[operation]
        )


def create_driver() -> Driver:
    return Driver()

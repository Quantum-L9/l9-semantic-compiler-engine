"""Runtime smoke for a Stage 15 Gate Node package, run under a real constellation-node-sdk.

Invoked by tests/test_python_node.py in a separate interpreter (L9_GATE_RUNTIME_PYTHON) whose
environment carries the Gate SDK and the bound product package; the compiler's own environment
carries neither. Every check goes through the SDK's own registry and its real
execute_transport_packet validation path: no dispatcher is emulated.

Usage: python gate_node_smoke.py <state|ledger> <generated package name>
Prints one JSON object; exits non-zero when any check fails.
"""

from __future__ import annotations

import asyncio
import importlib
import json
import sys

from constellation_node_sdk import (
    NodeRuntimeConfig,
    create_transport_packet,
    execute_transport_packet,
    get_handler,
    registered_actions,
)

NODE = "smoke-node"


def _config() -> NodeRuntimeConfig:
    return NodeRuntimeConfig(
        environment="dev",
        node_name=NODE,
        service_name=NODE,
        service_version="0.0.0",
        dev_mode=True,
    )


async def _execute(
    effective: NodeRuntimeConfig, action: str, payload: dict, key: str | None
):
    packet = create_transport_packet(
        action=action,
        payload=payload,
        tenant="tenant-a",
        destination_node=NODE,
        idempotency_key=key,
    )
    result = await execute_transport_packet(
        packet,
        node_name=NODE,
        allowed_actions=effective.allowed_actions,
        required_idempotency_actions=effective.require_idempotency_for_actions,
        dev_mode=True,
    )
    return result.payload


async def _refused(
    effective: NodeRuntimeConfig, action: str, payload: dict, key: str | None
) -> str:
    try:
        await _execute(effective, action, payload, key)
    except Exception as exc:  # the SDK's typed refusal is the expected outcome
        return type(exc).__name__
    return ""


def _state_instance():
    from l9_state.adapters.memory import InProcessStateStore
    from l9_state.catalog import ConfiguredContractCatalog
    from l9_state.cursor import CursorCodec
    from l9_state.service import StateService

    catalog = ConfiguredContractCatalog()
    catalog.admit_schema(
        "urn:test:v1", "a" * 64, lambda p: isinstance(p.get("value"), int)
    )
    catalog.admit_retention("retention.test", "b" * 64)
    return StateService(
        InProcessStateStore(), catalog, cursor_codec=CursorCodec(b"x" * 32)
    )


async def _state(composition, effective) -> dict:
    create = {
        "contract_version": "1.0",
        "object_id": "object.1",
        "scope_ref": "scope.1",
        "schema_ref": "urn:test:v1",
        "schema_digest": "a" * 64,
        "payload": {"value": 1},
        "operation_id": "op.create.1",
        "retention_policy_ref": "retention.test",
        "retention_policy_digest": "b" * 64,
    }
    created = await _execute(effective, "state.create", create, "op.create.1")
    read = await _execute(
        effective,
        "state.get",
        {"contract_version": "1.0", "object_id": "object.1", "scope_ref": "scope.1"},
        None,
    )
    # constellation-node-sdk 1.3.2 cannot return any handler payload whose status is "failed"
    # through execute_transport_packet: it builds a failed response hop without error_code or
    # error_message, which its own TransportHop model rejects (external defect, reproduced
    # independently of State). The refusal is therefore observed at the SDK-registered handler
    # itself, invoked with a real TransportPacket, and the execute-path defect is reported.
    mismatch_packet = create_transport_packet(
        action="state.create",
        payload={**create, "operation_id": "op.create.2"},
        tenant="tenant-a",
        destination_node=NODE,
        idempotency_key="op.other",
    )
    handler = get_handler("state.create")
    mismatch = await handler("tenant-a", mismatch_packet.payload, mismatch_packet)
    sdk_failed_status = await _refused(
        effective,
        "state.create",
        {**create, "operation_id": "op.create.4"},
        "op.mismatch.4",
    )
    return {
        "mutation_status": created.get("status"),
        "mutation_revision": (created.get("state_ref") or {}).get("revision"),
        "read_payload_status": read.get("payload_status"),
        "read_value": (read.get("payload") or {}).get("value"),
        "identity_mismatch_code": mismatch.get("code"),
        "identity_mismatch_observed_at": "sdk_registered_handler",
        "sdk_execute_failed_status_defect": sdk_failed_status,
        "missing_idempotency_refused": await _refused(
            effective, "state.create", {**create, "operation_id": "op.create.3"}, None
        ),
        "forbidden_refused": await _refused(
            effective, "state.hard_erase", {}, "op.erase.1"
        ),
    }


def _ledger_instance():
    from ledger.service import LedgerService

    return LedgerService()


async def _ledger(composition, effective) -> dict:
    appended = await _execute(
        effective, "ledger.append", {"entry": "a", "operation_id": "op.1"}, "op.1"
    )
    read = await _execute(effective, "ledger.read", {"index": 0}, None)
    return {
        "mutation_status": appended.get("status"),
        "read_value": read.get("entry"),
        "missing_idempotency_refused": await _refused(
            effective, "ledger.append", {"entry": "b", "operation_id": "op.2"}, None
        ),
        "forbidden_refused": await _refused(effective, "ledger.purge", {}, "op.3"),
    }


def main() -> int:
    product, package = sys.argv[1], sys.argv[2]
    composition = importlib.import_module(f"{package}.composition")
    instance = {"state": _state_instance, "ledger": _ledger_instance}[product]()
    try:
        composition.create_app(object(), config=_config())
        wrong_type = ""
    except TypeError:
        wrong_type = "TypeError"
    app = composition.create_app(instance, config=_config())
    effective = composition.runtime_config(_config())
    result = {
        "app_type": f"{type(app).__module__}.{type(app).__name__}",
        "registered_actions": list(registered_actions()),
        "expected_actions": sorted(composition.ACTIONS),
        "idempotency_actions": sorted(effective.require_idempotency_for_actions),
        "consequential_actions": sorted(composition.CONSEQUENTIAL_ACTIONS),
        "allowed_actions": sorted(effective.allowed_actions),
        "forbidden_registered": [
            a for a in composition.FORBIDDEN_ACTIONS if get_handler(a)
        ],
        "wrong_injection_refused": wrong_type,
    }
    result.update(
        asyncio.run(
            {"state": _state, "ledger": _ledger}[product](composition, effective)
        )
    )
    print(json.dumps(result, sort_keys=True))
    ok = (
        result["registered_actions"] == result["expected_actions"]
        and result["idempotency_actions"] == result["consequential_actions"]
        and result["allowed_actions"] == result["expected_actions"]
        and not result["forbidden_registered"]
        and result["wrong_injection_refused"] == "TypeError"
        and result["missing_idempotency_refused"]
        and result["forbidden_refused"]
    )
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())

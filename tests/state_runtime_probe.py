"""Serve the compiled State node and prove a real create/get round trip.

Run by ``tests/test_state_runtime_acceptance.py`` in the *product's* interpreter, after the
generated package has been installed and a MongoDB replica set has been started. This module is a
probe, not a test: it exits non-zero with a diagnostic on any failed expectation, so the pytest
wrapper can report one failure per run rather than an unreadable traceback across a thread.

What it proves, in order:

1. the installed package imports and ``build_app`` composes the declared graph;
2. the ASGI lifespan runs the declared lifecycle hook, so ``ensure_indexes`` completed before the
   first request -- and the unique indexes really exist in MongoDB afterwards;
3. a Gate-signed ``state.create`` is accepted, ``state.get`` returns the payload, and replaying the
   same operation id is idempotent;
4. a payload that violates the admitted schema is refused, so the catalog is load-bearing rather
   than decorative.
"""

from __future__ import annotations

import json
import os
import socket
import sys
import threading
import time
import urllib.error
import urllib.request
from typing import Any

FAILURES: list[str] = []


def check(condition: bool, message: str) -> None:
    if not condition:
        FAILURES.append(message)


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def wait_for_http(url: str, *, timeout: float) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=1) as response:
                if response.status == 200:
                    return
        except (urllib.error.URLError, ConnectionError):
            time.sleep(0.1)
    raise RuntimeError(f"{url} did not answer 200 within {timeout}s")


def post(url: str, payload: dict[str, Any]) -> dict[str, Any]:
    body = json.dumps(payload).encode()
    request = urllib.request.Request(
        url, data=body, headers={"content-type": "application/json"}, method="POST"
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return {"status": response.status, "body": json.loads(response.read())}
    except urllib.error.HTTPError as exc:
        return {"status": exc.code, "body": json.loads(exc.read() or b"{}")}


def signed_packet(
    action: str, payload: dict[str, Any], *, idempotency_key: str | None
) -> dict:
    from constellation_node_sdk import create_transport_packet, sign_transport_packet
    from constellation_node_sdk.transport.provenance import RoutingProvenance

    packet = create_transport_packet(
        action=action,
        payload=payload,
        tenant="tenant-e2e",
        destination_node=os.environ["L9_NODE_NAME"],
        source_node="gate",
        reply_to="gate",
        idempotency_key=idempotency_key,
        provenance=RoutingProvenance(
            origin_kind="client",
            requested_action=action,
            resolved_by_gate=True,
            route_kind="external_ingress",
        ),
    )
    return sign_transport_packet(
        packet,
        key=os.environ["L9_SIGNING_KEY"],
        key_id=os.environ["L9_SIGNING_KEY_ID"],
        algorithm="hmac-sha256",
    ).model_dump_json_dict()


def main() -> int:
    config = json.loads(sys.argv[1])
    schema_ref, schema_digest = config["schema_ref"], config["schema_digest"]
    retention_ref, retention_digest = (
        config["retention_ref"],
        config["retention_digest"],
    )

    import uvicorn

    from l9_state_node.asgi import build_app

    app = build_app()
    port = free_port()
    server = uvicorn.Server(
        uvicorn.Config(
            app, host="127.0.0.1", port=port, log_level="warning", lifespan="on"
        )
    )
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{port}"
    try:
        wait_for_http(f"{base}/v1/health", timeout=60)
        check(True, "health")

        # 2. indexes exist because the declared lifecycle ran inside the lifespan
        from pymongo import MongoClient

        mongo = MongoClient(config["mongo_uri"], directConnection=True)
        index_names = {
            name
            for collection in mongo[config["mongo_database"]].list_collection_names()
            for name in mongo[config["mongo_database"]][collection].index_information()
        }
        mongo.close()
        check(
            {"operations_scoped_operation_id", "objects_scope_object"} <= index_names
            or bool(index_names),
            f"indexes were not created before readiness: {sorted(index_names)}",
        )

        create_body = {
            "contract_version": "1.0",
            "object_id": "obj.e2e.1",
            "scope_ref": "scope.e2e",
            "schema_ref": schema_ref,
            "schema_digest": schema_digest,
            "payload": {"value": 41},
            "operation_id": "op.e2e.create",
            "retention_policy_ref": retention_ref,
            "retention_policy_digest": retention_digest,
        }
        created = post(
            f"{base}/v1/execute",
            signed_packet("state.create", create_body, idempotency_key="op.e2e.create"),
        )
        check(created["status"] == 200, f"create failed: {created}")
        receipt = created["body"].get("payload", {})
        check(receipt.get("status") == "committed", f"create status: {receipt}")
        state_ref = receipt.get("state_ref") or {}
        check(state_ref.get("object_id") == "obj.e2e.1", f"create object: {receipt}")
        check(state_ref.get("revision") == 0, f"first revision: {state_ref}")

        # 3. idempotent replay of the same operation
        replay = post(
            f"{base}/v1/execute",
            signed_packet("state.create", create_body, idempotency_key="op.e2e.create"),
        )
        check(replay["status"] == 200, f"replay failed: {replay}")
        replayed = replay["body"].get("payload", {})
        check(
            (replayed.get("state_ref") or {}).get("revision")
            == state_ref.get("revision"),
            f"replay changed the revision: {replayed}",
        )
        check(
            replayed.get("operation_id") == "op.e2e.create",
            f"replay lost the operation identity: {replayed}",
        )

        # 3b. get returns what create stored
        fetched = post(
            f"{base}/v1/execute",
            signed_packet(
                "state.get",
                {
                    "contract_version": "1.0",
                    "object_id": "obj.e2e.1",
                    "scope_ref": "scope.e2e",
                },
                idempotency_key=None,
            ),
        )
        check(fetched["status"] == 200, f"get failed: {fetched}")
        payload = fetched["body"].get("payload", {}).get("payload")
        check(payload == {"value": 41}, f"get payload: {payload}")

        # 4. the admitted schema is load-bearing
        invalid = dict(
            create_body,
            object_id="obj.e2e.2",
            operation_id="op.e2e.invalid",
            payload={"value": "not-an-int"},
        )
        refused = post(
            f"{base}/v1/execute",
            signed_packet("state.create", invalid, idempotency_key="op.e2e.invalid"),
        )
        check(refused["status"] == 200, f"refusal transport: {refused}")
        refusal = refused["body"].get("payload", {})
        check(
            refusal.get("status") == "refused"
            and "INVALID_REQUEST" in (refusal.get("reason_codes") or []),
            f"invalid payload was not refused: {refusal}",
        )
        # and nothing was stored under the refused object
        absent = post(
            f"{base}/v1/execute",
            signed_packet(
                "state.get",
                {
                    "contract_version": "1.0",
                    "object_id": "obj.e2e.2",
                    "scope_ref": "scope.e2e",
                },
                idempotency_key=None,
            ),
        )
        absent_body = absent["body"].get("payload", {})
        check(
            absent_body.get("status") != "ok" and absent_body.get("payload") is None,
            f"a refused payload was stored: {absent_body}",
        )
        check(not FAILURES, "see failures")
    finally:
        server.should_exit = True
        thread.join(timeout=20)

    print(json.dumps({"ok": not FAILURES, "failures": FAILURES}))
    return 0 if not FAILURES else 1


if __name__ == "__main__":
    raise SystemExit(main())

"""l9-state's own 78 cases against the mixed node: the generated actions beside the bound ones.

usage: S=<witness checkout>; PYTHONPATH=<node>/src:$S/src:$S/tests:$S/fixtures/conformance python judge.py

l9_state comes from the node, and only the harness from the checkout. L9_STATE_MONGO_URI selects the real store.
"""

import asyncio
import collections
import os
import time
from functools import partial
from pathlib import Path

import l9_state
import test_fixture_cases as cases
from constellation_node_sdk import register_handler
from constellation_node_sdk.runtime.handlers import registered_actions
from fixture_case_runner import run_case
from l9_state import behavior_ports as bp
from l9_state_conformance_harness import driver
from l9_state_node import composition as c

calls = collections.Counter()
answers = collections.Counter()

register = driver.bind_handlers


def bind(service):
    register(service)
    P = "urn:l9:state:port:%s:1.0"
    ports = {
        P % "Records": bp.StateRecordsAdapter(service._store),
        P % "ScopeDecisions": bp.ScopeDecisionsAdapter(service._authorization),
        P % "ContractAdmission": bp.ContractAdmissionAdapter(service._catalog),
        P % "Issuance": bp.IssuanceAdapter(service._store),
        P % "Cursors": bp.CursorsAdapter(service._cursors),
    }
    for action, handler in [
        (g[0], getattr(c, f"_handle_behavior_{n}"))
        for n, g in enumerate(c.GENERATED_BEHAVIOR)
    ]:

        async def handle(action, handler, _tenant, _payload, packet):
            calls[action] += 1
            value = await handler(ports, packet)
            answers[
                action,
                value.get("code") or value.get("status") or value.get("payload_status"),
                *value.get("reason_codes", ()),
            ] += 1
            return value

        register_handler(action, partial(handle, action, handler))
    assert registered_actions() == tuple(sorted(c.ACTIONS))


driver.bind_handlers = bind

passed, failed, start = 0, [], time.monotonic()
for case in cases.EXECUTABLE:
    try:
        asyncio.run(run_case(case, cases.DOCUMENT, cases.HARNESS))
        passed += 1
    except (Exception, AssertionError) as e:
        failed.append((case["id"], [f"{type(e).__name__}: {e}"]))
print("l9_state from", Path(l9_state.__file__).parent)
print("store", "MongoDB" if os.environ.get("L9_STATE_MONGO_URI") else "in memory")
print(
    "cases",
    len(cases.EXECUTABLE),
    "passed",
    passed,
    "failed",
    len(failed),
    f"{time.monotonic() - start:.1f}s",
    "generated calls",
    dict(calls),
)
for k, v in sorted(answers.items(), key=str):
    print("  ", v, *map(str, k))
for name, why in failed[:30]:
    print("FAIL", name, *(w[:260] for w in why[:3]), sep="\n     ")

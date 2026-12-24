"""Plain calls of the generated surfaces, for a caller that passes one mapping and reads one.

Product-owned. It supplies the port a generated surface needs; the behavior is the generated one.
"""

from __future__ import annotations

import asyncio
from typing import Any

from synthetic_tally import bump_counter, coverage_judge
from synthetic_tally.core.counters import MemoryCounterStore

_STORE = MemoryCounterStore({"c": 5})


def judge(request: dict[str, Any]) -> dict[str, Any]:
    found = coverage_judge(request=request)
    return {"outcome": found.outcome, "value": found.value}


def bump(request: dict[str, Any]) -> dict[str, Any]:
    ports = {"example.port/counter-store": _STORE}
    found = asyncio.run(bump_counter(request=request, ports=ports))
    return {"outcome": found.outcome, "value": found.value}

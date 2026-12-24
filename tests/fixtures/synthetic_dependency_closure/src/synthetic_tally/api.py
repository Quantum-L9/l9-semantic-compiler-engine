"""The public in-process call of the synthetic tally package."""

from __future__ import annotations

from typing import Any

from synthetic_tally.core.service import TallyService


def tally(request: dict[str, Any]) -> dict[str, Any]:
    entries, prior = request.get("entries"), request.get("prior", 0)
    if not isinstance(entries, list) or any(type(e) is not int for e in entries):
        return {"outcome": "rejected", "reason": "entries_not_whole_numbers"}
    total = TallyService().evaluate(entries, prior)
    return {"outcome": "ok", "total": total, "counted": len(entries)}

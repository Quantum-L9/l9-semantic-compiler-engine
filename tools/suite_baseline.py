"""Check a committed generated-suite baseline record and its venv receipt (E02).

Stdlib only. Reads one committed baseline record (JSON) and, for a
``baseline_observed`` record, the venv receipt it names, then enforces the E02
acceptance rules:

* a well-formed ``blocked`` record prints ``BLOCKED`` and exits 0 (never PASS);
* a ``baseline_observed`` record is refused (exit 1) when it reports zero
  executed cases, when the receipt's installed Gate_SDK or l9-conformance commit
  differs from the declared pins, when its per-class counts do not sum to the
  case total, or when the receipt's recorded suite/closure digest does not match
  the record (stale).
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any

SCHEMA = "l9.suite-baseline/candidate-1"
RECEIPT_SCHEMA = "l9.rehearsal-venv-receipt/candidate-1"
GATE_SDK_DISTRIBUTION = "constellation-node-sdk"
L9_CONFORMANCE_DISTRIBUTION = "l9-conformance"
COUNT_KEYS = (
    "compile_error",
    "dependency_install_refusal",
    "runner_error",
    "fixture_setup_error",
    "assertion_failure",
    "valid_pass",
    "skip",
)


def _canonical(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def _load(path: Path) -> dict[str, Any]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"{path} is not a JSON object")
    return data


def _ok(text: str) -> tuple[int, str, str]:
    return (0, text + "\n", "")


def _refusal(reason: str) -> tuple[int, str, str]:
    return (1, "", reason + "\n")


def _blocked_problem(record: dict[str, Any]) -> str | None:
    command = record.get("command")
    error = record.get("error")
    if not isinstance(command, str) or not command.strip():
        return "blocked record has no non-empty 'command'"
    if not isinstance(error, str) or not error.strip():
        return "blocked record has no non-empty 'error'"
    if any(key in record for key in ("executed_cases", "counts", "cases")):
        return "blocked record claims a case outcome"
    return None


def _pin(pins: Any, key: str) -> str | None:
    if not isinstance(pins, dict):
        return None
    value = pins.get(key)
    if isinstance(value, str) and re.fullmatch(r"[0-9a-f]{40}", value):
        return value
    return None


def _installed_commits(receipt: dict[str, Any]) -> dict[str, Any]:
    installed = receipt.get("installed")
    if not isinstance(installed, list):
        return {}
    return {
        _canonical(str(entry.get("name"))): entry.get("commit")
        for entry in installed
        if isinstance(entry, dict)
    }


def _observed_problem(path: Path, record: dict[str, Any]) -> str | None:
    executed = record.get("executed_cases")
    if not isinstance(executed, int) or executed <= 0:
        return "baseline_observed record reports zero executed cases"

    counts = record.get("counts")
    case_total = record.get("case_total")
    if not isinstance(counts, dict):
        return "baseline_observed record has no 'counts' object"
    if not isinstance(case_total, int) or case_total < 0:
        return "baseline_observed record has no integer 'case_total'"
    for key in COUNT_KEYS:
        if not isinstance(counts.get(key), int) or counts[key] < 0:
            return f"count {key!r} is missing or not a non-negative integer"
    if sum(counts[key] for key in COUNT_KEYS) != case_total:
        return "counts do not sum to the case total"

    gate_sdk_pin = _pin(record.get("pins"), "gate_sdk")
    conformance_pin = _pin(record.get("pins"), "l9_conformance")
    if gate_sdk_pin is None or conformance_pin is None:
        return "record has no declared Gate_SDK or l9-conformance pin"

    receipt_name = record.get("venv_receipt")
    if not isinstance(receipt_name, str) or not receipt_name.strip():
        return "baseline_observed record names no venv receipt"
    receipt_path = path.parent / receipt_name
    try:
        receipt = _load(receipt_path)
    except (OSError, ValueError) as exc:
        return f"cannot read venv receipt {receipt_path}: {exc}"
    if receipt.get("schema") != RECEIPT_SCHEMA:
        return f"venv receipt {receipt_path} has wrong schema"

    commits = _installed_commits(receipt)
    gate_sdk_commit = commits.get(_canonical(GATE_SDK_DISTRIBUTION))
    if gate_sdk_commit != gate_sdk_pin:
        return (
            "receipt installed Gate_SDK commit differs from the declared pin: "
            f"{gate_sdk_commit!r} != {gate_sdk_pin!r}"
        )
    conformance_commit = commits.get(_canonical(L9_CONFORMANCE_DISTRIBUTION))
    if conformance_commit != conformance_pin:
        return (
            "receipt installed l9-conformance commit differs from the declared pin: "
            f"{conformance_commit!r} != {conformance_pin!r}"
        )

    for field in ("suite_digest", "closure_digest"):
        if receipt.get(field) != record.get(field):
            return (
                f"receipt {field} does not match the record (stale): "
                f"{receipt.get(field)!r} != {record.get(field)!r}"
            )
    return None


def evaluate(record_path: str | Path) -> tuple[int, str, str]:
    """Return ``(exit_code, stdout, stderr)`` for one committed baseline record."""
    path = Path(record_path)
    try:
        record = _load(path)
    except (OSError, ValueError) as exc:
        return _refusal(f"cannot read {path}: {exc}")
    if record.get("schema") != SCHEMA:
        return _refusal(f"{path}: schema is not {SCHEMA!r}")
    status = record.get("status")
    if status == "blocked":
        problem = _blocked_problem(record)
        if problem is not None:
            return _refusal(problem)
        return _ok("BLOCKED")
    if status == "baseline_observed":
        problem = _observed_problem(path, record)
        if problem is not None:
            return _refusal(problem)
        return _ok("PASS")
    return _refusal(f"{path}: unknown status {status!r}")


def main(argv: list[str] | None = None) -> int:
    if argv is None:
        argv = sys.argv
    if len(argv) != 2:
        sys.stderr.write("usage: python tools/suite_baseline.py RECORD\n")
        return 2
    code, out, err = evaluate(argv[1])
    if out:
        sys.stdout.write(out)
    if err:
        sys.stderr.write(err)
    return code


if __name__ == "__main__":
    raise SystemExit(main())

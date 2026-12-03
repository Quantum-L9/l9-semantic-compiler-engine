"""Check a committed generated-suite baseline record and its venv receipt (E02).

Stdlib only. Reads one committed baseline record (JSON) and, for a
``baseline_observed`` record, the venv receipt and the suite IR it names, then
enforces the E02 acceptance rules:

* a well-formed ``blocked`` record prints ``BLOCKED`` and exits 0 (never PASS);
* any record (``blocked`` or ``baseline_observed``) is refused when its declared
  ``pins.gate_sdk`` or ``pins.l9_conformance`` is not the E02 contract pin, even
  when a receipt agrees with the wrong pin;
* a ``baseline_observed`` record is refused (exit 1) when it reports zero
  executed cases, when ``executed_cases`` disagrees with the counting rule
  below, when its counts carry a class outside ``COUNT_KEYS`` or do not sum to
  the case total, when the receipt lists a distribution twice or its installed
  Gate_SDK or l9-conformance commit differs from the declared pins, when the
  record lacks a well-formed ``suite_digest`` or ``closure_digest`` (``sha256:``
  + 64 lowercase hex), or when those digests do not match the suite IR (stale).

Digest source: the venv receipt (``tools/build_rehearsal_venv.py``) binds only
the installed commits; it emits no suite or closure digest. Both digests are
bound from the evidence of what was executed, the compiler-emitted fixture IR
of the rendered suite (``<out>/conformance/fixture-ir.json``,
``l9.fixture-ir/v1``) that the record names as ``suite_ir``:
``closure_digest`` is its ``subject.closure_digest`` (the consumed
ProductManifest closure digest, equal to ``provenance.closure_digest``) and
``suite_digest`` is its semantic digest, the value the conformance IR binds as
``fixture_ir_digest``.

Counting rule: every case the runner collected is classified into exactly one
of ``COUNT_KEYS`` and those counts sum to ``case_total``. A ``skip`` is
collected but never executed, so ``executed_cases == case_total - skip``; every
other class (including ``compile_error`` and ``dependency_install_refusal``)
counts as executed. An all-skip run therefore has zero executed cases and is
refused.
"""

from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any

SCHEMA = "l9.suite-baseline/candidate-1"
RECEIPT_SCHEMA = "l9.rehearsal-venv-receipt/candidate-1"
SUITE_IR_SCHEMA = "l9.fixture-ir/v1"
GATE_SDK_DISTRIBUTION = "constellation-node-sdk"
L9_CONFORMANCE_DISTRIBUTION = "l9-conformance"
GATE_SDK_PIN = "bc1c74c06d70126e82eba73c47df8f2f2af4bc2b"
L9_CONFORMANCE_PIN = "b9d8153797f053712443e96b328cd49babe4f856"
EXPECTED_PINS = {"gate_sdk": GATE_SDK_PIN, "l9_conformance": L9_CONFORMANCE_PIN}
DIGEST_PATTERN = re.compile(r"sha256:[0-9a-f]{64}")
DIGEST_FIELDS = ("suite_digest", "closure_digest")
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


def _is_count(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


def _digest(value: Any) -> str | None:
    if isinstance(value, str) and DIGEST_PATTERN.fullmatch(value):
        return value
    return None


def _pins_problem(record: dict[str, Any]) -> str | None:
    pins = record.get("pins")
    if not isinstance(pins, dict):
        return "record declares no 'pins' object"
    for key, expected in EXPECTED_PINS.items():
        if pins.get(key) != expected:
            return (
                f"declared pins.{key} is not the E02 contract pin: "
                f"{pins.get(key)!r} != {expected!r}"
            )
    return None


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


def _installed_commits(receipt: dict[str, Any]) -> tuple[dict[str, Any], str | None]:
    """Map canonical distribution name to commit; refuse a name listed twice."""
    installed = receipt.get("installed")
    if not isinstance(installed, list):
        return {}, None
    commits: dict[str, Any] = {}
    for entry in installed:
        if not isinstance(entry, dict):
            continue
        name = _canonical(str(entry.get("name")))
        if name in commits:
            return {}, (
                f"receipt lists distribution {name!r} more than once "
                "(conflicting install evidence)"
            )
        commits[name] = entry.get("commit")
    return commits, None


def _observed_problem(path: Path, record: dict[str, Any]) -> str | None:
    executed = record.get("executed_cases")
    if not _is_count(executed) or executed == 0:
        return "baseline_observed record reports zero executed cases"

    counts = record.get("counts")
    case_total = record.get("case_total")
    if not isinstance(counts, dict):
        return "baseline_observed record has no 'counts' object"
    if not _is_count(case_total):
        return "baseline_observed record has no integer 'case_total'"
    unknown = sorted(str(key) for key in counts if key not in COUNT_KEYS)
    if unknown:
        return f"counts carry unclassified class(es) outside COUNT_KEYS: {unknown}"
    for key in COUNT_KEYS:
        if not _is_count(counts.get(key)):
            return f"count {key!r} is missing or not a non-negative integer"
    if sum(counts[key] for key in COUNT_KEYS) != case_total:
        return "counts do not sum to the case total"
    if executed != case_total - counts["skip"]:
        return (
            "executed_cases is inconsistent with the counting rule "
            "(executed_cases == case_total - skip): "
            f"{executed} != {case_total} - {counts['skip']}"
        )

    for field in DIGEST_FIELDS:
        if _digest(record.get(field)) is None:
            return (
                f"record {field} is missing or not a well-formed sha256 digest: "
                f"{record.get(field)!r}"
            )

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

    commits, conflict = _installed_commits(receipt)
    if conflict is not None:
        return conflict
    gate_sdk_commit = commits.get(_canonical(GATE_SDK_DISTRIBUTION))
    # The declared pins already equal EXPECTED_PINS (checked in evaluate()).
    if gate_sdk_commit != GATE_SDK_PIN:
        return (
            "receipt installed Gate_SDK commit differs from the declared pin: "
            f"{gate_sdk_commit!r} != {GATE_SDK_PIN!r}"
        )
    conformance_commit = commits.get(_canonical(L9_CONFORMANCE_DISTRIBUTION))
    if conformance_commit != L9_CONFORMANCE_PIN:
        return (
            "receipt installed l9-conformance commit differs from the declared pin: "
            f"{conformance_commit!r} != {L9_CONFORMANCE_PIN!r}"
        )

    bound, problem = _suite_ir_digests(path, record)
    if problem is not None:
        return problem
    for field in DIGEST_FIELDS:
        if bound[field] != record[field]:
            return (
                f"suite IR {field} does not match the record (stale): "
                f"{bound[field]!r} != {record[field]!r}"
            )
    return None


def semantic_digest(value: Any) -> str:
    """The compiler's semantic digest of a JSON value (``engine.canonical.digest``)."""
    canonical = json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")
    return "sha256:" + hashlib.sha256(canonical).hexdigest()


def _suite_ir_digests(
    path: Path, record: dict[str, Any]
) -> tuple[dict[str, str], str | None]:
    """Bind ``suite_digest`` and ``closure_digest`` from the executed suite's fixture IR."""
    ir_name = record.get("suite_ir")
    if not isinstance(ir_name, str) or not ir_name.strip():
        return (
            {},
            "baseline_observed record names no 'suite_ir' (the executed fixture IR)",
        )
    ir_path = path.parent / ir_name
    try:
        suite_ir = _load(ir_path)
    except (OSError, ValueError) as exc:
        return {}, f"cannot read suite IR {ir_path}: {exc}"
    if suite_ir.get("schema") != SUITE_IR_SCHEMA:
        return {}, f"suite IR {ir_path} schema is not {SUITE_IR_SCHEMA!r}"
    subject = suite_ir.get("subject")
    provenance = suite_ir.get("provenance")
    closure = subject.get("closure_digest") if isinstance(subject, dict) else None
    if _digest(closure) is None:
        return {}, (
            "suite IR subject.closure_digest is missing or not a well-formed "
            f"sha256 digest: {closure!r}"
        )
    recorded = (
        provenance.get("closure_digest") if isinstance(provenance, dict) else None
    )
    if recorded != closure:
        return {}, (
            "suite IR provenance.closure_digest differs from subject.closure_digest: "
            f"{recorded!r} != {closure!r}"
        )
    return {"suite_digest": semantic_digest(suite_ir), "closure_digest": closure}, None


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
    if status in ("blocked", "baseline_observed"):
        problem = _pins_problem(record)
        if problem is not None:
            return _refusal(problem)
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

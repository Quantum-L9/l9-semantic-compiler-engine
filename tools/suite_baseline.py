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
  + 64 lowercase hex), or when those digests do not match the suite IR (stale);
* a ``baseline_observed`` record that passes every rule above but whose receipt
  records no l9-conformance harness prints ``BLOCKED`` with the reason and exits
  0: it is never ``PASS``;
* a ``baseline_observed`` record that passes every rule above and records the
  harness exits 0 and prints two separate verdicts, never a bare ``PASS``:
  ``STRUCTURE: PASS`` (the record is well-formed, pin-bound and digest-bound)
  and ``OUTCOME: PASS`` or ``OUTCOME: FAIL`` with every non-zero count class.
  ``OUTCOME: PASS`` requires at least one executed case and every executed case
  a ``valid_pass``; a setup error, any other non-pass class or zero valid passes
  is ``OUTCOME: FAIL``. The exit code judges the record's structure only.

Harness source: the receipt's ``harness`` field (``tools/build_rehearsal_venv.py
--harness-pin``) is where the l9-conformance commit is read. When it holds an
l9-conformance entry, that entry's ``commit`` is checked against
``pins.l9_conformance`` and must agree with any l9-conformance row in
``installed``. A receipt with no ``harness`` field at all predates that field;
its l9-conformance commit is read from ``installed``, as before. Either way, a
receipt that records no l9-conformance commit records no harness.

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

Transcription (``transcribe``, lane T3 M6): writes a ``baseline_observed`` record
from an l9-conformance receipt (``l9-conformance/conformance-receipt@1``), never
by hand. A case's receipt verdict is one of ``pass`` / ``fail`` / ``error`` /
``unresolved``, and must agree across every obligation that ran the case. Only
``pass`` (``valid_pass``) and ``fail`` (``assertion_failure``) determine a count
class. An ``error`` or ``unresolved`` case takes its class only from a
structured per-case diagnostic (``--diagnostic``, schema ``DIAGNOSTIC_SCHEMA``,
``case_classes: {case_id: class}``), which is recorded with its sha256 and can
never override a determined verdict. Without one, transcription is refused
(``UNDETERMINED_COUNT_CLASS``) naming the cases; no guessed record is written.
``--command``, ``--counting-basis``, ``--note`` and ``--subject`` are prose the
receipt does not carry. They are taken as given and listed in
``caller_supplied``. The supplied suite IR must be the one the receipt executed
(its semantic and closure digests equal the receipt's ``governing_coordinates``),
or the transcription is refused (``SUITE_IR_MISMATCH``). The record is judged by
``evaluate`` unchanged as a candidate beside the destination, which it replaces
only on success; a refusal leaves any existing record untouched.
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
L9_CONFORMANCE_PIN = "af00129cd6163be41c8fe858baf964fd4424a0f2"
EXPECTED_PINS = {"gate_sdk": GATE_SDK_PIN, "l9_conformance": L9_CONFORMANCE_PIN}
CONFORMANCE_RECEIPT_SCHEMA = "l9-conformance/conformance-receipt@1"
DIAGNOSTIC_SCHEMA = "l9.suite-baseline-diagnostic/candidate-1"
RECEIPT_VERDICTS = ("pass", "fail", "error", "unresolved")
# The only receipt verdicts that determine a count class by themselves.
DETERMINED_CLASS = {"pass": "valid_pass", "fail": "assertion_failure"}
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


def _harness_commit(
    receipt: dict[str, Any], installed: dict[str, Any]
) -> tuple[Any, str | None]:
    """The recorded l9-conformance harness commit (None = no harness recorded), or a refusal."""
    name = _canonical(L9_CONFORMANCE_DISTRIBUTION)
    if "harness" not in receipt:
        return installed.get(name), None
    harness = receipt["harness"]
    if not isinstance(harness, list) or not all(isinstance(h, dict) for h in harness):
        return None, "receipt 'harness' is not a list of objects"
    entries = [h for h in harness if _canonical(str(h.get("name"))) == name]
    if len(entries) > 1:
        return None, (
            f"receipt records harness {name!r} more than once "
            "(conflicting install evidence)"
        )
    if not entries:
        # No harness recorded; an installed l9-conformance row is still install evidence, and a
        # commit other than the pin is a refusal exactly as it is without a harness field.
        if name in installed and installed[name] != L9_CONFORMANCE_PIN:
            return None, (
                "receipt installed l9-conformance commit differs from the declared pin: "
                f"{installed[name]!r} != {L9_CONFORMANCE_PIN!r}"
            )
        return None, None
    commit = entries[0].get("commit")
    if name in installed and installed[name] != commit:
        return None, (
            f"receipt harness {name!r} commit {commit!r} disagrees with its "
            f"installed row {installed[name]!r} (conflicting install evidence)"
        )
    return commit, None


def _observed_problem(path: Path, record: dict[str, Any]) -> str | None:
    """A refusal, or None when every rule holds (the harness is judged separately)."""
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
    conformance_commit, conflict = _harness_commit(receipt, commits)
    if conflict is not None:
        return conflict
    # None means no harness recorded: not a refusal, but evaluate() never passes it.
    if conformance_commit is not None and conformance_commit != L9_CONFORMANCE_PIN:
        where = "harness" if "harness" in receipt else "installed"
        return (
            f"receipt {where} l9-conformance commit differs from the declared pin: "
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


def _missing_harness(path: Path, record: dict[str, Any]) -> str | None:
    """Why an otherwise valid observed record stays BLOCKED: its receipt records no harness.

    Called only after ``_observed_problem`` accepted the record, so the receipt is readable and
    free of conflicting install evidence.
    """
    receipt = _load(path.parent / record["venv_receipt"])
    commits, _ = _installed_commits(receipt)
    commit, _ = _harness_commit(receipt, commits)
    if commit is not None:
        return None
    return (
        "the venv receipt records no l9-conformance harness, so the declared "
        f"pins.l9_conformance {L9_CONFORMANCE_PIN!r} is not evidenced "
        "(build the venv with --harness-pin "
        f"{L9_CONFORMANCE_DISTRIBUTION}@{L9_CONFORMANCE_PIN})"
    )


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
        reason = _missing_harness(path, record)
        if reason is not None:
            return _ok(f"BLOCKED\n{reason}")
        return _ok(
            "STRUCTURE: PASS\n"
            + outcome_line(record["counts"], record["executed_cases"])
        )
    return _refusal(f"{path}: unknown status {status!r}")


def outcome_line(counts: dict[str, Any], executed: int) -> str:
    """The record's outcome, stated apart from its structural validity (never a bare PASS).

    ``OUTCOME: PASS`` only when at least one case executed and every executed case is a
    ``valid_pass``. Any compile, install, runner, fixture-setup or assertion outcome, or zero
    valid passes, is ``OUTCOME: FAIL``. Every non-zero class is named; skips are collected but
    not executed (counting rule), so they are reported and never judged.
    """
    tally = ", ".join(f"{key}={counts[key]}" for key in COUNT_KEYS if counts[key])
    passed = executed > 0 and counts["valid_pass"] == executed
    return (
        f"OUTCOME: {'PASS' if passed else 'FAIL'} "
        f"(valid_pass {counts['valid_pass']} of {executed} executed; {tally})"
    )


class TranscriptionRefused(ValueError):
    """A receipt that cannot be transcribed without guessing; ``code`` names why."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(f"{code}: {message}")
        self.code = code


def case_counts(
    receipt: dict[str, Any], classes: dict[str, Any] | None
) -> tuple[dict[str, int], int]:
    """Count classes per distinct case from the receipt, completed only by *classes*."""
    outcome = receipt.get("observation_or_outcome")
    obligations = outcome.get("obligations") if isinstance(outcome, dict) else None
    if not isinstance(obligations, list):
        raise TranscriptionRefused(
            "MALFORMED_RECEIPT", "receipt has no observation_or_outcome.obligations"
        )
    verdicts: dict[str, set[str]] = {}
    for obligation in obligations:
        for case in (
            (obligation.get("cases") or []) if isinstance(obligation, dict) else []
        ):
            case_id, verdict = case.get("case_id"), case.get("verdict")
            if not isinstance(case_id, str) or verdict not in RECEIPT_VERDICTS:
                raise TranscriptionRefused(
                    "MALFORMED_RECEIPT",
                    f"case record {case_id!r} has verdict {verdict!r} outside {RECEIPT_VERDICTS}",
                )
            verdicts.setdefault(case_id, set()).add(verdict)
    conflicting = sorted(c for c, v in verdicts.items() if len(v) > 1)
    if conflicting:
        raise TranscriptionRefused(
            "CONFLICTING_CASE_VERDICTS",
            f"{len(conflicting)} case(s) have conflicting verdicts across obligations: "
            + ", ".join(conflicting),
        )
    counts = {key: 0 for key in COUNT_KEYS}
    undetermined: list[str] = []
    for case_id in sorted(verdicts):
        (verdict,) = verdicts[case_id]
        supplied = (classes or {}).get(case_id)
        if supplied is not None and supplied not in COUNT_KEYS:
            raise TranscriptionRefused(
                "INVALID_DIAGNOSTIC",
                f"diagnostic class {supplied!r} for {case_id} is outside COUNT_KEYS",
            )
        determined = DETERMINED_CLASS.get(verdict)
        if determined is not None:
            if supplied is not None and supplied != determined:
                raise TranscriptionRefused(
                    "INVALID_DIAGNOSTIC",
                    f"diagnostic class {supplied!r} for {case_id} contradicts its receipt "
                    f"verdict {verdict!r} ({determined})",
                )
            counts[determined] += 1
        elif supplied is None:
            undetermined.append(case_id)
        else:
            counts[supplied] += 1
    if undetermined:
        raise TranscriptionRefused(
            "UNDETERMINED_COUNT_CLASS",
            f"{len(undetermined)} case(s) have an error/unresolved receipt verdict and no "
            "per-case diagnostic class (pass --diagnostic): " + ", ".join(undetermined),
        )
    return counts, len(verdicts)


def _diagnostic_classes(path: Path) -> tuple[dict[str, Any], dict[str, str]]:
    raw = path.read_bytes()
    try:
        document = json.loads(raw)
    except ValueError as exc:
        raise TranscriptionRefused("INVALID_DIAGNOSTIC", f"{path}: {exc}") from exc
    classes = document.get("case_classes") if isinstance(document, dict) else None
    if not isinstance(classes, dict):
        raise TranscriptionRefused(
            "INVALID_DIAGNOSTIC",
            f"{path} has no per-case 'case_classes' (a class for each case), so it "
            "cannot determine any count class",
        )
    if document.get("schema") != DIAGNOSTIC_SCHEMA:
        raise TranscriptionRefused(
            "INVALID_DIAGNOSTIC", f"{path} schema is not {DIAGNOSTIC_SCHEMA!r}"
        )
    return classes, {"sha256": "sha256:" + hashlib.sha256(raw).hexdigest()}


def transcribe(
    out: Path,
    *,
    receipt: str,
    venv_receipt: str,
    suite_ir: str,
    subject: str,
    command: str,
    counting_basis: str,
    note: str,
    diagnostic: str | None = None,
) -> dict[str, Any]:
    """Write the baseline record transcribed from a receipt; paths are relative to *out*'s dir."""
    base = out.parent
    document = _load(base / receipt)
    if document.get("schema") != CONFORMANCE_RECEIPT_SCHEMA:
        raise TranscriptionRefused(
            "MALFORMED_RECEIPT",
            f"{receipt} schema is not {CONFORMANCE_RECEIPT_SCHEMA!r}",
        )
    classes, diagnostic_record = None, None
    if diagnostic is not None:
        classes, digest = _diagnostic_classes(base / diagnostic)
        diagnostic_record = {"path": diagnostic, **digest}
    counts, case_total = case_counts(document, classes)
    bound, problem = _suite_ir_digests(out, {"suite_ir": suite_ir})
    if problem is not None:
        raise TranscriptionRefused("SUITE_IR", problem)
    # The suite IR must be the one the receipt executed (Codex P1, #108): its semantic digest and
    # closure digest are the receipt's bound coordinates, or the outcomes would be attributed to a
    # closure that never ran.
    coordinates = document.get("governing_coordinates") or {}
    executed = {
        "suite_digest": (coordinates.get("fixture_ir") or {}).get("semantic_digest"),
        "closure_digest": (coordinates.get("conformance_closure") or {}).get(
            "product_manifest_closure_digest"
        ),
    }
    mismatched = {k: (bound[k], v) for k, v in executed.items() if bound[k] != v}
    if mismatched:
        raise TranscriptionRefused(
            "SUITE_IR_MISMATCH",
            f"{suite_ir} is not the fixture IR the receipt executed: "
            + "; ".join(
                f"{k} {a!r} != receipt {b!r}" for k, (a, b) in mismatched.items()
            ),
        )
    implementation = (document.get("exact_subject_ref") or {}).get(
        "implementation"
    ) or {}
    outcome = document["observation_or_outcome"]
    record: dict[str, Any] = {
        "schema": SCHEMA,
        "status": "baseline_observed",
        "subject": subject,
        "subject_source_revision": implementation.get("source_revision"),
        "pins": dict(EXPECTED_PINS),
        "command": command,
        "counting_basis": counting_basis,
        "case_total": case_total,
        "executed_cases": case_total - counts["skip"],
        "counts": counts,
        "conformance_receipt": {
            "path": receipt,
            "receipt_digest": document.get("receipt_digest"),
            "overall_verdict": outcome.get("overall_verdict"),
            "birth_passable": (outcome.get("birth_gate") or {}).get("birth_passable"),
        },
        "note": note,
        "suite_ir": suite_ir,
        "suite_digest": bound["suite_digest"],
        "closure_digest": bound["closure_digest"],
        "venv_receipt": venv_receipt,
    }
    if diagnostic_record is not None:
        record["diagnostic"] = diagnostic_record
    record["caller_supplied"] = ["command", "counting_basis", "note", "subject"]
    # Judge a candidate beside the destination (relative paths resolve the same way), and replace
    # the destination only once it passes: a refusal never touches existing evidence (Codex P2).
    candidate = out.with_name(f".{out.name}.candidate")
    candidate.write_text(json.dumps(record, indent=1, ensure_ascii=False) + "\n")
    try:
        code, _, err = evaluate(candidate)
        if code != 0:
            raise TranscriptionRefused("CHECKER_REFUSED", err.strip())
        candidate.replace(out)
    finally:
        candidate.unlink(missing_ok=True)
    return record


def _transcribe_main(argv: list[str]) -> int:
    import argparse

    parser = argparse.ArgumentParser(prog="suite_baseline.py transcribe")
    parser.add_argument("out", type=Path)
    for flag in ("--receipt", "--venv-receipt", "--suite-ir", "--subject"):
        parser.add_argument(flag, required=True)
    for flag in ("--command", "--counting-basis", "--note"):
        parser.add_argument(flag, required=True)
    parser.add_argument("--diagnostic")
    args = parser.parse_args(argv)
    try:
        transcribe(
            args.out,
            receipt=args.receipt,
            venv_receipt=args.venv_receipt,
            suite_ir=args.suite_ir,
            subject=args.subject,
            command=args.command,
            counting_basis=args.counting_basis,
            note=args.note,
            diagnostic=args.diagnostic,
        )
    except TranscriptionRefused as exc:
        sys.stderr.write(f"REFUSED: {exc}\n")
        return 1
    sys.stdout.write(f"WROTE {args.out}\n")
    return 0


def main(argv: list[str] | None = None) -> int:
    if argv is None:
        argv = sys.argv
    if argv[1:2] == ["transcribe"]:
        return _transcribe_main(argv[2:])
    if len(argv) != 2:
        sys.stderr.write(
            "usage: python tools/suite_baseline.py RECORD\n"
            "       python tools/suite_baseline.py transcribe OUT --receipt ... "
            "(see module docstring)\n"
        )
        return 2
    code, out, err = evaluate(argv[1])
    if out:
        sys.stdout.write(out)
    if err:
        sys.stderr.write(err)
    return code


if __name__ == "__main__":
    raise SystemExit(main())

from __future__ import annotations

from typing import Any

from .canonical import digest
from .errors import InvalidRequest
from .models import CompilationReceipt


def emit_receipt(
    *,
    subject_ref: str,
    operation: str,
    inputs: list[dict],
    profile: dict,
    output: dict,
    governing: dict,
    result: str,
    verification: dict,
    compiler_version: str,
    diagnostics=(),
) -> CompilationReceipt:
    base: dict[str, Any] = {
        "schema": "l9.compiler-receipt/v1",
        "receipt_identity": "pending",
        "receipt_type": "l9.receipt/compilation@1",
        "exact_subject_ref": subject_ref,
        "claim": "declared semantic compilation executed against exact inputs and profile",
        "operation": operation,
        "inputs": inputs,
        "profile": profile,
        "output": output,
        "governing_coordinates": governing,
        "result": result,
        "verification_basis": verification,
        "producer_identity": {
            "compiler": "l9-semantic-compiler",
            "version": compiler_version,
        },
        "diagnostics": list(diagnostics),
    }
    content_digest = digest(base)
    base["receipt_identity"] = "l9.receipt-instance/" + content_digest.split(":", 1)[1]
    base["receipt_digest"] = digest(
        {k: v for k, v in base.items() if k != "receipt_digest"}
    )
    return CompilationReceipt(
        base["schema"],
        base["receipt_identity"],
        base["receipt_type"],
        base["exact_subject_ref"],
        base["claim"],
        base["operation"],
        tuple(base["inputs"]),
        base["profile"],
        base["output"],
        base["governing_coordinates"],
        base["result"],
        base["verification_basis"],
        base["producer_identity"],
        base["receipt_digest"],
        tuple(base["diagnostics"]),
    )


def validate_receipt_document(
    document: dict, *, expected_subject_ref: str | None = None
) -> None:
    if not isinstance(document, dict):
        raise InvalidRequest("prior compilation receipt must be a mapping")
    if document.get("schema") != "l9.compiler-receipt/v1":
        raise InvalidRequest(
            "prior compilation receipt schema mismatch",
            diagnostics={"schema": document.get("schema")},
        )
    if document.get("receipt_type") != "l9.receipt/compilation@1":
        raise InvalidRequest(
            "prior compilation receipt type mismatch",
            diagnostics={"receipt_type": document.get("receipt_type")},
        )
    if (
        expected_subject_ref is not None
        and document.get("exact_subject_ref") != expected_subject_ref
    ):
        raise InvalidRequest(
            "prior compilation receipt subject mismatch",
            diagnostics={
                "expected_subject_ref": expected_subject_ref,
                "observed_subject_ref": document.get("exact_subject_ref"),
            },
        )
    observed = document.get("receipt_digest")
    expected = digest({k: v for k, v in document.items() if k != "receipt_digest"})
    if observed != expected:
        raise InvalidRequest(
            "prior compilation receipt digest mismatch",
            diagnostics={"expected_digest": expected, "observed_digest": observed},
        )
    producer = document.get("producer_identity") or {}
    if producer.get("compiler") != "l9-semantic-compiler":
        raise InvalidRequest(
            "prior compilation receipt producer mismatch",
            diagnostics={"producer_identity": producer},
        )

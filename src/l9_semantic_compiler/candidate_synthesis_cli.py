"""CLI adapter for the separate, non-admitted schema-candidate operation.

This adapter never changes a worktree, registers a schema, or evaluates project,
compose, consumer acceptance, or admission. The proposed protocol and any
candidate grammar must be independently reviewed before production use.
"""

from __future__ import annotations

import json
import math
import sys
from collections.abc import Hashable
from pathlib import Path
from typing import Any

import yaml
from yaml.events import AliasEvent

from .engine.errors import (
    InternalFailure,
    InvalidRequest,
    SemanticCompilerError,
    UnknownSemanticOperator,
    UnresolvedReference,
)
from .passes import schema_candidate_synthesis as _synthesis

_CANDIDATE_FILE_SIZE_LIMIT = 2_000_000


class _CandidateRequestLoader(yaml.SafeLoader):
    """Strict candidate input parser; this does not change the legacy loader."""

    def compose_node(self, parent: Any, index: Any) -> Any:
        if self.check_event(AliasEvent):
            raise InvalidRequest("candidate input must not contain YAML aliases")
        return super().compose_node(parent, index)

    def construct_mapping(self, node: Any, deep: bool = False) -> dict[Hashable, Any]:
        if not isinstance(node, yaml.MappingNode):
            raise InvalidRequest("candidate input mapping is malformed")
        result: dict[Hashable, Any] = {}
        for key_node, value_node in node.value:
            if key_node.tag == "tag:yaml.org,2002:merge":
                raise InvalidRequest("candidate input must not contain YAML merges")
            key = self.construct_object(key_node, deep=deep)
            if not isinstance(key, str):
                raise InvalidRequest("candidate input mapping keys must be strings")
            if key in result:
                raise InvalidRequest("candidate input contains a duplicate mapping key")
            result[key] = self.construct_object(value_node, deep=deep)
        return result


def _construct_finite_yaml_float(loader: _CandidateRequestLoader, node: Any) -> float:
    value = yaml.SafeLoader.construct_yaml_float(loader, node)
    if not math.isfinite(value):
        raise InvalidRequest("candidate input contains a non-finite number")
    return value


_CandidateRequestLoader.add_constructor(
    "tag:yaml.org,2002:float", _construct_finite_yaml_float
)


def _json_pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise InvalidRequest("candidate input contains a duplicate mapping key")
        result[key] = value
    return result


def _reject_json_constant(_value: str) -> None:
    raise InvalidRequest("candidate input contains a non-finite number")


def _finite_json_float(value: str) -> float:
    parsed = float(value)
    if not math.isfinite(parsed):
        raise InvalidRequest("candidate input contains a non-finite number")
    return parsed


def _load_request(path: str) -> dict[str, Any]:
    try:
        with Path(path).open("rb") as handle:
            raw = handle.read(_CANDIDATE_FILE_SIZE_LIMIT + 1)
    except OSError as exc:
        raise InvalidRequest("candidate input cannot be read") from exc
    if len(raw) > _CANDIDATE_FILE_SIZE_LIMIT:
        raise InvalidRequest("candidate input exceeds the size limit")
    try:
        text = raw.decode("utf-8")
        try:
            # Generated output is JSON even when saved with a YAML extension or
            # no extension. PyYAML interprets valid JSON exponents differently.
            value = json.loads(
                text,
                object_pairs_hook=_json_pairs,
                parse_constant=_reject_json_constant,
                parse_float=_finite_json_float,
            )
        except json.JSONDecodeError:
            if Path(path).suffix.lower() == ".json":
                raise
            value = yaml.load(text, Loader=_CandidateRequestLoader)
    except SemanticCompilerError:
        raise
    except (
        UnicodeError,
        yaml.YAMLError,
        RecursionError,
        ValueError,
        OverflowError,
        # PyYAML's scalar constructors raise these for explicitly tagged
        # scalars such as ``!!bool maybe`` or ``!!int ""``.
        KeyError,
        AttributeError,
        IndexError,
    ) as exc:
        raise InvalidRequest("candidate input is malformed") from exc
    if not isinstance(value, dict):
        raise InvalidRequest("candidate input must be a mapping")
    return value


def _emit_result(value: dict[str, Any]) -> None:
    encoded = (
        json.dumps(
            value,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
            allow_nan=False,
        ).encode("utf-8")
        + b"\n"
    )
    sys.stdout.buffer.write(encoded)


def _report_diagnostics(diagnostics: Any) -> Any:
    """Return diagnostics that encode as strict JSON, or a typed placeholder."""
    try:
        json.dumps(diagnostics, allow_nan=False)
    except (TypeError, ValueError, OverflowError, RecursionError):
        keys = sorted(map(str, diagnostics)) if isinstance(diagnostics, dict) else []
        return {"diagnostics_unserializable": True, "keys": keys}
    return diagnostics


def _emit_error(exc: SemanticCompilerError) -> int:
    unknown = isinstance(exc, (UnknownSemanticOperator, UnresolvedReference))
    _emit_result(
        {
            "status": "unknown" if unknown else "failed",
            "canonical": False,
            "admission": "not_granted",
            "schemas_emitted": [],
            "error": {
                "code": exc.code,
                "message": str(exc),
                "diagnostics": _report_diagnostics(exc.diagnostics),
            },
        }
    )
    return 3 if unknown else 2


def _internal_failure(exc: Exception) -> InternalFailure:
    """Type an unexpected failure without echoing its (possibly input) message."""
    return InternalFailure(
        "candidate operation failed unexpectedly",
        diagnostics={
            "context": "candidate_cli",
            "reason": "unexpected_internal_exception",
            "exception_type": type(exc).__name__,
        },
    )


def schema_synthesize_command(request_path: str) -> int:
    """Generate candidate output only on complete, independently pinned inputs.

    The single public operation ``synthesize_candidate(request)`` resolves and
    verifies every input pin itself; this adapter never resolves inputs or
    passes pre-resolved data. Exit 0 means the candidate operation completed,
    not that schemas are authoritative or approved. Exit 3 represents
    missing/unsupported inputs; exit 2 is a typed mismatch, invalid request or
    internal failure. Failed calls emit no schemas and no traceback.
    """
    # nosemgrep: l9.baseline.python.broad-except -- CLI boundary: any fault becomes a typed internal-failure error, never a traceback
    try:
        request = _load_request(request_path)
        result = _synthesis.synthesize_candidate(request)
        output = _synthesis.candidate_bytes(result)
        if len(output) > _CANDIDATE_FILE_SIZE_LIMIT:
            raise UnknownSemanticOperator(
                "candidate output exceeds the size limit for candidate input",
                diagnostics={
                    "context": "candidate_output",
                    "reason": "candidate_file_size_limit_exceeded",
                    "limit_bytes": _CANDIDATE_FILE_SIZE_LIMIT,
                },
            )
    except SemanticCompilerError as exc:
        return _emit_error(exc)
    except Exception as exc:  # noqa: BLE001 - CLI boundary: never a traceback
        return _emit_error(_internal_failure(exc))
    sys.stdout.buffer.write(output)
    return 0


def schema_candidate_check_command(candidate_path: str) -> int:
    """Check candidate pair structure and self-consistency, not authenticity."""
    # nosemgrep: l9.baseline.python.broad-except -- CLI boundary: any fault becomes a typed internal-failure error, never a traceback
    try:
        candidate = _load_request(candidate_path)
        _synthesis.verify_candidate_pair(candidate)
    except SemanticCompilerError as exc:
        return _emit_error(exc)
    except Exception as exc:  # noqa: BLE001 - CLI boundary: never a traceback
        return _emit_error(_internal_failure(exc))
    _emit_result(
        {
            "status": "candidate_digests_consistent",
            "canonical": False,
            "admission": "not_granted",
            "authenticity": "not_established",
            "producer_consumer_qualification": "not_evaluated",
        }
    )
    return 0

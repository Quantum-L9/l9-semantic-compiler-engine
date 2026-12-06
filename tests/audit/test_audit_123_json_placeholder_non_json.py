"""Audit of Quantum-L9/l9-semantic-compiler-engine#123 (SCE-GDR-01 GDR-E3) at head 508470c.

Finding F123-1: ``<<l9:json:NAME>>`` emits non-JSON text for a non-finite number.

The lane spec (``docs/campaigns/sce-gdr-01/GDR-E3-templated-text-target.spec.md``, "Template
contract") says ``<<l9:json:NAME>>`` "inserts any JSON value as canonical JSON". The module
docstring says "the value of ``NAME`` as canonical JSON ... for any JSON value".
``_canonical_json`` calls ``json.dumps`` with the default ``allow_nan=True``. A YAML ``.nan``,
``.inf`` or ``-.inf`` in the semantic spec therefore reaches the template as the bare tokens
``NaN``, ``Infinity`` or ``-Infinity``. None of these is JSON, and the compile still succeeds. In an
end-to-end probe, the W7 runbook fixture with ``response_minutes: .nan`` compiled with exit 0 and
wrote ``"response_minutes":NaN`` into ``runbook.txt``.

This is not hypothetical for this campaign. Website-Bot's DomainSpec validator lists "A finite
business-fact number (YAML ``.inf``, ``.nan``)" as "not representable in JSON"
(Website-Bot ``docs/sce-gdr-01/GDR-E2.spec.md``).

Criterion (L9-UNKNOWN-001, fail closed): a JSON placeholder whose value is not representable as
JSON is a typed refusal, never non-JSON output. A finite value still renders.
"""

from __future__ import annotations

import math

import pytest

from l9_semantic_compiler.engine.errors import SemanticCompilerError
from l9_semantic_compiler.passes.templated_text import fill


@pytest.mark.parametrize(
    "value",
    [
        math.nan,
        math.inf,
        -math.inf,
        [1, math.nan],
        {"minutes": math.inf},
    ],
)
def test_audit_123_json_placeholder_refuses_a_non_json_number(value: object) -> None:
    with pytest.raises(SemanticCompilerError):
        fill("x=<<l9:json:v>>", {"v": value})


def test_audit_123_json_placeholder_still_renders_finite_numbers() -> None:
    assert fill("x=<<l9:json:v>>", {"v": [1, 2.5, {"b": 0}]}) == 'x=[1,2.5,{"b":0}]'

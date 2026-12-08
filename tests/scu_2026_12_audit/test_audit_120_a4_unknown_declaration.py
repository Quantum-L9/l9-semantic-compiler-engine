"""Audit of Quantum-L9/l9-semantic-compiler-engine#120 (SCU A4) at head 23e7cd1.

Finding F120-2: a key whose value is the explicit Unknown marker still declares its token.

The F120-1 remediation (``_key_affirms``) treats any non-empty string that is not in
``_NEGATING_VALUES`` as affirming its key. L9 records an unresolved value with the literal marker
``Unknown``; the State witness topology itself carries ``identity_ref: Unknown`` (lines 19, 26 and
34). ``UNRESOLVED`` is the status this module emits. With either marker as the value:

* an applicable binding declaring ``independent_deployment: Unknown`` makes the guarantee
  SATISFIED;
* a topology declaring ``implicit_gate_registration: Unknown`` makes the forbidden surface
  UNSATISFIED.

L9-UNKNOWN-001: an unknown value must not be coerced into establishing a value or success. The
lane spec (F120-1 decision) says a value "whose meaning is unknown here ... never declares the
key's token". Criterion: a key whose value is an explicit unknown marker (``Unknown``,
``unknown``, ``UNRESOLVED``) neither satisfies an obligation nor establishes a forbidden surface's
presence. Both stay UNRESOLVED. The catalog and topology are synthetic; they exercise the generic
rule.
"""

from __future__ import annotations

import pytest

from l9_semantic_compiler.passes.obligation_binding_satisfaction import (
    resolve_binding_satisfaction,
)
from l9_semantic_compiler.passes.pattern_port_obligations import (
    PENDING_ADMISSION_GATE,
)

CAPABILITY = "p#capability_requirement/guarantee:independent_deployment"
FORBIDDEN = "p#forbidden_surface/forbidden:implicit_gate_registration"


def _statuses(marker: str) -> dict[str, str]:
    result = resolve_binding_satisfaction(
        port_obligation_ir={
            "kind": "port_obligation_ir",
            "obligation_digest": "sha256:audit",
            "subject": None,
            "obligations": [
                {
                    "id": CAPABILITY,
                    "operator": "capability_requirement",
                    "value": "independent_deployment",
                    "trace": {},
                },
                {
                    "id": FORBIDDEN,
                    "operator": "forbidden_surface",
                    "value": "implicit_gate_registration",
                    "trace": {},
                },
            ],
        },
        binding_catalog={
            "artifact_id": "l9.binding-catalog/global@1",
            "bindings": [
                {
                    "id": "l9.binding/audit-unknown@1",
                    "class": "target",
                    "applies_to": {"product_kind": "node"},
                    "target": {"independent_deployment": marker},
                }
            ],
        },
        topology={
            "product": {"kind": "node"},
            "deployment": {"implicit_gate_registration": marker},
        },
        pending_admission_gate=PENDING_ADMISSION_GATE,
    )
    return {r["obligation_id"]: r["status"] for r in result["records"]}


@pytest.mark.parametrize("marker", ["Unknown", "unknown", "UNRESOLVED"])
def test_audit_120_an_unknown_value_does_not_satisfy_an_obligation(marker: str) -> None:
    assert _statuses(marker)[CAPABILITY] == "UNRESOLVED"


@pytest.mark.parametrize("marker", ["Unknown", "unknown", "UNRESOLVED"])
def test_audit_120_an_unknown_value_does_not_establish_a_forbidden_surface(
    marker: str,
) -> None:
    assert _statuses(marker)[FORBIDDEN] == "UNRESOLVED"

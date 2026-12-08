"""Audit of Quantum-L9/l9-semantic-compiler-engine#120 (SCU A4) at head de270be.

Finding F120-3: the string-affirmation grammar is a denylist, so contrary and unknown-meaning
identifiers still affirm a key.

After F120-2, ``_key_affirms`` accepts a string as affirming its key when the string matches the
identifier-like ``_AFFIRMING_STRING`` and is not in ``_NON_EVIDENCE_VALUES``. Every identifier the
list does not name therefore affirms, including values that contradict the key or leave it
unknown. With these values on an applicable binding's ``independent_deployment``, the guarantee
is SATISFIED. On the topology's ``implicit_gate_registration``, the forbidden surface is
UNSATISFIED ("declared present"):

* contrary: ``forbidden``, ``prohibited``, ``not_supported``, ``not_required``,
  ``not_applicable``. ``forbidden`` and ``prohibited`` are the module's own absence markers
  (``_ABSENCE_KEY_MARKERS``): as a key they prove absence, and as a value they prove presence.
* unknown-meaning: ``unavailable`` (L9-UNKNOWN-001's own word), ``deferred``, and
  ``Unknown:pending``, which carries L9's Unknown marker.

L9-UNKNOWN-001 and L9-COMPAT-001 require that a contrary or unknown value never establishes
satisfaction or presence. A key name's equality with an obligation token is not a declared
compatibility, and a denylist cannot bound "meaning unknown here", as the spec's F120-2
decision claims to. Criterion: for each of these values, both obligations stay UNRESOLVED. The
catalog and topology are synthetic; they exercise the generic rule, not a product.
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
VALUES = [
    "forbidden",
    "prohibited",
    "not_supported",
    "not_required",
    "not_applicable",
    "unavailable",
    "deferred",
    "Unknown:pending",
]


def _statuses(value: str) -> dict[str, str]:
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
                    "id": "l9.binding/audit-contrary@1",
                    "class": "target",
                    "applies_to": {"product_kind": "node"},
                    "target": {"independent_deployment": value},
                }
            ],
        },
        topology={
            "product": {"kind": "node"},
            "deployment": {"implicit_gate_registration": value},
        },
        pending_admission_gate=PENDING_ADMISSION_GATE,
    )
    return {r["obligation_id"]: r["status"] for r in result["records"]}


@pytest.mark.parametrize("value", VALUES)
def test_audit_120_a_contrary_or_unknown_value_does_not_satisfy(value: str) -> None:
    assert _statuses(value)[CAPABILITY] == "UNRESOLVED"


@pytest.mark.parametrize("value", VALUES)
def test_audit_120_a_contrary_or_unknown_value_does_not_establish_presence(
    value: str,
) -> None:
    assert _statuses(value)[FORBIDDEN] == "UNRESOLVED"

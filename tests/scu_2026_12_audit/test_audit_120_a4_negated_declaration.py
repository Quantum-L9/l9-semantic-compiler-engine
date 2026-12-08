"""Audit of Quantum-L9/l9-semantic-compiler-engine#120 (SCU A4) at head b84b958.

Finding F120-1: a field that declares the obligation's token with the value ``false`` is
counted as declaring it.

``_declared_tokens`` and ``_topology_token_index`` index every mapping *key* as a declared token,
whatever value the key holds. That gives two wrong verdicts:

* ``structural_requirement`` and ``capability_requirement``: an applicable binding that declares
  ``independent_deployment: false`` makes the guarantee ``independent_deployment`` SATISFIED.
  Evidence that contradicts the obligation is reported as satisfying it. That is a pass claim
  without its evidence (``l9.contract/assurance-and-verification@1``) and an unknown or
  conflicting value treated as success (L9-UNKNOWN-001). Token equality between a key name and an
  obligation is not a declared compatibility (L9-COMPAT-001).
* ``forbidden_surface``: a topology that declares ``implicit_gate_registration: false`` makes the
  obligation ``forbidden:implicit_gate_registration`` UNSATISFIED ("surface declared present").
  The declaration says the surface is *not* used, so presence is not established.

Lane spec criterion 2 (and the CTO's focus): SATISFIED only by proven evidence, and missing or
contradicting evidence is UNRESOLVED. Criterion: a declaration whose value is ``false`` neither
satisfies a structural or capability obligation nor establishes a forbidden surface's presence.
Both stay UNRESOLVED. The binding catalog and topology below are synthetic; they exercise the
module's generic matching rule, not a product.
"""

from __future__ import annotations

from l9_semantic_compiler.passes.obligation_binding_satisfaction import (
    resolve_binding_satisfaction,
)
from l9_semantic_compiler.passes.pattern_port_obligations import (
    PENDING_ADMISSION_GATE,
)

CAPABILITY = "p#capability_requirement/guarantee:independent_deployment"
FORBIDDEN = "p#forbidden_surface/forbidden:implicit_gate_registration"
IR = {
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
}
CATALOG = {
    "artifact_id": "l9.binding-catalog/global@1",
    "bindings": [
        {
            "id": "l9.binding/audit-negated@1",
            "class": "target",
            "applies_to": {"product_kind": "node"},
            "target": {"independent_deployment": False},
        }
    ],
}
TOPOLOGY = {
    "product": {"kind": "node"},
    "deployment": {"implicit_gate_registration": False},
}


def _statuses() -> dict[str, str]:
    result = resolve_binding_satisfaction(
        port_obligation_ir=IR,
        binding_catalog=CATALOG,
        topology=TOPOLOGY,
        pending_admission_gate=PENDING_ADMISSION_GATE,
    )
    return {r["obligation_id"]: r["status"] for r in result["records"]}


def test_audit_120_a_false_declaration_does_not_satisfy_an_obligation() -> None:
    assert _statuses()[CAPABILITY] == "UNRESOLVED"


def test_audit_120_a_false_declaration_does_not_establish_a_forbidden_surface() -> None:
    assert _statuses()[FORBIDDEN] == "UNRESOLVED"

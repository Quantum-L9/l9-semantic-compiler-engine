from __future__ import annotations

from ..engine.models import SemanticIR


def reference_interpret(ir: SemanticIR):
    return ir.payload

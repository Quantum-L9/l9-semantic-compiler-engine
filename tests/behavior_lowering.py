"""One document in, one generated module out: the lowering as a black box (docs/adr/0019).

``behavior_lowering:lower`` is the stable entry for a verifier that knows nothing of the generator. It
applies the whole decision a build makes: the check of ``l9.schema/behavior-contract@1``, the support for
generable, the text of the behavior binding, then the lowering. The schema and the binding are the
carried bytes of the Foundation candidate, which ``src/`` never holds. Import it with ``src`` and
``tests`` on the path.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import yaml
from synthetic_behavior_node import CANDIDATE

from l9_semantic_compiler.engine.canonical import digest
from l9_semantic_compiler.engine.errors import LoweringUnavailable
from l9_semantic_compiler.passes import behavior_contract as bc
from l9_semantic_compiler.passes import python_behavior as pb

FUNCTION = "behavior"
SCHEMA = yaml.safe_load((CANDIDATE / "behavior_contract.schema.yaml").read_text())
(BINDING,) = [
    entry
    for entry in yaml.safe_load((CANDIDATE / "binding_catalog.yaml").read_text())[
        "bindings"
    ]
    if entry["id"] == pb.PYTHON_BEHAVIOR_BINDING
]


def lower(document: Mapping[str, Any]) -> tuple[str, str]:
    """(module source, name of its callable); a ``SemanticCompilerError`` for a refused document."""
    bc.require_behavior_contract(document, SCHEMA, source="document")
    if not bc.content_supports_generable(document):
        raise LoweringUnavailable(
            "the document does not support generable",
            diagnostics={"rule": bc.R_SUPPORTS},
        )
    pb.require_behavior_binding(BINDING)
    payload = pb.lower_python_behavior(
        document,
        function=FUNCTION,
        product_ref="example.product",
        contract_ref=str(document["contract"]["ref"]),
        contract_digest=digest(document),
    )
    return pb.render_python_behavior(payload).decode("utf-8"), FUNCTION

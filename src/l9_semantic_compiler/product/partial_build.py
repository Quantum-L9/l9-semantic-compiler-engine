"""What stays sound when a build is refused: the product model and the accepted operations (docs/adr/0040).

One refused behavior contract, or one open adapter, refuses the whole package, and rightly. It used to hide
everything else as well. This writes, beside the refusal and never in place of it:

* the product model, with the refused contracts and every open item in its ``unresolved``;
* the status and the reasons of Stages 8 and 12, which the manifest in that model does not hold;
* every operation whose behavior contract is accepted, with what its realization still waits for;
* the generated module of each, under a name Python does not import.

No later stage takes it: ``engine/partial_output.py`` has the form and the refusal.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from ..engine.canonical import normalize
from ..engine.errors import SemanticCompilerError
from ..engine.partial_output import PARTIAL_SUFFIX, write_partial_output
from ..passes.behavior_contract import (
    declared_behavior_documents,
    resolve_behavior_contracts,
)
from ..passes.python_behavior import lower_python_behavior, render_python_behavior
from .compiler import (
    ImplementationBuild,
    ProductBuild,
    behavior_contract_schema,
    compile_product,
    conformance_stages_record,
)

_NOTICE = (
    "# PARTIAL OUTPUT of a refused build. It is no part of a product: it is not importable under this\n"
    "# name, not admitted and not deployable. Read partial-build.yaml beside it for the refusal.\n"
)
_OPERATIONS = (
    ("interface_action", "actions"),
    ("public_programmatic_surface", "public_programmatic_surfaces"),
)


def _operations(topology: Mapping[str, Any]) -> list[tuple[str, str, str]]:
    """(kind, operation id, behavior contract) of every interface entry that names a contract."""
    interfaces = topology.get("interfaces") or {}
    return [
        (kind, str(entry["id"]), entry["behavior_contract_ref"])
        for kind, key in _OPERATIONS
        for entry in interfaces.get(key) or []
        if isinstance(entry.get("behavior_contract_ref"), str)
    ]


def _module(
    operation: str, ref: str, digest: str, document: Mapping[str, Any], product_ref: str
) -> tuple[str, bytes]:
    slug = re.sub(r"[^0-9a-z]+", "_", operation.lower()).strip("_")
    payload = lower_python_behavior(
        document,
        function=f"behavior_{slug}",
        product_ref=product_ref,
        contract_ref=ref,
        contract_digest=digest,
    )
    return payload["function"], _NOTICE.encode() + render_python_behavior(payload)


def write_partial_build(
    output_dir: Path,
    *,
    command: str,
    refusal: Mapping[str, Any],
    inputs: Mapping[str, Any],
    product: ProductBuild | None = None,
    implementation: ImplementationBuild | None = None,
) -> dict[str, Any] | None:
    """Write what is sound of a refused build; its report, or None when there is nothing to say.

    *inputs* are the arguments of ``compile_product``. *product* is None when that call was the one that
    refused: it is then repeated over the refused contracts. Only a product with an accepted behavior
    contract has a partial output, and only when a contract is refused or an obligation is open.
    """
    if product is None:
        product = compile_product(**inputs, over_refused_behavior=True)
    topology = product.product_topology_ir["payload"]
    digests = declared_behavior_documents(topology)
    if not digests:
        return None
    schema = behavior_contract_schema(inputs["authority_lock_path"])
    if schema is None:
        return None
    found = resolve_behavior_contracts(
        topology=topology,
        repository=product.repository_ir["payload"],
        repo_root=Path(inputs["repository_path"]).resolve().parent,
        schema=schema,
    )
    waiting = {
        entry["obligation_ref"]: entry["reason"]
        for entry in (
            implementation.implementation_ir["unresolved"] if implementation else ()
        )
    }
    if not found.contracts or not (
        found.refused or (implementation is not None and implementation.blockers)
    ):
        return None
    product_ref = str(product.product_manifest["product"]["id"])
    accepted: list[dict[str, Any]] = []
    refused: list[dict[str, Any]] = []
    modules: dict[str, bytes] = {}
    for kind, operation, ref in _operations(topology):
        record: dict[str, Any] = {
            "operation": operation,
            "kind": kind,
            "behavior_contract_ref": ref,
        }
        if ref in found.refused:
            refused.append({**record, **found.refused[ref].record()})
            continue
        record["behavior_contract_digest"] = digests[ref]
        if operation in waiting:
            record["waits_for"] = waiting[operation]
        try:
            name, body = _module(
                operation, ref, digests[ref], found.contracts[ref], product_ref
            )
        except SemanticCompilerError as exc:
            record["not_generated"] = str(exc)
        else:
            path = f"behavior/{name}.py{PARTIAL_SUFFIX}"
            if path in modules:
                # Two ids with one Python name: the finished build numbers them, a preview need not.
                record["not_generated"] = f"{path} is the module of another operation"
            else:
                modules[path] = body
                record["module"] = path
        accepted.append(record)
    written = write_partial_output(
        output_dir,
        document=normalize(
            {
                "command": command,
                "product_ref": product_ref,
                "refusal": dict(refusal),
                "accepted_operations": accepted,
                "refused_operations": refused,
            }
        ),
        model={
            "product_topology_ir": product.product_topology_ir,
            "repository_ir": product.repository_ir,
            "workflow_ir": product.workflow_ir,
            "product_manifest": product.product_manifest,
        },
        conformance_stages=conformance_stages_record(product),
        modules=modules,
    )
    return {
        "status": "partial",
        "consumable": False,
        "accepted_operations": [e["operation"] for e in accepted],
        "refused_operations": [e["operation"] for e in refused],
        "files": [str(path) for path in written],
        "conformance_stages": dict(product.conformance_stages),
    }


__all__ = ["write_partial_build"]

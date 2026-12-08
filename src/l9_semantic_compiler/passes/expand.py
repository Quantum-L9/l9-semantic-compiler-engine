from __future__ import annotations

from copy import deepcopy
from typing import Any

from ..engine.errors import UnknownSemanticOperator, UnresolvedReference


def _admitted_operator_ids(semantic_algebra: dict[str, Any] | None) -> set[str]:
    if not isinstance(semantic_algebra, dict):
        return set()
    values = semantic_algebra.get("primitive_operators", []) or []
    return {
        str(item.get("id"))
        for item in values
        if isinstance(item, dict) and item.get("id")
    }


def _calculus_operator_ids(domain_calculi: list[dict[str, Any]] | None) -> set[str]:
    out: set[str] = set()
    for calculus in domain_calculi or []:
        if not isinstance(calculus, dict):
            continue
        out.update(
            str(value)
            for value in calculus.get("admitted_operators", []) or []
            if value
        )
    return out


def expand_calculi(
    spec: dict,
    *,
    semantic_algebra: dict[str, Any] | None = None,
    domain_calculi: list[dict[str, Any]] | None = None,
) -> dict:
    requested = list(spec.get("calculi", []) or [])
    if not requested:
        return deepcopy(spec)

    algebra_ops = _admitted_operator_ids(semantic_algebra)
    calculus_ops = _calculus_operator_ids(domain_calculi)
    if not algebra_ops:
        raise UnresolvedReference(
            "calculus expansion requires a P2-resolved Semantic Algebra view"
        )
    if not calculus_ops:
        raise UnresolvedReference(
            "calculus expansion requires at least one P2-resolved Domain Calculus view"
        )

    result = deepcopy(spec)
    for calc in requested:
        if not isinstance(calc, dict):
            raise UnknownSemanticOperator("calculus request must be a mapping")
        op = calc.get("operator")
        if op not in algebra_ops or op not in calculus_ops:
            raise UnknownSemanticOperator(
                str(op),
                diagnostics={
                    "operator": op,
                    "admitted_by_semantic_algebra": op in algebra_ops,
                    "admitted_by_domain_calculus": op in calculus_ops,
                },
            )
        if op == "copy_path":
            source = calc.get("source")
            target = calc.get("target")
            if not source or not target:
                raise UnknownSemanticOperator("copy_path requires source/target")
            cur: Any = result
            for token in source.split("."):
                cur = cur[token]
            dest = result
            toks = target.split(".")
            for token in toks[:-1]:
                dest = dest.setdefault(token, {})
            dest[toks[-1]] = deepcopy(cur)
            continue
        raise UnknownSemanticOperator(str(op))
    return result

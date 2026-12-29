"""Gate is chosen by the target binding a product selects, never by the compiler.

No admitted binding hosts a product without Gate transport, and none is proposed here: the kind and the
binding below are synthetic, so that a later admission finds the seam already proven. What is proven is that
such a binding is selected by the ordinary rule, that neither existing lowering takes it for its own, and
that no kind without a binding falls back to the Gate Node binding.
"""

from __future__ import annotations

import copy
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from l9_semantic_compiler.engine.errors import LoweringUnavailable, UnresolvedReference
from l9_semantic_compiler.passes import python_dependency, python_node
from l9_semantic_compiler.passes.binding_selection import select_target_binding
from l9_semantic_compiler.passes.node_birth import ci_consumer, cited_binding
from l9_semantic_compiler.passes.node_docs import UNRESOLVED_BINDING
from l9_semantic_compiler.product.compiler import (
    ImplementationAuthority,
    implementation_authority,
)

ROOT = Path(__file__).resolve().parents[1]
KIND = "example_hosted_product"
HOSTED = "l9.binding/example-hosted-product@1"
DEPENDENCY = "l9.binding/python-dependency-package@1"
NODE = "l9.binding/python-gate-node@1"


@pytest.fixture(scope="module")
def admitted() -> ImplementationAuthority:
    return implementation_authority(ROOT / "semantics.lock.yaml")


@pytest.fixture(scope="module")
def hosted(admitted) -> dict[str, Any]:
    """The admitted Node binding for another kind, with everything but its Gate transport."""
    entry = copy.deepcopy(dict(admitted.binding(NODE) or {}))
    entry["id"] = HOSTED
    entry["applies_to"] = {**entry["applies_to"], "product_kind": KIND}
    del entry["target"]["transport_technology"]
    return entry


@pytest.fixture(scope="module")
def extended(admitted, hosted) -> ImplementationAuthority:
    catalog = copy.deepcopy(dict(admitted.binding_catalog))
    catalog["bindings"].append(hosted)
    return replace(admitted, binding_catalog=catalog)


def test_each_kind_selects_its_own_binding_and_no_other_kinds_choice_moves(extended):
    chosen = {
        kind: select_target_binding(extended, kind)["binding"]
        for kind in (KIND, "node", "dependency")
    }
    assert chosen == {KIND: HOSTED, "node": NODE, "dependency": DEPENDENCY}


def test_a_kind_without_a_binding_is_refused_and_no_gate_binding_is_offered(admitted):
    with pytest.raises(UnresolvedReference) as refused:
        select_target_binding(admitted, KIND)
    assert "gate" not in str((str(refused.value), refused.value.diagnostics)).lower()
    assert cited_binding(KIND) == UNRESOLVED_BINDING
    with pytest.raises(Exception, match="not a CI consumer product_kind"):
        ci_consumer(KIND)


def test_the_ci_record_names_each_kind_core_accepts_and_no_other():
    """Core's metadata resolver accepts a website too; no website is born from a package build."""
    for kind in ("node", "dependency", "service"):
        assert ci_consumer(kind) == {
            "schema": "l9.ci-consumer/v1",
            "repo_class": "python",
            "product_kind": kind,
            "waiver_refs": [],
        }
    for kind in ("website", "Service", None):
        with pytest.raises(Exception, match="not a CI consumer product_kind"):
            ci_consumer(kind)


@pytest.mark.parametrize("transport", [None, "example-http-transport"])
def test_the_gate_node_lowering_refuses_a_binding_without_gate_transport(
    hosted, transport
):
    """Before it reads the ImplementationIR: nothing of a Gate Node can have been derived."""
    binding = copy.deepcopy(hosted)
    if transport is not None:
        binding["target"]["transport_technology"] = transport
    with pytest.raises(LoweringUnavailable) as refused:
        python_node.lower_python_node(
            {},
            binding=binding,
            repo_root=ROOT,
            implementation_roots=[],
            ir_digest="sha256:" + "0" * 64,
            compiler_version="0",
        )
    assert refused.value.diagnostics == {"target": binding["target"]}


def test_the_dependency_lowering_refuses_a_binding_that_owns_the_process(
    admitted, hosted
):
    assert python_dependency.applies(admitted.binding(DEPENDENCY))
    assert not python_dependency.applies(hosted)

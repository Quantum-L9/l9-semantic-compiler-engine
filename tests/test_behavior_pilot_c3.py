"""D02 behavioral lowering pilot: C3 (``request_digest`` / ``state_digest``).

Step 1 reads the pinned bytes, not a revision assumed by hand: the compiler pins
Quantum-L9/.github at ``acbd296b`` (``src/l9_semantic_compiler/product/compiler.py:131``) and the
admitted Stage 14 catalogs at that revision are ``binding_catalog.yaml`` (blob ``55ba048e…``) and
``implementation_ir.schema.yaml`` (blob ``79f41ae3…``). Neither admits a behavior-contract kind
that determines C3:

* ``binding_catalog.yaml`` — ``l9.binding/python-gate-node@1`` maps no behavior construct; its only
  behavior rule is ``behavior_code_is_emitted_only_where_an_admitted_behavior_contract_determines_it``
  (``authority/admitted/.github/binding_catalog.yaml:180``).
* ``implementation_ir.schema.yaml`` — declares ``behavior_contract_ref`` and
  ``provenance.behavior_contracts``, and rules that a generable behavior resolves only through an
  *admitted* behavior contract, but enumerates no admitted behavior-contract kind
  (``authority/admitted/.github/implementation_ir.schema.yaml:129,263,304-306``).

So the branch taken is **2b (not admitted)**: no ``src/`` file changes. C3 stays bound (realized by
State's own carried source, never generated) and a declared behavior-contract coordinate stays
unresolved; a generable behavior stays refused at Stage 15. The owner questions are recorded in
``docs/evidence/realization-gap-2026-12/D02/D02-behavior-pilot.md``.

v3.63.0 (docs/adr/0021) admits ``l9.behavior-contract/v1`` and ``l9.binding/python-gate-node@2``, which maps
it. ``python-gate-node@1`` still maps none and State names no behavior contract, so C3 stays as it was.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest
import yaml
from test_implementation import _BINDING, _rewrite_topology, _state

from l9_semantic_compiler.engine.canonical import digest
from l9_semantic_compiler.engine.errors import LoweringUnavailable
from l9_semantic_compiler.passes import python_node
from l9_semantic_compiler.passes.python_node import lower_python_node
from l9_semantic_compiler.product.compiler import (
    compile_implementation,
    compile_product,
    implementation_authority,
)

_C3_SYNTHETIC_BEHAVIOR = "example.behavior/request-digest@1"
_IMPLEMENTATION_EVIDENCE = Path("tests/specimens/l9-state-implementation")
_DIGEST_VECTORS = Path("tests/specimens/l9-state-711da68/fixtures/DIGEST_VECTORS.json")

REALIZATION_GAP = "resolved_manifest_gate:repository_structure_realized"  # W2-3


def _stages(args):
    product = compile_product(**args)
    built = compile_implementation(
        product,
        authority_lock_path=args["authority_lock_path"],
        repository_path=args["repository_path"],
        target_binding=_BINDING,
    )
    return product, built


def _direct_lowering(args, product, ir):
    """Stage 15 lowering on *ir* as given, bypassing the Stage 14 validator by design."""
    authority = implementation_authority(args["authority_lock_path"])
    structure = (product.repository_ir.get("payload") or {}).get(
        "repository_structure"
    ) or {}
    return lower_python_node(
        ir,
        binding=authority.binding(ir["target"]["binding_ref"]) or {},
        repo_root=Path(args["repository_path"]).resolve().parent,
        implementation_roots=structure.get("implementation_roots") or [],
        ir_digest=digest(ir),
        compiler_version="test",
    )


def test_step1_the_binding_of_state_maps_no_behavior_contract_that_determines_c3():
    authority = implementation_authority("semantics.lock.yaml")
    # A kind is admitted, but no contract of C3 is, and this binding brings no behavior schema.
    assert authority.behavior_contracts == {}
    assert authority.behavior_schema is None
    assert list(python_node.SUPPORTED_BEHAVIOR_KINDS) == ["l9.behavior-contract/v1"]
    binding = authority.binding(_BINDING)
    assert binding is not None
    maps = binding.get("maps") or {}
    # Canary: the Python Gate Node binding maps no behavior construct (a map key naming
    # "behavior" would be the admission point); the catalog's only behavior rule is the guard.
    assert not [key for key in maps if "behavior" in key]
    assert (
        "behavior_code_is_emitted_only_where_an_admitted_behavior_contract_determines_it"
        in binding["rules"]
    )


def test_c3_stays_bound_to_state_owned_source_never_generated(tmp_path):
    product, built = _stages(_state(tmp_path))
    # W2-3: the specimen's declared roots are unrealized; that named gap is its only one.
    assert product.unresolved == (REALIZATION_GAP,) and built.realizable
    ir = built.implementation_ir
    actions = ir["interfaces"]["actions"]
    assert {a["behavior"]["disposition"] for a in actions} == {"bound"}
    assert {a["behavior"]["implementation_ref"] for a in actions} == {
        "src/l9_state/service.py::StateService"
    }
    # C3 emits no generated behavior: no action is generable and no behavior contract is bound.
    assert not any(a["behavior"]["disposition"] == "generable" for a in actions)
    assert ir["provenance"]["behavior_contracts"] == []
    # C3's realizing source is carried as bound evidence, never regenerated.
    record = yaml.safe_load((_IMPLEMENTATION_EVIDENCE / "SPECIMEN.yaml").read_text())
    assert "src/l9_state/digests.py" in record["files"]


def test_c3_declared_behavior_contract_stays_unresolved_not_generable(tmp_path):
    args = _state(tmp_path)
    _rewrite_topology(
        args,
        lambda t: t["interfaces"]["actions"][0].update(
            behavior_contract_ref=_C3_SYNTHETIC_BEHAVIOR
        ),
    )
    product, built = _stages(args)
    behavior = built.implementation_ir["interfaces"]["actions"][0]["behavior"]
    assert behavior == {
        "disposition": "unresolved",
        "behavior_contract_ref": _C3_SYNTHETIC_BEHAVIOR,
    }
    assert not built.realizable
    assert {
        "obligation_ref": "state.create",
        "result": "unresolved",
        "reason": "behavior-contract coordinate kind is not admitted",
    } in built.implementation_ir["unresolved"]


def test_c3_generable_behavior_stays_refused_typed_never_generated(tmp_path):
    args = _state(tmp_path)
    product, built = _stages(args)
    ir = copy.deepcopy(built.implementation_ir)
    action = ir["interfaces"]["actions"][0]
    action["behavior"] = {
        "disposition": "generable",
        "behavior_contract_ref": _C3_SYNTHETIC_BEHAVIOR,
    }
    contract_digest = digest({"owner": "Quantum-L9/l9-state", "c3": "request_digest"})
    ir["provenance"]["behavior_contracts"] = [
        {"ref": _C3_SYNTHETIC_BEHAVIOR, "digest": contract_digest}
    ]
    with pytest.raises(LoweringUnavailable) as caught:
        _direct_lowering(args, product, ir)
    diagnostics = caught.value.diagnostics
    assert diagnostics["binding_ref"] == _BINDING
    assert diagnostics["supported_behavior_kinds"] == ["l9.behavior-contract/v1"]
    (refused,) = diagnostics["actions"]
    assert refused["action_ref"] == "state.create"
    assert refused["behavior_contract_ref"] == _C3_SYNTHETIC_BEHAVIOR
    assert refused["behavior_contract_digest"] == contract_digest
    assert refused["missing"] == [
        "admitted behavior-contract kind with a Python lowering"
    ]


def test_c3_digest_vectors_are_owner_carried_reference_not_generated():
    vectors = json.loads(_DIGEST_VECTORS.read_text())
    assert vectors["schema"] == "l9.state.digest-vectors/v1"
    assert vectors["algorithm"] == "RFC8785-JCS+SHA-256"
    assert {v["kind"] for v in vectors["vectors"]} == {"state_digest", "request_digest"}
    # Every reference vector is closed: it names its own canonical form and expected digest, so
    # the owner's fixture — not generated code — is the reference a future admitted lowering binds.
    for vector in vectors["vectors"]:
        assert isinstance(vector.get("canonical_utf8"), str)
        assert isinstance(vector.get("sha256"), str)
        assert len(vector["sha256"]) == 64

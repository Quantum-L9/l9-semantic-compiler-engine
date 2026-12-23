"""Every derived document conforms to the admitted ``l9.schema/port-obligation-ir@1``, judged twice.

The compiler's own schema interpreter is one judge. The other is the ``jsonschema`` library over a
JSON Schema translated here from the same admitted bytes, with every object closed: a field the
Foundation schema does not declare is a violation there even where the interpreter would allow it.
"""

from __future__ import annotations

import copy
import hashlib
from pathlib import Path

import jsonschema
import pytest
import yaml

from l9_semantic_compiler.passes import pattern_port_obligations as ppo
from l9_semantic_compiler.passes.validate import schema_violations
from l9_semantic_compiler.product.compiler import _CANONICAL_AUTHORITY_REVISION

ROOT = Path(__file__).resolve().parents[1]
SCHEMA_PATH = ROOT / "tests/fixtures/scu_2026_12/a3/port_obligation_ir.schema.yaml"
# git blob of semantics/port_obligation_ir.schema.yaml at Quantum-L9/.github@218057b0 and 88f6f96c.
SCHEMA_BLOB = "e9813adfe011a7dcaa5d6d7263bd95009fb28322"
SCHEMA = yaml.safe_load(SCHEMA_PATH.read_text())
CATALOG, PROFILES = ppo.load_pinned_inputs(
    yaml.safe_load((ROOT / "semantics.lock.yaml").read_text()),
    ROOT,
    _CANONICAL_AUTHORITY_REVISION,
)
PATTERNS = [record["id"] for record in CATALOG["patterns"]]


def _json_schema(node: dict) -> dict:
    out: dict = {k: node[k] for k in ("const", "enum") if k in node}
    kind = node.get("type")
    if kind == "object":
        out.update(
            type="object",
            properties={k: _json_schema(v) for k, v in node["properties"].items()},
            required=node.get("required", []),
            additionalProperties=False,
        )
    elif kind == "array":
        out.update(type="array", items=_json_schema(node["items"]))
    elif kind in ("string", "semantic_ref"):
        out.update(type="string", minLength=1)
    elif kind is not None:
        raise AssertionError(f"untranslated type {kind}")
    return out


INDEPENDENT = jsonschema.Draft202012Validator(_json_schema(SCHEMA))


def _derive(selection: list[str]) -> dict:
    return ppo.derive_port_obligations(
        pattern_catalog=CATALOG,
        derivation_profiles=PROFILES,
        selection=selection,
        subject={"product_ref": "witness", "topology_digest": "sha256:" + "0" * 64},
        authority_revision=_CANONICAL_AUTHORITY_REVISION,
    )


def test_the_schema_is_the_admitted_bytes():
    raw = SCHEMA_PATH.read_bytes()
    blob = b"blob %d\0" % len(raw) + raw
    assert hashlib.sha1(blob, usedforsecurity=False).hexdigest() == SCHEMA_BLOB
    assert SCHEMA["artifact_id"] == ppo.IR_SCHEMA_ARTIFACT


@pytest.mark.parametrize("pattern", PATTERNS)
def test_every_admitted_pattern_derives_a_conforming_document(pattern):
    ir = _derive([pattern])
    assert schema_violations(ir, SCHEMA) == []
    assert list(INDEPENDENT.iter_errors(ir)) == []


def test_all_patterns_together_conform_and_keep_every_obligation():
    ir = _derive(PATTERNS)
    assert schema_violations(ir, SCHEMA) == []
    assert list(INDEPENDENT.iter_errors(ir)) == []
    apart = [o for pattern in PATTERNS for o in _derive([pattern])["obligations"]]
    assert sorted(o["obligation_id"] for o in apart) == [
        o["obligation_id"] for o in ir["obligations"]
    ]


@pytest.mark.parametrize(
    "mutate",
    [
        lambda ir: ir.pop("provenance"),
        lambda ir: ir["subject"].pop("product_ref"),
        lambda ir: ir["obligations"][0].pop("source_field"),
        lambda ir: ir["obligations"][0].update(operator="provider_choice"),
        lambda ir: ir["derivation"].update(profile_ref="other"),
        lambda ir: ir.update(schema="l9.port-ir/v1"),
        lambda ir: ir["unresolved"][0].pop("reason"),
    ],
)
def test_both_judges_reject_a_broken_document(mutate):
    ir = copy.deepcopy(_derive(["l9.pattern/authority-candidate-admission@1"]))
    mutate(ir)
    assert schema_violations(ir, SCHEMA)
    assert list(INDEPENDENT.iter_errors(ir))


def test_the_retired_pending_shape_does_not_conform():
    """What the compiler emitted before: one compiler-local field is enough to fail closed."""
    ir = {**_derive([PATTERNS[0]]), "admission": {"status": "pending_admission"}}
    assert list(INDEPENDENT.iter_errors(ir))

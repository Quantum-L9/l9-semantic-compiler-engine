"""T5-G: a pinned schema without declared semantic_rules is malformed, never shape-only."""

from __future__ import annotations

import pytest
from test_conformance_ir import POSITIVE as CONFORMANCE_IR
from test_conformance_ir import SCHEMA as CONFORMANCE_SCHEMA
from test_f1_corpus import HARNESS_SCHEMA, HARNESS_SURFACE
from test_fixture_ir import POSITIVE as FIXTURE_IR
from test_fixture_ir import SCHEMA as FIXTURE_SCHEMA

from l9_semantic_compiler.passes.conformance_ir import conformance_ir_violations
from l9_semantic_compiler.passes.fixture_ir import fixture_ir_violations
from l9_semantic_compiler.passes.harness_surface import harness_surface_violations


def _validators():
    return [
        (
            FIXTURE_SCHEMA,
            lambda schema: fixture_ir_violations(FIXTURE_IR, schema, evidence=None),
        ),
        (
            HARNESS_SCHEMA,
            lambda schema: harness_surface_violations(
                HARNESS_SURFACE, schema, repo_root=None, interface_actions=None
            ),
        ),
        (
            CONFORMANCE_SCHEMA,
            lambda schema: conformance_ir_violations(
                CONFORMANCE_IR, schema, fixture_ir=FIXTURE_IR
            ),
        ),
    ]


@pytest.mark.parametrize("index", [0, 1, 2], ids=["fixture", "harness", "conformance"])
@pytest.mark.parametrize("rules", ["absent", [], None, ["ok", 3]])
def test_a_schema_pin_without_semantic_rules_is_refused(index, rules):
    schema, validate = _validators()[index]
    pinned = {k: v for k, v in schema.items() if k != "semantic_rules"}
    if rules != "absent":
        pinned["semantic_rules"] = rules
    assert [v["rule"] for v in validate(pinned)] == ["schema_pin_malformed"]

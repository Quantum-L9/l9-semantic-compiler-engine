"""The long sweeps over ``l9.binding/json-schema-2020-12@2``; the short cases are in the other module."""

from __future__ import annotations

from collections import Counter

import pytest
import structural_requirements_support as support
from jsonschema import Draft202012Validator
from test_enforcing_json_schema import (
    BINDING,
    SCHEMA,
    check,
    complete,
    sweep_damaged_schemas,
)

from l9_semantic_compiler.engine.errors import SemanticDivergence
from l9_semantic_compiler.passes import enforcing_json_schema as enforcing
from l9_semantic_compiler.passes.enforcement_witness import holds, witness_enforcement
from l9_semantic_compiler.passes.structural_requirements import (
    document_violations,
    structural_requirements_digest,
)


@pytest.mark.parametrize("name", ["parcel_manifest", "reading_series"])
def test_every_deleted_weakened_or_added_keyword_diverges(name):
    sweep_damaged_schemas(name)


def test_the_self_check_alone_catches_each_deleted_or_weakened_keyword():
    document = complete("outline")
    rendered = enforcing.lower_structural_requirements(document, BINDING)
    damaged = [d for d in support.damaged(rendered) if d[0] != "strengthen"]
    for kind, keyword, schema in damaged:
        with pytest.raises(SemanticDivergence):
            check(document, schema)
            pytest.fail(f"{kind} {keyword} passed the self-check")
    assert len(damaged) > 50


def test_the_schema_the_compiler_and_a_separate_reading_agree_on_random_documents():
    """Fixed seed. ``support.accepts`` is written from the grammar text, not from the compiler."""
    generator = support.Generator(20261223)
    kept = accepted = 0
    results: Counter = Counter()
    while kept < 150:
        document = generator.document()
        document[support.DIGEST] = structural_requirements_digest(document)
        if document_violations(document, SCHEMA):
            continue
        kept += 1
        rendered = enforcing.lower_structural_requirements(document, BINDING)
        content = enforcing.render_enforcing_json_schema(rendered)
        judge = Draft202012Validator(enforcing.parse_enforcing_schema(content))
        root, definitions = document["root"], document["definitions"]
        for _ in range(12):
            value = generator.value(3)
            expected = support.accepts(root, value, definitions)
            accepted += expected
            assert judge.is_valid(value) is expected, (root, definitions, value)
            assert holds(root, value, definitions) is expected, (root, value)
        if kept % 5 == 0:
            report = witness_enforcement(document, content, BINDING)
            results[report["result"]] += 1
    assert accepted > 200
    assert results["PASS"] > results["INCOMPLETE"] > 0

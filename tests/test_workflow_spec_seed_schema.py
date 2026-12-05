"""Stage 1 enforces the admitted WorkflowSpec schema (l9.schema/workflow-spec@1), W4-STATE G10.

The admitted schema (authority/admitted/semantic-compiler-foundation/semantics/
workflow_spec.schema.yaml) requires ``workflow.calculus_ref`` and fifteen top-level sections, under
the semantic rules ``calculus_ref_must_resolve`` and
``blank_or_omitted_values_must_not_be_silently_defaulted``. Stage 1 (``validate_seed``) used to
check six hard-coded top-level keys, so a WorkflowSpec without ``calculus_ref`` passed. It now
validates against a byte-exact packaged copy of the admitted schema and refuses with
``InvalidSpec`` naming the missing or blank field.
"""

from __future__ import annotations

import copy
import hashlib
from importlib import resources
from pathlib import Path

import pytest
import yaml

from l9_semantic_compiler.engine.errors import InvalidSpec
from l9_semantic_compiler.passes.validate import validate_seed

ROOT = Path(__file__).resolve().parents[1]
ADMITTED = (
    ROOT
    / "authority/admitted/semantic-compiler-foundation/semantics/workflow_spec.schema.yaml"
)


def _packaged() -> bytes:
    return (
        resources.files("l9_semantic_compiler")
        / "resources"
        / "workflow_spec.schema.yaml"
    ).read_bytes()


def _own_spec() -> dict:
    return yaml.safe_load((ROOT / "workflow-spec.yaml").read_text())


def _refusal(document: dict) -> InvalidSpec:
    with pytest.raises(InvalidSpec) as caught:
        validate_seed(document)
    return caught.value


def test_packaged_schema_is_the_admitted_schema_byte_for_byte():
    assert _packaged() == ADMITTED.read_bytes()
    schema = yaml.safe_load(_packaged())
    assert schema["artifact_id"] == "l9.schema/workflow-spec@1"
    assert "calculus_ref" in schema["properties"]["workflow"]["required"]
    assert {
        "calculus_ref_must_resolve",
        "blank_or_omitted_values_must_not_be_silently_defaulted",
    } <= set(schema["semantic_rules"])


def test_a_conforming_workflow_spec_passes_stage_1():
    validate_seed(_own_spec())


def test_omitted_calculus_ref_is_refused_naming_the_field():
    document = _own_spec()
    del document["workflow"]["calculus_ref"]
    error = _refusal(document)
    assert "workflow.calculus_ref" in str(error)
    assert error.diagnostics["schema_ref"] == "l9.schema/workflow-spec@1"
    assert error.diagnostics["field"] == "workflow.calculus_ref"


@pytest.mark.parametrize("blank", [None, "", "   "])
def test_blank_calculus_ref_is_refused_not_defaulted(blank):
    document = _own_spec()
    document["workflow"]["calculus_ref"] = blank
    error = _refusal(document)
    assert "workflow.calculus_ref" in str(error)
    assert error.diagnostics["field"] == "workflow.calculus_ref"
    assert (
        error.diagnostics["rule"]
        == "blank_or_omitted_values_must_not_be_silently_defaulted"
    )


@pytest.mark.parametrize(
    "field", ["purpose", "authority", "state_machine", "unknowns", "provenance"]
)
def test_every_admitted_top_level_section_is_required(field):
    # The old Stage 1 checked six keys; none of these was among them.
    document = _own_spec()
    del document[field]
    error = _refusal(document)
    assert error.diagnostics["field"] == field


def test_nested_required_fields_are_enforced():
    document = _own_spec()
    del document["unknowns"]["material"]
    assert _refusal(document).diagnostics["field"] == "unknowns.material"


def test_a_spec_is_not_mutated_by_validation():
    document = _own_spec()
    before = copy.deepcopy(document)
    validate_seed(document)
    assert document == before


def test_the_l9_state_354a177_specimen_is_refused_at_stage_1():
    # G10: Quantum-L9/l9-state@354a177e's workflow-spec.yaml omits workflow.calculus_ref; the
    # specimen bytes are immutable evidence, so the refusal is the recorded outcome.
    path = ROOT / "tests/specimens/l9-state-354a177/workflow-spec.yaml"
    record = yaml.safe_load(
        (ROOT / "tests/specimens/l9-state-354a177/SPECIMEN.yaml").read_text()
    )
    raw = path.read_bytes()
    assert (
        # git's own blob identity (SHA-1 by the git object format), not a security hash
        hashlib.sha1(b"blob %d\0" % len(raw) + raw, usedforsecurity=False).hexdigest()
        == record["git_blob_sha1"]["workflow-spec.yaml"]
    )
    error = _refusal(yaml.safe_load(raw))
    assert error.diagnostics["field"] == "workflow.calculus_ref"


# G10 condition 4: every committed specimen whose WorkflowSpec omits workflow.calculus_ref is
# refused, raw and untouched, at Stage 1 with a typed refusal naming the field. The set is
# discovered, then pinned, so a specimen cannot silently join or leave it.
_SPECIMENS = ROOT / "tests" / "specimens"
_LACKING = sorted(
    p.parent.name
    for p in _SPECIMENS.glob("*/workflow-spec.yaml")
    if "calculus_ref" not in (yaml.safe_load(p.read_text())["workflow"] or {})
)


def test_the_specimens_lacking_calculus_ref_are_exactly_the_known_set():
    assert _LACKING == [
        "content-to-record",
        "l9-state-202a630",
        "l9-state-281712e",
        "l9-state-354a177",
        "l9-state-711da68",
        "l9-state-ae0c3f8",
        "l9-state-ec92985",
    ]


@pytest.mark.parametrize("name", _LACKING)
def test_each_raw_specimen_lacking_calculus_ref_refuses_at_stage_1(name):
    path = _SPECIMENS / name / "workflow-spec.yaml"
    before = path.read_bytes()
    error = _refusal(yaml.safe_load(before))
    assert isinstance(error, InvalidSpec)
    assert error.typed_ref == "l9.semantic-compiler.error/INVALID_SPEC"
    assert error.diagnostics["field"] == "workflow.calculus_ref"
    assert "calculus_ref" in str(error)
    assert path.read_bytes() == before


def test_the_overlay_refuses_a_committed_specimen():
    from workflow_calculus_overlay import overlay_calculus_ref

    path = _SPECIMENS / "l9-state-354a177" / "workflow-spec.yaml"
    before = path.read_bytes()
    with pytest.raises(AssertionError, match="committed specimen"):
        overlay_calculus_ref(path)
    assert path.read_bytes() == before


def test_the_overlay_value_is_the_admitted_self_host_declaration():
    from workflow_calculus_overlay import CALCULUS_REF

    own = yaml.safe_load((ROOT / "workflow-spec.yaml").read_text())
    assert CALCULUS_REF == own["workflow"]["calculus_ref"]

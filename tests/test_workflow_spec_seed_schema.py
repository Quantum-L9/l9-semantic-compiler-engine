"""Stage 1 enforces the admitted WorkflowSpec schema (l9.schema/workflow-spec@1), W4-STATE G10.

The admitted schema (authority/admitted/semantic-compiler-foundation/semantics/
workflow_spec.schema.yaml) requires fifteen top-level sections, under the semantic rules
``calculus_ref_must_resolve`` and ``blank_or_omitted_values_must_not_be_silently_defaulted``.
Stage 1 (``validate_seed``) validates against a byte-exact packaged copy of it and refuses with
``InvalidSpec`` naming the missing or blank field.

SCE-REPIN (ADR-046:81; operator ruling SCEREL-D1, "an admitted .github schema outranks a
compiler-side relaxation"): both copies are byte-exact to the admitted Quantum-L9/.github@88f6f96c
``semantics/workflow_spec.schema.yaml``, which requires ``workflow.calculus_ref``. SCE-REL C-W1
had made it optional; that relaxation is withdrawn. An omitted one is refused at Stage 1 naming the
field; a declared one must be non-blank and must resolve to the packaged workflow calculus
(``l9.workflow-calculus/global@1``) under ``calculus_ref_must_resolve``.
"""

from __future__ import annotations

import copy
import hashlib
from importlib import resources
from pathlib import Path

import pytest
import yaml

from l9_semantic_compiler.cli import main
from l9_semantic_compiler.engine.canonical import digest_bytes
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


def test_the_declared_global_calculus_ref_resolves():
    document = _own_spec()
    assert document["workflow"]["calculus_ref"] == "l9.workflow-calculus/global@1"
    validate_seed(document)


@pytest.mark.parametrize(
    "unknown",
    ["l9.workflow-calculus/global@2", "l9.workflow-calculus/unknown@1", 7, ["x"]],
)
def test_an_unknown_calculus_ref_is_refused_under_calculus_ref_must_resolve(unknown):
    document = _own_spec()
    document["workflow"]["calculus_ref"] = unknown
    error = _refusal(document)
    assert error.typed_ref == "l9.semantic-compiler.error/INVALID_SPEC"
    assert "workflow.calculus_ref" in str(error)
    assert error.diagnostics["schema_ref"] == "l9.schema/workflow-spec@1"
    assert error.diagnostics["field"] == "workflow.calculus_ref"
    assert error.diagnostics["rule"] == "calculus_ref_must_resolve"


def test_the_packaged_calculus_is_the_admitted_calculus_byte_for_byte():
    admitted = (
        ROOT
        / "authority/admitted/semantic-compiler-foundation/semantics/workflow_calculus.yaml"
    )
    packaged = (
        resources.files("l9_semantic_compiler") / "resources" / "workflow_calculus.yaml"
    ).read_bytes()
    assert packaged == admitted.read_bytes()
    assert yaml.safe_load(packaged)["artifact_id"] == "l9.workflow-calculus/global@1"


def test_calculus_loading_walks_no_source_tree_path():
    source = (
        Path(__file__).resolve().parents[1]
        / "src/l9_semantic_compiler/passes/validate.py"
    ).read_text()
    assert "parents[" not in source
    assert "__file__" not in source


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


def test_the_l9_state_354a177_specimen_refuses_at_stage_1():
    # Quantum-L9/l9-state@354a177e's workflow-spec.yaml omits workflow.calculus_ref; the
    # specimen bytes are immutable evidence, and under the admitted schema (SCE-REPIN) the
    # untouched bytes are refused at Stage 1 naming the field.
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


# Every committed specimen whose WorkflowSpec omits workflow.calculus_ref is refused, raw and
# untouched, at Stage 1 with a typed refusal naming the field (G10, restored by SCE-REPIN under the
# admitted schema; C-W1 had let them pass). The set is discovered, then pinned, so a specimen
# cannot silently join or leave it.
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


# Pass ordinals: every shape failure is a typed Stage 1 refusal naming the pass, never a bare
# TypeError or KeyError escaping from the ordering comparison.


def test_a_missing_pass_ordinal_is_refused_naming_the_pass():
    document = _own_spec()
    del document["passes"][1]["ordinal"]
    error = _refusal(document)
    assert "passes[1].ordinal" in str(error)
    assert error.diagnostics == {"field": "passes[1].ordinal", "rule": "required"}


@pytest.mark.parametrize(
    "ordinal", [None, "two", "2", True, [2], {"value": 2}, float("nan")]
)
def test_a_non_numeric_pass_ordinal_is_refused_naming_the_pass(ordinal):
    document = _own_spec()
    document["passes"][1]["ordinal"] = ordinal
    error = _refusal(document)
    assert "passes[1].ordinal" in str(error)
    assert error.diagnostics == {"field": "passes[1].ordinal", "rule": "type"}


def test_uniformly_string_pass_ordinals_are_refused_as_non_numeric():
    # Strings compare among themselves, so this shape never raised: it was ordered lexically.
    document = _own_spec()
    for entry in document["passes"]:
        entry["ordinal"] = str(entry["ordinal"])
    assert _refusal(document).diagnostics == {
        "field": "passes[0].ordinal",
        "rule": "type",
    }


@pytest.mark.parametrize("entry", ["a-pass", None, 3, ["ordinal", 1]])
def test_a_pass_that_is_not_a_mapping_is_refused_naming_the_pass(entry):
    document = _own_spec()
    document["passes"][1] = entry
    error = _refusal(document)
    assert "passes[1]" in str(error)
    assert error.diagnostics == {"field": "passes[1]", "rule": "type"}


def test_fractional_pass_ordinals_stay_accepted():
    document = _own_spec()
    ordinals = [entry["ordinal"] for entry in document["passes"]]
    assert any(isinstance(ordinal, float) for ordinal in ordinals)
    validate_seed(document)


def test_non_monotonic_pass_ordinals_keep_their_refusal():
    document = _own_spec()
    document["passes"][0]["ordinal"], document["passes"][1]["ordinal"] = (
        document["passes"][1]["ordinal"],
        document["passes"][0]["ordinal"],
    )
    error = _refusal(document)
    assert str(error) == "workflow pass order is not monotonic"
    assert error.diagnostics == {}


def test_equal_adjacent_pass_ordinals_are_not_refused_by_stage_1():
    # Neither the admitted schema (``passes: array``) nor the admitted calculus's ordered
    # composition rule speaks of ordinal uniqueness, so Stage 1 does not invent that refusal.
    document = _own_spec()
    document["passes"][1]["ordinal"] = document["passes"][0]["ordinal"]
    validate_seed(document)


# YAML values that JSON has no form for. ``compile`` digests the parsed document in its first pass, so
# these are refused there, typed and naming the member, and never as a TypeError from the digest.


def _compile_cli(tmp_path, capsys, text: str) -> tuple[int, dict]:
    spec = tmp_path / "workflow-spec.yaml"
    spec.write_text(text, encoding="utf-8")
    request = {
        "schema": "l9.semantic-compile-request/v1",
        "semantic_spec": {
            "path": str(spec),
            "ref": "l9.example/workflow",
            "revision": "version:1",
            "digest": digest_bytes(spec.read_bytes()),
        },
        "compilation_profile": {
            "ref": "l9.compilation/example@1",
            "revision": "version:1",
            "digest": "sha256:" + "a" * 64,
        },
        "outputs": [
            {
                "id": "a",
                "path": "a.yaml",
                "target_ir_contract": "l9.target-ir/yaml@1",
                "binding_chain": ["yaml/v1"],
            }
        ],
        "authorized": True,
        "output_root": str(tmp_path / "out"),
    }
    path = tmp_path / "request.yaml"
    path.write_text(yaml.safe_dump(request), encoding="utf-8")
    code = main(["compile", str(path)])
    where = yaml.safe_load(capsys.readouterr().out)["diagnostic_coordinates"]
    return code, {key: where.get(key) for key in ("error_code", "field", "rule")}


@pytest.mark.parametrize(
    "value", ["2026-01-01", "2026-01-01T00:00:00Z", "!!set {a: null}"]
)
def test_compile_refuses_a_yaml_only_pass_ordinal_naming_the_pass(
    tmp_path, capsys, value
):
    document = _own_spec()
    document["passes"][1]["ordinal"] = "ORDINAL"
    text = yaml.safe_dump(document).replace("ordinal: ORDINAL", f"ordinal: {value}")
    code, failure = _compile_cli(tmp_path, capsys, text)
    assert code == 2
    assert failure == {
        "error_code": "INVALID_SPEC",
        "field": "passes[1].ordinal",
        "rule": "type",
    }


def test_compile_refuses_an_unquoted_date_anywhere_in_the_document(tmp_path, capsys):
    text = yaml.safe_dump({**_own_spec(), "note": {"dates": ["DATE"]}})
    code, failure = _compile_cli(
        tmp_path, capsys, text.replace("- DATE", "- 2026-01-01")
    )
    assert code == 2
    assert failure == {
        "error_code": "INVALID_SPEC",
        "field": "note.dates[0]",
        "rule": "type",
    }


# A document, or a section of one, that is not a mapping.


@pytest.mark.parametrize("document", [["a"], "text", 3, None])
def test_a_document_that_is_not_a_mapping_is_refused(document):
    assert _refusal(document).diagnostics == {"field": "", "rule": "type"}


@pytest.mark.parametrize("section", ["capabilities", "relationships"])
@pytest.mark.parametrize("value", [None, 3, "requires products", ["requires"]])
def test_a_topology_section_that_is_not_a_mapping_is_refused(section, value):
    document = yaml.safe_load((ROOT / "product-topology.yaml").read_text())
    validate_seed(document)
    document[section] = value
    error = _refusal(document)
    assert section in str(error)
    assert error.diagnostics == {"field": section, "rule": "type"}


def test_product_build_refuses_a_list_as_the_workflow_spec(tmp_path, capsys):
    bad = tmp_path / "workflow-spec.yaml"
    bad.write_text("- a\n", encoding="utf-8")
    argv = ["product-build", "--output-dir", str(tmp_path / "out")]
    assert main([*argv, "--workflow-spec", str(bad)]) == 2
    assert "INVALID_SPEC" in capsys.readouterr().out

"""The pending-admission route of ``l9.binding/json-schema-2020-12@2`` through ``compile`` (ADR-0018).

Modelled on ``test_scu_impl_ir_v2_candidate.py``: the candidate is read from git objects at an exact
revision under one named gate, its output is labelled and never admitted, and without the gate
nothing changes.
"""

from __future__ import annotations

import copy
import json
from dataclasses import asdict, replace
from pathlib import Path

import pytest
import structural_requirements_support as support
import yaml
from jsonschema import Draft202012Validator

from l9_semantic_compiler.cli import main
from l9_semantic_compiler.engine.canonical import digest, digest_bytes
from l9_semantic_compiler.engine.compiler import CompilationRequest, SemanticCompiler
from l9_semantic_compiler.engine.errors import (
    InvalidProfile,
    InvalidRequest,
    InvalidSpec,
    InvalidTargetBinding,
    TargetBindingMissing,
    UnknownSemanticOperator,
    UnresolvedReference,
)
from l9_semantic_compiler.engine.models import CompilationFailure
from l9_semantic_compiler.engine.registry import SemanticRegistry
from l9_semantic_compiler.engine.structural_candidate import structural_candidate
from l9_semantic_compiler.passes import (
    enforcement_witness,
    enforcing_json_schema,
    render,
)
from l9_semantic_compiler.passes.observe import observation_profile_digest
from l9_semantic_compiler.passes.structural_requirements import (
    structural_requirements_digest,
)

_SPECIMEN = support.FIXTURES / "positive" / "parcel_manifest.yaml"
_ERROR = "l9.semantic-compiler.error/"


@pytest.fixture(scope="module")
def store(tmp_path_factory) -> tuple[Path, str]:
    root = tmp_path_factory.mktemp("candidate-authority")
    return root, support.commit_candidate(root, support.candidate_files())


@pytest.fixture(scope="module")
def candidate(store):
    root, revision = store
    return structural_candidate(
        gate=support.GATE, authority_root=root, candidate_revision=revision
    )


def _compile(candidate, request: dict):
    return SemanticCompiler(structural_candidate=candidate).compile_outcome(
        CompilationRequest.from_dict(request), registry=SemanticRegistry()
    )


def _outputs(binding: str) -> list[dict]:
    return [
        {
            "id": "schema",
            "path": "contract.schema.json",
            "target_ir_contract": "l9.json-schema-ir/v1",
            "binding_chain": [binding],
        }
    ]


def _refused(outcome, code: str, at: str, output_root: Path) -> CompilationFailure:
    assert isinstance(outcome, CompilationFailure)
    assert (outcome.typed_failure, outcome.failing_pass_ref) == (_ERROR + code, at)
    assert not list(output_root.rglob("*.json"))
    return outcome


# --- the compiled schema -----------------------------------------------------------------------


@pytest.mark.parametrize("observed", ["projected", "filesystem"])
def test_a_contract_compiles_to_a_schema_that_enforces_it(
    tmp_path, candidate, store, observed
):
    changes = {}
    if observed == "filesystem":
        profile = {"ref": "l9.example/observation@1", "observer": "filesystem/v1"}
        profile["digest"] = observation_profile_digest(profile)
        changes["target_observation_profile"] = profile
    result = _compile(candidate, support.request(_SPECIMEN, tmp_path, **changes))
    assert result.status == "succeeded"
    assert result.equivalence_result == "PASS"
    schema = json.loads((tmp_path / "contract.schema.json").read_bytes())
    judge = Draft202012Validator(schema)
    sealed = {
        "manifest_version": "1.0",
        "manifest_id": "m-1",
        "issued_at": "2024-02-29T23:59:59Z",
        "content_digest": "sha256:" + "a" * 64,
        "carrier_ref": "c",
        "phase": "sealed",
        "parcels": [{"weight_grams": 1, "fragile": False}],
        "seal": "A" * 12,
    }
    assert judge.is_valid(sealed)
    for change in (
        {"phase": "draft"},
        {"issued_at": "2023-02-29T23:59:59Z"},
        {"seal": "A" * 12 + "\n"},
        {"parcels": [{"weight_grams": 1, "fragile": False}] * 2},
        {"unlisted": 1},
        {"tags": {"Bad": "x"}},
    ):
        assert not judge.is_valid({**sealed, **change}), change
    assert not judge.is_valid({k: v for k, v in sealed.items() if k != "seal"})

    label = result.receipt.governing_coordinates["pending_admission"]
    assert label["admitted"] is False
    assert label["operational_realization"] == "not_claimed"
    assert label["candidate_authority_revision"] == store[1]
    assert label["binding_digest"] == digest(
        yaml.safe_load(support.BINDING_PATH.read_text())[0]
    )
    assert result.provenance["pending_admission"] == label
    verified = result.receipt.verification_basis["semantic_equivalence"]
    assert verified["reference_source"] == "producer_fresh_rendering_of_the_source"
    assert verified["independence"] == "producer_self_check"
    self_check = verified["enforcement_self_check"]["schema"]
    assert (self_check["result"], self_check["not_witnessed"]) == ("PASS", [])


def test_two_compilations_are_byte_identical(tmp_path, candidate):
    first, second = (
        _compile(candidate, support.request(_SPECIMEN, tmp_path / name))
        for name in ("one", "two")
    )
    assert first.artifact_plan == second.artifact_plan
    assert first.receipt.receipt_digest == second.receipt.receipt_digest
    assert digest_bytes(first.artifact_plan.artifacts[0].content) == (
        "sha256:56d7cc3bc59a192b71ff759dc4d1188bc4f2960a430d34d7f161221cbf02f2c6"
    )


def test_an_unchanged_contract_is_a_no_change_and_a_changed_one_is_rendered_again(
    tmp_path, candidate
):
    source = tmp_path / "contract.yaml"
    source.write_bytes(_SPECIMEN.read_bytes())
    first = _compile(candidate, support.request(source, tmp_path / "out"))
    receipt = tmp_path / "receipt.json"
    receipt.write_text(json.dumps(asdict(first.receipt)))
    again = support.request(
        source, tmp_path / "out", prior_compilation_receipt=str(receipt)
    )
    assert _compile(candidate, again).status == "no_change"
    document = support.specimen("parcel_manifest")
    document["root"]["all_of"][0]["properties"]["parcels"]["max_items"] = 49
    document[support.DIGEST] = structural_requirements_digest(document)
    source.write_text(yaml.safe_dump(document))
    changed = support.request(
        source, tmp_path / "out", prior_compilation_receipt=str(receipt)
    )
    result = _compile(candidate, changed)
    assert result.status == "succeeded"
    assert b'"maxItems": 49' in (tmp_path / "out/contract.schema.json").read_bytes()


@pytest.fixture
def compiled(tmp_path, candidate):
    """One compiled contract, and how to offer its receipt to a later compile."""
    out = tmp_path / "out"
    first = _compile(candidate, support.request(_SPECIMEN, out))
    receipt = tmp_path / "receipt.json"
    receipt.write_text(json.dumps(asdict(first.receipt)))

    def again(using, **changes):
        changes["prior_compilation_receipt"] = str(receipt)
        return _compile(using, support.request(_SPECIMEN, out, **changes))

    assert again(candidate).status == "no_change"
    return again


def test_a_no_change_result_says_what_the_first_result_said(compiled, candidate):
    """Its provenance had no label, and nothing in it told how much the self-check had covered."""
    first = compiled(candidate, equivalence_mode="EXACT")
    assert first.status == "succeeded"
    unchanged = compiled(candidate)
    assert unchanged.status == "no_change"
    for result in (first, unchanged):
        assert result.provenance["pending_admission"] == candidate.label
        assert result.receipt.governing_coordinates["pending_admission"] == (
            candidate.label
        )
    stated = [
        result.receipt.verification_basis["semantic_equivalence"][
            "enforcement_self_check"
        ]
        for result in (first, unchanged)
    ]
    assert stated[0] == stated[1]
    assert stated[0]["schema"]["coverage"]["whole_contract"] is True


def test_every_stage_receipt_under_the_gate_is_labelled(tmp_path, candidate):
    resume = {"enabled": True, "mode": "reuse", "store_root": str(tmp_path / "ledger")}
    request = support.request(_SPECIMEN, tmp_path / "out", resume_profile=resume)
    assert not _compile(candidate, request).provenance["recovery"]["stage_reuse"]
    receipts = [
        checkpoint["stage_receipt"]
        for path in (tmp_path / "ledger").rglob("*.yaml")
        if (checkpoint := yaml.safe_load(path.read_text())).get("stage_receipt")
    ]
    assert len(receipts) > 5
    for receipt in receipts:
        label = receipt["governing_coordinates"].get("pending_admission")
        assert label == candidate.label, receipt["stage"]
    assert _compile(candidate, request).provenance["recovery"]["stage_reuse"]
    # A stage that states another candidate revision is not this one's evidence.
    other = replace(
        candidate, label={**candidate.label, "candidate_authority_revision": "0" * 40}
    )
    assert not _compile(other, request).provenance["recovery"]["stage_reuse"]


@pytest.mark.parametrize("changed", ["grammar", "binding"])
def test_a_changed_meaning_makes_the_schema_stale(compiled, candidate, changed):
    """The loader refuses both texts today. A compiler that accepts both must still not reuse."""
    schema, binding = copy.deepcopy((candidate.schema, candidate.binding))
    if changed == "grammar":
        schema["grammar"]["node_kinds"]["const"] = "Holds iff the value is another one."
    else:
        binding["observation"]["unmapped"] = "Any other keyword is ignored."
    result = compiled(replace(candidate, schema=schema, binding=binding))
    assert result.status == "succeeded"
    assert (
        result.provenance["incremental"]["reason"] == "output_binding_or_plan_changed"
    )
    assert result.provenance["incremental"]["reused_outputs"] == []


def test_a_reworded_purpose_does_not_make_the_schema_stale(compiled, candidate):
    schema = {**candidate.schema, "purpose": "Said in other words."}
    assert compiled(replace(candidate, schema=schema)).status == "no_change"


@pytest.mark.parametrize("changed", ["compiler", "validator", "mode"])
def test_a_verdict_is_inherited_only_from_the_same_verification(
    compiled, candidate, monkeypatch, changed
):
    """A no-change receipt inherits the verdict, so what produced the verdict must be the same."""
    changes = {}
    reason = "verification_profile_changed"
    if changed == "compiler":
        monkeypatch.setattr(SemanticCompiler, "version", "0.0.1")
        reason = "compiler_version_changed"
    elif changed == "validator":
        monkeypatch.setattr(enforcement_witness, "version", lambda _: "0.0.1")
    else:
        changes["equivalence_mode"] = "EXACT"
        reason = "equivalence_mode_changed"
    result = compiled(candidate, **changes)
    assert result.status == "succeeded"
    assert result.provenance["incremental"]["reason"] == reason


# --- the bounds of a document (all nestings: tests/test_json_schema_2_bounds.py) ---------------


def _at(tmp_path: Path, text: str) -> dict:
    source = tmp_path / "document.yaml"
    source.write_text(text)
    return support.request(source, tmp_path / "out")


@pytest.mark.parametrize("levels", [256, 257])
def test_a_document_nests_as_deep_as_the_text_allows(tmp_path, candidate, levels):
    """102 levels were refused: the limit was the one of a catalog."""
    document = support.specimen("parcel_manifest")
    shape: dict = {"type": "null"}
    for _ in range(levels - 2):
        shape = {"type": "array", "items": shape}
    document["root"], document["definitions"] = shape, {}
    document[support.DIGEST] = structural_requirements_digest(document)
    outcome = _compile(candidate, _at(tmp_path, json.dumps(document)))
    if levels == 256:
        assert outcome.status == "succeeded"
        return
    _refused(outcome, "INVALID_SPEC", "P0.parsing", tmp_path)
    assert [v["rule"] for v in outcome.diagnostic_coordinates["violations"]] == [
        "the_document_nests_at_most_max_depth_levels"
    ]


@pytest.mark.parametrize(
    "text",
    [
        "[" * 5_000 + "]" * 5_000,
        "{a: " * 3_000 + "1" + "}" * 3_000,
        # Nine aliases of nine aliases of ...: 10^9 values in a few hundred bytes.
        "schema: l9.structural-requirements-ir/v1\na0: &a0 [1]\n"
        + "".join(f"a{n}: &a{n} [{f'*a{n - 1},' * 9}]\n" for n in range(1, 10)),
    ],
    ids=["arrays", "objects", "aliases"],
)
def test_a_text_far_past_the_maximum_is_a_typed_refusal(tmp_path, candidate, text):
    outcome = _compile(candidate, _at(tmp_path, text))
    _refused(outcome, "INVALID_SPEC", "P0.parsing", tmp_path)


# --- refusals ----------------------------------------------------------------------------------


def test_an_unresolved_contract_leaves_no_schema(tmp_path, candidate):
    source = support.FIXTURES / "positive" / "outline.yaml"
    outcome = _compile(candidate, support.request(source, tmp_path))
    failure = _refused(outcome, "LOWERING_UNAVAILABLE", "P9.target_lowering", tmp_path)
    named = failure.diagnostic_coordinates["unresolved"]
    assert [entry["id"] for entry in named] == ["depth_limit"]


def test_the_v1_binding_never_renders_a_structural_contract(tmp_path, candidate):
    outputs = _outputs("l9.binding/json-schema-2020-12@1")
    request = support.request(_SPECIMEN, tmp_path, outputs=outputs)
    _refused(
        _compile(candidate, request),
        "TARGET_CAPABILITY_INSUFFICIENT",
        "P9.target_lowering",
        tmp_path,
    )


def test_an_invalid_contract_is_refused_with_its_rule(tmp_path, candidate):
    source = tmp_path / "contract.yaml"
    source.write_text(_SPECIMEN.read_text().replace("max_items: 50", "max_items: 51"))
    outcome = _compile(candidate, support.request(source, tmp_path / "out"))
    failure = _refused(
        outcome, "INVALID_SPEC", "P1.contract_validation", tmp_path / "out"
    )
    (violation,) = failure.diagnostic_coordinates["violations"]
    assert violation["rule"].startswith("structural_requirements_digest_is")


def test_a_repeated_key_is_refused_before_the_last_one_wins(tmp_path, candidate):
    text = _SPECIMEN.read_text()
    line = "      seal: {type: string, pattern: '^[A-Z0-9]{12}$'}\n"
    assert line in text
    source = tmp_path / "contract.yaml"
    source.write_text(text.replace(line, "      seal: {type: any}\n" + line))
    outcome = _compile(candidate, support.request(source, tmp_path / "out"))
    _refused(outcome, "INVALID_SPEC", "P0.parsing", tmp_path / "out")


def test_the_gate_compiles_nothing_but_a_structural_contract(tmp_path, candidate):
    request = support.request(Path("examples/semantic-spec.yaml"), tmp_path)
    outcome = _compile(candidate, request)
    _refused(outcome, "INVALID_REQUEST", "P1.contract_validation", tmp_path)


@pytest.mark.parametrize("fault", ["renderer", "lowering"])
def test_a_faulty_stage_never_writes_the_schema(
    tmp_path, candidate, monkeypatch, fault
):
    """A dropped constraint is found before the first write, even where both renderings share it."""
    if fault == "renderer":
        real = render.render_enforcing_json_schema
        monkeypatch.setattr(
            render,
            "render_enforcing_json_schema",
            lambda schema: real({k: v for k, v in schema.items() if k != "allOf"}),
        )
    else:
        monkeypatch.setattr(enforcing_json_schema, "render_pattern", lambda text: "")
    outcome = _compile(candidate, support.request(_SPECIMEN, tmp_path))
    failure = _refused(outcome, "SEMANTIC_DIVERGENCE", "P11.rendering", tmp_path)
    assert failure.first_divergence_report["path"].startswith("$")


# --- the candidate authority -------------------------------------------------------------------


@pytest.mark.parametrize("gate", [None, "", support.GATE.replace("@1", "@2"), "true"])
def test_only_the_exact_gate_reads_the_candidate(store, gate):
    with pytest.raises(InvalidRequest):
        structural_candidate(
            gate=gate, authority_root=store[0], candidate_revision=store[1]
        )


@pytest.mark.parametrize("revision", [None, "HEAD", "main", "a" * 39, "A" * 40])
def test_only_an_exact_revision_is_read(store, revision):
    with pytest.raises(InvalidRequest):
        structural_candidate(
            gate=support.GATE, authority_root=store[0], candidate_revision=revision
        )


def test_the_working_tree_is_never_read(tmp_path):
    revision = support.commit_candidate(tmp_path, support.candidate_files())
    for path in (tmp_path / "semantics").iterdir():
        path.write_text("tampered: true\n")
    read = structural_candidate(
        gate=support.GATE, authority_root=tmp_path, candidate_revision=revision
    )
    assert read.binding["id"] == support.BINDING
    with pytest.raises(UnresolvedReference):
        structural_candidate(
            gate=support.GATE, authority_root=tmp_path, candidate_revision="0" * 40
        )


def _without_v2() -> bytes:
    """A revision before v3.63.0: its catalog holds @1 alone."""
    return Path("authority/replay/218057b0/binding_catalog.yaml").read_bytes()


@pytest.mark.parametrize(
    ("changes", "error"),
    [
        ({"binding_catalog.yaml": _without_v2}, TargetBindingMissing),
        (
            {
                "binding_catalog.yaml": lambda: (
                    support.candidate_catalog() + b"\nbindings: []\n"
                )
            },
            InvalidSpec,
        ),
        (
            {
                "binding_catalog.yaml": lambda: support.candidate_catalog().replace(
                    b"    unique_items: uniqueItems\n", b""
                )
            },
            InvalidTargetBinding,
        ),
        (
            {
                "structural_requirements_ir.schema.yaml": lambda: (
                    support.SCHEMA_PATH.read_bytes().replace(
                        b"    unique_items: true, the only value.",
                        b"    distinct: true.",
                    )
                )
            },
            UnknownSemanticOperator,
        ),
        (
            {
                "structural_requirements_ir.schema.yaml": lambda: (
                    support.SCHEMA_PATH.read_bytes() + b"since: 2026-12-23\n"
                )
            },
            InvalidSpec,
        ),
        (
            {
                "structural_requirements_ir.schema.yaml": lambda: (
                    support.SCHEMA_PATH.read_bytes().replace(
                        b"Holds iff the value equals the scalar.",
                        b"Holds iff the value is not the scalar.",
                    )
                )
            },
            UnknownSemanticOperator,
        ),
    ],
)
def test_a_candidate_that_is_not_the_implemented_one_is_refused(
    tmp_path, changes, error
):
    files = support.candidate_files()
    for name, content in changes.items():
        before = files[f"semantics/{name}"]
        files[f"semantics/{name}"] = content()
        assert files[f"semantics/{name}"] != before
    revision = support.commit_candidate(tmp_path, files)
    with pytest.raises(error):
        structural_candidate(
            gate=support.GATE, authority_root=tmp_path, candidate_revision=revision
        )


def test_another_catalog_may_differ_at_the_candidate_revision(tmp_path):
    """Unlike the ImplementationIR candidate, this one does not read the technology catalog."""
    files = support.candidate_files()
    files["semantics/technology_capabilities.yaml"] = b"entirely: different\n"
    revision = support.commit_candidate(tmp_path, files)
    read = structural_candidate(
        gate=support.GATE, authority_root=tmp_path, candidate_revision=revision
    )
    assert [c["catalog"] for c in read.label["candidate_catalogs"]] == [
        "semantics/structural_requirements_ir.schema.yaml",
        "semantics/binding_catalog.yaml",
    ]


def test_a_registry_file_can_neither_name_the_target_nor_shadow_the_binding(
    tmp_path, candidate
):
    entry = {
        "id": support.BINDING,
        "source_ir": "l9.structural-requirements-ir/v1",
        "target_ir": "l9.json-schema-ir/v1",
        "target": "json-schema-enforcing",
    }
    path = tmp_path / "bindings.yaml"
    document = {"schema": "l9.semantic-compiler-local-bindings/v1", "bindings": [entry]}
    path.write_text(yaml.safe_dump(document))
    with pytest.raises(InvalidProfile, match="unsupported target"):
        SemanticCompiler(bindings_path=path)
    entry["target"] = "json-schema"
    path.write_text(yaml.safe_dump(document))
    with pytest.raises(InvalidProfile, match="already defined"):
        SemanticCompiler(bindings_path=path, structural_candidate=candidate)


def test_the_readme_does_not_claim_that_json_schema_is_read_back_as_semantics():
    text = Path("README.md").read_text()
    assert "JSON-Schema targets back to semantics" not in text
    assert "docs/adr/0018-enforcing-json-schema.md" in text
    for flag in (
        "--pending-admission-gate",
        "--candidate-authority-root",
        "--candidate-authority-revision",
    ):
        assert flag in text


def test_no_source_module_names_a_candidate_revision():
    """The candidate moves until it is admitted; a revision is an input, never code."""
    package = Path("src/l9_semantic_compiler")
    for name in (
        "engine/structural_candidate.py",
        "passes/structural_requirements.py",
        "passes/enforcing_json_schema.py",
        "passes/enforcement_witness.py",
    ):
        text = (package / name).read_text()
        words = "".join(c if c in "0123456789abcdef" else " " for c in text).split()
        assert not [word for word in words if len(word) == 40]


# --- without the gate --------------------------------------------------------------------------


def test_without_the_gate_nothing_changes(tmp_path, candidate):
    """The default compiler refuses the source, does not know the binding, and labels nothing."""
    assert support.BINDING not in SemanticCompiler().bindings.bindings
    outcome = _compile(None, support.request(_SPECIMEN, tmp_path))
    failure = _refused(outcome, "INVALID_SPEC", "P1.contract_validation", tmp_path)
    assert failure.diagnostic_coordinates["message"] == (
        "unsupported semantic spec schema: l9.structural-requirements-ir/v1"
    )
    source = Path("examples/semantic-spec.yaml")
    outputs = [
        {
            "id": "data",
            "path": "data.txt",
            "target_ir_contract": "l9.target-ir/json@1",
            "binding_chain": ["json/v1"],
        }
    ]
    result = _compile(None, support.request(source, tmp_path, outputs=outputs))
    text = json.dumps([result.receipt.governing_coordinates, result.provenance])
    assert "pending_admission" not in text
    report = result.receipt.verification_basis["semantic_equivalence"]
    assert "enforcement_self_check" not in report
    assert report["reference_source"] == "producer_reference_interpreter"


# --- the command line --------------------------------------------------------------------------


def _cli(tmp_path: Path, capsys, request: dict, *flags: str) -> tuple[int, dict]:
    path = tmp_path / "request.yaml"
    path.write_text(yaml.safe_dump(request))
    code = main(["compile", str(path), *flags])
    return code, yaml.safe_load(capsys.readouterr().out)


def test_the_compile_command_reaches_the_candidate_only_through_its_flags(
    tmp_path, capsys, store
):
    request = support.request(_SPECIMEN, tmp_path / "out")
    root = ("--candidate-authority-root", str(store[0]))
    revision = ("--candidate-authority-revision", store[1])
    gate = ("--pending-admission-gate", support.GATE)
    code, report = _cli(tmp_path, capsys, request, *gate, *root, *revision)
    assert (code, report["status"]) == (0, "succeeded")
    assert report["provenance"]["pending_admission"]["admitted"] is False
    assert (tmp_path / "out/contract.schema.json").is_file()
    for flags in (
        (*root, *revision),
        (*gate, *root),
        (*gate, *revision),
        ("--pending-admission-gate", "x", *root, *revision),
    ):
        code, report = _cli(tmp_path, capsys, request, *flags)
        assert code == 2
        assert report["typed_failure"] == _ERROR + "INVALID_REQUEST", flags
    code, report = _cli(tmp_path, capsys, request)
    assert (code, report["typed_failure"]) == (2, _ERROR + "INVALID_SPEC")

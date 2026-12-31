"""The dependency conformance closure (docs/adr/0014), compiled through the real CLI.

The synthetic product and its throwaway profile owner are ``tests/synthetic_dependency_product.py``.
These tests check what the compiler emits and refuses. ``tests/test_dependency_closure_runner.py``
loads and executes the same closures with l9-conformance.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
import synthetic_dependency_product as sdp
import yaml
from test_product import _canonical_authority_store

from l9_semantic_compiler.cli import main
from l9_semantic_compiler.engine.canonical import digest
from l9_semantic_compiler.passes.dependency_subject import SUBJECT_MANIFEST_SCHEMA
from l9_semantic_compiler.product.compiler import verify_package_build

ERROR = "l9.semantic-compiler.error/"
NODE_KEYS = {
    "artifact_dir",
    "artifact_manifest",
    "artifact_manifest_digest",
    "driver_factory",
}


@pytest.fixture(scope="module")
def store(tmp_path_factory) -> Path:
    return _canonical_authority_store(tmp_path_factory.mktemp("authority"))


def _build(product: sdp.Product, store: Path, out: Path, *extra: str) -> list[str]:
    return [
        "birth-closure",
        *product.inputs(),
        "--authority-lock",
        str(product.root / "semantics.lock.yaml"),
        "--contract-catalog",
        str(product.root / "contracts/compiler-core.yaml"),
        "--authority-root",
        str(store),
        "--output-dir",
        str(out),
        *extra,
    ]


def _cli(capsys, argv: list[str]) -> tuple[int, dict[str, Any]]:
    capsys.readouterr()
    code = main(argv)
    return code, yaml.safe_load(capsys.readouterr().out)


def _closure(capsys, product, store, out, *extra: str) -> dict[str, Any]:
    code, report = _cli(
        capsys,
        _build(product, store, out, "--source-revision", product.commit, *extra),
    )
    assert code == 0, yaml.safe_dump(report)
    assert report["status"] == "closure_compiled"
    return json.loads((out / "conformance/closure.json").read_text())


def _refusals(
    capsys, product, store, out, *extra: str, revision: str | None = ""
) -> set[tuple[str, str, str]]:
    revision = product.commit if revision == "" else revision
    supplied = ("--source-revision", revision) if revision is not None else ()
    code, report = _cli(capsys, _build(product, store, out, *supplied, *extra))
    assert code == 2, report
    assert report["typed_failure"] == ERROR + "UNSATISFIED_PRECONDITION"
    # A refused run leaves no closure behind.
    assert not (out / "conformance").exists() and not (out / "birth-package").exists()
    return {
        (r["stage"], r["code"], r["field"]) for r in report["diagnostics"]["refusals"]
    }


def _tree(root: Path) -> dict[str, bytes]:
    return {
        p.relative_to(root).as_posix(): p.read_bytes()
        for p in sorted(root.rglob("*"))
        if p.is_file()
    }


def _case(document: dict[str, Any], case_id: str) -> dict[str, Any]:
    (case,) = [c for c in document["fixture_cases"] if c["id"] == case_id]
    return case


RESUMES = "tally.resumes_from_an_earlier_total"


# ── what is emitted ──────────────────────────────────────────────────────────


def test_the_closure_has_exactly_the_v3_form_and_every_digest_holds(
    tmp_path, capsys, store
):
    product = sdp.write_product(tmp_path, store)
    out = tmp_path / "out"
    closure = _closure(capsys, product, store, out)
    base = out / "conformance"
    assert closure["schema"] == "l9.conformance-closure/v3"
    assert set(closure) == {
        "schema",
        "product_ref",
        "ir",
        "ir_digest",
        "fixture_ir",
        "fixture_ir_digest",
        "suite_dir",
        "suite_files",
        "suite_binding",
        "source_revision",
        "profile_refs",
        "authority_revision",
        "authority_status",
        "schema_binding",
        "product_manifest_closure_digest",
        "compiler",
        "subject",
        "package",
        "consumed_packages",
        "fixture_case_sets",
    }
    assert closure["subject"]["archetype_ref"] == sdp.ARCHETYPE
    assert closure["package"] == {
        "dir": "package",
        "manifest_digest": digest(verify_package_build(base / "package")),
    }
    assert closure["consumed_packages"] == []
    assert not NODE_KEYS & set(closure)
    assert not (base / "node").exists()
    assert closure["suite_binding"] == "local-call/v2"
    assert (
        closure["source_revision"]
        == f"Quantum-L9/l9-semantic-compiler@{product.commit}"
    )
    assert sdp.sha256((base / closure["ir"]).read_bytes()) == closure["ir_digest"]
    (table,) = closure["suite_files"]
    assert [p.name for p in (base / "suite").iterdir()] == [table["path"]]
    assert sdp.sha256((base / "suite" / table["path"]).read_bytes()) == table["sha256"]
    raw = (base / closure["subject"]["manifest"]).read_bytes()
    assert sdp.sha256(raw) == closure["subject"]["manifest_digest"]
    assert closure["fixture_case_sets"] == [
        {
            "profile_ref": sdp.PROFILE,
            "fixture_case_ref": sdp.FIXTURE_REF,
            "fixture_case_digest": sdp.sha256(
                (product.root / "conformance/fixture-cases.yaml").read_bytes()
            ),
        }
    ]
    fixture_ir = json.loads((base / "fixture-ir.json").read_text())
    schemas = closure["schema_binding"]["schemas"]
    assert set(schemas) == {"conformance_ir", "fixture_ir"}
    assert schemas["fixture_ir"]["ref"] == fixture_ir["schema"]
    assert fixture_ir["interface_surface"]["actions"] == []


def test_a_v2_fixture_document_binds_the_v2_schema(tmp_path, capsys, store):
    def edit(document):
        document["schema"] = "l9.fixture-ir/v2"

    product = sdp.write_product(tmp_path, store, fixture=edit)
    closure = _closure(capsys, product, store, tmp_path / "out")
    schemas = closure["schema_binding"]["schemas"]
    assert schemas["fixture_ir"]["ref"] == "l9.fixture-ir/v2"
    assert set(schemas) == {"conformance_ir", "fixture_ir"}


def test_every_shipped_file_is_accounted_for_by_origin(tmp_path, capsys, store):
    product = sdp.write_product(tmp_path, store)
    out = tmp_path / "out"
    _closure(capsys, product, store, out)
    base = out / "conformance"
    manifest = yaml.safe_load((base / "subject-manifest.yaml").read_text())
    subject = _tree(base / "subject")
    assert manifest["schema"] == SUBJECT_MANIFEST_SCHEMA
    assert manifest["packages"] == [sdp.PACKAGE] and manifest["source_path"] == "src"
    assert {f["path"]: f["sha256"] for f in manifest["files"]} == {
        path: sdp.sha256(raw) for path, raw in subject.items()
    }
    evidence = json.loads((base / "subject-evidence.json").read_text())
    assert evidence["status"] == "compiler_owned_not_admitted"
    assert {f["path"]: f["origin"] for f in evidence["files"]} == {
        f"{sdp.PACKAGE}/__init__.py": "compiler_generated",
        f"{sdp.PACKAGE}/api.py": "product_authored",
        f"{sdp.PACKAGE}/core/__init__.py": "product_authored",
        f"{sdp.PACKAGE}/core/service.py": "product_authored",
        f"{sdp.PACKAGE}/py.typed": "compiler_generated",
    }
    assert {f["sha256"] for f in evidence["files"]} == {
        f["sha256"] for f in manifest["files"]
    }
    # What the package build made and the importable subject does not hold, and what lies beside
    # the source and does not ship, are both named.
    assert [f["path"] for f in evidence["generated_outside_subject"]] == [
        "pyproject.toml"
    ]
    assert evidence["source_outside_declared_layout"] == [
        {
            "source_path": f"src/{sdp.PACKAGE}/notes.txt",
            "sha256": sdp.sha256(
                (product.root / f"src/{sdp.PACKAGE}/notes.txt").read_bytes()
            ),
            "reason": "data_file_not_in_declared_layout",
        }
    ]
    package = verify_package_build(base / "package")
    for entry in package["emission"]["artifacts"]:
        if entry["path"].startswith("src/"):
            assert (
                sdp.sha256(subject[entry["path"].removeprefix("src/")])
                == entry["digest"]
            )
    # Product bytes are read, never written.
    assert not (product.root / f"src/{sdp.PACKAGE}/__init__.py").exists()
    committed = [f for f in evidence["files"] if f["origin"] == "product_authored"]
    assert {f["provenance"] for f in committed} == {"product_authored_source"}


SERVICE = f"src/{sdp.PACKAGE}/core/service.py"
DIFFERS = ("subject", "source_differs_from_revision")
UNKNOWN_COMMIT = ("inputs", "source_revision_commit_unknown", "--source-revision")
NOT_NAMED = ("inputs", "source_revision_repository_not_named", "--source-revision")


def _at(product: sdp.Product, commit: str) -> sdp.Product:
    return replace(product, commit=commit)


def _add_module(root: Path) -> str:
    path = f"src/{sdp.PACKAGE}/core/late.py"
    (root / path).write_text("VALUE = 1\n")
    return path


def test_a_closure_never_names_a_commit_it_is_not_the_source_of(
    tmp_path, capsys, store
):
    """F-231-1: the subject's product files are exactly those of ``--source-revision``."""
    product = sdp.write_product(tmp_path, store)
    out = tmp_path / "out"
    service = product.root / SERVICE
    service.write_text(service.read_text() + "\n\nCHANGED = True\n")
    late = _add_module(product.root)
    both = {(*DIFFERS, SERVICE), (*DIFFERS, late)}

    # Modified and added, never committed.
    assert _refusals(capsys, product, store, out) == both
    current = _at(product, sdp.commit(product.root))
    # An older commit of the same checkout, then a commit nobody made.
    assert _refusals(capsys, product, store, out) == both
    assert _refusals(capsys, _at(product, "0" * 40), store, out) == {UNKNOWN_COMMIT}
    assert not out.exists()
    _closure(capsys, current, store, out)

    # A module the commit holds and the working tree lost.
    (product.root / late).unlink()
    assert _refusals(capsys, current, store, tmp_path / "lost") == {(*DIFFERS, late)}


def test_an_older_commit_with_the_same_source_is_its_source(tmp_path, capsys, store):
    product = sdp.write_product(tmp_path, store)
    (product.root / "NOTES.md").write_text("not source\n")
    assert sdp.commit(product.root) != product.commit
    closure = _closure(capsys, product, store, tmp_path / "out")
    assert closure["source_revision"] == f"{product.repository_id}@{product.commit}"


def test_a_source_that_is_no_checkout_has_no_revision(tmp_path, capsys, store):
    product = sdp.write_product(tmp_path, store)
    shutil.rmtree(product.root / ".git")
    assert _refusals(capsys, product, store, tmp_path / "out") == {UNKNOWN_COMMIT}


ENCLOSING = "Quantum-L9/example-payloads"
SUBTREE = "payloads/product"


def _factory_checkout(tmp_path: Path, product: sdp.Product) -> sdp.Product:
    """The payload as one directory of a larger repository, in the scratch checkout the factory
    hands the engine: a commit holding that directory's tree alone, beside the fetched real commit
    (l9-repo-template ``product_resolution._materialize_subtree``)."""
    outer = tmp_path / "outer"
    shutil.copytree(
        product.root, outer / SUBTREE, ignore=shutil.ignore_patterns(".git")
    )
    payload = sdp.commit(outer)
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    sdp.git(scratch, "init", "-q")
    sdp.git(scratch, "fetch", "-q", "--no-tags", "--depth=1", str(outer), payload)
    tree = sdp.git(scratch, "rev-parse", f"{payload}:{SUBTREE}")
    made = sdp.git(scratch, "commit-tree", tree, "-m", "engine source")
    sdp.git(scratch, "checkout", "-q", "--detach", made)
    return replace(product, root=scratch, commit=payload)


def test_a_payload_commit_is_named_with_its_own_repository_and_subfolder(
    tmp_path, capsys, store
):
    payload = _factory_checkout(tmp_path, sdp.write_product(tmp_path, store))
    # The enclosing repository's commit is never printed under the product's id.
    for claimed in (payload.commit, f"{payload.repository_id}@{payload.commit}"):
        assert _refusals(
            capsys, _at(payload, claimed), store, tmp_path / "refused"
        ) == {NOT_NAMED}

    named = _at(payload, f"{ENCLOSING}@{payload.commit}")
    out = tmp_path / "out"
    closure = _closure(capsys, named, store, out)
    base = out / "conformance"
    manifest = yaml.safe_load((base / "subject-manifest.yaml").read_text())
    evidence = json.loads((base / "subject-evidence.json").read_text())
    for document in (closure, manifest, evidence):
        assert document["source_revision"] == named.commit
    assert manifest["source_path"] == f"{SUBTREE}/src"
    assert evidence["source_subtree"] == SUBTREE

    # The scratch checkout is judged against that commit's bytes, not trusted.
    (payload.root / SERVICE).write_text("class TallyService: ...\n")
    assert _refusals(capsys, named, store, tmp_path / "edited") == {(*DIFFERS, SERVICE)}


def test_a_payload_at_the_top_of_another_repository_is_named_by_it(
    tmp_path, capsys, store
):
    product = sdp.write_product(tmp_path, store)
    named = _at(product, f"{ENCLOSING}@{product.commit}")
    closure = _closure(capsys, named, store, tmp_path / "out")
    assert closure["source_revision"] == named.commit


def test_the_case_table_states_the_declared_cases_and_nothing_else(
    tmp_path, capsys, store
):
    product = sdp.write_product(tmp_path, store)
    out = tmp_path / "out"
    closure = _closure(capsys, product, store, out)
    table = json.loads((out / "conformance/suite/l9_local_call_cases.json").read_text())
    assert table["surfaces"] == {"tally": f"{sdp.PACKAGE}.api:tally"}
    assert table["call_convention"] == "single_mapping_argument"
    assert table["closure_digest"] == closure["product_manifest_closure_digest"]
    cases = {c["id"]: c for c in table["cases"]}
    assert set(cases) == {RESUMES, "W-SUM", "W-REJECT"}
    resumes = cases[RESUMES]
    assert resumes["setup"] == [
        {
            "id": "first",
            "surface": "tally",
            "request": {"entries": [4]},
            "precondition": {"outcome": "ok"},
        }
    ]
    assert [c["id"] for c in resumes["calls"]] == ["second", "whole"]
    assert resumes["calls"][0]["request"]["prior"] == {
        "$from": {"step": "first", "path": "total"}
    }
    assert resumes["assertions"][1]["operand"] == {
        "$observed": {"step": "whole", "path": "total"}
    }
    # The negative witness asserts a typed result value.
    assert [
        (a["path"], a["predicate"], a.get("operand"))
        for a in cases["W-REJECT"]["assertions"]
    ] == [
        ("outcome", "equals", "rejected"),
        ("reason", "equals", "entries_not_whole_numbers"),
        ("total", "is_absent", None),
    ]


def test_every_obligation_of_the_bound_profile_is_in_the_conformance_ir(
    tmp_path, capsys, store
):
    product = sdp.write_product(tmp_path, store)
    out = tmp_path / "out"
    _closure(capsys, product, store, out)
    ir = json.loads((out / "conformance/conformance-ir.json").read_text())
    assert product.catalog is not None
    profile = yaml.safe_load((product.catalog / sdp.PROFILE_PATH).read_text())
    governed = {tuple(o["governing_refs"]): o for o in ir["obligations"]}
    for obligation in profile["obligations"]:
        derived = governed[(obligation["law_ref"],)]
        assert derived["verification_class"] == obligation["verification_class"]
        assert derived["observable_semantics"] == obligation["statement"]
    # Nothing beyond the profile and the product's own law, and no replay claim for the rest.
    assert set(governed) == {(o["law_ref"],) for o in profile["obligations"]}
    for ref in sdp.PROFILE_LAWS:
        assert governed[(ref,)]["disposition"] == "unresolved"
        assert "execution_plan" not in governed[(ref,)]
    for law in sdp.LAWS:
        assert governed[(law,)]["disposition"] == "executable"
    index = json.loads((out / "conformance/fixture-ir.json").read_text())["law_index"]
    sources = {law["law_ref"]: law["source"]["artifact"] for law in index}
    assert {sources[ref] for ref in sdp.PROFILE_LAWS} == {sdp.PROFILE}
    assert {sources[ref] for ref in sdp.LAWS} == {sdp.INVARIANTS_REF}


@pytest.mark.parametrize("value", [7, True, "x", {"id": "tally"}, ["tally"], [None]])
def test_surfaces_that_are_no_list_of_mappings_are_a_refusal(
    tmp_path, capsys, store, value
):
    """The manifest gate refuses the product as well; this says which field is wrong."""

    def topology(t: dict[str, Any]) -> None:
        surfaces = t["interfaces"]["public_programmatic_surfaces"]
        t["interfaces"]["public_programmatic_surfaces"] = (
            [*surfaces, *value] if isinstance(value, list) else value
        )

    product = sdp.write_product(tmp_path, store, topology=topology)
    codes = {code for _, code, _ in _refusals(capsys, product, store, tmp_path / "out")}
    assert "public_surface_malformed" in codes


def test_two_runs_are_byte_identical(tmp_path, capsys, store):
    product = sdp.write_product(tmp_path, store)
    for name in ("a", "b"):
        _closure(capsys, product, store, tmp_path / name)
    assert _tree(tmp_path / "a") == _tree(tmp_path / "b")
    # A rerun into the same directory leaves the same tree.
    _closure(capsys, product, store, tmp_path / "a")
    assert _tree(tmp_path / "a") == _tree(tmp_path / "b")
    # An equal product at another path compiles to the same bytes: no location enters a closure.
    other = sdp.write_product(tmp_path / "elsewhere", store)
    assert other.commit == product.commit
    _closure(capsys, other, store, tmp_path / "c")
    assert _tree(tmp_path / "c") == _tree(tmp_path / "b")


def test_a_product_that_binds_no_profile_declares_no_set(tmp_path, capsys, store):
    product = sdp.write_product(tmp_path, store, bind_profile=False)
    closure = _closure(capsys, product, store, tmp_path / "out")
    assert closure["profile_refs"] == [] and closure["fixture_case_sets"] == []


# ── what stays unresolved ────────────────────────────────────────────────────


def _parallel(case):
    case["when"]["mode"] = "parallel"
    case["given"]["steps"] = []
    for step in case["when"]["steps"]:
        step["request"] = {"entries": [1]}


def _context(case):
    case["when"]["steps"][0]["context"] = {"tenant_ref": "t", "principal_ref": "p"}


def _result_contract(case):
    case["expect"]["assertions"][0].update(
        predicate="result_contract_is", operand=sdp.SURFACE["contract_ref"]
    )


def _observation(case):
    case["expect"]["observations"] = [
        {"id": "o", "kind": "interface_action", "operation": "tally", "request": {}}
    ]


def _no_operand(case):
    case["expect"]["assertions"][0].pop("operand")


@pytest.mark.parametrize(
    ("edit", "reason"),
    [
        (_no_operand, "local_call_operand_not_declared"),
        (_parallel, "local_call_has_no_parallel_group"),
        (_context, "local_call_has_no_invocation_context"),
        (_result_contract, "local_call_has_no_result_contract_or_group"),
        (_observation, "local_call_has_no_observation_surface"),
    ],
)
def test_a_case_the_table_cannot_state_is_unresolved_in_every_layer(
    tmp_path, capsys, store, edit, reason
):
    product = sdp.write_product(
        tmp_path, store, fixture=lambda d: edit(_case(d, RESUMES))
    )
    out = tmp_path / "out"
    _closure(capsys, product, store, out)
    base = out / "conformance"
    table = json.loads((base / "suite/l9_local_call_cases.json").read_text())
    (row,) = [c for c in table["cases"] if c["id"] == RESUMES]
    assert row == {
        "id": RESUMES,
        "disposition": "unresolved",
        "blocked_by": [reason],
        "source_law_refs": ["TALLY-RESUME-001", "TALLY-SUM-001"],
    }
    fixture_ir = json.loads((base / "fixture-ir.json").read_text())
    assert _case(fixture_ir, RESUMES)["blocked_by"] == [reason]
    assert [u["case_ref"] for u in fixture_ir["unresolved"]] == [RESUMES]
    ir = json.loads((base / "conformance-ir.json").read_text())
    dispositions = {o["governing_refs"][0]: o["disposition"] for o in ir["obligations"]}
    # Every law the case witnesses is unresolved, W-SUM's passing case notwithstanding.
    assert dispositions["TALLY-RESUME-001"] == "unresolved"
    assert dispositions["TALLY-SUM-001"] == "unresolved"
    assert dispositions["TALLY-REJECT-001"] == "executable"


def test_a_declared_harness_control_is_known_and_its_case_unresolved(
    tmp_path, capsys, store
):
    """A harness surface is optional for a dependency; declared, it is read and never driven."""
    ref = "urn:synthetic:tally:harness:Surface:1.0"
    surface = {
        "schema": "l9.harness-surface/v1",
        "owner": "Quantum-L9/l9-semantic-compiler",
        "revision": ref,
        "product_ref": "l9.semantic-compiler",
        "harness_controls": [
            {
                "control_ref": "tally.clock",
                "kind": "clock",
                "contract_ref": sdp.SURFACE["contract_ref"],
                "implementation_ref": f"src/{sdp.PACKAGE}/api.py::tally",
            }
        ],
        "harness_observations": [],
    }
    raw = yaml.safe_dump(surface, sort_keys=False).encode()

    def source(root: Path) -> None:
        (root / "harness-surface.yaml").write_bytes(raw)

    def topology(document):
        document["conformance"]["harness_surface_ref"] = {
            "ref": ref,
            "digest": sdp.sha256(raw),
        }

    def repository(document):
        document["source_surfaces"]["authoritative"]["conformance"].append(
            {"path": "harness-surface.yaml", "coordinate": ref}
        )

    def fixture(document):
        step = _case(document, RESUMES)["given"]["steps"][0]
        step.update(kind="harness_control", operation="tally.clock")
        call = _case(document, RESUMES)["when"]["steps"][0]
        call["request"].pop("prior")

    product = sdp.write_product(
        tmp_path,
        store,
        source=source,
        topology=topology,
        repository=repository,
        fixture=fixture,
    )
    out = tmp_path / "out"
    closure = _closure(capsys, product, store, out)
    assert "harness_surface" not in closure["schema_binding"]["schemas"]
    table = json.loads((out / "conformance/suite/l9_local_call_cases.json").read_text())
    (row,) = [c for c in table["cases"] if c["id"] == RESUMES]
    assert row["blocked_by"] == ["local_call_has_no_harness_control"]


def _coverage(tmp_path, capsys, store, witnesses, **edits) -> dict[str, Any]:
    def workflow(document):
        document["validation"]["witnesses"] = witnesses

    product = sdp.write_product(tmp_path, store, workflow=workflow, **edits)
    out = tmp_path / "out"
    _closure(capsys, product, store, out)
    requirements = json.loads((out / "birth-requirements.json").read_text())
    return requirements["conformance"]["declared_witnesses"]


def _unresolved(coverage: dict[str, Any]) -> dict[str, list[str]]:
    return {u["witness_ref"]: u["reasons"] for u in coverage["unresolved"]}


def test_a_workflow_witness_no_fixture_carries_is_reported_never_dropped(
    tmp_path, capsys, store
):
    prose = {"id": "W-PROSE", "given": "Some state.", "expect": "Some outcome."}
    carried = {"id": "W-SUM", "given": "Entries.", "expect": "Their sum."}
    coverage = _coverage(tmp_path, capsys, store, [prose, carried])
    assert coverage["carried"] == {"W-SUM": ["W-SUM"]}
    unresolved = _unresolved(coverage)
    assert set(unresolved) == {"W-PROSE"}
    assert "witness_expected_result_not_declared" in unresolved["W-PROSE"]


def test_a_witness_is_carried_only_by_an_executable_case_that_states_it(
    tmp_path, capsys, store
):
    """F-231-4: sharing an id with a case carries nothing."""
    declared = yaml.safe_load(
        (sdp.FIXTURE / "conformance/fixture-cases.yaml").read_text()
    )["witnesses"]
    same, other = (dict(w) for w in declared)
    other["expected"] = [{"path": "total", "predicate": "equals", "operand": 999}]
    blocked = {"id": RESUMES, "given": "An earlier total.", "expect": "It is added."}
    # A witness that declares its input and cites nothing is still compared by that input.
    partial = {
        "id": "W-PARTIAL",
        "input": {"operation": "tally", "request": {"entries": [100]}},
    }

    def fixture(document):
        _context(_case(document, RESUMES))
        document["fixture_cases"][0]["provenance"]["derivation_ref"] = (
            "witness:W-PARTIAL"
        )

    coverage = _coverage(
        tmp_path, capsys, store, [same, other, blocked, partial], fixture=fixture
    )
    assert coverage["carried"] == {"W-SUM": ["W-SUM"]}
    assert _unresolved(coverage) == {
        "W-REJECT": ["witness_case_differs_from_its_declaration"],
        "W-PARTIAL": ["witness_case_differs_from_its_declaration"],
        RESUMES: ["witness_case_unresolved"],
    }


def test_the_foundation_gap_is_recorded_beside_the_closure(tmp_path, capsys, store):
    product = sdp.write_product(tmp_path, store)
    out = tmp_path / "out"
    _closure(capsys, product, store, out)
    requirements = json.loads((out / "birth-requirements.json").read_text())
    (gap,) = requirements["conformance"]["unknowns"]
    assert gap["code"] == "fixture_ir_states_no_programmatic_surface"
    assert gap["owner"] == "Quantum-L9/.github"


# ── what is refused ──────────────────────────────────────────────────────────


def _set(path: tuple[str, ...], value: Any):
    def edit(document):
        for key in path[:-1]:
            document = document[key]
        document[path[-1]] = value

    return edit


@pytest.mark.parametrize(
    ("edit", "expected"),
    [
        (
            lambda d: d.pop("local_call_surfaces"),
            ("fixtures", "local_call_surfaces_not_declared", "local_call_surfaces"),
        ),
        (
            _set(("local_call_surfaces", "other"), "synthetic_tally.api:tally"),
            (
                "fixtures",
                "local_call_binding_names_no_public_surface",
                "local_call_surfaces.other",
            ),
        ),
        (
            _set(("local_call_surfaces", "tally"), "synthetic_tally.api"),
            (
                "fixtures",
                "local_call_binding_target_malformed",
                "local_call_surfaces.tally",
            ),
        ),
        (
            _set(("local_call_surfaces", "tally"), "json:loads"),
            (
                "subject",
                "local_call_binding_outside_subject",
                "local_call_surfaces.tally",
            ),
        ),
        (
            _set(("local_call_surfaces", "tally"), "synthetic_tally.api:missing"),
            (
                "subject",
                "local_call_callable_not_defined",
                "local_call_surfaces.tally",
            ),
        ),
        (
            lambda d: d["witnesses"][0].pop("expected"),
            ("fixtures", "declared_witness_unresolved", "witnesses(W-SUM)"),
        ),
        (
            lambda d: d["law_index"][0].update(statement="Another law."),
            ("fixtures", "derived_block_differs", "law_index[0].statement"),
        ),
    ],
    ids=[
        "no-binding",
        "unknown-surface",
        "malformed-target",
        "outside-subject",
        "undefined-callable",
        "under-declared-witness",
        "restated-law",
    ],
)
def test_a_defective_fixture_document_is_refused(
    tmp_path, capsys, store, edit, expected
):
    product = sdp.write_product(tmp_path, store, fixture=edit)
    assert _refusals(capsys, product, store, tmp_path / "out") == {expected}


@pytest.mark.parametrize("revision", ["6fa635d", "not a repository@" + "0" * 40])
def test_a_source_revision_that_is_no_coordinate_is_refused(
    tmp_path, capsys, store, revision
):
    product = sdp.write_product(tmp_path, store)
    assert _refusals(capsys, product, store, tmp_path / "out", revision=revision) == {
        ("inputs", "source_revision_not_a_source_coordinate", "--source-revision")
    }


def test_a_declared_package_without_its_initializer_is_refused(tmp_path, capsys, store):
    """A package nothing imports: only the subject finds that its initializer is missing."""

    def repository(document):
        build = document["packaging"]["build_system"]
        build["packages"] = [*build["packages"], f"{sdp.PACKAGE}.extra"]

    product = sdp.write_product(tmp_path, store, repository=repository)
    assert _refusals(capsys, product, store, tmp_path / "out") == {
        (
            "subject",
            "residual_source_missing",
            f"src/{sdp.PACKAGE}/extra/__init__.py",
        )
    }


def test_an_omitted_source_revision_is_refused(tmp_path, capsys, store):
    product = sdp.write_product(tmp_path, store)
    assert _refusals(capsys, product, store, tmp_path / "out", revision=None) == {
        ("inputs", "source_revision_not_supplied", "--source-revision")
    }


def _write(relative: str, text: str):
    def edit(root: Path) -> None:
        (root / relative).write_text(text)

    return edit


def _link(root: Path) -> None:
    (root / f"src/{sdp.PACKAGE}/core/linked.py").symlink_to("service.py")


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        (
            _write(f"src/{sdp.PACKAGE}/__init__.py", "from .api import tally\n"),
            (
                "subject",
                "generated_path_holds_other_source",
                f"src/{sdp.PACKAGE}/__init__.py",
            ),
        ),
        (
            # The package build follows the bound source's imports, so it refuses this first.
            lambda root: (root / f"src/{sdp.PACKAGE}/core/__init__.py").unlink(),
            (
                "package",
                "l9.semantic-compiler.error/UNRESOLVED_REFERENCE",
                "package-build",
            ),
        ),
        (
            _link,
            ("subject", "subject_symlink", f"src/{sdp.PACKAGE}/core/linked.py"),
        ),
    ],
    ids=["generated-path-taken", "missing-initializer", "symlink"],
)
def test_a_subject_that_is_not_exactly_what_ships_is_refused(
    tmp_path, capsys, store, source, expected
):
    product = sdp.write_product(tmp_path, store, source=source)
    assert _refusals(capsys, product, store, tmp_path / "out") == {expected}


def test_the_generated_file_installed_in_the_source_is_accepted(
    tmp_path, capsys, store
):
    product = sdp.write_product(tmp_path, store)
    _closure(capsys, product, store, tmp_path / "before")
    relative = f"src/{sdp.PACKAGE}/__init__.py"
    shutil.copy(
        tmp_path / "before/conformance/package" / relative, product.root / relative
    )
    # The generated module names the ImplementationIR digest, which a realized root moves, so the
    # installed file is this build's own only once it is committed with the source.
    product.commit = sdp.commit(product.root)
    _closure(capsys, product, store, tmp_path / "after")
    evidence = json.loads(
        (tmp_path / "after/conformance/subject-evidence.json").read_text()
    )
    assert evidence["files"][0]["origin"] == "compiler_generated"


def test_a_declared_interface_action_is_refused_not_dropped(tmp_path, capsys, store):
    def topology(document):
        original = yaml.safe_load((sdp.ROOT / "product-topology.yaml").read_text())
        document["interfaces"]["actions"] = original["interfaces"]["actions"]

    product = sdp.write_product(tmp_path, store, topology=topology)
    assert (
        "conformance",
        "interface_actions_not_expressible",
        "interfaces.actions",
    ) in _refusals(capsys, product, store, tmp_path / "out")


@pytest.mark.parametrize(
    ("edit", "expected"),
    [
        (
            lambda p: p["obligations"][0].update(
                verification_class="static_inspection"
            ),
            (
                "fixtures",
                "profile_obligation_class_differs",
                "law_index(TALLY-SUM-001).verification_class",
            ),
        ),
        (
            lambda p: p["obligations"][0].update(law_ref="TALLY-OTHER-001"),
            (
                "fixtures",
                "profile_law_kind_undetermined",
                "law_index(TALLY-OTHER-001).law_kind",
            ),
        ),
        (
            lambda p: p["obligations"][0].pop("statement"),
            (
                "conformance",
                "profile_obligation_malformed",
                f"conformance.profile_refs({sdp.PROFILE}).obligations[0]",
            ),
        ),
    ],
    ids=["class", "unstated-product-law", "malformed"],
)
def test_a_profile_obligation_the_ir_cannot_carry_exactly_is_refused(
    tmp_path, capsys, store, edit, expected
):
    product = sdp.write_product(tmp_path, store, profile=edit)
    assert _refusals(capsys, product, store, tmp_path / "out") == {expected}


def _malformed_surface(document):
    document["interfaces"]["public_programmatic_surfaces"][0].pop("contract_ref")


def _malformed(field: str, value: Any):
    def edit(document):
        case = _case(document, RESUMES)
        (case if field == "id" else case["given"]["steps"][0])[field] = value

    return edit


@pytest.mark.parametrize(
    ("edits", "field"),
    [
        (
            {"topology": _malformed_surface},
            "interfaces.public_programmatic_surfaces[0].contract_ref",
        ),
        ({"fixture": _malformed("id", ["a"])}, ".id"),
        ({"fixture": _malformed("kind", ["interface_action"])}, ".kind"),
        ({"fixture": _malformed("operation", {"a": 1})}, ".operation"),
    ],
    ids=["surface", "case-id", "step-kind", "step-operation"],
)
def test_malformed_product_input_is_a_typed_refusal_naming_the_field(
    tmp_path, capsys, store, edits, field
):
    """F-231-3: never a traceback."""
    product = sdp.write_product(tmp_path, store, **edits)
    code, report = _cli(
        capsys,
        _build(product, store, tmp_path / "out", "--source-revision", product.commit),
    )
    assert code == 2
    refusals = report["diagnostics"]["refusals"]
    assert any(field in f"{r['field']} {r['detail']}" for r in refusals), refusals


def test_witnesses_without_a_fixture_document_are_named_and_need_no_driver(
    tmp_path, capsys, store
):
    """A product whose only conformance cases are WorkflowSpec witnesses."""

    def workflow(document):
        document["validation"]["witnesses"] = [
            {"id": "W-PROSE", "given": "Some state.", "expect": "Some outcome."}
        ]

    product = sdp.write_product(
        tmp_path,
        store,
        workflow=workflow,
        topology=lambda t: t["conformance"].pop("fixture_case_refs"),
    )
    assert _refusals(capsys, product, store, tmp_path / "out") == {
        (
            "product_files",
            "fixture_case_documents_not_one",
            "conformance.fixture_case_refs",
        ),
        (
            "fixtures",
            "declared_witnesses_not_executable",
            "workflow-spec: validation.witnesses",
        ),
    }


@pytest.mark.parametrize("raw", [None, b"validation: [unclosed\n"])
def test_an_unreadable_workflow_is_the_product_stages_typed_refusal(
    tmp_path, capsys, store, raw
):
    product = sdp.write_product(tmp_path, store)
    path = product.root / "workflow-spec.yaml"
    path.unlink()
    if raw is not None:
        path.write_bytes(raw)
    code, report = _cli(
        capsys,
        _build(product, store, tmp_path / "out", "--source-revision", product.commit),
    )
    assert code == 2 and report["status"] == "refused"
    assert "refusals" not in report["diagnostics"]


# ── birth-ready and the birth package ────────────────────────────────────────


def test_the_birth_package_carries_the_kind_neutral_repository_files(
    tmp_path, capsys, store
):
    product = sdp.write_product(tmp_path, store)
    out = tmp_path / "out"
    _closure(capsys, product, store, out)
    files = _tree(out / "birth-package")
    assert json.loads(files[".l9/ci.json"]) == {
        "schema": "l9.ci-consumer/v1",
        "repo_class": "python",
        "product_kind": "dependency",
        "waiver_refs": [],
    }
    make = files["Repo.mk"].decode()
    assert [
        line.split(":")[0] for line in make.splitlines() if line.startswith("repo-")
    ] == ["repo-setup", "repo-validate", "repo-check", "repo-test"]
    assert f'import_module("{sdp.PACKAGE}")' in make
    for foreign in ("node", "asgi", "gate"):
        assert foreign not in make.lower()
    index = json.loads(files[".l9/repo-contracts.json"])
    assert ".l9/ci.json" in {c["path"] for c in index["contracts"]}
    assert not {".l9/node-runtime.json", ".l9/gate-registration.json"} & set(files)


def _repo_mk(capsys, product, store, out) -> list[str]:
    _closure(capsys, product, store, out)
    return (out / "birth-package/Repo.mk").read_text().splitlines()


def test_repo_check_names_the_declared_source_and_test_roots(tmp_path, capsys, store):
    """Core's mypy.ini names no path, so a bare ``mypy`` checks nothing and exits 2."""
    lines = _repo_mk(
        capsys, sdp.write_product(tmp_path, store), store, tmp_path / "out"
    )
    assert "\t@$(PYTHON) -m mypy -- src tests" in lines

    def moved(root: Path) -> None:
        (root / "tests").rename(root / "checks")
        (root / "shell-checks").mkdir()
        (root / "shell-checks/run.sh").write_text("exit 0\n")

    def repository(document):
        document["repository_structure"]["validation_roots"] = [
            "checks/",
            "checks/nested",
            "shell-checks/",
        ]

    product = sdp.write_product(
        tmp_path / "moved", store, source=moved, repository=repository
    )
    lines = _repo_mk(capsys, product, store, tmp_path / "moved-out")
    # Declared, not assumed; a root inside another is checked once, one without Python never.
    assert "\t@$(PYTHON) -m mypy -- src checks" in lines


def test_an_empty_and_an_absent_root_give_the_same_birth_package(
    tmp_path, capsys, store
):
    """F-232-3: git records no empty directory, so a clone must compile to the same bytes."""

    def repository(document):
        document["repository_structure"]["validation_roots"] = ["tests/", "checks/"]

    def source(root: Path) -> None:
        (root / "checks").mkdir()

    product = sdp.write_product(tmp_path, store, source=source, repository=repository)
    clone = tmp_path / "clone"
    sdp.git(tmp_path, "clone", "-q", str(product.root), str(clone))
    assert (product.root / "checks").is_dir() and not (clone / "checks").exists()
    _closure(capsys, product, store, tmp_path / "a")
    _closure(capsys, replace(product, root=clone), store, tmp_path / "b")
    assert _tree(tmp_path / "a") == _tree(tmp_path / "b")
    lines = (tmp_path / "a/birth-package/Repo.mk").read_text().splitlines()
    assert "\t@$(PYTHON) -m mypy -- src tests" in lines


def test_a_root_mypy_would_not_read_is_left_out_and_none_is_an_option(
    tmp_path, capsys, store
):
    """F-232-4: one root without Python fails the whole check; a dash must not end it."""
    roots = ["docs/examples", "vendored", "tests", "tests/.hidden", "--version"]
    held = [
        "docs/examples/a.py",
        "vendored/node_modules/b.py",
        "tests/.hidden/c.py",
        "--version/d.py",
    ]

    def repository(document):
        document["repository_structure"]["validation_roots"] = roots

    def source(root: Path) -> None:
        for path in held:
            (root / path).parent.mkdir(parents=True, exist_ok=True)
            (root / path).write_text("VALUE: int = 1\n")

    product = sdp.write_product(tmp_path, store, source=source, repository=repository)
    lines = _repo_mk(capsys, product, store, tmp_path / "out")
    named = ["src", "tests", "tests/.hidden", "--version"]
    assert f"\t@$(PYTHON) -m mypy -- {' '.join(named)}" in lines

    # mypy itself agrees, under Core's exclusion: every named root is read, and each root left out
    # alone makes it refuse.
    (product.root / "mypy.ini").write_text("[mypy]\nexclude = ^docs/\n")

    def check(*paths: str) -> str:
        done = subprocess.run(
            [sys.executable, "-m", "mypy", "--ignore-missing-imports", "-v", "--"]
            + list(paths),
            cwd=product.root,
            capture_output=True,
            text=True,
            check=False,
        )
        return done.stdout + done.stderr

    found = check(*named)
    assert "no .py[i] files" not in found
    assert all(
        path in found for path in held if path.split("/")[0] in ("tests", "--version")
    )
    for root in ("docs/examples", "vendored"):
        assert "no .py[i] files" in check(root)


@pytest.mark.parametrize("extra", ["docs/examples", "vendored"])
def test_a_product_with_only_unread_roots_beside_its_source_still_checks_it(
    tmp_path, capsys, store, extra
):
    def repository(document):
        document["repository_structure"]["validation_roots"] = [extra]

    product = sdp.write_product(tmp_path, store, repository=repository)
    lines = _repo_mk(capsys, product, store, tmp_path / "out")
    assert "\t@$(PYTHON) -m mypy -- src" in lines


@pytest.mark.parametrize(
    ("groups", "target"),
    [
        (None, "."),
        ({"docs": ["sphinx"]}, "."),
        ({"dev": ["pytest>=8"], "docs": ["sphinx"]}, "'.[dev]'"),
    ],
)
def test_repo_setup_installs_the_dev_extra_only_when_declared(
    tmp_path, capsys, store, groups, target
):
    def repository(document):
        if groups is not None:
            document["packaging"]["optional_dependencies"] = groups

    product = sdp.write_product(tmp_path, store, repository=repository)
    lines = _repo_mk(capsys, product, store, tmp_path / "out")
    assert f"\t@$(PYTHON) -m pip install -e {target} -r requirements-ci.txt" in lines


def test_birth_ready_refuses_only_what_no_admitted_record_determines(
    tmp_path, capsys, store
):
    """The one open obligation is the repository role of the kind, a Foundation decision."""
    product = sdp.write_product(tmp_path, store)
    assert _refusals(capsys, product, store, tmp_path / "out", "--birth-ready") == {
        ("birth_ready", "package.birth.unknown", "repository.role")
    }


def test_a_committed_product_with_real_source_is_resolved(tmp_path, capsys, store):
    """CNV-17 provenances product-owned source by its committed bytes, whatever the kind."""
    product = sdp.write_product(tmp_path, store)
    stage = [
        "product-build",
        "--source-root",
        str(product.root),
        "--authority-root",
        str(store),
        "--output-dir",
    ]
    code, report = _cli(capsys, [*stage, str(tmp_path / "committed")])
    assert code == 0, report
    assert report["unresolved"] == []
    copy = tmp_path / "copy"
    shutil.copytree(product.root, copy, ignore=shutil.ignore_patterns(".git"))
    stage[2] = str(copy)
    code, report = _cli(capsys, [*stage, str(tmp_path / "uncommitted")])
    assert code == 2
    assert report["unresolved"] == [
        "resolved_manifest_gate:repository_structure_realized"
    ]


# ── where and how the engine is invoked ──────────────────────────────────────


def _nested(tmp_path: Path, product: sdp.Product) -> sdp.Product:
    """The same committed product as one subfolder of a larger repository."""
    outer = tmp_path / "outer"
    root = outer / SUBTREE
    shutil.copytree(product.root, root, ignore=shutil.ignore_patterns(".git"))
    (outer / "README.md").write_text("another repository\n")
    return replace(product, root=root, commit=f"{ENCLOSING}@{sdp.commit(outer)}")


GENERATED_DIRECTORIES = ("conformance/package", "birth-package")


def test_a_subfolder_of_a_larger_repository_compiles_to_the_same_bytes(
    tmp_path, capsys, store
):
    product = sdp.write_product(tmp_path, store)
    _closure(capsys, product, store, tmp_path / "toplevel")
    nested = _nested(tmp_path, product)
    closure = _closure(capsys, nested, store, tmp_path / "subfolder")
    top, sub = _tree(tmp_path / "toplevel"), _tree(tmp_path / "subfolder")
    # The commit the source is named by differs, and what states it; nothing else does.
    assert {p for p in top if top[p] != sub.get(p)} == {
        "conformance/closure.json",
        "conformance/subject-evidence.json",
        "conformance/subject-manifest.yaml",
        "birth-requirements.json",
    }
    assert top.keys() == sub.keys()
    assert closure["source_revision"] == nested.commit
    # The documented route: everything generated from one, installed and committed in the other, is
    # reproduced by the next build.
    for directory in GENERATED_DIRECTORIES:
        shutil.copytree(
            tmp_path / "subfolder" / directory,
            product.root,
            dirs_exist_ok=True,
            ignore=shutil.ignore_patterns("evidence"),
        )
    product.commit = sdp.commit(product.root)
    _closure(capsys, product, store, tmp_path / "installed")
    for directory in GENERATED_DIRECTORIES:
        assert _tree(tmp_path / "installed" / directory) == _tree(
            tmp_path / "toplevel" / directory
        )


def test_a_file_changed_only_in_the_enclosing_repository_is_not_the_products_commit(
    tmp_path, capsys, store
):
    """F-236-1: the enclosing commit attests its own bytes, under its own repository only."""
    product = sdp.write_product(tmp_path, store)
    nested = _nested(tmp_path, product)
    outer = tmp_path / "outer"
    own = f"{product.repository_id}@{product.commit}"
    service = nested.root / SERVICE
    service.write_text(service.read_text() + "\n\nCHANGED = True\n")
    changed = sdp.commit(outer)
    out = tmp_path / "out"
    # The product's own commit is not in this checkout.
    assert _refusals(capsys, _at(nested, own), store, out) == {UNKNOWN_COMMIT}
    # Nor does it hold these bytes when it is.
    sdp.git(outer, "fetch", "-q", str(product.root), product.commit)
    assert _refusals(capsys, _at(nested, own), store, out) == {(*DIFFERS, SERVICE)}
    # The enclosing commit is refused under the product's id, and unnamed.
    for claimed in (changed, f"{product.repository_id}@{changed}"):
        assert _refusals(capsys, _at(nested, claimed), store, out) == {NOT_NAMED}
    # The older enclosing commit holds other bytes.
    assert _refusals(capsys, nested, store, out) == {(*DIFFERS, SERVICE)}
    closure = _closure(capsys, _at(nested, f"{ENCLOSING}@{changed}"), store, out)
    evidence = json.loads((out / "conformance/subject-evidence.json").read_text())
    assert closure["source_revision"] == f"{ENCLOSING}@{changed}"
    assert evidence["source_subtree"] == SUBTREE
    assert product.commit not in json.dumps([closure, evidence])


def test_a_nested_source_equal_to_the_products_commit_may_name_that_commit(
    tmp_path, capsys, store
):
    product = sdp.write_product(tmp_path, store)
    nested = _nested(tmp_path, product)
    sdp.git(tmp_path / "outer", "fetch", "-q", str(product.root), product.commit)
    out = tmp_path / "out"
    closure = _closure(capsys, _at(nested, product.commit), store, out)
    assert closure["source_revision"] == f"{product.repository_id}@{product.commit}"
    manifest = yaml.safe_load((out / "conformance/subject-manifest.yaml").read_text())
    assert manifest["source_path"] == "src"


def test_a_shared_clone_of_a_shared_clone_compiles_to_the_same_bytes(
    tmp_path, capsys, store
):
    """F-236-4, through the command."""
    product = sdp.write_product(tmp_path, store)
    _closure(capsys, product, store, tmp_path / "own")
    source = product.root
    for name in ("one", "two"):
        sdp.git(tmp_path, "clone", "-q", "--shared", str(source), name)
        source = tmp_path / name
    _closure(capsys, replace(product, root=source), store, tmp_path / "borrowed")
    assert _tree(tmp_path / "own") == _tree(tmp_path / "borrowed")


def _package_build(capsys, product, store, out: Path) -> Path:
    code, report = _cli(
        capsys,
        [
            "package-build",
            *("--source-root", str(product.root)),
            *("--authority-root", str(store)),
            *("--output-dir", str(out)),
        ],
    )
    assert code == 0, report
    return out / "package"


def test_a_stale_generated_file_is_refused_with_a_route_that_works(
    tmp_path, capsys, store
):
    """F-236-2. Uncommitted source is a real provenance difference: it changes the IR digest."""
    product = sdp.write_product(tmp_path, store)
    plain = tmp_path / "plain"
    shutil.copytree(product.root, plain, ignore=shutil.ignore_patterns(".git"))
    early = _package_build(
        capsys, replace(product, root=plain), store, tmp_path / "early"
    )
    relative = f"src/{sdp.PACKAGE}/__init__.py"
    shutil.copy(early / relative, product.root / relative)
    product.commit = sdp.commit(product.root)
    code, report = _cli(
        capsys,
        _build(product, store, tmp_path / "out", "--source-revision", product.commit),
    )
    assert code == 2
    (refusal,) = report["diagnostics"]["refusals"]
    assert refusal["code"] == "generated_path_holds_other_source"
    assert "run package-build" in refusal["detail"]
    assert f"package/{relative}" in refusal["detail"]
    assert not (tmp_path / "out/conformance").exists()

    # The route, followed as it is stated, with the stale file still there.
    current = _package_build(capsys, product, store, tmp_path / "current")
    shutil.copy(current / relative, product.root / relative)
    product.commit = sdp.commit(product.root)
    _closure(capsys, product, store, tmp_path / "out")


# ── the documents of a product that is not a node ────────────────────────────


def test_the_documents_of_a_dependency_state_its_package_and_never_a_node(
    tmp_path, capsys, store
):
    product = sdp.write_product(tmp_path, store)
    out = tmp_path / "out"
    _closure(capsys, product, store, out)
    documents = {
        name: (out / "birth-package" / name).read_text()
        for name in ("README.md", "AGENTS.md", "ARCHITECTURE.md", "llm.txt")
    }
    for text in documents.values():
        assert "node package" not in text and "the node's semantic" not in text
    readme = documents["README.md"]
    assert f"- Package: {sdp.PACKAGE}" in readme.replace("`", "")
    assert "- Distribution: synthetic-tally 0.1.0" in readme.replace("`", "")
    assert "the consumer owns the process lifecycle" in readme
    assert "- Realized: false" in readme.replace("`", "")
    assert sdp.BINDING in documents["ARCHITECTURE.md"]

    contracts = tmp_path / "contracts"
    code, report = _cli(
        capsys,
        [
            "repo-contracts",
            *product.inputs(),
            "--authority-lock",
            str(product.root / "semantics.lock.yaml"),
            "--output-dir",
            str(contracts),
        ],
    )
    assert code == 0, report
    standalone = (contracts / "README.md").read_text()
    # That command builds nothing, and says so without calling the product a node.
    assert "no package was built" in standalone and "node package" not in standalone

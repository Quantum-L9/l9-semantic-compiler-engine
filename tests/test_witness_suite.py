"""The witness suite a product declares (docs/adr/0034, SCE-FPR-B23).

The synthetic composed service of ``tests/test_service_closure.py``, with its two laws proven by witnesses it
declares in its RepositorySpec instead of cases. The last tests execute the closure with l9-conformance itself.
"""

from __future__ import annotations

import ast
import hashlib
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
import synthetic_dependency_product as sdp
import synthetic_http_service as shs
import test_birth_closure as tbc
import yaml
from test_dependency_closure_runner import _judge, _verdicts, runner
from test_service_closure import Built, _closure, _provider, store

from l9_semantic_compiler.engine.errors import SemanticCompilerError
from l9_semantic_compiler.passes.source_revision import committed_source
from l9_semantic_compiler.passes.witness_suite import (
    INDEX_FILE,
    _registered,
    resolve_witness_suite,
)
from l9_semantic_compiler.product.birth_closure import compile_birth_closure

__all__ = ["runner", "store"]

WITNESSES = """\
\"\"\"Witnesses of the order service.\"\"\"

from helpers import ask

WITNESSES = {}


def witness(name):
    def keep(function):
        WITNESSES[name] = function
        return function

    return keep


@witness("order.refuses_a_stranger")
def refuses():
    assert ask("guess")["outcome"] == "closed"


@witness("order.costs_the_quoted_price")
def costs():
    assert ask("open sesame")["value"]["minor"] == 3


@witness("order.is_not_cited")
def spare():
    raise AssertionError("no law cites it")
"""
HELPERS = f"""\
from {shs.PACKAGE}.calls import order


def ask(session):
    return order(REQUEST | {{"session": session}})


REQUEST = __REQUEST__
"""
CITED = {
    "order.refuses_a_stranger": "ORDER-SIGN-IN-001",
    "order.costs_the_quoted_price": "ORDER-PRICE-001",
}
Edit = Callable[[Any], None]


def _nothing(_: Any) -> None:
    return None


def _write(
    root: Path,
    store: Path,
    *,
    declared: Any = "witnesses:WITNESSES",
    module: str = WITNESSES,
    document: Edit = _nothing,
    repository: Edit = _nothing,
    files: dict[str, str] | None = None,
    keep_cases: bool = False,
) -> Path:
    """The service with ``proof/witnesses.py`` declared as its suite."""

    def cases(fixture: dict[str, Any]) -> None:
        request = fixture["fixture_cases"][0]["when"]["steps"][0]["request"]
        texts = {
            "witnesses.py": module,
            "helpers.py": HELPERS.replace("__REQUEST__", repr(request)),
        }
        for path, text in {**texts, **(files or {})}.items():
            (root / "proof" / path).parent.mkdir(parents=True, exist_ok=True)
            (root / "proof" / path).write_text(text)
        if keep_cases:
            for case in fixture["fixture_cases"]:
                case["id"] = "table." + case["id"]
        else:
            fixture["fixture_cases"] = []
            del fixture["local_call_surfaces"]
        fixture["witnesses"] = [{"id": w, "cites": [law]} for w, law in CITED.items()]
        document(fixture)

    def spec(text: dict[str, Any]) -> None:
        structure = text["repository_structure"]
        structure["conformance_harness_roots"] = ["proof"]
        structure["conformance_witnesses"] = declared
        repository(structure)

    return shs.write_conforming_service(root, store, edit_cases=cases, edit_spec=spec)


@pytest.fixture(scope="module")
def provider(store, tmp_path_factory) -> Path:
    return _provider(store, tmp_path_factory.mktemp("provider"))


@pytest.fixture(scope="module")
def built(store, provider, tmp_path_factory) -> Built:
    base = tmp_path_factory.mktemp("witnessed")
    root = _write(base / "service", store)
    code, report, product = _closure(store, root, base / "out", provider)
    assert code == 0, report
    return Built(store, provider, product, base / "out")


def _json(out: Path, name: str) -> Any:
    return json.loads((out / "conformance" / name).read_text())


def test_the_closure_binds_the_declared_module_and_every_file_beside_it(built):
    closure = _json(built.out, "closure.json")
    assert closure["suite_binding"] == "local-witness/v1"
    bound = {f["path"]: f["sha256"] for f in closure["suite_files"]}
    assert set(bound) == {INDEX_FILE, "helpers.py", "witnesses.py"}
    for name in ("helpers.py", "witnesses.py"):
        raw = (built.service.root / "proof" / name).read_bytes()
        assert bound[name] == "sha256:" + hashlib.sha256(raw).hexdigest()
        assert (built.out / "conformance/suite" / name).read_bytes() == raw


def test_the_index_holds_the_cited_witnesses_and_no_other(built):
    index = _json(built.out, f"suite/{INDEX_FILE}")
    assert (index["module"], index["registry"]) == ("witnesses", "WITNESSES")
    assert index["port_evidence"] == "reference_ports"
    assert index["cases"] == [
        {"id": w, "disposition": "executable", "witness": w} for w in CITED
    ]


def test_each_law_is_witnessed_by_exactly_what_cites_it(built):
    ir = _json(built.out, "conformance-ir.json")
    found = {o["governing_refs"][0]: o for o in ir["obligations"]}
    for witness, law in CITED.items():
        assert found[law]["witnessed_by"] == [witness]
        assert found[law]["execution_plan"]["cases"] == [witness]
    assert _json(built.out, "fixture-ir.json")["fixture_cases"] == []


def test_the_requirements_name_the_suite_and_what_no_law_cites(built):
    report = yaml.safe_load((built.out / "birth-requirements.json").read_text())
    conformance = report["conformance"]
    suite = conformance["witness_suite"]
    assert suite["declaration"] == "witnesses:WITNESSES"
    assert suite["module_path"] == "proof/witnesses.py"
    assert suite["not_cited"] == ["order.is_not_cited"]
    codes = {u["code"] for u in conformance["unknowns"]}
    assert "fixture_ir_states_no_composed_witness" in codes


def test_the_suite_is_no_part_of_the_subject(built):
    subject = built.out / "conformance/subject"
    assert not [
        p for p in subject.rglob("*") if p.name in ("witnesses.py", "helpers.py")
    ]


def test_cases_beside_a_witness_suite_are_listed_and_not_run(store, provider, tmp_path):
    root = _write(tmp_path / "service", store, keep_cases=True)
    code, report, _ = _closure(store, root, tmp_path / "out", provider)
    assert code == 0, report
    index = _json(tmp_path / "out", f"suite/{INDEX_FILE}")
    by = {c["id"]: c for c in index["cases"]}
    assert by["order.refuses_a_stranger"]["disposition"] == "executable"
    skipped = by["table.order.refuses_a_stranger"]
    assert skipped["blocked_by"] == ["local_witness_suite_runs_no_case_table"]
    # A law that a case cites too stays open: half its evidence did not run.
    ir = _json(tmp_path / "out", "conformance-ir.json")
    law = next(
        o for o in ir["obligations"] if o["governing_refs"] == ["ORDER-PRICE-001"]
    )
    assert law["disposition"] == "unresolved"


def _cites(value: Any) -> Edit:
    return lambda d: d["witnesses"][0].update(cites=value)


def _drop(key: str) -> Edit:
    return lambda structure: structure.pop(key)


REFUSED: dict[str, tuple[dict[str, Any], str]] = {
    "no registry": ({"declared": "witnesses"}, "conformance_witnesses_malformed"),
    "a path": ({"declared": "proof/witnesses.py:W"}, "conformance_witnesses_malformed"),
    "a submodule": ({"declared": "a.b:W"}, "conformance_witnesses_malformed"),
    "a module outside": ({"declared": "calls:W"}, "witness_module_unresolved"),
    "no such registry": (
        {"declared": "witnesses:OTHER"},
        "witness_registry_not_defined",
    ),
    "a function": ({"declared": "witnesses:witness"}, "witness_registry_not_defined"),
    "an empty registry": ({"module": "WITNESSES = {}\n"}, "witness_registry_empty"),
    "not python": ({"module": "WITNESSES = {\n"}, "witness_registry_not_defined"),
    "a name twice": (
        {"module": WITNESSES + '\n\nWITNESSES["order.is_not_cited"] = spare\n'},
        "witness_name_repeated",
    ),
    "no harness root": (
        {"repository": _drop("conformance_harness_roots")},
        "witness_harness_roots_not_declared",
    ),
    "a runner's file": (
        {"files": {"conftest.py": ""}},
        "witness_file_replaces_the_runner_s_own",
    ),
    "a standard module": (
        {"files": {"json.py": ""}},
        "witness_file_replaces_the_runner_s_own",
    ),
    "the product's name": (
        {"files": {f"{shs.PACKAGE}/__init__.py": ""}},
        "witness_file_shadows_a_package",
    ),
    "an unknown witness": (
        {"document": lambda d: d["witnesses"][0].update(id="order.unwritten")},
        "witness_not_registered",
    ),
    "a witness twice": (
        {"document": lambda d: d["witnesses"].append(d["witnesses"][0])},
        "witness_id_duplicate",
    ),
    "no law": ({"document": _cites([])}, "witness_clause_not_cited"),
    "an unknown law": (
        {"document": _cites(["ORDER-NONE-001"])},
        "witness_clause_not_declared",
    ),
    "nothing cited": (
        {"document": lambda d: d.update(witnesses=[])},
        "no_witness_cited",
    ),
}


@pytest.mark.parametrize("why", REFUSED)
def test_a_suite_that_is_not_what_it_says_is_refused(why, store, provider, tmp_path):
    edits, code = REFUSED[why]
    root = _write(tmp_path / "service", store, **edits)
    status, report, _ = _closure(store, root, tmp_path / "out", provider)
    assert status == 2
    codes = {r["code"] for r in report["diagnostics"]["refusals"]}
    assert codes == {code}
    assert not (tmp_path / "out/conformance").exists()


@pytest.mark.parametrize("change", ["edited", "added", "removed", "linked"])
def test_a_witness_file_that_is_not_the_commit_s_is_refused(
    change, store, provider, tmp_path
):
    root = _write(tmp_path / "service", store)
    commit = sdp.commit(root)
    helpers = root / "proof/helpers.py"
    if change == "edited":
        helpers.write_text(helpers.read_text() + "\n")
    elif change == "added":
        (root / "proof/more.py").write_text("")
    else:
        text = helpers.read_text()
        helpers.unlink()
        if change == "linked":
            (tmp_path / "elsewhere.py").write_text(text)
            helpers.symlink_to(tmp_path / "elsewhere.py")
    committed = committed_source(root, commit)
    assert committed is not None
    suite, refusals = resolve_witness_suite(
        "witnesses:WITNESSES",
        yaml.safe_load((root / "repository-spec.yaml").read_text()),
        root,
        committed,
        commit,
    )
    assert suite is None
    assert {r.code for r in refusals} == {"witness_file_differs_from_revision"}


@pytest.mark.parametrize(
    ("source", "names"),
    [
        ('R = {"a": f, "b": g}', ["a", "b"]),
        ('R: dict = {}\nR["a"] = f', ["a"]),
        ("R = dict(a=f)", None),
        ("S = {}", None),
        ('R = {}\ndef m(n):\n    print(n)\n@m("a")\ndef f(): ...', []),
        (
            'R = {}\ndef m(n):\n    def k(f):\n        R[n] = f\n    return k\n@m("a")\ndef f(): ...',
            ["a"],
        ),
        (
            "R = {}\ndef m(n):\n    def k(f):\n        R[n] = f\n    return k\n@m(X)\ndef f(): ...",
            [],
        ),
    ],
)
def test_the_registry_is_read_from_the_source_and_never_run(source, names):
    assert _registered(ast.parse(source), "R") == names


# ── executed by l9-conformance ───────────────────────────────────────────────


def test_the_runner_executes_the_witnesses(runner, built, tmp_path):
    receipt = _judge(runner, tmp_path / "work", built.out, built.service)
    assert "refused" not in receipt, receipt
    laws, cases = _verdicts(receipt)
    assert cases == dict.fromkeys(CITED, "pass")
    assert {laws[law] for law in shs.LAWS} == {"pass"}


def test_the_runner_reports_a_witness_that_does_not_hold(
    runner, store, provider, tmp_path
):
    wrong = WITNESSES.replace('["minor"] == 3', '["minor"] == 4')
    root = _write(tmp_path / "service", store, module=wrong)
    code, report, product = _closure(store, root, tmp_path / "out", provider)
    assert code == 0, report
    laws, cases = _verdicts(
        _judge(runner, tmp_path / "work", tmp_path / "out", product)
    )
    assert cases["order.costs_the_quoted_price"] == "fail"
    assert laws["ORDER-PRICE-001"] == "fail" and laws["ORDER-SIGN-IN-001"] == "pass"


def test_only_a_product_consumed_in_process_declares_a_suite(tmp_path):
    """A Node's suite is its driver's: the field is refused there, not ignored."""
    state = tbc._state(tmp_path)
    spec = yaml.safe_load(state["repository_path"].read_text())
    spec["repository_structure"]["conformance_witnesses"] = "witnesses:WITNESSES"
    state["repository_path"].write_text(yaml.safe_dump(spec, sort_keys=False))
    with pytest.raises(SemanticCompilerError) as refused:
        compile_birth_closure(source_revision=tbc.REVISION, **state)
    codes = {r["code"] for r in refused.value.diagnostics["refusals"]}
    assert "conformance_witnesses_not_defined_for_product_kind" in codes

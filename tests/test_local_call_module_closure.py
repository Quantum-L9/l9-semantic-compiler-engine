"""The local-call path through a module ``local-call-module`` wrote, and no handwritten one (docs/adr/0041).

A synthetic dependency with three surfaces that read the request only is closed, and its case table is run
against the bound subject the way l9-conformance does. The last test uses the real runner; its interpreter is
declared as ``tests/test_dependency_closure_runner.py`` says.
"""

from __future__ import annotations

import copy
import json
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
import synthetic_behavior_dependency as sbd
import synthetic_dependency_product as sdp
from test_dependency_closure import _build
from test_dependency_closure_runner import _judge, _verdicts, runner
from test_local_call_module import DECLARED, MODULE, PACKAGE, READS_ONLY, behavior
from test_product import _canonical_authority_store

from l9_semantic_compiler.cli import main
from l9_semantic_compiler.passes.local_call_module import FIELD

__all__ = ["runner"]
Edit = Callable[[dict[str, Any]], None]

# As l9_conformance/local_call/test_l9_local_call.py: one argument, plain data back, equality on a path.
_TABLE = """
import copy, importlib, json, sys
sys.path.insert(0, sys.argv[1])
table = json.load(open(sys.argv[2]))
said = {}
for case in table["cases"]:
    if case["id"].split(".")[0] not in sys.argv[3:]:
        continue
    results = {}
    for step in case["setup"] + case["calls"]:
        module, _, name = table["surfaces"][step["surface"]].partition(":")
        found = getattr(importlib.import_module(module), name)(copy.deepcopy(step["request"]))
        assert json.loads(json.dumps(found)) == found, "not plain JSON data"
        results[step["id"]] = found
    good = True
    for a in case["assertions"]:
        value = results[a["step"]]
        for part in filter(None, a["path"].split(".")):
            value = value[part]
        good = good and a["predicate"] == "equals" and value == a["operand"]
    said[case["id"]] = "pass" if good else "fail"
print(json.dumps(said))
"""
_APART = "audit_unit.tells_two_outcomes_of_one_value_apart"
_NAMES = {f"{s}.names_what_is_missing" for s in READS_ONLY}
_MISSING = {"requirement": sbd._REQUIREMENT, "subject": "unit-a"}
_UNVERIFIED = {
    **_MISSING,
    "record": {
        "subject": "unit-a",
        "revision": "rev-1",
        "verified": False,
        "verdict": "satisfied",
    },
}
_LAW = {
    "id": "JUDGE-MISSING-FIRST-001",
    "statement": "A judgment names what is missing before what is wrong.",
    "verification_class": "fixture_replay",
}


def _cases(document: dict[str, Any]) -> None:
    document["local_call_surfaces"].update(
        {s: f"{PACKAGE}.plain_calls:{s}" for s in READS_ONLY}
    )
    document["fixture_cases"] += [
        sbd._case(
            f"{surface}.names_what_is_missing",
            _LAW["id"],
            [("none", surface, _MISSING), ("bad", surface, {"subject": 1})],
            ("none", "outcome", "no_evidence"),
            ("none", "value.judgment.status", "unresolved"),
            ("none", "value.authorization", False),
            ("bad", "value.code", "INVALID_REQUEST"),
        )
        for surface in READS_ONLY
    ]
    same = {"status": "unresolved", "reasons": ["NO_EVIDENCE"]}
    document["fixture_cases"].append(
        sbd._case(
            _APART,
            _LAW["id"],
            [("none", "audit_unit", _MISSING), ("open", "audit_unit", _UNVERIFIED)],
            ("none", "value.judgment", same),
            ("open", "value.judgment", same),
            ("none", "outcome", "no_evidence"),
            ("open", "outcome", "evidence_not_verified"),
        )
    )


def _behavior(surface: str) -> dict[str, Any]:
    """The behavior of *surface*. Two outcomes of audit_unit have the same value."""
    document = behavior(surface)
    if surface == "audit_unit":
        results = {o["id"]: o for o in document["outcomes"]}
        results["evidence_not_verified"]["result"] = copy.deepcopy(
            results["no_evidence"]["result"]
        )
    return document


def _write(
    base: Path, store: Path, module: bytes | None, **contracts: Edit
) -> sdp.Product:
    def source(root: Path) -> None:
        (root / f"src/{PACKAGE}/calls.py").unlink()  # the handwritten one
        if module is not None:
            (root / MODULE).write_bytes(module)

    def repository(r: dict[str, Any]) -> None:
        r[FIELD] = dict(DECLARED)

    return sbd.write_product(
        base,
        store,
        bind_profile=True,
        laws=(_LAW,),
        fixture=_cases,
        source=source,
        repository=repository,
        contracts={
            s: lambda d, s=s: (
                d.clear(),
                d.update(_behavior(s)),
                contracts.get(s, lambda _: None)(d),
            )
            for s in READS_ONLY
        },
    )


@pytest.fixture
def close(tmp_path: Path, monkeypatch, capsys) -> Callable[..., tuple[Path, Any]]:
    """Writes the product, its module by the command, and its closure."""
    path = sbd.SURFACES["coverage_judge"][0]
    monkeypatch.setattr(
        sbd, "SURFACES", {s: (path, "coverage-judge") for s in READS_ONLY}
    )

    def closed(**contracts: Edit) -> tuple[Path, Any]:
        store = _canonical_authority_store(tmp_path / "authority")
        draft = _write(tmp_path / "draft", store, None, **contracts)
        argv = ["local-call-module", "--source-root"]
        assert main([*argv, str(draft.root)]) == 0
        module = (draft.root / MODULE).read_bytes()
        product = _write(tmp_path / "product", store, module, **contracts)
        assert main([*argv, str(product.root), "--check"]) == 0
        out = tmp_path / "out"
        build = _build(product, store, out, "--source-revision", product.commit)
        capsys.readouterr()
        assert main([*build, *sbd.flags(sbd.foundation())]) == 0, (
            capsys.readouterr().out
        )
        return out, product

    return closed


def _table(out: Path) -> dict[str, str]:
    at = out / "conformance"
    ran = subprocess.run(
        [
            sys.executable,
            "-c",
            _TABLE,
            str(at / "subject"),
            str(at / "suite/l9_local_call_cases.json"),
            *READS_ONLY,
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert ran.returncode == 0, ran.stderr
    found: dict[str, str] = json.loads(ran.stdout)
    return found


def _authorizes(document: dict[str, Any]) -> None:
    """A valid contract that decides wrongly: a judgment with nothing to judge authorizes."""
    (outcome,) = [o for o in document["outcomes"] if o["id"] == "no_evidence"]
    outcome["result"]["record"]["authorization"] = {"const": True}


def test_the_cases_pass_through_the_written_module_alone(close):
    out, product = close()
    assert _table(out) == dict.fromkeys({*_NAMES, _APART}, "pass")
    assert not (product.root / f"src/{PACKAGE}/calls.py").exists()
    subject = out / "conformance/subject" / PACKAGE / "plain_calls.py"
    assert subject.read_bytes() == (product.root / MODULE).read_bytes()


def test_an_answer_that_hides_its_outcome_fails_where_two_outcomes_have_one_value(
    close,
):
    out, _ = close()
    subject = out / "conformance/subject" / PACKAGE / "plain_calls.py"
    told = '"outcome": answer.outcome'
    text = subject.read_text()
    assert text.count(told) == len(READS_ONLY)
    subject.chmod(0o644)
    subject.write_text(text.replace(told, '"outcome": "no_evidence"'))
    assert _table(out)[_APART] == "fail"


def test_a_wrong_answer_fails_its_case_through_the_written_module(close):
    out, _ = close(recheck=_authorizes)
    found = _table(out)
    assert found.pop("recheck.names_what_is_missing") == "fail"
    assert set(found.values()) == {"pass"}


def test_the_runner_of_l9_conformance_judges_the_written_module(
    close,
    runner,  # noqa: F811
    tmp_path,
):
    out, product = close(recheck=_authorizes)
    receipt = _judge(runner, tmp_path / "work", out, product)
    assert "refused" not in receipt, receipt
    _, cases = _verdicts(receipt)
    found = {c: v for c, v in cases.items() if c.split(".")[0] in READS_ONLY}
    assert found.pop("recheck.names_what_is_missing") == "fail"
    assert set(found) == {*_NAMES, _APART} - {"recheck.names_what_is_missing"}
    assert set(found.values()) == {"pass"}

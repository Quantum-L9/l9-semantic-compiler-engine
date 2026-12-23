"""Generated behavior judged by l9-conformance itself, on product-owned cases (docs/adr/0020).

The compiler builds the closure; the runner is the conformance owner's code in its own interpreter and issues
the only verdict. Two prerequisites, declared as tests/test_dependency_closure_runner.py declares its own:

* ``L9_CONFORMANCE_PYTHON`` -- for the Node, an interpreter with ``l9-conformance``, pytest and the Gate SDK;
  for the Dependency, one whose ``l9-conformance`` reads ``l9.conformance-closure/v2``;
* ``L9_CANDIDATE_AUTHORITY_ROOT`` -- for the Dependency only.

Without them the tests skip and name the variable. The last test needs neither.
"""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path
from typing import Any

import pytest
import synthetic_behavior_conformance as sbc
import synthetic_behavior_dependency as sbd
import synthetic_behavior_node as sbn
from test_dependency_closure import _build
from test_dependency_closure_runner import (
    _RUN,
    _unavailable,
    _verdicts,
    runner,
    runner_workdir,
)
from test_product import _canonical_authority_store

from l9_semantic_compiler.cli import main
from l9_semantic_compiler.product.birth_closure import (
    compile_birth_closure,
    write_birth_closure,
)

__all__ = ["runner"]
LAWS = ("SLOT-ONCE-001", "SLOT-REVISION-001", "SLOT-RECONCILE-001")
ONCE = "revise.commits_once"
STALE = "revise.refuses_another_revision"
UNDECIDED = "reconcile.reports_what_is_undecided"
RAISED_ONCE = "bump_counter.raises_once"


@pytest.fixture(scope="module")
def node_runner() -> Path:
    declared = os.environ.get("L9_CONFORMANCE_PYTHON")
    if not declared or not Path(declared).is_file():
        _unavailable(
            "l9-conformance interpreter not provided: set L9_CONFORMANCE_PYTHON"
        )
    probe = subprocess.run(
        [
            str(declared),
            "-c",
            "import constellation_node_sdk, l9_conformance.runner, pytest",
        ],
        capture_output=True,
        text=True,
        check=False,
        env={"PATH": "/usr/bin:/bin"},
    )
    if probe.returncode != 0:
        _unavailable(
            "L9_CONFORMANCE_PYTHON cannot run a node closure: "
            f"{probe.stderr.strip()[-300:]}"
        )
    return Path(str(declared))


def _judge(
    interpreter: Path, out: Path, root: Path, work: Path, index: str
) -> dict[str, Any]:
    directory = runner_workdir.assemble(out, root, work)
    done = subprocess.run(
        [str(interpreter), "-c", _RUN, str(directory), index],
        capture_output=True,
        text=True,
        check=False,
        env={"PATH": "/usr/bin:/bin"},
    )
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout.splitlines()[-1])


def _node_closure(tmp_path: Path, **edits: Any) -> tuple[Path, Path]:
    (tmp_path / "store").mkdir()
    store = sbn.candidate_store(tmp_path / "store")
    args = sbc.write_product(tmp_path / "product", **edits)
    closure = compile_birth_closure(
        **args,
        target_binding=sbn.BINDING,
        source_revision="example/slots@" + "1" * 40,
        candidate=sbn.candidate(args, store),
    )
    write_birth_closure(
        closure, tmp_path / "out", product_root=args["topology_path"].parent
    )
    return tmp_path / "out", args["topology_path"].parent


def _node(interpreter: Path, tmp_path: Path, **edits: Any) -> dict[str, Any]:
    out, root = _node_closure(tmp_path, **edits)
    return _judge(interpreter, out, root, tmp_path / "work", "")


def test_the_runner_judges_a_generated_node(node_runner, tmp_path):
    receipt = _node(node_runner, tmp_path)
    assert "refused" not in receipt, receipt
    laws, cases = _verdicts(receipt)
    assert laws == dict.fromkeys(LAWS, "pass")
    assert cases == dict.fromkeys((ONCE, STALE, UNDECIDED), "pass")
    assert receipt["observation_or_outcome"]["overall_verdict"] == "pass"


def _accept_any_revision(document: dict[str, Any]) -> None:
    """A valid contract that decides wrongly: the revision guard always holds."""
    (guard,) = [
        s["guard"]
        for s in document["steps"]
        if "guard" in s
        and "input.expected_revision" in json.dumps(s["guard"]["require"])
    ]
    same = {"var": "input.expected_revision"}
    guard["require"] = {"op": "eq", "args": [same, same]}


def test_a_node_generated_from_a_wrong_contract_fails_its_case(node_runner, tmp_path):
    receipt = _node(
        node_runner, tmp_path, contracts={"slot.revise": _accept_any_revision}
    )
    laws, cases = _verdicts(receipt)
    assert cases[STALE] == "fail" and laws["SLOT-REVISION-001"] == "fail"
    assert cases[ONCE] == cases[UNDECIDED] == "pass"


def _dependency(
    interpreter: Path, tmp_path: Path, capsys, **edits: Any
) -> dict[str, Any]:
    root, reason = sbd.foundation()
    if root is None:
        pytest.skip(reason)
    store = _canonical_authority_store(tmp_path)
    product = sbd.write_product(
        tmp_path / "p",
        store,
        bind_profile=True,
        laws=sbd.LAWS,
        fixture=sbd.conformance_cases,
        **edits,
    )
    argv = _build(product, store, tmp_path / "out", "--source-revision", product.commit)
    assert main([*argv, *sbd.flags(root)]) == 0, capsys.readouterr().out
    assert product.catalog is not None
    index = str(product.catalog / "catalog/INDEX.yaml")
    return _judge(interpreter, tmp_path / "out", product.root, tmp_path / "work", index)


def test_the_runner_judges_a_generated_dependency(runner, tmp_path, capsys):  # noqa: F811
    receipt = _dependency(runner, tmp_path, capsys)
    assert "refused" not in receipt, receipt
    laws, cases = _verdicts(receipt)
    assert len(cases) == 5 and set(cases.values()) == {"pass"}
    assert {laws[law["id"]] for law in sbd.LAWS} == {"pass"}
    # Two obligations of the profile are not provable by replay and stay open, so the whole does.
    assert sorted(v for v in laws.values() if v != "pass") == ["unresolved"] * 2
    assert receipt["observation_or_outcome"]["overall_verdict"] == "unresolved"


def _raise_one_too_many(document: dict[str, Any]) -> None:
    """A valid contract that decides wrongly: it adds one more than it is asked for."""
    (step,) = [s["derive"] for s in document["steps"] if "derive" in s]
    step["value"]["args"].append({"const": 1})


def test_a_dependency_generated_from_a_wrong_contract_fails_its_case(
    runner,  # noqa: F811
    tmp_path,
    capsys,
):
    receipt = _dependency(
        runner, tmp_path, capsys, contracts={"bump_counter": _raise_one_too_many}
    )
    laws, cases = _verdicts(receipt)
    assert cases[RAISED_ONCE] == "fail" and laws["BUMP-ONCE-001"] == "fail"
    assert {v for case, v in cases.items() if case != RAISED_ONCE} == {"pass"}


def test_the_node_closure_is_built_without_any_runner(tmp_path):
    out, _ = _node_closure(tmp_path)
    closure = json.loads((out / "conformance/closure.json").read_text())
    ir = json.loads((out / "conformance/fixture-ir.json").read_text())
    assert closure["schema"] == "l9.conformance-closure/v1"
    assert [c["id"] for c in ir["fixture_cases"]] == [ONCE, STALE, UNDECIDED]
    label = json.loads((out / "birth-requirements.json").read_text())[
        "pending_admission"
    ]
    assert label["admitted"] is False

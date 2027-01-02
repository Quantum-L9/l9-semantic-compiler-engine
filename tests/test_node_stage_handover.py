"""A node's closure made from the node build an earlier command recorded (docs/adr/0043, amended 2027-01-01).

``node-build --stage-store`` records the node and everything it was made from; ``birth-closure --stage-store``
uses it in place of Stages 14 and 15, or refuses it by name. The product is the carried specimen of a real
node, whose adapters are its own source. What is the same for a package is tested in test_stage_handover.py.
"""

from __future__ import annotations

import contextlib
import io
import shutil
from collections.abc import Callable
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

import pytest
import yaml
from test_birth_closure import BINDING, REVISION, _state

from l9_semantic_compiler.cli import main
from l9_semantic_compiler.engine.compiler import SemanticCompiler
from l9_semantic_compiler.engine.stage_handover import StageHandover
from l9_semantic_compiler.engine.stages import StageCheckpointStore
from l9_semantic_compiler.product import birth_closure
from l9_semantic_compiler.product import compiler as pc

STAGE = "product.node-build"
_OPTIONS = {
    "--topology": "product-topology.yaml",
    "--repository-spec": "repository-spec.yaml",
    "--workflow-spec": "workflow-spec.yaml",
    "--authority-lock": "semantics.lock.yaml",
}


@dataclass(frozen=True)
class Case:
    """The product and the store its node build was recorded in."""

    root: Path
    store: Path

    def run(self, command: str, out: Path, *extra: Any) -> tuple[int, dict[str, Any]]:
        argv = [command, "--output-dir", str(out), "--target-binding", BINDING]
        for option, name in _OPTIONS.items():
            argv += [option, str(self.root / name)]
        if command == "birth-closure":
            argv += ["--source-revision", REVISION]
        printed = io.StringIO()
        with contextlib.redirect_stdout(printed):
            code = main([*argv, *map(str, extra)])
        return code, yaml.safe_load(printed.getvalue())

    def close(self, out: Path) -> tuple[int, dict[str, Any]]:
        return self.run("birth-closure", out, "--stage-store", self.store)


def _files(root: Path) -> dict[str, bytes]:
    return {
        p.relative_to(root).as_posix(): p.read_bytes()
        for p in sorted(root.rglob("*"))
        if p.is_file()
    }


@pytest.fixture(scope="module")
def recorded(tmp_path_factory) -> Case:
    base = tmp_path_factory.mktemp("node")
    _state(base)
    case = Case(base / "l9-state", base / "store")
    code, report = case.run(
        "node-build", base / "built", "--stage-store", base / "store"
    )
    assert code == 0, report
    assert list(report["recorded_stages"]) == [STAGE]
    return case


@pytest.fixture
def own(recorded, tmp_path) -> Case:
    """The recorded node in a folder and a store of its own, for a test that changes them."""
    shutil.copytree(recorded.root, tmp_path / "product")
    shutil.copytree(recorded.store, tmp_path / "store")
    return Case(tmp_path / "product", tmp_path / "store")


def _never(*args: Any, **kwargs: Any) -> Any:
    raise AssertionError("a stage that was given is made again")


def test_a_closure_from_the_recorded_node_is_the_closure_from_source(
    recorded, tmp_path, monkeypatch
):
    code, cold = recorded.run("birth-closure", tmp_path / "cold")
    assert code == 0, cold
    monkeypatch.setattr(birth_closure, "compile_implementation", _never)
    monkeypatch.setattr(birth_closure, "compile_node", _never)
    code, warm = recorded.close(tmp_path / "warm")
    assert code == 0, warm
    assert _files(tmp_path / "warm") == _files(tmp_path / "cold")
    (checkpoint,) = StageCheckpointStore(recorded.store).load_all()
    assert warm.pop("reused_stages") == {STAGE: checkpoint["checkpoint_digest"]}
    assert warm == cold


def test_a_closure_from_source_makes_the_node(recorded, tmp_path, monkeypatch):
    """What the test above forbids does happen without a store, so it can fail."""
    monkeypatch.setattr(birth_closure, "compile_node", _never)
    with pytest.raises(AssertionError, match="made again"):
        recorded.run("birth-closure", tmp_path / "out")


def test_recording_changes_no_file_and_no_other_line(recorded, tmp_path):
    code, plain = recorded.run("node-build", tmp_path / "plain")
    assert code == 0, plain
    code, told = recorded.run(
        "node-build", tmp_path / "told", "--stage-store", tmp_path / "store"
    )
    assert code == 0, told
    assert _files(tmp_path / "told") == _files(tmp_path / "plain")
    assert told.pop("recorded_stages") and told == plain


def _refused(case: Case, out: Path) -> dict[str, Any]:
    """The diagnostics of the refusal; nothing is written and no earlier closure is left."""
    out.mkdir(exist_ok=True)
    (out / "birth-requirements.json").write_text("an earlier run")
    code, report = case.close(out)
    assert code == 2, report
    assert not _files(out)
    return report["diagnostics"]


def _edited(name: str) -> Callable[[Path], None]:
    def edit(root: Path) -> None:
        path = root / name
        path.write_text(path.read_text() + "\n# later\n")

    return edit


def _removed(name: str) -> Callable[[Path], None]:
    return lambda root: (root / name).unlink()


@pytest.mark.parametrize(
    ("edit", "changed"),
    [
        (_edited("src/l9_state/service.py"), "product/src/l9_state/service.py"),
        # Its content says the same, and the node names the digest of the file.
        (_edited("product-topology.yaml"), "product/product-topology.yaml"),
        (_edited("workflow-spec.yaml"), "product/workflow-spec.yaml"),
        (_edited("uv.lock"), "product/uv.lock"),
        (_removed("uv.lock"), "product/uv.lock"),
    ],
    ids=["bound source", "topology text", "workflow text", "lock", "no lock"],
)
def test_changed_source_makes_the_node_stale(own, tmp_path, edit, changed):
    edit(own.root)
    told = _refused(own, tmp_path / "out")
    assert told["problem"] == "predecessor_stale"
    assert changed in told["differs_in"]["source"]


def test_a_node_of_another_compiler_version_is_refused(own, tmp_path, monkeypatch):
    monkeypatch.setattr(SemanticCompiler, "version", "999.0.0")
    told = _refused(own, tmp_path / "out")
    assert told["problem"] == "predecessor_stale"
    assert told["differs_in"]["compiler_version"]["expected"] == "999.0.0"


def test_a_declaration_with_a_date_without_quotes_can_be_recorded(recorded):
    """The specimen has them, as the real node does, and its build accepts them."""
    text = (recorded.root / "repository-spec.yaml").read_text()
    assert "decided: 2026-11-12\n" in text


def test_an_absent_node_is_refused_and_not_made_from_source(recorded, tmp_path):
    told = _refused(replace(recorded, store=tmp_path / "nothing"), tmp_path / "out")
    assert (told["problem"], told["stage"]) == ("predecessor_absent", STAGE)


def test_a_damaged_node_is_refused_and_the_remedy_names_its_command(own, tmp_path):
    (path,) = (own.store / "objects").glob("*.yaml")
    path.write_text(path.read_text().replace("class StateService", "class Other", 1))
    told = _refused(own, tmp_path / "out")
    assert told["problem"] == "predecessor_damaged"
    assert "run node-build with --stage-store again" in told["remedy"]


def _other_code(artifacts: list[dict[str, Any]]) -> None:
    next(a for a in artifacts if a["relative_path"].endswith("service.py"))[
        "content"
    ] += "# other\n"


def _one_file_less(artifacts: list[dict[str, Any]]) -> None:
    artifacts.remove(
        next(a for a in artifacts if a["relative_path"].endswith("composition.py"))
    )


def _one_file_more(artifacts: list[dict[str, Any]]) -> None:
    artifacts.append({**artifacts[0], "relative_path": "src/more.py"})


def _no_evidence(artifacts: list[dict[str, Any]]) -> None:
    artifacts[:] = [a for a in artifacts if "receipt" not in a["relative_path"]]


def _outside(artifacts: list[dict[str, Any]]) -> None:
    artifacts.append({**artifacts[0], "relative_path": "../outside.py"})


@pytest.mark.parametrize(
    "change", [_other_code, _one_file_less, _one_file_more, _no_evidence, _outside]
)
def test_a_record_that_only_agrees_with_itself_is_refused(
    own, tmp_path, monkeypatch, change
):
    """Every digest of the store is right, and what it holds is not the node its evidence attests."""
    plain = StageHandover.record

    def record(self: Any, payload: Any, **kwargs: Any) -> str:
        change(payload)
        return plain(self, payload, **kwargs)

    monkeypatch.setattr(StageHandover, "record", record)
    store = tmp_path / "again"
    assert own.run("node-build", tmp_path / "b", "--stage-store", store)[0] == 0
    told = _refused(replace(own, store=store), tmp_path / "out")
    assert told["problem"] == "predecessor_damaged"


def test_a_file_the_record_would_not_name_stops_it(own, tmp_path, monkeypatch):
    """If a pass ever reads a product file the coordinates leave out, recording says so."""
    (own.root / "notes.txt").write_text("unnamed")
    plain = pc.compile_node

    def reads_more(*args: Any, **kwargs: Any) -> Any:
        (own.root / "notes.txt").read_text()
        return plain(*args, **kwargs)

    monkeypatch.setattr("l9_semantic_compiler.cli.compile_node", reads_more)
    code, report = own.run(
        "node-build", tmp_path / "out", "--stage-store", tmp_path / "s"
    )
    assert code == 2
    assert report["diagnostics"] == {
        "problem": "stage_input_not_bound",
        "files": ["notes.txt"],
    }
    assert not (tmp_path / "s").exists()


def test_a_store_in_the_product_source_is_refused(own, tmp_path):
    code, report = own.run(
        "node-build", tmp_path / "out", "--stage-store", own.root / "src/store"
    )
    assert code == 2 and report["typed_failure"].endswith("OUTPUT_PATH_FORBIDDEN")
    assert not (own.root / "src/store").exists()

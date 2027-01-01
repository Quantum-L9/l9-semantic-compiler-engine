"""What is known of the unbound operations when a build stops before the ImplementationIR (CORE-TAIL).

A declared port realization says which operations it answers as unavailable, and it is read from the
declarations alone. So that is named also when the list itself was not computed, and never called complete.
"""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

import pytest
import synthetic_http_service as shs
import synthetic_register_service as srs
import yaml
from test_unrealized_declarations import _nothing_open, _run, register, store

from l9_semantic_compiler import cli
from l9_semantic_compiler.engine.errors import UnsatisfiedPrecondition
from l9_semantic_compiler.passes.unrealized import NONE_KNOWN, NOTHING_READ, STOPPED

__all__ = ["register", "store"]
RECORD = {
    "port_ref": "example.port/audience",
    "document": {"path": "stores/audience.yaml"},
    "reason": "nobody counts people yet",
    "unbound_operations": ["count", "list"],
}


def _unbound(**given: Any) -> dict[str, Any]:
    report = _nothing_open(**given)
    assert "unbound_operations" in report["not_computed"] and "total" not in report
    found = report["unbound_operations"]
    assert found["computed"] is False and found["reason"] == STOPPED
    assert not {"count", "entries"} & set(found)
    return found


def test_the_operations_a_realization_leaves_unavailable_are_named_without_an_ir():
    found = _unbound(ir=None, realizations=[RECORD])
    assert found["complete"] is False
    assert [e["operation"] for e in found["known"]] == ["count", "list"]
    assert found["known"][0] == {
        "operation": "count",
        "port_ref": "example.port/audience",
        "declared_at": "stores/audience.yaml",
        "reason": "nobody counts people yet",
    }


def test_what_the_ir_leaves_open_is_named_without_the_realizations():
    ir = {
        "interfaces": {"actions": [{"action_ref": "ask"}]},
        "unresolved": [{"obligation_ref": "ask", "reason": "no_adapter"}],
    }
    found = _unbound(ir=ir, realizations=None)
    assert found["known"] == [{"operation": "ask", "reason": "no_adapter"}]


def test_known_operations_do_not_hide_that_no_realization_was_read():
    """Audit F296-2. What the realizations leave unavailable is missing from the list, and nothing says why."""
    ir = {
        "interfaces": {"actions": [{"action_ref": "ask"}]},
        "unresolved": [{"obligation_ref": "ask", "reason": "no_adapter"}],
    }
    assert NOTHING_READ in _unbound(ir=ir, realizations=None).values()
    assert NOTHING_READ not in _unbound(ir=None, realizations=[RECORD]).values()


@pytest.mark.parametrize(
    ("realizations", "said"), [([], NONE_KNOWN), (None, NOTHING_READ)]
)
def test_a_report_that_knows_none_says_so_and_has_no_empty_list(realizations, said):
    found = _unbound(ir=None, realizations=realizations)
    assert found["none_known"] == said
    assert not {"known", "complete"} & set(found)


def test_a_computed_list_says_neither():
    found = _nothing_open(realizations=[RECORD])["unbound_operations"]
    assert set(found) == {"computed", "count", "entries"}


@pytest.fixture
def stopped(monkeypatch) -> None:
    def refuses(*args: Any, **kwargs: Any) -> Any:
        raise UnsatisfiedPrecondition("stopped before the ImplementationIR")

    monkeypatch.setattr(cli, "compile_implementation", refuses)


@pytest.mark.parametrize("command", ["package-build", "implementation-build"])
def test_a_command_that_stops_before_the_ir_names_them(
    capsys, tmp_path, register, stopped, command
):
    code, report = _run(capsys, command, register, tmp_path / "out")
    assert code == 2 and "stopped before" in report["message"]
    found = report["unrealized_declarations"]["unbound_operations"]
    assert found["computed"] is False and found["complete"] is False
    assert [e["port_ref"] for e in found["known"]] == [srs.AUDIENCE]


def test_node_build_reports_it_too(capsys, tmp_path, register, stopped):
    """Given the product of another kind, it still says what the declarations show before it refuses."""
    binding = ("--target-binding", "l9.binding/python-http-service@1")
    code, report = _run(capsys, "node-build", register, tmp_path / "out", *binding)
    assert code == 2
    found = report["unrealized_declarations"]["unbound_operations"]
    assert [e["port_ref"] for e in found["known"]] == [srs.AUDIENCE]


def test_a_product_without_such_a_realization_says_that_none_is_known(
    capsys, tmp_path, store, stopped
):
    root: Path = shs.write_service(tmp_path / "service", store)
    capsys.readouterr()
    code, report = _run(capsys, "package-build", root, tmp_path / "out")
    assert code == 2
    found = report["unrealized_declarations"]["unbound_operations"]
    assert found["none_known"] == NONE_KNOWN


@pytest.mark.parametrize("command", ["package-build", "implementation-build"])
def test_they_are_named_also_when_no_product_model_is_ever_made(
    capsys, tmp_path, register, monkeypatch, command
):
    """A composition that is refused itself leaves no model; the realizations need none."""

    def refuses(*args: Any, **kwargs: Any) -> Any:
        raise UnsatisfiedPrecondition(
            "a composition is refused", diagnostics={"adapters": []}
        )

    monkeypatch.setattr(cli, "compile_product", refuses)
    code, report = _run(capsys, command, register, tmp_path / "out")
    assert code == 2
    lists = report["unrealized_declarations"]
    assert len(lists["not_computed"]) == 5
    assert [e["port_ref"] for e in lists["unbound_operations"]["known"]] == [
        srs.AUDIENCE
    ]


@pytest.mark.parametrize("value", ["text", 7, [None], {"documents": "x"}, {}])
@pytest.mark.parametrize(
    "path", ["port_realizations", "source_surfaces.authoritative.domain"]
)
def test_declarations_no_stage_judged_end_in_no_traceback(
    capsys, tmp_path, register, monkeypatch, path, value
):
    """Without a model nobody has read them, so what cannot be read only leaves the operations unnamed."""

    def refuses(*args: Any, **kwargs: Any) -> Any:
        raise UnsatisfiedPrecondition("refused", diagnostics={"adapters": []})

    root = shutil.copytree(register, tmp_path / "product")
    file = root / "repository-spec.yaml"
    document = yaml.safe_load(file.read_text())
    *above, last = path.split(".")
    node = document
    for name in above:
        node = node[name]
    node[last] = value
    file.write_text(yaml.safe_dump(document, sort_keys=False))
    monkeypatch.setattr(cli, "compile_product", refuses)
    code, report = _run(capsys, "package-build", root, tmp_path / "out")
    assert (code, report["message"]) == (2, "refused")
    found = report["unrealized_declarations"]["unbound_operations"]
    assert found["computed"] is False and "known" not in found


def test_a_realization_that_is_not_current_is_said_not_to_have_been_read(
    capsys, tmp_path, register, stopped
):
    root = shutil.copytree(register, tmp_path / "product")
    topology, repository = (
        yaml.safe_load((root / f"{name}.yaml").read_text())
        for name in ("product-topology", "repository-spec")
    )
    generated = cli.compile_port_realizations(topology, repository, root)[0].files
    (root / min(generated)).write_text("# edited by hand\n")
    code, report = _run(capsys, "package-build", root, tmp_path / "out")
    assert code == 2
    found = report["unrealized_declarations"]["unbound_operations"]
    assert found["none_known"] == NOTHING_READ


@pytest.mark.parametrize("raw", [b"a: [1\nb: :\n", b"\xff\xfe\x00"])
@pytest.mark.parametrize("command", ["package-build", "implementation-build"])
@pytest.mark.parametrize("stops", ["compile_product", "compile_implementation"])
def test_a_realization_that_is_no_yaml_leaves_the_refusal_standing(
    capsys, tmp_path, register, monkeypatch, stops, command, raw
):
    """Audit F296-1. The refusal is lost in a traceback, because the report beside it reads the document."""

    def refuses(*args: Any, **kwargs: Any) -> Any:
        raise UnsatisfiedPrecondition("refused", diagnostics={"adapters": []})

    root = shutil.copytree(register, tmp_path / "product")
    (root / "stores/audience.yaml").write_bytes(raw)
    monkeypatch.setattr(cli, stops, refuses)
    code, report = _run(capsys, command, root, tmp_path / "out")
    assert (code, report["message"]) == (2, "refused")
    found = report["unrealized_declarations"]["unbound_operations"]
    assert found["none_known"] == NOTHING_READ


@pytest.mark.parametrize("command", ["package-build", "implementation-build"])
def test_a_realization_that_is_no_yaml_ends_in_no_traceback(
    capsys, tmp_path, register, command
):
    """Audit F296-1, with nothing replaced: the build itself says what it refuses."""
    root = shutil.copytree(register, tmp_path / "product")
    (root / "stores/audience.yaml").write_text("a: [1\nb: :\n")
    code, report = _run(capsys, command, root, tmp_path / "out")
    assert code == 2
    found = report["unrealized_declarations"]["unbound_operations"]
    assert found["computed"] is False

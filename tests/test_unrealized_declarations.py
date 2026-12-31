"""One report of everything a build does not realize, and a zero only when all of it was looked at (ADR-0040)."""

from __future__ import annotations

import contextlib
import io
import re
from pathlib import Path
from typing import Any

import pytest
import synthetic_behavior_node as sbn
import synthetic_http_service as shs
import synthetic_register_service as srs
import yaml
from test_product import _canonical_authority_store

from l9_semantic_compiler.cli import main
from l9_semantic_compiler.engine.source_reads import digests_only, recording
from l9_semantic_compiler.passes.unrealized import (
    LISTS,
    READ_REPOSITORY,
    READ_TOPOLOGY,
    unrealized_declarations,
)
from l9_semantic_compiler.passes.workflow_lowering import lower_workflow


@pytest.fixture(scope="module")
def store(tmp_path_factory) -> Path:
    return _canonical_authority_store(tmp_path_factory.mktemp("authority") / "a")


def _run(capsys, command: str, root: Path, out: Path, *extra: Any) -> tuple[int, dict]:
    capsys.readouterr()
    code = main(
        [command, "--source-root", str(root), "--output-dir", str(out)]
        + [str(e) for e in extra]
    )
    return code, yaml.safe_load(capsys.readouterr().out)


def _refs(report: dict[str, Any], name: str, key: str) -> list[Any]:
    found = report["unrealized_declarations"][name]
    assert found["computed"] is True
    assert found["count"] == len(found["entries"])
    return [e.get(key) for e in found["entries"]]


# ── CG-3: a service that builds, with a port nobody realizes and a schedule nobody reads ──


@pytest.fixture(scope="module")
def register(store, tmp_path_factory) -> Path:
    root = srs.write_register(tmp_path_factory.mktemp("register") / "p", store)
    (root / "schedule.yaml").write_text("jobs: [{id: nightly, every: 1d}]\n")
    path = root / "repository-spec.yaml"
    spec = yaml.safe_load(path.read_text())
    spec["source_surfaces"]["authoritative"]["domain"].append(
        {
            "path": "schedule.yaml",
            "semantic_role": "schedule",
            "coordinate": "example.schedule/jobs@1",
        }
    )
    spec["tooling"] = {"line_length": 88}
    path.write_text(yaml.safe_dump(spec, sort_keys=False))
    lock = [
        *("product-lock", "--topology", root / "product-topology.yaml"),
        *("--repository-spec", path, "--workflow-spec", root / "workflow-spec.yaml"),
        *("--authority-root", store, "--authority-revision"),
        *(shs._CANONICAL_AUTHORITY_REVISION, "--output", root / "semantics.lock.yaml"),
    ]
    assert main([str(a) for a in lock]) == 0
    return root


@pytest.fixture(scope="module")
def built(register, tmp_path_factory):
    said = io.StringIO()
    out = tmp_path_factory.mktemp("built")
    with contextlib.redirect_stdout(said):
        code = main(
            ["package-build", "--source-root", str(register), "--output-dir", str(out)]
        )
    assert code == 0, said.getvalue()
    return yaml.safe_load(said.getvalue())


def test_an_operation_answered_as_unavailable_is_unbound(built):
    (operation,) = built["unrealized_declarations"]["unbound_operations"]["entries"]
    assert operation["port_ref"] == srs.AUDIENCE
    assert operation["operation"] in str(srs.REACH)
    assert operation["declared_at"] == "stores/audience.yaml"
    assert operation["reason"] == "nobody counts people yet"


def test_its_port_is_a_provider_gap(built):
    assert _refs(built, "provider_gaps", "ref") == [srs.AUDIENCE]


def test_a_source_no_pass_reads_is_named_with_its_place(built):
    entries = built["unrealized_declarations"]["unread_sources"]["entries"]
    schedule = next(e for e in entries if e["path"] == "schedule.yaml")
    assert schedule["semantic_role"] == "schedule"
    assert schedule["coordinate"] == "example.schedule/jobs@1"
    assert schedule["digest_bound"] is True
    assert schedule["declared_at"].startswith(
        "repository-spec#source_surfaces.authoritative.domain["
    )


def test_a_source_a_pass_reads_is_not_named(built):
    unread = set(_refs(built, "unread_sources", "path"))
    assert not unread & {
        "product-topology.yaml",
        "workflow-spec.yaml",
        *(f"behavior/{name}.yaml" for name in srs.SURFACES),
    }


def test_a_block_no_pass_interprets_is_named(built):
    entries = built["unrealized_declarations"]["unread_sections"]["entries"]
    assert {"document": "repository-spec", "section": "tooling"} in entries
    assert any(e["document"] == "workflow-spec" for e in entries)


def test_the_total_is_the_sum_and_every_list_was_computed(built):
    report = built["unrealized_declarations"]
    assert "not_computed" not in report
    assert report["total"] == sum(report[name]["count"] for name in LISTS)
    assert report["total"] > 0


def test_the_residual_total_did_not_say_so(built):
    """The number CG-3 is about stays what it was: it counts one of the five lists."""
    of_workflow = built["residual_obligations"]["total"]
    assert of_workflow < built["unrealized_declarations"]["total"]


# ── the other commands, and a build that stopped ─────────────────────────────


def test_an_open_adapter_and_what_waits_for_it_stand_apart(capsys, tmp_path):
    def opened(t: dict[str, Any]) -> None:
        del t["adapters"]["integration"][0]["implementation_ref"]

    root = tmp_path / "p"
    sbn.write_product(root, "orders", topology=opened)
    code, report = _run(
        capsys, "node-build", root, tmp_path / "o", "--target-binding", sbn.BINDING
    )
    assert code == 2
    gaps = _refs(report, "provider_gaps", "ref")
    waiting = _refs(report, "unbound_operations", "operation")
    assert gaps and waiting
    assert not set(gaps) & set(waiting)
    # The command stopped, so nobody can say yet which source stays unread, nor count everything.
    unread = report["unrealized_declarations"]["unread_sources"]
    assert unread["computed"] is False
    assert "count" not in unread
    assert report["unrealized_declarations"]["not_computed"] == ["unread_sources"]
    assert "total" not in report["unrealized_declarations"]


def test_implementation_build_reports_it_too(capsys, tmp_path, register):
    _, report = _run(capsys, "implementation-build", register, tmp_path / "o")
    assert report["unrealized_declarations"]["command"] == "implementation-build"
    assert "schedule.yaml" in _refs(report, "unread_sources", "path")
    assert _refs(report, "provider_gaps", "ref") == [srs.AUDIENCE]


def test_a_required_capability_nobody_provides_is_a_gap(capsys, tmp_path, store):
    def needs(t: dict[str, Any]) -> None:
        t["capabilities"]["requires"] = [
            {"capability_ref": shs.PROVIDED, "contract_refs": [shs.QUOTE]}
        ]

    root = shs.write_service(tmp_path / "p", store, edit_topology=needs)
    code, report = _run(capsys, "package-build", root, tmp_path / "o")
    assert code == 0
    assert _refs(report, "provider_gaps", "ref") == [shs.PROVIDED]


# ── the rule about zero ──────────────────────────────────────────────────────


def _nothing_open(**changed: Any) -> dict[str, Any]:
    workflow = yaml.safe_load((shs.ROOT / "workflow-spec.yaml").read_text())
    lowered = {
        **lower_workflow(workflow, source_digest="d"),
        "sections_not_covered": [],
    }
    with recording() as reads:
        pass
    given: dict[str, Any] = {
        "command": "package-build",
        "topology": {},
        "repository": {},
        "repo_root": Path("/nowhere"),
        "reads": reads,
        "digest_bound": {},
        "workflow_lowering": lowered,
        "ir": {"unresolved": []},
        "residuals": {"residual_obligations": []},
        "realizations": [],
        "capabilities": [],
    }
    return unrealized_declarations(**{**given, **changed})


def test_zero_is_written_when_every_list_was_computed():
    assert _nothing_open()["total"] == 0


@pytest.mark.parametrize(
    ("absent", "lists"),
    [
        ("reads", ["unread_sources"]),
        ("workflow_lowering", ["unread_sections"]),
        ("residuals", ["open_obligations"]),
        ("realizations", ["unbound_operations", "provider_gaps"]),
        ("ir", ["unbound_operations", "open_obligations", "provider_gaps"]),
    ],
)
def test_zero_is_never_written_for_a_list_nobody_computed(absent, lists):
    report = _nothing_open(**{absent: None})
    assert report["not_computed"] == lists
    assert "total" not in report
    assert all("count" not in report[name] for name in lists)


# ── the two things the report rests on ───────────────────────────────────────


def test_only_a_read_of_the_content_counts(tmp_path):
    for name in ("used", "bound", "ignored", "before"):
        (tmp_path / name).write_text(name)
    (tmp_path / "before").read_text()
    with recording() as reads:
        (tmp_path / "used").read_bytes()
        with digests_only():
            (tmp_path / "bound").read_bytes()
        (tmp_path / "written").write_text("x")
    (tmp_path / "ignored").read_text()
    assert [
        n
        for n in ("used", "bound", "ignored", "before", "written")
        if reads.covers(tmp_path / n)
    ] == ["used"]
    assert reads.covers(tmp_path)


@pytest.mark.parametrize("section", ["observability", "configuration", "recovery"])
def test_a_block_named_as_unread_changes_no_generated_file(
    capsys, tmp_path, store, section
):
    """CG-5: the list says no pass interprets the block, so its content must not matter."""

    def files(value: Any) -> tuple[dict[str, bytes], dict[str, Any]]:
        def declares(t: dict[str, Any]) -> None:
            t[section] = value

        name = f"{section}-{len(str(value))}"
        root = shs.write_service(tmp_path / name, store, edit_topology=declares)
        out = tmp_path / f"{name}-out"
        code, report = _run(capsys, "package-build", root, out)
        assert code == 0
        source = out / "package/src"
        return {
            # A header names the digest of what it was generated from, and that covers the block.
            str(p.relative_to(source)): re.sub(
                rb"sha256:[0-9a-f]{64}", b"<digest>", p.read_bytes()
            )
            for p in source.rglob("*")
            if p.is_file()
        }, report

    one, report = files({"stated": "one thing"})
    other, _ = files({"stated": "quite another thing", "more": [1, 2]})
    assert one == other
    assert {"document": "product-topology", "section": section} in report[
        "unrealized_declarations"
    ]["unread_sections"]["entries"]


def test_the_blocks_a_pass_reads_are_not_the_unread_ones():
    assert not READ_TOPOLOGY & {
        *("observability", "configuration", "failure", "recovery"),
        *("operations", "governance", "receipts"),
    }
    assert not READ_REPOSITORY & {"authority_rules", "invariants", "forbidden"}


def test_a_block_that_a_pass_reads_is_not_called_unread(capsys, tmp_path, store):
    """Audit F286-1: ``passes/node_deploy.py`` reads ``deployment`` of the RepositorySpec."""

    def deploys(r: dict[str, Any]) -> None:
        r["deployment"] = {"schema": "l9.node-deployment/v1", "owner_team": "team"}

    root = shs.write_service(tmp_path / "p", store, edit_repository=deploys)
    code, report = _run(capsys, "package-build", root, tmp_path / "o")
    assert code == 0
    sections = report["unrealized_declarations"]["unread_sections"]["entries"]
    said = [e for e in sections if e["section"] == "deployment"]
    # Left out, or named with the command that reads it, as the validation of the WorkflowSpec is.
    assert all("read_by" in e for e in said), said

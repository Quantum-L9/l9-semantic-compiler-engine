"""``tooling_profile`` in ``.l9/repo-contracts.json`` from declared ecosystems only (ADR-0006).

The profile is read from the ProductTopology's ``distribution.artifact_forms`` and nothing else:
never from file shapes in the source tree. Undeclared ecosystems emit no field and a typed
Unknown, so the factory refuses instead of guessing. Every test works on a temporary copy.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest
import yaml
from workflow_calculus_overlay import overlay_calculus_ref
from test_node_birth import _birth_args
from test_python_node import _cli

from l9_semantic_compiler.passes import node_birth
from l9_semantic_compiler.passes.node_birth import tooling_profile
from l9_semantic_compiler.product.compiler import verify_node_build
from l9_semantic_compiler.repo_contracts import (
    REPO_CONTRACTS_FILE,
    TOOLING_PROFILES,
    declared_tooling_profile,
)

_HERE = Path(__file__).resolve().parent
_EC9 = _HERE / "specimens" / "l9-state-ec92985"
_GOLDEN = _HERE / "golden" / "l9-state-ec92985"


def _repo_contracts(root: Path, out: Path) -> int:
    from l9_semantic_compiler.cli import main

    return main(
        [
            "repo-contracts",
            "--topology",
            str(root / "product-topology.yaml"),
            "--repository-spec",
            str(root / "repository-spec.yaml"),
            "--workflow-spec",
            str(root / "workflow-spec.yaml"),
            "--authority-lock",
            str(root / "semantics.lock.yaml"),
            "--output-dir",
            str(out),
        ]
    )


def _state(tmp_path: Path) -> Path:
    root = tmp_path / "state"
    shutil.copytree(_EC9, root)
    overlay_calculus_ref(
        root / "workflow-spec.yaml"
    )  # G10: temporary copy only (tests/workflow_calculus_overlay.py)
    (root / "SPECIMEN.yaml").unlink()
    return root


def _topology(root: Path, mutate) -> None:
    path = root / "product-topology.yaml"
    topology = yaml.safe_load(path.read_text())
    mutate(topology)
    path.write_text(yaml.safe_dump(topology, sort_keys=False))


def _index(out: Path) -> dict:
    return json.loads((out / REPO_CONTRACTS_FILE).read_text())


# State: a Python-only product


def test_state_golden_index_declares_the_python_profile():
    assert declared_tooling_profile(_index(_GOLDEN)) == "python"


def test_state_profile_ignores_file_shapes_in_the_source_tree(tmp_path, capsys):
    root = _state(tmp_path)
    (root / "biome.json").write_text("{}\n")
    (root / "package.json").write_text('{"name": "x"}\n')
    (root / "tsconfig.json").write_text("{}\n")
    out = tmp_path / "out"
    assert _repo_contracts(root, out) == 0
    capsys.readouterr()
    assert (out / REPO_CONTRACTS_FILE).read_bytes() == (
        _GOLDEN / REPO_CONTRACTS_FILE
    ).read_bytes()


def test_node_build_records_the_profile_beside_the_compiled_documents(tmp_path, capsys):
    out = tmp_path / "build"
    assert _cli(_birth_args(tmp_path / "state"), out) == 0
    capsys.readouterr()
    node = out / "node"
    manifest = verify_node_build(node)
    index = _index(node)
    assert declared_tooling_profile(index) == "python"
    assert "compiled_documents" in index
    fields = {u["field"] for u in manifest["birth"]["unknowns"]}
    assert "distribution.artifact_forms" not in fields


# Undeclared ecosystems: no field, a typed Unknown, never a guess


@pytest.mark.parametrize(
    "mutate",
    [
        lambda t: t.pop("distribution"),
        lambda t: t["distribution"].pop("artifact_forms"),
        lambda t: t["distribution"].update(artifact_forms=[]),
        lambda t: t["distribution"].update(artifact_forms=["npm_package"]),
        lambda t: t["distribution"].update(artifact_forms=["python_package", "wheel"]),
    ],
)
def test_undeclared_or_unknown_ecosystems_emit_no_profile(tmp_path, capsys, mutate):
    root = _state(tmp_path)
    _topology(root, mutate)
    out = tmp_path / "out"
    assert _repo_contracts(root, out) == 0
    report = yaml.safe_load(capsys.readouterr().out)
    index = _index(out)
    assert "tooling_profile" not in index
    assert declared_tooling_profile(index) is None
    assert {
        "field": "distribution.artifact_forms",
        "blocks": f"{REPO_CONTRACTS_FILE} tooling_profile",
    } in report["unknowns"]


def test_unknown_tokens_are_named_in_the_unknown():
    profile, unknowns = tooling_profile(
        {"distribution": {"artifact_forms": ["python_package", "wheel", "npm_package"]}}
    )
    assert profile is None
    assert "npm_package, wheel" in unknowns[0]["reason"]


@pytest.mark.parametrize(
    ("topology", "reason"),
    [
        (None, "was not supplied"),
        ({}, "declares no distribution.artifact_forms"),
        ({"distribution": {"artifact_forms": "python_package"}}, "declares no"),
        ({"distribution": {"artifact_forms": [1]}}, "non-string"),
    ],
)
def test_malformed_declarations_are_unknown(topology, reason):
    profile, unknowns = tooling_profile(topology)
    assert profile is None
    assert len(unknowns) == 1 and reason in unknowns[0]["reason"]


def test_declared_ecosystems_compose_sorted_and_deduplicated(monkeypatch):
    # The composition rule, independent of which tokens are mapped today.
    monkeypatch.setitem(node_birth.ECOSYSTEM_BY_ARTIFACT_FORM, "ts_form", "typescript")
    forms = ["ts_form", "python_package", "python_package"]
    assert tooling_profile({"distribution": {"artifact_forms": forms}}) == (
        "python+typescript",
        [],
    )
    assert tooling_profile({"distribution": {"artifact_forms": ["ts_form"]}}) == (
        "typescript",
        [],
    )
    assert tooling_profile(
        {"distribution": {"artifact_forms": ["python_package"]}}
    ) == ("python", [])


# The stable reader


def test_reader_refuses_values_outside_the_profile_set():
    base = {"schema": "l9.repo-contracts/v1"}
    for profile in TOOLING_PROFILES:
        assert declared_tooling_profile({**base, "tooling_profile": profile}) == profile
    for bad in ("Python", "typescript+python", "", None):
        with pytest.raises(ValueError):
            declared_tooling_profile({**base, "tooling_profile": bad})
    with pytest.raises(ValueError):
        declared_tooling_profile({"schema": "other/v1"})

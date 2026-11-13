"""Repository-operations renderers (candidate plumbing; no repository-operations IR schema yet)."""

from __future__ import annotations

import tomllib
from pathlib import Path

import pytest
import yaml

from l9_semantic_compiler.engine.errors import (
    InvalidTargetBinding,
    LoweringUnavailable,
    UnresolvedReference,
)
from l9_semantic_compiler.engine.models import TargetIR
from l9_semantic_compiler.passes.plan import construct_artifact_plan
from l9_semantic_compiler.passes.repository_operations import (
    MAKEFILE_BINDING,
    PYPROJECT_BINDING,
    argv_from_command,
    lower_makefile,
    lower_pyproject,
    render_makefile,
    render_pyproject,
)

ROOT = Path(__file__).resolve().parents[1]
CATALOG = ROOT / "authority/admitted/.github/binding_catalog.yaml"


def _binding(ref: str) -> dict:
    entries = yaml.safe_load(CATALOG.read_text())["bindings"]
    (entry,) = [e for e in entries if e.get("id") == ref]
    return entry


RESOLVED = {
    "package_identity": "ledger-node",
    "version_declaration": "0.1.0",
    "description": 'Ledger "node" \\ with\ttab and \x7f',
    "python_runtime_constraint": ">=3.11",
    "dependency_intent": ["PyYAML>=6.0"],
    "optional_dependency_groups": {"dev": ["pytest>=8"]},
    "cli_entrypoints": {"ledger-node": "ledger_node.cli:main"},
    "build_system": {
        "requires": ["setuptools>=68"],
        "build-backend": "setuptools.build_meta",
    },
    "package_layout": {"package_dir": {"": "src"}, "packages": ["ledger_node"]},
}


def test_pyproject_round_trips_and_is_deterministic():
    binding = _binding(PYPROJECT_BINDING)
    doc = lower_pyproject(binding, RESOLVED, ecosystem="python")
    first = render_pyproject(doc)
    assert first == render_pyproject(
        lower_pyproject(binding, dict(RESOLVED), ecosystem="python")
    )
    parsed = tomllib.loads(first.decode())
    assert parsed["project"]["description"] == RESOLVED["description"]
    assert parsed["project"]["scripts"] == {"ledger-node": "ledger_node.cli:main"}
    # Explicit layout (F-M2-2): no auto-discovery table is emitted.
    assert parsed["tool"]["setuptools"] == {
        "packages": ["ledger_node"],
        "package-dir": {"": "src"},
    }


def test_pyproject_renders_through_the_artifact_plan():
    doc = lower_pyproject(_binding(PYPROJECT_BINDING), RESOLVED, ecosystem="python")
    tir = TargetIR("l9.target-ir/v1", "p", "d", (PYPROJECT_BINDING,), "toml", doc)
    plan = construct_artifact_plan((tir,), [{"id": "x", "path": "pyproject.toml"}])
    assert (
        tomllib.loads(plan.artifacts[0].content.decode())["project"]["name"]
        == "ledger-node"
    )


@pytest.mark.parametrize(
    "field",
    sorted(
        [
            "package_identity",
            "version_declaration",
            "python_runtime_constraint",
            "dependency_intent",
            "build_system",
            "package_layout",
        ]
    ),
)
def test_pyproject_unresolved_required_field_fails_closed(field):
    resolved = {k: v for k, v in RESOLVED.items() if k != field}
    with pytest.raises(UnresolvedReference) as exc:
        lower_pyproject(_binding(PYPROJECT_BINDING), resolved, ecosystem="python")
    assert [m["field"] for m in exc.value.diagnostics["missing"]] == [field]


def test_pyproject_refuses_unresolved_ecosystem_undeclared_field_and_other_backend():
    binding = _binding(PYPROJECT_BINDING)
    with pytest.raises(UnresolvedReference):
        lower_pyproject(binding, RESOLVED, ecosystem=None)
    with pytest.raises(InvalidTargetBinding):
        lower_pyproject(binding, {**RESOLVED, "license": "MIT"}, ecosystem="python")
    other = {
        **RESOLVED,
        "build_system": {"requires": ["hatchling"], "build-backend": "hatchling.build"},
    }
    with pytest.raises(LoweringUnavailable):
        lower_pyproject(binding, other, ecosystem="python")
    with pytest.raises(InvalidTargetBinding):
        lower_pyproject(_binding(MAKEFILE_BINDING), RESOLVED, ecosystem="python")


@pytest.mark.parametrize(
    "layout",
    [
        {"where": ["src"]},
        {"package_dir": {"": "src"}},
        {"package_dir": {"": "../src"}, "packages": ["a"]},
        {"package_dir": {"": "/src"}, "packages": ["a"]},
        {"package_dir": {}, "packages": ["a"]},
        {"package_dir": {"": "src"}, "packages": ["a-b"]},
        {"package_dir": {"": "src"}, "packages": ["a", "a"]},
        {"package_dir": {"": "src"}, "packages": []},
        {"package_dir": {"": "src"}, "packages": ["a"], "where": ["src"]},
    ],
)
def test_pyproject_refuses_layout_that_is_not_explicit(layout):
    with pytest.raises(UnresolvedReference) as exc:
        lower_pyproject(
            _binding(PYPROJECT_BINDING),
            {**RESOLVED, "package_layout": layout},
            ecosystem="python",
        )
    assert exc.value.diagnostics == {"field": "package_layout"}


def test_makefile_renders_only_resolved_operations():
    payload = lower_makefile(
        _binding(MAKEFILE_BINDING),
        {
            "validate": {
                "status": "resolved",
                "argv": argv_from_command("python -m pytest"),
            },
            "test": {"status": "unknown"},
        },
    )
    text = render_makefile(payload).decode()
    assert "validate:\n\tpython -m pytest\n" in text
    assert "test:" not in text and "build:" not in text
    assert payload["omitted"] == [
        {"operation": "build", "status": "missing"},
        {"operation": "test", "status": "unknown"},
    ]


def test_makefile_quotes_and_escapes_dollar():
    payload = lower_makefile(
        _binding(MAKEFILE_BINDING),
        {"test": {"status": "resolved", "argv": ["pytest", "-k", "a b$HOME"]}},
    )
    assert "\tpytest -k 'a b$$HOME'\n" in render_makefile(payload).decode()


@pytest.mark.parametrize(
    "operations, error",
    [
        ({"deploy": {"status": "resolved", "argv": ["x"]}}, InvalidTargetBinding),
        ({"test": {"status": "resolved", "argv": ["true"]}}, UnresolvedReference),
        ({"test": {"status": "unknown"}}, UnresolvedReference),
        ({"test": {"status": "resolved", "argv": []}}, UnresolvedReference),
    ],
)
def test_makefile_refusals(operations, error):
    with pytest.raises(error):
        lower_makefile(_binding(MAKEFILE_BINDING), operations)


@pytest.mark.parametrize("command", ["a && b", "a | b", "a; b", "a > f", ""])
def test_command_must_be_a_single_plain_command(command):
    with pytest.raises(UnresolvedReference):
        argv_from_command(command)

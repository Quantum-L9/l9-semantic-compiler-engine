"""Node distribution: pyproject from declared packaging intent only (D-DIST, F-M2-1, F-M2-2).

The State packaging block below is State's own declaration at Quantum-L9/l9-wip agent/r5/STATE
401a94c (repository-spec.yaml ``packaging``), copied as data, with one addition: a machine-readable
``version_source.ref``. State declares the version source in prose only; the compiler realizes a
declared field reference, never prose.
"""

from __future__ import annotations

import copy
import tomllib
from pathlib import Path

import pytest
import yaml
from test_python_node import _node, _state_with_registration_symbol

from l9_semantic_compiler.engine.errors import (
    LoweringUnavailable,
    RevisionMismatch,
    UnresolvedReference,
)
from l9_semantic_compiler.passes.node_distribution import (
    NOT_DECLARED,
    PYPROJECT_FILE,
    import_coverage,
    node_distribution,
    package_layout,
    requirement_module,
)
from l9_semantic_compiler.product.compiler import verify_node_build, write_node_build

STATE_PACKAGING = {
    "status": "declared",
    "distribution_name": "l9-state",
    "import_package": "l9_state",
    "version": "0.1.0",
    "requires_python": ">=3.12",
    "build_system": {
        "backend": "setuptools.build_meta",
        "requires": ["setuptools>=75.0.0", "wheel"],
    },
    "runtime_dependencies": [
        "constellation-node-sdk @ git+https://github.com/Quantum-L9/Gate_SDK.git@v1",
        "fastapi>=0.115.0",
        "pydantic>=2.9.0",
        "rfc8785==0.1.4",
    ],
    "optional_dependencies": {
        "server": ["pymongo==4.18.2"],
        "dev": ["pymongo==4.18.2", "pytest>=8.3.0"],
    },
    "node_distribution": {
        "name": "l9-state-node",
        "status": "owner_confirmed",
        "version_source": {"ref": "packaging.version", "status": "owner_proposed"},
    },
}
STATE_PACKAGES = [
    "l9_state",
    "l9_state.adapters",
    "l9_state.bindings",
    "l9_state_node",
]
LAYOUT = {"package_dir": {"": "src"}, "packages": ["a"]}


def _with_packaging(args, packaging):
    path = Path(args["repository_path"])
    repository = yaml.safe_load(path.read_text())
    repository["packaging"] = packaging
    path.write_text(yaml.safe_dump(repository, sort_keys=False))
    return args


def _state_node(tmp_path, packaging=STATE_PACKAGING):
    return _node(
        _with_packaging(
            _state_with_registration_symbol(tmp_path), copy.deepcopy(packaging)
        )
    )


# ── import coverage ──────────────────────────────────────────────────────────


def test_requirement_module_is_the_normalized_distribution_name():
    assert requirement_module("constellation-node-sdk @ git+https://x/y.git@v1") == (
        "constellation_node_sdk"
    )
    assert requirement_module("Foo.Bar_baz>=1") == "foo_bar_baz"
    with pytest.raises(UnresolvedReference):
        requirement_module(">=1")


def test_coverage_records_base_and_every_covering_extra_and_skips_stdlib():
    coverage = import_coverage(
        ["json", "__future__", "pydantic", "pymongo"],
        runtime=["pydantic>=2"],
        extras={"server": ["pymongo==4"], "dev": ["pymongo==4", "pytest"]},
    )
    assert coverage == {
        "pydantic": {"group": "base", "requirement": "pydantic>=2"},
        "pymongo": {
            "group": "extra",
            "extras": ["dev", "server"],
            "requirements": ["pymongo==4", "pymongo==4"],
        },
    }


@pytest.mark.parametrize(
    "module, runtime",
    [
        # Transitive provision does not count: fastapi arrives with the SDK but is not declared.
        ("fastapi", ["constellation-node-sdk @ git+https://x/y.git@v1"]),
        # No import-name mapping is inferred (PyYAML provides yaml, but nothing declares that).
        ("yaml", ["PyYAML>=6"]),
    ],
)
def test_uncovered_import_is_refused_naming_the_module(module, runtime):
    with pytest.raises(UnresolvedReference) as exc:
        import_coverage([module], runtime=runtime, extras={})
    assert exc.value.diagnostics["module"] == module


# ── explicit layout ──────────────────────────────────────────────────────────


def test_layout_lists_every_package_under_one_root():
    assert package_layout(
        [
            "src/a/__init__.py",
            "src/a/b/__init__.py",
            "src/a/b/c.py",
            "src/d/__init__.py",
        ]
    ) == {"package_dir": {"": "src"}, "packages": ["a", "a.b", "d"]}


@pytest.mark.parametrize(
    "paths",
    [
        ["src/a/__init__.py", "lib/b/__init__.py"],
        ["src/a/__init__.py", "src/top.py"],
        ["src/a/__init__.py", "src/a/b/c.py"],
        ["a.py"],
        [],
    ],
)
def test_layout_that_is_not_a_package_tree_is_not_realized(paths):
    with pytest.raises(LoweringUnavailable):
        package_layout(paths)


# ── declared node distribution ───────────────────────────────────────────────


def test_absent_packaging_declares_no_distribution():
    assert node_distribution({}, layout=LAYOUT, modules=[]) is None


@pytest.mark.parametrize(
    "mutate, field",
    [
        (lambda p: p.pop("node_distribution"), "packaging.node_distribution"),
        (
            lambda p: p["node_distribution"].pop("name"),
            "packaging.node_distribution.name",
        ),
        (
            lambda p: p["node_distribution"].update(name="L9_State"),
            "packaging.node_distribution.name",
        ),
        (
            lambda p: p["node_distribution"]["version_source"].pop("ref"),
            "packaging.node_distribution.version_source.ref",
        ),
        (
            lambda p: p["node_distribution"]["version_source"].update(
                ref="packaging.requires_python"
            ),
            "packaging.node_distribution.version_source.ref",
        ),
        (lambda p: p.pop("version"), "packaging.version"),
        (lambda p: p.pop("runtime_dependencies"), "packaging.runtime_dependencies"),
    ],
)
def test_undeclared_or_unrealizable_field_fails_closed_naming_it(mutate, field):
    packaging = copy.deepcopy(STATE_PACKAGING)
    mutate(packaging)
    with pytest.raises(UnresolvedReference) as exc:
        node_distribution({"packaging": packaging}, layout=LAYOUT, modules=[])
    assert exc.value.diagnostics["field"] == field


# ── node-build ───────────────────────────────────────────────────────────────


def test_state_node_without_packaging_records_not_declared_and_no_pyproject(
    tmp_path,
):
    build = _node(_state_with_registration_symbol(tmp_path))
    assert build.manifest["distribution"] == {"status": NOT_DECLARED}
    assert PYPROJECT_FILE not in {a.relative_path for a in build.plan.artifacts}


def test_state_node_pyproject_is_rendered_from_declared_values_only(tmp_path):
    build = _state_node(tmp_path / "state")
    (artifact,) = [a for a in build.plan.artifacts if a.relative_path == PYPROJECT_FILE]
    pyproject = tomllib.loads(artifact.content.decode())
    assert pyproject["project"] == {
        "name": "l9-state-node",
        "version": "0.1.0",
        "requires-python": ">=3.12",
        "dependencies": STATE_PACKAGING["runtime_dependencies"],
        "optional-dependencies": STATE_PACKAGING["optional_dependencies"],
    }
    # Explicit layout: exactly the planned package directories, no auto-discovery.
    planned = sorted(
        a.relative_path[len("src/") : -len("/__init__.py")].replace("/", ".")
        for a in build.plan.artifacts
        if a.relative_path.endswith("/__init__.py")
    )
    assert planned == STATE_PACKAGES
    assert pyproject["tool"] == {
        "setuptools": {"packages": STATE_PACKAGES, "package-dir": {"": "src"}}
    }
    distribution = build.manifest["distribution"]
    assert distribution["name"] == "l9-state-node"
    assert distribution["name_status"] == "owner_confirmed"
    assert distribution["version_source"] == "packaging.version"
    assert distribution["version_source_status"] == "owner_proposed"
    coverage = distribution["import_coverage"]
    # Imported by the generated composition root and by the bound Gate adapter.
    assert coverage["fastapi"] == {"group": "base", "requirement": "fastapi>=0.115.0"}
    assert coverage["constellation_node_sdk"]["group"] == "base"
    assert coverage["pymongo"]["group"] == "extra"
    assert coverage["pymongo"]["extras"] == ["dev", "server"]
    assert not {"l9_state", "l9_state_node", "json"} & set(coverage)


def test_state_node_with_fastapi_undeclared_is_refused_naming_fastapi(tmp_path):
    packaging = copy.deepcopy(STATE_PACKAGING)
    packaging["runtime_dependencies"].remove("fastapi>=0.115.0")
    with pytest.raises(UnresolvedReference) as exc:
        _state_node(tmp_path, packaging)
    assert exc.value.diagnostics["module"] == "fastapi"


def test_written_pyproject_is_verified_against_its_recorded_digest(tmp_path):
    build = _state_node(tmp_path / "state")
    out = tmp_path / "node"
    write_node_build(build, out)
    assert verify_node_build(out)["distribution"]["pyproject"]["path"] == PYPROJECT_FILE
    (out / PYPROJECT_FILE).write_bytes((out / PYPROJECT_FILE).read_bytes() + b"\n")
    with pytest.raises(RevisionMismatch):
        verify_node_build(out)

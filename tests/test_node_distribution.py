"""Node distribution: pyproject from declared packaging intent only (D-DIST, F-M2-1, F-M2-2).

The State packaging block below is State's own declaration at Quantum-L9/l9-wip agent/r5/STATE
401a94c (repository-spec.yaml ``packaging``), copied as data, with one addition: a machine-readable
``version_source.ref``, and ``extras: [server]`` (requested of State by the coordinator). State
declares the version source in prose only; the compiler realizes a declared field reference, never
prose.
"""

from __future__ import annotations

import copy
import subprocess
import sys
import tomllib
import zipfile
from pathlib import Path

import pytest
import yaml
from locked_products import give_lock
from test_python_node import _node, _state_with_registration_symbol

from l9_semantic_compiler.engine.errors import (
    LoweringUnavailable,
    RevisionMismatch,
    UnresolvedReference,
)
from l9_semantic_compiler.passes.node_distribution import (
    NOT_DECLARED,
    PYPROJECT_FILE,
    dependency_identity,
    import_coverage,
    node_distribution,
    package_layout,
    requirement_module,
)
from l9_semantic_compiler.product.compiler import verify_node_build, write_node_build

# The Gate SDK's immutable commit the product declares (not chosen by the compiler). The product's
# own repository-spec records this exact resolution; a moving ref is never pinned here.
GATE_SDK_COMMIT = "bc1c74c06d70126e82eba73c47df8f2f2af4bc2b"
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
        f"constellation-node-sdk @ git+https://github.com/Quantum-L9/Gate_SDK.git@{GATE_SDK_COMMIT}",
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
        "extras": ["server"],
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
    # SCE-M2: the product's lock must be the lock of this declaration. STATE_PACKAGING has a real
    # one; any other declaration is a product without a lock (its image is a typed Unknown).
    lock = path.parent / "uv.lock"
    if packaging == STATE_PACKAGING:
        give_lock(path.parent, "state-packaging")
    elif lock.exists():
        lock.unlink()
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


# ── exact artifact identity ──────────────────────────────────────────────────


def test_index_requirement_identity_is_the_declared_intent():
    assert dependency_identity("pydantic>=2.9.0") == {
        "name": "pydantic",
        "requirement": "pydantic>=2.9.0",
        "kind": "index",
        "commit": None,
        "owner": None,
    }


def test_direct_url_requirement_identity_is_its_immutable_commit():
    requirement = f"constellation-node-sdk @ git+https://github.com/Quantum-L9/Gate_SDK.git@{GATE_SDK_COMMIT}"
    assert dependency_identity(requirement) == {
        "name": "constellation_node_sdk",
        "requirement": requirement,
        "kind": "direct",
        "commit": GATE_SDK_COMMIT,
        "owner": None,
    }


@pytest.mark.parametrize(
    "requirement, name, owner",
    [
        (
            "constellation-node-sdk @ git+https://github.com/Quantum-L9/Gate_SDK.git@v1",
            "constellation_node_sdk",
            "Gate_SDK",
        ),
        (
            "other-sdk @ git+https://github.com/example/sdk.git@main",
            "other_sdk",
            "product_owner",
        ),
    ],
)
def test_a_moving_ref_records_the_owner_that_must_pin_it(requirement, name, owner):
    """A moving ref is never pinned or re-channelled: its identity is the named owner's to pin."""
    assert dependency_identity(requirement) == {
        "name": name,
        "requirement": requirement,
        "kind": "direct",
        "commit": None,
        "owner": owner,
    }


def test_a_declared_moving_ref_is_recorded_unresolved_not_guessed():
    packaging = copy.deepcopy(STATE_PACKAGING)
    packaging["runtime_dependencies"][0] = (
        "constellation-node-sdk @ git+https://github.com/Quantum-L9/Gate_SDK.git@v1"
    )
    distribution = node_distribution(
        {"packaging": packaging}, layout=LAYOUT, modules=["constellation_node_sdk"]
    )
    (sdk,) = distribution.record["dependency_identities"][:1]
    assert sdk == {
        "name": "constellation_node_sdk",
        "requirement": (
            "constellation-node-sdk @ git+https://github.com/Quantum-L9/Gate_SDK.git@v1"
        ),
        "kind": "direct",
        "commit": None,
        "owner": "Gate_SDK",
    }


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
        *(
            (
                lambda p, ref=ref: p["node_distribution"]["version_source"].update(
                    ref=ref
                ),
                "packaging.node_distribution.version_source.ref",
            )
            for ref in ([], {}, ["packaging.version"], {"a": 1}, 7, None)
        ),
        (lambda p: p.pop("version"), "packaging.version"),
        (
            lambda p: p["node_distribution"].pop("extras"),
            "packaging.node_distribution.extras",
        ),
        (
            lambda p: p["node_distribution"].update(extras=["mongo"]),
            "packaging.node_distribution.extras",
        ),
        (
            lambda p: p["node_distribution"].update(extras=["server", "server"]),
            "packaging.node_distribution.extras",
        ),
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
        # Only the extras the node declares it carries; the library's `dev` extra is not carried.
        "optional-dependencies": {"server": ["pymongo==4.18.2"]},
    }
    # Explicit layout: exactly the planned package directories, no auto-discovery.
    planned = sorted(
        a.relative_path[len("src/") : -len("/__init__.py")].replace("/", ".")
        for a in build.plan.artifacts
        if a.relative_path.endswith("/__init__.py")
    )
    assert planned == STATE_PACKAGES
    assert pyproject["tool"] == {
        "setuptools": {
            "packages": STATE_PACKAGES,
            "package-dir": {"": "src"},
            "package-data": {"l9_state_node": ["py.typed"]},
        }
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
    assert coverage["pymongo"]["extras"] == ["server"]
    assert distribution["extras"] == ["server"]
    assert distribution["dependency_identities"] == [
        {
            "name": "constellation_node_sdk",
            "requirement": (
                f"constellation-node-sdk @ git+https://github.com/Quantum-L9/Gate_SDK.git@{GATE_SDK_COMMIT}"
            ),
            "kind": "direct",
            "commit": GATE_SDK_COMMIT,
            "owner": None,
        },
        {
            "name": "fastapi",
            "requirement": "fastapi>=0.115.0",
            "kind": "index",
            "commit": None,
            "owner": None,
        },
        {
            "name": "pydantic",
            "requirement": "pydantic>=2.9.0",
            "kind": "index",
            "commit": None,
            "owner": None,
        },
        {
            "name": "rfc8785",
            "requirement": "rfc8785==0.1.4",
            "kind": "index",
            "commit": None,
            "owner": None,
        },
    ]
    assert distribution["optional_dependency_identities"] == {
        "server": [
            {
                "name": "pymongo",
                "requirement": "pymongo==4.18.2",
                "kind": "index",
                "commit": None,
                "owner": None,
            }
        ]
    }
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


def test_an_extra_the_node_does_not_carry_covers_nothing(tmp_path):
    """pymongo is declared in `dev` and `server`; a node carrying neither is refused on pymongo."""
    packaging = copy.deepcopy(STATE_PACKAGING)
    packaging["node_distribution"]["extras"] = []
    with pytest.raises(UnresolvedReference) as exc:
        _state_node(tmp_path, packaging)
    assert exc.value.diagnostics["module"] == "pymongo"


def test_built_wheel_contains_exactly_the_planned_packages_and_modules(tmp_path):
    """F-M2-2: the explicit layout yields a wheel holding the node's files and nothing else.

    Built offline with the environment's setuptools (dev dependency), without dependencies.
    """
    build = _state_node(tmp_path / "state")
    out = tmp_path / "node"
    write_node_build(build, out)
    dist = tmp_path / "dist"
    subprocess.run(
        [
            sys.executable,
            "-m",
            "pip",
            "wheel",
            "--no-build-isolation",
            "--no-deps",
            "--no-index",
            "--quiet",
            "--wheel-dir",
            str(dist),
            str(out),
        ],
        check=True,
        cwd=tmp_path,
    )
    (wheel,) = dist.glob("*.whl")
    assert wheel.name == "l9_state_node-0.1.0-py3-none-any.whl"
    names = zipfile.ZipFile(wheel).namelist()
    payload = sorted(
        n for n in names if not n.startswith("l9_state_node-0.1.0.dist-info/")
    )
    planned = sorted(
        a.relative_path[len("src/") :]
        for a in build.plan.artifacts
        if a.relative_path.endswith((".py", "/py.typed"))
    )
    assert payload == planned
    assert "l9_state_node/py.typed" in payload
    assert (
        sorted(
            n.rsplit("/", 1)[0].replace("/", ".")
            for n in payload
            if n.endswith("/__init__.py")
        )
        == STATE_PACKAGES
    )

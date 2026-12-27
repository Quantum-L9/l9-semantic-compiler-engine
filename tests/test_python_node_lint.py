"""Generated Python Gate Node modules pass the organization lint preset (SCE-G8-NODE-LINT, CNV-16).

A node's generated package is committed into the consumer repository, whose ``make check`` runs
``ruff check`` and ``ruff format --check`` under the Core python-tooling preset. Generated code that
fails that preset is a compiler defect, so these tests render real nodes, lay them out as a
consumer would (``src/<package>`` beside the bound sources), and run the pinned Ruff over them with
the Core preset. The preset is vendored byte for byte from l9-ci-core
``presets/python-tooling/ruff.toml`` at ``c0e7cd53bad52bd074d79207f213eee8bea83a55`` and its digest is
checked, so a silent edit to the fixture cannot weaken the check.

They also prove the emitter changed layout only: every generated module parses to the very ast its
builder returned, imports compared as a set because isort fixes their order.
"""

from __future__ import annotations

import ast
import copy
import hashlib
import re
import subprocess
import sys
from pathlib import Path

import pytest
from test_node_birth import _birth_args
from test_python_node import _ledger_node, _node

from l9_semantic_compiler.passes import python_node
from l9_semantic_compiler.product import compiler as product_compiler

ROOT = Path(__file__).resolve().parents[1]
CORE_PRESET = ROOT / "tests/fixtures/core_python_tooling/ruff.toml"
CORE_PRESET_SHA256 = "af57d8354e87724ef053ce890c4b220d2e7669e76fa2799df4e799a7c79784c7"


def _pinned_ruff() -> str:
    """The Ruff version Core's toolchain lock pins (requirements-ci.txt), which CI installs."""
    text = (ROOT / "requirements-ci.txt").read_text(encoding="utf-8")
    match = re.search(r"^ruff==(\S+)$", text, flags=re.MULTILINE)
    assert match, "requirements-ci.txt pins no ruff version"
    return match.group(1)


def _ruff(*args: str, cwd: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "ruff", *args],
        cwd=cwd,
        capture_output=True,
        text=True,
        check=False,
    )


def _lay_out(tmp_path: Path, artifacts: dict[str, bytes]) -> Path:
    """A consumer checkout: the Core preset at the root, the node's Python under ``src/``."""
    root = tmp_path / "consumer"
    root.mkdir()
    preset = CORE_PRESET.read_bytes()
    assert hashlib.sha256(preset).hexdigest() == CORE_PRESET_SHA256
    (root / "ruff.toml").write_bytes(preset)
    for relative, content in artifacts.items():
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
    return root


def _assert_core_preset_accepts(root: Path, package: str) -> None:
    version = _ruff("--version", cwd=root)
    assert version.returncode == 0, version.stderr
    assert version.stdout.split() == ["ruff", _pinned_ruff()]
    target = f"src/{package}"
    check = _ruff("check", "--no-cache", "--config", "ruff.toml", target, cwd=root)
    assert check.returncode == 0, check.stdout + check.stderr
    fmt = _ruff(
        "format",
        "--check",
        "--diff",
        "--no-cache",
        "--config",
        "ruff.toml",
        target,
        cwd=root,
    )
    assert fmt.returncode == 0, fmt.stdout + fmt.stderr


def _python_artifacts(build) -> dict[str, bytes]:
    return {
        a.relative_path: a.content
        for a in build.plan.artifacts
        if a.relative_path.endswith(".py")
    }


def _generated(build) -> dict[str, bytes]:
    paths = {g["path"] for g in build.manifest["generated"]}
    return {p: c for p, c in _python_artifacts(build).items() if p in paths}


def test_state_node_modules_pass_the_core_ruff_preset(tmp_path):
    build = _node(_birth_args(tmp_path / "state"))
    generated = _generated(build)
    assert sorted(generated) == [
        "src/l9_state_node/__init__.py",
        "src/l9_state_node/asgi.py",
        "src/l9_state_node/composition.py",
    ]
    root = _lay_out(tmp_path, _python_artifacts(build))
    _assert_core_preset_accepts(root, "l9_state_node")


def test_second_node_modules_pass_the_core_ruff_preset(tmp_path):
    build = _node(_ledger_node(tmp_path / "ledger"))
    package = build.manifest["package"]
    assert _generated(build)
    root = _lay_out(tmp_path, _python_artifacts(build))
    _assert_core_preset_accepts(root, package)


def test_generated_modules_are_byte_identical_across_two_runs(tmp_path):
    first = _generated(_node(_birth_args(tmp_path / "one")))
    second = _generated(_node(_birth_args(tmp_path / "two")))
    assert first == second


def _state_build_and_payload(tmp_path, monkeypatch):
    """Build the State birth package and keep the lowered payload its modules were rendered from."""
    captured: list[dict] = []
    original = product_compiler.node_modules

    def recording(payload):
        captured.append(copy.deepcopy(dict(payload)))
        return original(payload)

    monkeypatch.setattr(product_compiler, "node_modules", recording)
    build = _node(_birth_args(tmp_path))
    assert len(captured) == 1 and captured[0]["runtime"] is not None
    return build, captured[0]


def _stressed_payload(state_payload: dict) -> dict:
    """The State payload pushed past every line the emitter may have to wrap."""
    payload = copy.deepcopy(state_payload)
    second = copy.deepcopy(payload["inbound"][0])
    second.update(
        implementation_module="l9_state_extension.services.extended_service_implementation",
        implementation_class="ExtendedStateServiceImplementationWithAVeryLongName",
        registration_module="l9_state_extension.bindings.gate_registration_adapter_module",
        registration_callable="bind_extended_state_service_handlers_through_the_gate",
        port_ref="urn:l9:state:port:ExtendedGateActionsWithAVeryLongPortIdentifier:1.0",
        implementation_ref="src/l9_state_extension/services/extended_service_implementation.py"
        "::ExtendedStateServiceImplementationWithAVeryLongName",
        registration_ref="src/l9_state_extension/bindings/gate_registration_adapter_module.py"
        "::bind_extended_state_service_handlers_through_the_gate",
    )
    payload["inbound"].append(second)
    payload["actions"] = payload["actions"] + [
        f"state.extension.operation_with_a_deliberately_long_name_{i:02d}"
        for i in range(6)
    ]
    payload["product_ref"] = (
        "l9.state.with-a-product-reference-long-enough-to-wrap-its-lines"
    )
    return payload


def test_stressed_payload_still_passes_the_core_ruff_preset(tmp_path, monkeypatch):
    build, state_payload = _state_build_and_payload(tmp_path / "state", monkeypatch)
    payload = _stressed_payload(state_payload)
    rendered = {
        f"src/{payload['package']}/{name}.py": python_node.render_python(
            {"module": name, "node": payload}
        )
        for name in ("__init__", "composition", "asgi")
    }
    artifacts = {**_python_artifacts(build), **rendered}
    # Ruff classifies an import first-party only when its module exists under src/, as the bound
    # sources do in a consumer checkout (they are carried byte for byte); the synthetic extension
    # inbound's modules are therefore laid out too.
    for entry in payload["inbound"][1:]:
        for key in ("implementation_module", "registration_module"):
            parts = entry[key].split(".")
            for depth in range(1, len(parts)):
                artifacts.setdefault(f"src/{'/'.join(parts[:depth])}/__init__.py", b"")
            artifacts[f"src/{'/'.join(parts)}.py"] = b""
    root = _lay_out(tmp_path, artifacts)
    _assert_core_preset_accepts(root, payload["package"])


def _without_imports(tree: ast.Module) -> tuple[list[str], list[tuple]]:
    body = [n for n in tree.body if not isinstance(n, (ast.Import, ast.ImportFrom))]
    imports = sorted(
        (
            type(n).__name__,
            getattr(n, "module", None),
            getattr(n, "level", 0),
            tuple(sorted((a.name, a.asname or "") for a in n.names)),
        )
        for n in tree.body
        if isinstance(n, (ast.Import, ast.ImportFrom))
    )
    return [ast.dump(n) for n in body], imports


@pytest.mark.parametrize("module", ["__init__", "composition", "asgi"])
def test_emitted_source_is_the_builders_ast_exactly(tmp_path, monkeypatch, module):
    _, state_payload = _state_build_and_payload(tmp_path, monkeypatch)
    for payload in (state_payload, _stressed_payload(state_payload)):
        built = python_node._MODULES[module](payload)
        # ast.unparse is only the independent reference here: re-parsing it fills the fields an
        # ast built in code leaves unset (type_params), so both sides dump alike.
        reference = ast.parse(ast.unparse(ast.fix_missing_locations(built)))
        emitted = ast.parse(
            python_node.render_python({"module": module, "node": payload})
        )
        assert _without_imports(emitted) == _without_imports(reference)


def _statements(count: int) -> bytes:
    """One assignment of each shape for every object name of up to *count* characters."""
    body: list[ast.stmt] = []
    for size in range(1, count):
        name = "o" * size
        for args in ([], [ast.Constant(value="x")], [ast.Name(id="n" * 60)]):
            call = ast.Call(
                func=ast.Name(id=f"_Construct_{name}"), args=args, keywords=[]
            )
            target = ast.Name(id=f"obj_{name}")
            body.append(ast.Assign(targets=[target], value=call))
            body.append(
                ast.AnnAssign(
                    target=target, annotation=ast.Name(id="Any"), value=call, simple=1
                )
            )
    lines = [line for node in body for line in python_node._statement(node, 1)]
    return ("def build():\n" + "\n".join(lines) + "\n").encode()


def test_an_assignment_of_any_name_length_is_laid_out_as_ruff_lays_it_out(tmp_path):
    """Names from about 36 characters used to fail the consumer's ``ruff format --check``."""
    root = _lay_out(tmp_path, {"src/names/module.py": _statements(75)})
    found = _ruff(
        "format",
        "--check",
        "--diff",
        "--no-cache",
        "--config",
        "ruff.toml",
        "src/names",
        cwd=root,
    )
    assert found.returncode == 0, found.stdout[:3000] + found.stderr

"""SCE-GDR-01 GDR-E1 (finding F2): a missing declaration input is a typed refusal, never a traceback.

``compile_product`` and ``generate_product_lock`` read the product's declaration inputs. A missing
file, a directory in its place, or an unreadable file now refuses with the compiler's existing
missing-input failure, ``UNSATISFIED_PRECONDITION`` (``engine/errors.py`` ``UnsatisfiedPrecondition``;
resolution text in ``engine/failures.py``). The diagnostics have the same shape the CLI's node-input
check uses (``cli._require_node_inputs``): ``missing`` names the path, ``inputs`` names the input.

The optional contract catalog keeps its established contract (``tests/test_product.py``
``test_missing_declared_contract_catalog_is_unresolved_not_a_crash``): a missing declared catalog
leaves the manifest unresolved and is never a crash.

The inputs are the repository's own self-host declaration; each test replaces exactly one of them.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest
import yaml

from l9_semantic_compiler.engine.errors import UnsatisfiedPrecondition
from l9_semantic_compiler.product.compiler import (
    compile_product,
    generate_product_lock,
    write_product_build,
)

ROOT = Path(__file__).resolve().parents[1]
INPUTS = {
    "topology": ("topology_path", ROOT / "product-topology.yaml"),
    "repository_spec": ("repository_path", ROOT / "repository-spec.yaml"),
    "workflow_spec": ("workflow_path", ROOT / "workflow-spec.yaml"),
    "authority_lock": ("authority_lock_path", ROOT / "semantics.lock.yaml"),
}
CATALOG = ROOT / "contracts" / "compiler-core.yaml"
CODE = "l9.semantic-compiler.error/UNSATISFIED_PRECONDITION"


def _kwargs(**override) -> dict:
    args = {keyword: path for keyword, path in INPUTS.values()}
    args["contract_catalog_path"] = CATALOG
    args.update(override)
    return args


def _absent(tmp_path: Path, name: str, shape: str) -> Path:
    path = tmp_path / f"{name}.yaml"
    if shape == "directory":
        path.mkdir()
    return path


@pytest.mark.parametrize("shape", ["missing", "directory"])
@pytest.mark.parametrize("name", sorted(INPUTS))
def test_compile_product_refuses_a_missing_declaration_input_by_name(
    tmp_path, name, shape
):
    keyword, _ = INPUTS[name]
    absent = _absent(tmp_path, name, shape)
    with pytest.raises(UnsatisfiedPrecondition) as refused:
        compile_product(**_kwargs(**{keyword: absent}))
    assert refused.value.typed_ref == CODE
    assert refused.value.diagnostics == {
        "missing": [str(absent)],
        "inputs": {name: str(absent)},
    }


def test_the_refusal_is_deterministic(tmp_path):
    absent = tmp_path / "product-topology.yaml"
    refusals = []
    for _ in range(2):
        with pytest.raises(UnsatisfiedPrecondition) as refused:
            compile_product(**_kwargs(topology_path=absent))
        refusals.append(
            (refused.value.typed_ref, str(refused.value), refused.value.diagnostics)
        )
    assert refusals[0] == refusals[1]


@pytest.mark.parametrize("name", ["topology", "repository_spec", "workflow_spec"])
def test_generate_product_lock_refuses_a_missing_declaration_input(tmp_path, name):
    keyword, _ = INPUTS[name]
    absent = tmp_path / f"{name}.yaml"
    args = {
        k: v
        for k, v in _kwargs(**{keyword: absent}).items()
        if k in {"topology_path", "repository_path", "workflow_path"}
    }
    with pytest.raises(UnsatisfiedPrecondition) as refused:
        generate_product_lock(
            **args,
            authority_root=ROOT,
            authority_revision="0" * 40,
            lock_path=tmp_path / "out" / "semantics.lock.yaml",
        )
    assert refused.value.diagnostics["missing"] == [str(absent)]
    assert not (tmp_path / "out").exists()


def test_a_missing_declared_contract_catalog_stays_unresolved_not_refused(tmp_path):
    build = compile_product(**_kwargs(contract_catalog_path=tmp_path / "absent.yaml"))
    assert build.resolved is False
    gate = build.product_manifest["resolved_manifest_gate"]
    assert gate["local_contract_catalog_valid"] is False


@pytest.mark.parametrize("name", ["topology", "workflow_spec"])
def test_product_lock_command_prints_the_typed_refusal_without_a_traceback(
    tmp_path, name
):
    flags = {
        "topology": "--topology",
        "repository_spec": "--repository-spec",
        "workflow_spec": "--workflow-spec",
    }
    argv = [
        sys.executable,
        "-m",
        "l9_semantic_compiler",
        "product-lock",
        "--topology",
        str(INPUTS["topology"][1]),
        "--repository-spec",
        str(INPUTS["repository_spec"][1]),
        "--workflow-spec",
        str(INPUTS["workflow_spec"][1]),
        "--authority-root",
        str(ROOT),
        "--authority-revision",
        "0" * 40,
        "--output",
        str(tmp_path / "out" / "semantics.lock.yaml"),
    ]
    absent = tmp_path / f"{name}.yaml"
    argv[argv.index(flags[name]) + 1] = str(absent)
    result = subprocess.run(argv, capture_output=True, text=True, cwd=ROOT, check=False)
    assert result.returncode == 2, result.stderr
    assert "Traceback" not in result.stderr + result.stdout
    refusal = yaml.safe_load(result.stdout)
    assert refusal["status"] == "refused"
    assert refusal["typed_failure"] == CODE
    assert refusal["diagnostics"]["missing"] == [str(absent)]
    assert not (tmp_path / "out").exists()


def test_complete_inputs_build_byte_identically(tmp_path):
    """Regression: with every input present, outputs and receipts are unchanged and stable.

    The committed self-host artifacts are checked byte for byte by tests/test_selfhost.py; this
    adds a direct two-run identity check of every product-build output, receipts included.
    """
    outputs = []
    for run in ("a", "b"):
        build = compile_product(**_kwargs())
        paths = write_product_build(build, tmp_path / run)
        outputs.append(
            {
                p.relative_to(tmp_path / run).as_posix(): p.read_bytes()
                for p in map(Path, paths)
            }
        )
    assert outputs[0] == outputs[1]
    assert outputs[0]


@pytest.mark.parametrize("name", sorted(INPUTS))
def test_product_build_command_prints_the_typed_refusal_without_a_traceback(
    tmp_path, name
):
    """F2's reproduction, generalized: product-build with one input absent refuses, exit 2."""
    flags = {
        "topology": "--topology",
        "repository_spec": "--repository-spec",
        "workflow_spec": "--workflow-spec",
        "authority_lock": "--authority-lock",
    }
    absent = tmp_path / f"{name}.yaml"
    out = tmp_path / "out"
    argv = [sys.executable, "-m", "l9_semantic_compiler", "product-build"]
    argv += ["--output-dir", str(out), "--contract-catalog", str(CATALOG)]
    for other, flag in flags.items():
        argv += [flag, str(absent if other == name else INPUTS[other][1])]
    result = subprocess.run(argv, capture_output=True, text=True, cwd=ROOT, check=False)
    assert result.returncode == 2, result.stderr
    assert "Traceback" not in result.stderr + result.stdout
    refusal = yaml.safe_load(result.stdout)
    assert refusal == {
        "status": "refused",
        "typed_failure": CODE,
        "message": f"required declaration inputs are missing: {absent}",
        "diagnostics": {"missing": [str(absent)], "inputs": {name: str(absent)}},
    }
    assert not out.exists()


def test_product_build_from_a_directory_without_declarations_refuses(tmp_path):
    """The exact F2 reproduction: run from a directory holding no product-topology.yaml."""
    out = tmp_path / "out"
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "l9_semantic_compiler",
            "product-build",
            "--output-dir",
            str(out),
            "--authority-lock",
            str(ROOT / "semantics.lock.yaml"),
        ],
        capture_output=True,
        text=True,
        cwd=tmp_path,
        check=False,
    )
    assert result.returncode == 2, result.stderr
    assert "Traceback" not in result.stderr + result.stdout
    refusal = yaml.safe_load(result.stdout)
    assert refusal["typed_failure"] == CODE
    assert refusal["diagnostics"]["inputs"] == {"topology": "product-topology.yaml"}
    assert not out.exists()


# ── Stage 14: the authority lock read after the product build ────────────────────────────────
#
# With --authority-root, compile_product tolerates an absent lock (the manifest is unresolved, not
# refused), so Stage 14 is the first reader that needs it. It used to read the lock unguarded and
# die with FileNotFoundError; it now refuses exactly as every other missing declaration input does.


@pytest.mark.parametrize("shape", ["missing", "directory"])
def test_implementation_authority_refuses_a_missing_lock_by_name(tmp_path, shape):
    from l9_semantic_compiler.product.compiler import implementation_authority

    absent = _absent(tmp_path, "authority_lock", shape)
    with pytest.raises(UnsatisfiedPrecondition) as refused:
        implementation_authority(absent)
    assert refused.value.typed_ref == CODE
    assert refused.value.diagnostics == {
        "missing": [str(absent)],
        "inputs": {"authority_lock": str(absent)},
    }


@pytest.mark.parametrize(
    "raw, problem",
    [
        (b"- not\n- a mapping\n", "semantics lock is not a mapping"),
        (b"authority: [unclosed\n", "semantics lock is not parseable YAML"),
    ],
)
def test_implementation_authority_refuses_a_lock_that_is_not_one_mapping(
    tmp_path, raw, problem
):
    from l9_semantic_compiler.engine.errors import InvalidSpec
    from l9_semantic_compiler.product.compiler import implementation_authority

    lock = tmp_path / "semantics.lock.yaml"
    lock.write_bytes(raw)
    with pytest.raises(InvalidSpec) as refused:
        implementation_authority(lock)
    assert str(refused.value) == problem
    assert refused.value.diagnostics["authority_lock"] == str(lock)


@pytest.mark.parametrize("target_binding", [None, "l9.binding/python-gate-node@1"])
def test_implementation_build_command_refuses_a_missing_lock_without_a_traceback(
    tmp_path, target_binding
):
    """The reproduction: implementation-build, --authority-root given, the lock file absent."""
    absent = tmp_path / "semantics.lock.yaml"
    out = tmp_path / "out"
    argv = [sys.executable, "-m", "l9_semantic_compiler", "implementation-build"]
    argv += ["--output-dir", str(out), "--contract-catalog", str(CATALOG)]
    argv += ["--topology", str(INPUTS["topology"][1])]
    argv += ["--repository-spec", str(INPUTS["repository_spec"][1])]
    argv += ["--workflow-spec", str(INPUTS["workflow_spec"][1])]
    argv += ["--authority-lock", str(absent), "--authority-root", str(tmp_path)]
    if target_binding is not None:
        argv += ["--target-binding", target_binding]
    result = subprocess.run(argv, capture_output=True, text=True, cwd=ROOT, check=False)
    assert result.returncode == 2, result.stderr
    assert "Traceback" not in result.stderr + result.stdout
    assert yaml.safe_load(result.stdout) == {
        "status": "refused",
        "typed_failure": CODE,
        "message": f"required declaration inputs are missing: {absent}",
        "diagnostics": {
            "missing": [str(absent)],
            "inputs": {"authority_lock": str(absent)},
        },
    }
    assert not (out / "implementation-ir.yaml").exists()
    assert not (out / "implementation-ir.receipt.yaml").exists()


# ── F-229-5: every command that reads the lock refuses a missing or malformed one ───────────


_BAD_LOCKS = {
    "missing": None,
    "list": "- not\n- a mapping\n",
    "empty": "",
    "unparseable": "authority: [unclosed\n",
    "bad_tag": "authority: !!timestamp not-a-date\n",
    "authority_list": "authority: [x]\n",
    "sources_list": "authority: {current_global_sources: [x]}\n",
    "source_list": "authority: {current_global_sources: {binding_catalog.yaml: [x]}}\n",
}


@pytest.mark.parametrize("authority_root", [False, True], ids=["plain", "root"])
@pytest.mark.parametrize("shape", ["missing", "list", "bad_tag", "source_list"])
@pytest.mark.parametrize(
    "command",
    [
        "product-build",
        "implementation-build",
        "node-build",
        "repo-contracts",
        "birth-closure",
    ],
)
def test_no_command_prints_a_traceback_for_a_bad_lock(
    tmp_path, capsys, monkeypatch, command, shape, authority_root
):
    from l9_semantic_compiler.cli import main

    monkeypatch.chdir(ROOT)
    lock = tmp_path / "semantics.lock.yaml"
    if _BAD_LOCKS[shape] is not None:
        lock.write_text(_BAD_LOCKS[shape])
    argv = [command, "--output-dir", str(tmp_path / "out")]
    argv += ["--contract-catalog", str(CATALOG), "--authority-lock", str(lock)]
    for name, flag in (
        ("topology", "--topology"),
        ("repository_spec", "--repository-spec"),
        ("workflow_spec", "--workflow-spec"),
    ):
        argv += [flag, str(INPUTS[name][1])]
    if authority_root:
        argv += ["--authority-root", str(tmp_path)]
    if command == "birth-closure":
        argv += ["--source-revision", "0" * 40]
    # An untyped error would propagate out of main().
    assert main(argv) == 2
    report = yaml.safe_load(capsys.readouterr().out)
    if command == "product-build" and authority_root:
        # A derived lock that fails verification leaves the manifest unresolved, never refused.
        assert "typed_failure" not in report
        return
    assert report["status"] == "refused"
    assert report["typed_failure"] in {
        CODE,
        "l9.semantic-compiler.error/INVALID_SPEC",
    }


@pytest.mark.parametrize("shape", sorted(_BAD_LOCKS))
def test_pattern_port_obligations_refuses_a_bad_lock(tmp_path, capsys, shape):
    from l9_semantic_compiler.cli import main

    lock = tmp_path / "semantics.lock.yaml"
    if _BAD_LOCKS[shape] is not None:
        lock.write_text(_BAD_LOCKS[shape])
    argv = ["pattern-port-obligations", "--authority-lock", str(lock)]
    assert main([*argv, "--selection", "hexagonal"]) == 2
    capsys.readouterr()


@pytest.mark.parametrize("shape", sorted(set(_BAD_LOCKS) - {"missing"}))
def test_compile_product_refuses_a_malformed_lock_by_name(tmp_path, shape):
    from l9_semantic_compiler.engine.errors import InvalidSpec

    lock = tmp_path / "semantics.lock.yaml"
    lock.write_text(_BAD_LOCKS[shape])
    with pytest.raises(InvalidSpec) as refused:
        compile_product(**_kwargs(authority_lock_path=lock))
    assert refused.value.diagnostics["authority_lock"] == str(lock)

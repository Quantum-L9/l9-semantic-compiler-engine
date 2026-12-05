"""tools/rehearse_product.py up to execution: committed inputs only, no product code executed."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest
import yaml
from workflow_calculus_overlay import overlay_calculus_ref

_ROOT = Path(__file__).resolve().parents[1]
_SPEC = importlib.util.spec_from_file_location(
    "rehearse_product", _ROOT / "tools" / "rehearse_product.py"
)
tool = importlib.util.module_from_spec(_SPEC)  # type: ignore[arg-type]
_SPEC.loader.exec_module(tool)  # type: ignore[union-attr]


@pytest.fixture(autouse=True)
def _g10_overlay(monkeypatch):
    """G10: the 711da68 WorkflowSpec omits workflow.calculus_ref, so the raw specimen refuses at
    Stage 1 (tests/test_workflow_spec_seed_schema.py). These tests exercise the later stages,
    so the rehearsal's own temporary product copy gets the shared overlay; the committed
    specimen bytes are never touched (tests/workflow_calculus_overlay.py)."""
    product_copy = tool.product_copy

    def overlaid(specimen, compiler_root, into):
        root = product_copy(specimen, compiler_root, into)
        overlay_calculus_ref(root / "workflow-spec.yaml")
        return root

    # Both names: `_product_copy` is the alias of the public `product_copy` (T2, M2).
    monkeypatch.setattr(tool, "product_copy", overlaid)
    monkeypatch.setattr(tool, "_product_copy", overlaid)


def test_the_state_711da68_document_stops_at_execution_pending_without_a_venv(tmp_path):
    document = tool.rehearse_specimen(
        _ROOT / "tests/specimens/l9-state-711da68",
        compiler_root=_ROOT,
        schemas_dir=_ROOT / "tests/specimens/github-semantics-f1-v3.40.0/semantics",
        authority_revision="Quantum-L9/.github@44e02a090ea0e27f91c8fe3c245e2033ad80699f",
        driver="l9_state_conformance_harness.driver:create_driver",
        out=tmp_path,
    )
    assert document == json.loads((tmp_path / "rehearsal_record.json").read_text())
    assert document["status"] == "rehearsal_failed"
    assert document["refusals"] == []
    assert document["stages"]["execution"] == {"status": "pending"}
    assert document["venv_receipt_sha256"] is None
    assert document["subject"] == {
        "repository": "Quantum-L9/l9-wip",
        "revision": "711da6842378eea88d5dace26ffa48bedd632a7b",
        "specimen": "tests/specimens/l9-state-711da68",
    }
    # G10: the rehearsal now compiles the overlaid copy (the raw 711da68 WorkflowSpec omits
    # workflow.calculus_ref and refuses at Stage 1), so the WorkflowSpec digest bound by the
    # manifest closure moved this digest from sha256:2dec3b1c...a217b0e; only the
    # subject/provenance closure and fixture-IR digests differ, obligations and cases are equal.
    # G7: the copy's lock now labels the revision its bytes are bound at, so the manifest no longer
    # carries a disagreeing declared_labels.effective_revision and its closure digest (bound into
    # this IR) moved from sha256:83d68717...12f8a4; obligations and cases are unchanged.
    assert document["digests"]["conformance_ir"] == (
        "sha256:2f1dea221b34ae7c4aa595513e424b758786d8f586baebb1e4b78aa5db7f637b"
    )
    assert sorted(p.name for p in (tmp_path / "suite").iterdir()) == [
        "conftest.py",
        "l9_conformance_cases.json",
        "l9_conformance_eval.py",
        "test_l9_conformance.py",
    ]
    assert not (tmp_path / "pytest.log").exists()


def _own_receipt() -> dict:
    import subprocess
    import sys

    listed = json.loads(
        subprocess.run(
            [sys.executable, "-I", "-m", "pip", "list", "--format=json"],
            capture_output=True,
            text=True,
            check=True,
        ).stdout
    )
    pip = next(d["version"] for d in listed if d["name"].lower() == "pip")
    return {"pip": pip, "installed": [d for d in listed if d["name"].lower() != "pip"]}


def test_the_interpreter_is_bound_to_its_venv_receipt():
    """T5-E: equal installed sets bind; any name or version difference is reported."""
    import sys

    receipt = _own_receipt()
    assert tool.installed_set_mismatch(sys.executable, receipt) == []
    altered = json.loads(json.dumps(receipt))
    altered["installed"][0]["version"] = "0.0.0-not-installed"
    altered["installed"].append({"name": "not-a-real-dist", "version": "1"})
    assert len(tool.installed_set_mismatch(sys.executable, altered)) == 2


def test_a_mismatched_venv_receipt_is_refused_and_nothing_executes(
    tmp_path, monkeypatch
):
    """T5-E: the suite never runs on an interpreter its receipt does not describe."""
    import sys

    class NoRun:
        def run_suite(self, *args, **kwargs):
            raise AssertionError("the suite must not run on an unbound interpreter")

    monkeypatch.setattr(tool, "_runner", lambda: NoRun())
    receipt = tmp_path / "receipt.json"
    receipt.write_text(json.dumps({"pip": "0", "installed": []}))
    document = tool.rehearse_specimen(
        _ROOT / "tests/specimens/l9-state-711da68",
        compiler_root=_ROOT,
        schemas_dir=_ROOT / "tests/specimens/github-semantics-f1-v3.40.0/semantics",
        authority_revision="Quantum-L9/.github@44e02a090ea0e27f91c8fe3c245e2033ad80699f",
        driver="l9_state_conformance_harness.driver:create_driver",
        out=tmp_path / "out",
        python=sys.executable,
        venv_receipt=receipt,
    )
    assert document["python"] == sys.executable
    assert document["status"] == "rehearsal_failed"
    assert {r["code"] for r in document["refusals"]} == {"venv_receipt_mismatch"}
    assert document["stages"]["execution"] == {"status": "pending"}
    assert not (tmp_path / "out" / "pytest.log").exists()


def _compiler_lock_authority() -> dict:
    return yaml.safe_load((_ROOT / "semantics.lock.yaml").read_text())["authority"]


def test_product_copy_records_the_revision_of_the_authority_bytes(tmp_path):
    # G7 (W4-STATE): the copy's effective_revision named the lock's baseline_revision (31b4f4f6)
    # while every revision-bound source it copies is at another revision (95015fcb), so the
    # closure birth-closure built from it recorded an authority the bytes did not come from.
    authority = _compiler_lock_authority()
    bound = {
        s["source_revision"]
        for s in authority["current_global_sources"].values()
        if s.get("source_revision") is not None
    }
    assert len(bound) == 1
    (revision,) = bound
    root = tool._product_copy(
        _ROOT / "tests/specimens/l9-state-711da68", _ROOT, tmp_path
    )
    copied = yaml.safe_load((root / "semantics.lock.yaml").read_text())["authority"]
    assert copied["effective_revision"] == f"Quantum-L9/.github@{revision}"
    assert copied["current_global_sources"] == authority["current_global_sources"]
    if authority["baseline_revision"] != revision:
        assert authority["baseline_revision"] not in copied["effective_revision"]


@pytest.mark.parametrize(
    "sources",
    [
        {
            "a.yaml": {"source_revision": "1" * 40},
            "b.yaml": {"source_revision": "2" * 40},
        },
        {"a.yaml": {"blob_sha": "0" * 40}},
        {},
    ],
    ids=["mixed", "unbound", "empty"],
)
def test_a_lock_without_one_source_revision_is_refused(sources):
    with pytest.raises(ValueError, match="exactly one source_revision"):
        tool.authority_source_revision(
            {"repository": "Quantum-L9/.github", "current_global_sources": sources}
        )


# M4 (lane T3): --schemas and --authority-revision are derived, never chosen by hand. The schemas are
# the compiler's digest-verified conformance-closure binding (the bytes birth-closure uses); the
# authority revision is the one revision the copied lock's bytes are bound at (its effective_revision).


def _binding_digests() -> dict:
    binding = yaml.safe_load(
        (
            _ROOT / "src/l9_semantic_compiler/resources/conformance/BINDING.yaml"
        ).read_text()
    )
    return binding, {k: v["digest"] for k, v in binding["schemas"].items()}


def _lock_revision() -> str:
    authority = _compiler_lock_authority()
    return f"{authority['repository']}@{tool.authority_source_revision(authority)}"


def test_inputs_are_derived_from_the_lock_and_the_binding(tmp_path):
    binding, digests = _binding_digests()
    document = tool.rehearse_specimen(
        _ROOT / "tests/specimens/l9-state-711da68",
        compiler_root=_ROOT,
        driver="l9_state_conformance_harness.driver:create_driver",
        out=tmp_path,
    )
    assert document["authority_revision"] == _lock_revision()
    assert document["inputs"] == {
        "authority_revision": {"source": "lock", "path": "semantics.lock.yaml"},
        "schemas": {
            "source": "binding",
            "binding_ref": binding["binding_ref"],
            "digests": digests,
        },
    }
    assert document["refusals"] == []
    assert document["stages"]["execution"] == {"status": "pending"}


def test_explicit_inputs_are_labelled_as_explicit(tmp_path):
    document = tool.rehearse_specimen(
        _ROOT / "tests/specimens/l9-state-711da68",
        compiler_root=_ROOT,
        schemas_dir=_ROOT / "tests/specimens/github-semantics-f1-v3.40.0/semantics",
        authority_revision="Quantum-L9/.github@44e02a090ea0e27f91c8fe3c245e2033ad80699f",
        driver="l9_state_conformance_harness.driver:create_driver",
        out=tmp_path,
    )
    assert document["inputs"]["schemas"]["source"] == "explicit"
    assert document["inputs"]["authority_revision"] == {"source": "explicit"}


@pytest.mark.parametrize(
    "flag",
    [
        ["--schemas", "tests/specimens/github-semantics-f1-v3.40.0/semantics"],
        ["--authority-revision", "Quantum-L9/.github@" + "0" * 40],
    ],
    ids=["schemas", "authority-revision"],
)
def test_the_cli_offers_no_manual_schema_or_authority_choice(tmp_path, flag):
    argv = [
        str(_ROOT / "tests/specimens/l9-state-711da68"),
        "--compiler-root",
        str(_ROOT),
        "--driver",
        "l9_state_conformance_harness.driver:create_driver",
        "--out",
        str(tmp_path),
        *flag,
    ]
    with pytest.raises(SystemExit) as refused:
        tool.main(argv)
    assert refused.value.code == 2


def test_the_cli_rehearses_with_derived_inputs(tmp_path, capsys):
    code = tool.main(
        [
            str(_ROOT / "tests/specimens/l9-state-711da68"),
            "--compiler-root",
            str(_ROOT),
            "--driver",
            "l9_state_conformance_harness.driver:create_driver",
            "--out",
            str(tmp_path),
        ]
    )
    assert code == 0
    record = json.loads((tmp_path / "rehearsal_record.json").read_text())
    assert record["authority_revision"] == _lock_revision()
    assert record["inputs"]["schemas"]["source"] == "binding"


def _tree(root: Path) -> dict[str, bytes]:
    return {
        p.relative_to(root).as_posix(): p.read_bytes()
        for p in sorted(root.rglob("*"))
        if p.is_file()
    }


def test_prepare_into_is_the_public_cli_over_the_product_copy(tmp_path, capsys):
    # M2 (W4-EVO FRONTIER): the rehearsal copy had no CLI, so W4-STATE called _product_copy
    # through a hand-written shim. --prepare-into is that copy, through the tool's own CLI.
    specimen = _ROOT / "tests/specimens/l9-state-354a177"
    code = tool.main(
        [
            str(specimen),
            "--compiler-root",
            str(_ROOT),
            "--prepare-into",
            str(tmp_path / "cli"),
        ]
    )
    assert code == 0
    printed = Path(capsys.readouterr().out.strip())
    assert printed == tmp_path / "cli" / specimen.name
    direct = tool.product_copy(specimen, _ROOT, tmp_path / "direct")
    assert _tree(printed) == _tree(direct)
    assert (printed / "semantics.lock.yaml").is_file()
    assert (printed / "tests").is_dir()
    assert tool._product_copy is tool.product_copy


def test_prepare_into_takes_no_rehearsal_flags(tmp_path):
    with pytest.raises(SystemExit) as raised:
        tool.main(
            [
                str(_ROOT / "tests/specimens/l9-state-354a177"),
                "--compiler-root",
                str(_ROOT),
                "--prepare-into",
                str(tmp_path),
                "--out",
                str(tmp_path / "out"),
            ]
        )
    assert raised.value.code == 2
    assert not (tmp_path / "l9-state-354a177").exists()


def test_a_rehearsal_still_requires_its_flags(tmp_path):
    with pytest.raises(SystemExit) as raised:
        tool.main(
            [
                str(_ROOT / "tests/specimens/l9-state-354a177"),
                "--compiler-root",
                str(_ROOT),
                "--out",
                str(tmp_path / "out"),
            ]
        )
    assert raised.value.code == 2


def test_prepare_into_refuses_an_existing_copy(tmp_path, capsys):
    specimen = _ROOT / "tests/specimens/l9-state-354a177"
    (tmp_path / specimen.name).mkdir()
    code = tool.main(
        [str(specimen), "--compiler-root", str(_ROOT), "--prepare-into", str(tmp_path)]
    )
    assert code == 2
    assert "already exists" in capsys.readouterr().err
    assert list((tmp_path / specimen.name).iterdir()) == []


@pytest.mark.parametrize(
    "lock",
    [
        "authority: [unclosed\n",
        "schema: x\nauthority:\n  repository: r\n  baseline_revision: b\n  current_global_sources: {}\n",
    ],
    ids=["unparseable", "no-source-revision"],
)
def test_prepare_into_refuses_a_bad_compiler_lock_before_copying(
    tmp_path, capsys, lock
):
    # F104-1 class on the M2 path: a bad input is a typed refusal, and nothing is written.
    compiler_root = tmp_path / "compiler"
    (compiler_root / "authority/admitted/.github").mkdir(parents=True)
    (compiler_root / "semantics.lock.yaml").write_text(lock)
    specimen = _ROOT / "tests/specimens/l9-state-354a177"
    into = tmp_path / "prep"
    code = tool.main(
        [
            str(specimen),
            "--compiler-root",
            str(compiler_root),
            "--prepare-into",
            str(into),
        ]
    )
    assert code == 2
    assert capsys.readouterr().err.startswith("REFUSED:")
    assert not (into / specimen.name).exists()

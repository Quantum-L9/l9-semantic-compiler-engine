"""tools/rehearse_product.py up to execution: committed inputs only, no product code executed."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest
import yaml

_ROOT = Path(__file__).resolve().parents[1]
_SPEC = importlib.util.spec_from_file_location(
    "rehearse_product", _ROOT / "tools" / "rehearse_product.py"
)
tool = importlib.util.module_from_spec(_SPEC)  # type: ignore[arg-type]
_SPEC.loader.exec_module(tool)  # type: ignore[union-attr]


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
    # G7: the copy's lock now labels the revision its bytes are bound at, so the manifest no longer
    # carries a disagreeing declared_labels.effective_revision and its closure digest (bound into
    # this IR) moved from sha256:83d68717...12f8a4; obligations and cases are unchanged.
    assert document["digests"]["conformance_ir"] == (
        "sha256:2dec3b1c6f5f8fbccae8fb2a9dcce313bdf803888e2dbdaeacc2b22c1a217b0e"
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

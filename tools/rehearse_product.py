"""Rehearse one product specimen end to end and emit the rehearsal result document (R5 Task 5).

Stages 1-6 run in this process through ``l9_semantic_compiler.product.rehearsal.rehearse``, which never
imports product code. Execution, when ``--python`` names a rehearsal-only venv
(``tools/build_rehearsal_venv.py``), runs only through ``tools/run_conformance_suite.py``: a subprocess
on a temporary copy, offline, no credentials, plugins disabled, with a timeout, and the driver
factory's bytes re-verified against the checked digest, and only after the interpreter's installed set
(read through ``-I -m pip list``) equals the ``--venv-receipt`` (T5-E: a mismatch is the typed refusal
``venv_receipt_mismatch`` and nothing runs). Without ``--python`` the document stops at
``execution: pending``. The status is ``rehearsal_passed`` / ``rehearsal_failed`` only, never realized,
and this tool issues no receipt.

Inputs, all explicit:

* ``SPECIMEN`` -- a product specimen directory (``tests/specimens/<name>``): plain files plus an optional
  deterministic ``source.tar.gz`` and a ``SPECIMEN.yaml`` naming its source revision; it is copied to a
  temporary directory and never modified;
* ``--compiler-root`` -- this repository (its ``semantics.lock.yaml`` and ``authority/admitted/.github``
  are the compiler's authority closure, copied into the temporary product root as the test harness does);
* ``--driver module:factory``, ``--python``, ``--venv-receipt``, ``--timeout``;
* ``--out`` -- a directory that receives ``rehearsal_record.json``, ``conformance_ir.json``,
  ``suite/`` and, after execution, ``pytest.log``.

Derived, never chosen by hand (M4): the ``fixture_ir``, ``conformance_ir`` and ``harness_surface``
schemas are the compiler's digest-verified conformance-closure binding
(``resources/conformance/BINDING.yaml``, the bytes ``birth-closure`` uses), and the authority revision
is the one revision the compiler lock's sources are bound at, the copied lock's
``effective_revision`` (``authority_source_revision``). The record's ``inputs`` names both sources.
The Python API keeps ``schemas_dir`` / ``authority_revision`` as labelled explicit overrides for
reproducing earlier runs; the command line offers neither.

``--prepare-into DIR`` instead only prepares the rehearsal copy at ``DIR/<specimen name>`` (the
copy every rehearsal runs on; see :func:`product_copy`) and prints its path. It takes no rehearsal
flag and refuses a copy that already exists. That copy is the ``--source-root`` for
``l9-semantic-compiler birth-closure`` and the ``product/`` of the independent runner's work
directory (``tools/runner_workdir.py``)::

    python tools/rehearse_product.py tests/specimens/l9-state-354a177 --compiler-root . \\
        --prepare-into PREP

Example (the State 711da68 run of record)::

    python tools/rehearse_product.py tests/specimens/l9-state-711da68 --compiler-root . \\
        --driver l9_state_conformance_harness.driver:create_driver \\
        --python VENV/bin/python --venv-receipt VENV.receipt.json --timeout 900 --out OUT
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path
from typing import Any

import yaml

_TOOLS = Path(__file__).resolve().parent


def _runner() -> Any:
    spec = importlib.util.spec_from_file_location(
        "run_conformance_suite", _TOOLS / "run_conformance_suite.py"
    )
    module = importlib.util.module_from_spec(spec)  # type: ignore[arg-type]
    spec.loader.exec_module(module)  # type: ignore[union-attr]
    return module


def _canonical(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def installed_set_mismatch(python: str, receipt: dict[str, Any]) -> list[str]:
    """T5-E: differences between the interpreter's installed set and the venv receipt (empty = bound).

    The set is read through the interpreter itself (``-I -m pip list``), never through product code.
    ``pip`` is the installer the receipt records separately (``receipt["pip"]``); every other
    distribution must match the receipt's ``installed`` names and versions exactly.
    """
    listed = subprocess.run(
        [
            python,
            "-I",
            "-m",
            "pip",
            "list",
            "--format=json",
            "--disable-pip-version-check",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    if listed.returncode != 0:
        return [f"{python} -I -m pip list failed: {listed.stderr.strip()[:200]}"]
    actual = {_canonical(d["name"]): d["version"] for d in json.loads(listed.stdout)}
    if actual.pop("pip", None) != receipt.get("pip"):
        return [f"pip is not the receipt's {receipt.get('pip')!r}"]
    expected = {
        _canonical(str(d.get("name"))): d.get("version")
        for d in receipt.get("installed") or []
    }
    return [
        f"{name}: installed {actual.get(name)!r}, receipt {expected.get(name)!r}"
        for name in sorted(set(actual) | set(expected))
        if actual.get(name) != expected.get(name)
    ]


def authority_source_revision(authority: dict[str, Any]) -> str:
    """The one revision the copied authority bytes are bound at (G7, W4-STATE).

    The rehearsal copy's ``effective_revision`` is what birth-closure records as the closure's
    ``authority_revision``, so it must name the revision of the bytes actually resolved: the single
    ``source_revision`` shared by every revision-bound ``current_global_sources`` entry. It is never
    ``baseline_revision``, which can predate the sources (31b4f4f6 under a 95015fcb lock). A lock
    with no revision-bound source, or sources at more than one revision, has no such revision and
    is refused rather than labelled.
    """
    revisions = {
        source["source_revision"]
        for source in (authority.get("current_global_sources") or {}).values()
        if isinstance(source, dict) and source.get("source_revision") is not None
    }
    if len(revisions) != 1:
        raise ValueError(
            "the compiler lock's current_global_sources are not bound at exactly one "
            f"source_revision: {sorted(map(str, revisions))}"
        )
    return revisions.pop()


def product_copy(specimen: Path, compiler_root: Path, into: Path) -> Path:
    """Prepare the rehearsal copy of *specimen* at ``into/<specimen name>`` and return it.

    The specimen's plain files, the compiler's ``authority/admitted/.github``, the extracted
    ``source.tar.gz`` (``data`` filter), an empty ``tests/`` validation root, and a
    ``semantics.lock.yaml`` carrying the compiler lock's authority with ``effective_revision`` at
    the revision of the copied bytes (:func:`authority_source_revision`). The specimen itself is
    never written. This is the copy every rehearsal runs on; ``--prepare-into`` exposes it alone,
    for ``birth-closure`` and the independent runner's ``product/`` (W4-EVO FRONTIER M2).
    """
    # The lock is parsed and checked before anything is copied, so a bad lock writes nothing.
    lock = yaml.safe_load((compiler_root / "semantics.lock.yaml").read_text())
    authority = {
        k: lock["authority"][k]
        for k in ("repository", "baseline_revision", "current_global_sources")
    }
    authority["effective_revision"] = (
        f"{authority['repository']}@{authority_source_revision(authority)}"
    )
    root = into / specimen.name
    shutil.copytree(specimen, root)
    shutil.copytree(
        compiler_root / "authority/admitted/.github",
        root / "authority/admitted/.github",
    )
    archive = root / "source.tar.gz"
    if archive.is_file():
        with tarfile.open(archive) as tar:
            tar.extractall(root, filter="data")
    # A declared validation root the specimen does not carry (product tests are not evidence here).
    (root / "tests").mkdir(exist_ok=True)
    (root / "semantics.lock.yaml").write_text(
        yaml.safe_dump(
            {"schema": lock["schema"], "authority": authority}, sort_keys=False
        )
    )
    return root


def derived_inputs(
    compiler_root: Path,
) -> tuple[dict[str, Any], str, dict[str, Any]]:
    """The schemas, the authority revision and their provenance, derived without manual choice."""
    sys.path.insert(0, str(compiler_root / "src"))
    from l9_semantic_compiler.product.birth_closure import (
        bound_schemas,
        rehearsal_schemas,
    )

    binding, schemas = bound_schemas()
    lock = yaml.safe_load((compiler_root / "semantics.lock.yaml").read_text())
    authority = lock["authority"]
    revision = f"{authority['repository']}@{authority_source_revision(authority)}"
    inputs = {
        "authority_revision": {"source": "lock", "path": "semantics.lock.yaml"},
        "schemas": {
            "source": "binding",
            "binding_ref": binding["binding_ref"],
            "digests": {k: v["digest"] for k, v in binding["schemas"].items()},
        },
    }
    # A v2 harness surface (candidate, Quantum-L9/.github#306) is checked against its own pin.
    return rehearsal_schemas(schemas), revision, inputs


# The name rehearsals and earlier evidence (W4-STATE) used; the same function.
_product_copy = product_copy


def rehearse_specimen(
    specimen: Path,
    *,
    compiler_root: Path,
    driver: str,
    out: Path,
    schemas_dir: Path | None = None,
    authority_revision: str | None = None,
    python: str | None = None,
    venv_receipt: Path | None = None,
    timeout: int = 900,
) -> dict[str, Any]:
    """Run the rehearsal and write its artifacts to *out*; return the result document."""
    sys.path.insert(0, str(compiler_root / "src"))
    from l9_semantic_compiler.product.rehearsal import apply_outcomes, rehearse

    provenance = yaml.safe_load((specimen / "SPECIMEN.yaml").read_text())["provenance"]
    schemas, derived_revision, inputs = derived_inputs(compiler_root)
    if schemas_dir is not None:
        schemas = {
            k: yaml.safe_load((schemas_dir / f"{k}.schema.yaml").read_text())
            for k in ("fixture_ir", "conformance_ir", "harness_surface")
        }
        inputs["schemas"] = {"source": "explicit", "path": str(schemas_dir)}
    if authority_revision is None:
        authority_revision = derived_revision
    else:
        inputs["authority_revision"] = {"source": "explicit"}
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        root = _product_copy(specimen, compiler_root, Path(tmp))
        record = rehearse(
            topology_path=root / "product-topology.yaml",
            repository_path=root / "repository-spec.yaml",
            workflow_path=root / "workflow-spec.yaml",
            authority_lock_path=root / "semantics.lock.yaml",
            authority_revision=authority_revision,
            schemas=schemas,
            driver=driver,
        )
        artifacts = record["artifacts"]
        if "conformance_ir" in artifacts:
            (out / "conformance_ir.json").write_text(
                json.dumps(artifacts["conformance_ir"], sort_keys=True, indent=1)
            )
        suite = artifacts.get("suite")
        if suite is not None:
            suite_dir = out / "suite"
            suite_dir.mkdir(exist_ok=True)
            for name, content in suite.items():
                (suite_dir / name).write_bytes(content)
            if python is not None and venv_receipt is not None:
                # T5-E: the receipt must describe the interpreter that runs; else nothing runs.
                record["refusals"].extend(
                    {
                        "stage": "venv",
                        "code": "venv_receipt_mismatch",
                        "field": "python",
                        "detail": problem,
                    }
                    for problem in installed_set_mismatch(
                        python, json.loads(venv_receipt.read_text())
                    )
                )
            if (
                python is not None
                and "driver_factory" in record
                and not record["refusals"]
            ):
                outcomes, reason = _runner().run_suite(
                    suite_dir,
                    root,
                    record["driver_factory"],
                    timeout,
                    python=python,
                    log=out / "pytest.log",
                )
                record = apply_outcomes(record, outcomes, reason)
    try:
        specimen_ref = (
            specimen.resolve().relative_to(compiler_root.resolve()).as_posix()
        )
    except ValueError:
        specimen_ref = specimen.name
    document = {
        "schema": "l9.semantic-compiler-rehearsal-record/candidate-1",
        "status": record["status"],
        "subject": {
            "repository": provenance["source_repository"],
            "revision": provenance["source_revision"],
            "specimen": specimen_ref,
        },
        "authority_revision": authority_revision,
        "inputs": inputs,
        "driver_factory": record.get("driver_factory"),
        "python": python,
        "venv_receipt_sha256": (
            "sha256:" + hashlib.sha256(venv_receipt.read_bytes()).hexdigest()
            if venv_receipt is not None
            else None
        ),
        "stages": record["stages"],
        "refusals": record["refusals"],
        "digests": record["digests"],
    }
    (out / "rehearsal_record.json").write_text(
        json.dumps(document, sort_keys=True, indent=1) + "\n"
    )
    return document


# M4: the schemas and the authority revision are derived (derived_inputs), never rehearsal flags.
_REHEARSAL_REQUIRED = ("driver", "out")
_REHEARSAL_ONLY = (*_REHEARSAL_REQUIRED, "python", "venv_receipt")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("specimen", type=Path)
    parser.add_argument("--compiler-root", type=Path, required=True)
    parser.add_argument(
        "--prepare-into",
        type=Path,
        help=(
            "only prepare the rehearsal copy at PREPARE_INTO/<specimen name>, print its path "
            "and stop (no rehearsal flags; the copy must not exist)"
        ),
    )
    parser.add_argument("--driver", help="module:factory")
    parser.add_argument("--out", type=Path)
    parser.add_argument(
        "--python",
        help="rehearsal-only venv interpreter; omit to stop before execution",
    )
    parser.add_argument("--venv-receipt", type=Path)
    parser.add_argument("--timeout", type=int, default=900)
    args = parser.parse_args(argv)
    if args.prepare_into is not None:
        given = [k for k in _REHEARSAL_ONLY if getattr(args, k) is not None]
        if given:
            parser.error(
                "--prepare-into takes no rehearsal flags: "
                + ", ".join("--" + k.replace("_", "-") for k in given)
            )
        target = args.prepare_into / args.specimen.name
        if target.exists():
            print(f"REFUSED: {target} already exists", file=sys.stderr)
            return 2
        try:
            prepared = product_copy(
                args.specimen, args.compiler_root, args.prepare_into
            )
        except (OSError, yaml.YAMLError, KeyError, TypeError, ValueError) as exc:
            print(f"REFUSED: {type(exc).__name__}: {exc}", file=sys.stderr)
            return 2
        print(prepared)
        return 0
    missing = [k for k in _REHEARSAL_REQUIRED if getattr(args, k) is None]
    if missing:
        parser.error(
            "the following arguments are required: "
            + ", ".join("--" + k.replace("_", "-") for k in missing)
        )
    if (args.python is None) != (args.venv_receipt is None):
        parser.error("--python and --venv-receipt go together")
    document = rehearse_specimen(
        args.specimen,
        compiler_root=args.compiler_root,
        driver=args.driver,
        out=args.out,
        python=args.python,
        venv_receipt=args.venv_receipt,
        timeout=args.timeout,
    )
    print(document["status"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

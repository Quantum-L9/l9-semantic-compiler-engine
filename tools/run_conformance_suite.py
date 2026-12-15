"""Run a rendered pytest/v2 conformance suite against a product, outside the compiler.

The compiler package never executes product code (tests/test_hardening.py). This tool does, and only:

* through the driver factory the rehearsal checked (``record["driver_factory"]``: under a declared
  conformance harness root, raw digest recorded); the module's bytes are re-verified against that
  digest immediately before the run, and only the declared import root is on ``PYTHONPATH``;
* with the given interpreter: the rehearsal-only venv (``tools/build_rehearsal_venv.py``), never the
  compiler's;
* on a temporary copy of the rendered suite;
* with ``PYTEST_DISABLE_PLUGIN_AUTOLOAD=1`` and ``-p no:cacheprovider``;
* with a timeout;
* with an environment that carries no credentials (only PATH / locale / TMPDIR are inherited) and HTTP(S)
  proxies pointed at a closed local port, so a network call fails instead of leaving the machine.

It writes the suite's per-case outcome record; ``l9_semantic_compiler.product.rehearsal.apply_outcomes``
folds it into the rehearsal record. Usage::

    python tools/run_conformance_suite.py SUITE_DIR PRODUCT_ROOT FACTORY_JSON OUTCOMES_JSON \
        --python REHEARSAL_VENV/bin/python [--timeout S]

``FACTORY_JSON`` is the rehearsal record's ``driver_factory`` entry.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Mapping
from pathlib import Path

_SAFE_ENV = ("PATH", "LANG", "LC_ALL", "TMPDIR")


def _sha256(data: bytes) -> str:
    return "sha256:" + hashlib.sha256(data).hexdigest()


def run_suite(
    suite_dir: Path,
    product_root: Path,
    factory: Mapping[str, str],
    timeout: int,
    python: str = sys.executable,
    log: Path | None = None,
    run_record: Path | None = None,
) -> tuple[dict[str, str] | None, str]:
    """Per-case outcomes, or None and the reason the suite did not complete.

    ``log`` receives the command line and pytest's combined output (evidence; not the verdict).
    ``run_record`` receives the suite's run record (outcomes plus the subject the driver
    reported; see ``passes/pytest_suite.py``) when the suite wrote one.
    """
    module_file = product_root / factory["module_path"]
    if (
        not module_file.is_file()
        or _sha256(module_file.read_bytes()) != factory["digest"]
    ):
        return (
            None,
            f"driver module {factory['module_path']} differs from the checked digest",
        )
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp) / "suite"
        shutil.copytree(suite_dir, work)
        outcomes = Path(tmp) / "outcomes.json"
        run = Path(tmp) / "run.json"
        env = {k: os.environ[k] for k in _SAFE_ENV if k in os.environ}
        env.update(
            PYTEST_DISABLE_PLUGIN_AUTOLOAD="1",
            PYTHONDONTWRITEBYTECODE="1",
            PYTHONPATH=str(product_root / factory["import_root"]),
            L9_CONFORMANCE_DRIVER=factory["driver"],
            L9_CONFORMANCE_OUTCOMES=str(outcomes),
            L9_CONFORMANCE_RUN=str(run),
            HTTP_PROXY="http://127.0.0.1:9",
            HTTPS_PROXY="http://127.0.0.1:9",
            NO_PROXY="",
        )
        command = [python, "-m", "pytest", "-q", "-p", "no:cacheprovider", str(work)]
        try:
            completed = subprocess.run(
                command,
                cwd=work,
                env=env,
                capture_output=True,
                timeout=timeout,
                check=False,
            )
        except subprocess.TimeoutExpired:
            return None, f"the suite exceeded the {timeout}s timeout"
        if log is not None:
            log.write_bytes(
                (" ".join(command) + "\n").encode()
                + completed.stdout
                + completed.stderr
            )
        if not outcomes.is_file():
            return None, "the suite wrote no outcome record"
        if run_record is not None and run.is_file():
            run_record.write_bytes(run.read_bytes())
        return json.loads(outcomes.read_text()), ""


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("suite_dir", type=Path)
    parser.add_argument("product_root", type=Path)
    parser.add_argument("factory", type=Path, help="the record's driver_factory (JSON)")
    parser.add_argument("outcomes", type=Path)
    parser.add_argument(
        "--python", required=True, help="rehearsal-only venv interpreter"
    )
    parser.add_argument("--timeout", type=int, default=600)
    parser.add_argument(
        "--log", type=Path, help="write the command and pytest output here"
    )
    parser.add_argument(
        "--run-record",
        type=Path,
        help="write the suite's run record (outcomes plus the reported subject) here",
    )
    args = parser.parse_args(argv)
    outcomes, reason = run_suite(
        args.suite_dir,
        args.product_root,
        json.loads(args.factory.read_text()),
        args.timeout,
        args.python,
        args.log,
        args.run_record,
    )
    args.outcomes.write_text(
        json.dumps({"outcomes": outcomes, "reason": reason}, sort_keys=True, indent=1)
    )
    return 0 if outcomes is not None else 2


if __name__ == "__main__":
    raise SystemExit(main())

"""Run a rendered pytest/v2 conformance suite against a product, outside the compiler.

The compiler package never executes product code (tests/test_hardening.py). This tool does, and only:

* on a temporary copy of the rendered suite, with the product's ``src/`` (and an optional
  ``conformance_driver/``) on ``PYTHONPATH``;
* with ``PYTEST_DISABLE_PLUGIN_AUTOLOAD=1`` and ``-p no:cacheprovider``;
* with a timeout;
* with an environment that carries no credentials (only PATH / locale / TMPDIR are inherited) and HTTP(S)
  proxies pointed at a closed local port, so a network call fails instead of leaving the machine.

It writes the suite's per-case outcome record; ``l9_semantic_compiler.product.rehearsal.apply_outcomes``
folds it into the rehearsal record. Usage::

    python tools/run_conformance_suite.py SUITE_DIR PRODUCT_ROOT DRIVER OUTCOMES_JSON [--timeout S]
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

_SAFE_ENV = ("PATH", "LANG", "LC_ALL", "TMPDIR")


def run_suite(
    suite_dir: Path, product_root: Path, driver: str, timeout: int
) -> tuple[dict[str, str] | None, str]:
    """Per-case outcomes, or None and the reason the suite did not complete."""
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp) / "suite"
        shutil.copytree(suite_dir, work)
        outcomes = Path(tmp) / "outcomes.json"
        env = {k: os.environ[k] for k in _SAFE_ENV if k in os.environ}
        env.update(
            PYTEST_DISABLE_PLUGIN_AUTOLOAD="1",
            PYTHONDONTWRITEBYTECODE="1",
            PYTHONPATH=os.pathsep.join(
                [str(product_root / "conformance_driver"), str(product_root / "src")]
            ),
            L9_CONFORMANCE_DRIVER=driver,
            L9_CONFORMANCE_OUTCOMES=str(outcomes),
            HTTP_PROXY="http://127.0.0.1:9",
            HTTPS_PROXY="http://127.0.0.1:9",
            NO_PROXY="",
        )
        try:
            subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "pytest",
                    "-q",
                    "-p",
                    "no:cacheprovider",
                    str(work),
                ],
                cwd=work,
                env=env,
                capture_output=True,
                timeout=timeout,
                check=False,
            )
        except subprocess.TimeoutExpired:
            return None, f"the suite exceeded the {timeout}s timeout"
        if not outcomes.is_file():
            return None, "the suite wrote no outcome record"
        return json.loads(outcomes.read_text()), ""


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("suite_dir", type=Path)
    parser.add_argument("product_root", type=Path)
    parser.add_argument("driver", help="module:factory")
    parser.add_argument("outcomes", type=Path)
    parser.add_argument("--timeout", type=int, default=600)
    args = parser.parse_args(argv)
    outcomes, reason = run_suite(
        args.suite_dir, args.product_root, args.driver, args.timeout
    )
    args.outcomes.write_text(
        json.dumps({"outcomes": outcomes, "reason": reason}, sort_keys=True, indent=1)
    )
    return 0 if outcomes is not None else 2


if __name__ == "__main__":
    raise SystemExit(main())

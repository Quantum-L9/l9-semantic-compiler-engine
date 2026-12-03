"""Build the rehearsal-only venv a product's conformance suite runs in (coordinator ruling D1).

Never the compiler's venv: the rehearsal runner (``tools/run_conformance_suite.py --python``) is the
only consumer. This step needs the network (package index, pinned VCS sources); the suite run that
follows is offline.

What is installed, and nothing else:

* the product's declared runtime dependencies, ``packaging.runtime_dependencies`` of its
  RepositorySpec, as declared;
* except that a declared direct-URL requirement must name an immutable commit (40 hex). A moving ref
  (a tag or branch, e.g. ``@v1``) is refused unless ``--pin NAME=URL@SHA`` replaces that requirement
  by name; every pin must replace a declared requirement and must itself name a 40-hex commit;
* the suite runner, ``--with`` exact requirements (``name==version``), e.g. ``pytest==9.1.1``.

The product itself is not installed: the runner puts its declared import root on ``PYTHONPATH``.

The receipt records the exact installed set from ``pip install --report``: every distribution with
its version and its source (archive URL and hashes, or VCS URL and commit), plus the requirement list,
the interpreter and the pip version. Usage::

    python tools/build_rehearsal_venv.py VENV_DIR REPOSITORY_SPEC RECEIPT_JSON \\
        --pin constellation-node-sdk=git+https://github.com/Quantum-L9/Gate_SDK.git@<sha> \\
        --with pytest==9.1.1
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import yaml

_NAME = re.compile(r"^\s*([A-Za-z0-9][A-Za-z0-9._-]*)")
_DIRECT = re.compile(r"@\s*(\S+)$")
_COMMIT = re.compile(r"@([0-9a-f]{40})$")
_EXACT = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*==[A-Za-z0-9.+!_-]+$")
# The Gate SDK's moving ref is refused by name: its owner's policy pins the immutable commit, and
# this tool never chooses an SDK channel or a commit itself.
GATE_SDK_DISTRIBUTION = "constellation-node-sdk"
GATE_SDK_OWNER = "Gate_SDK"


class RefusedRequirements(ValueError):
    pass


def _canonical(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def requirements(
    repository: Mapping[str, Any], pins: Sequence[str], extra: Sequence[str]
) -> list[str]:
    """The exact requirement list to install; refuses moving refs, unused pins and loose extras."""
    packaging = repository.get("packaging")
    declared = (
        packaging.get("runtime_dependencies")
        if isinstance(packaging, Mapping)
        else None
    )
    if not isinstance(declared, list) or not all(isinstance(r, str) for r in declared):
        raise RefusedRequirements(
            "packaging.runtime_dependencies is not a list of strings"
        )
    by_pin: dict[str, str] = {}
    for pin in pins:
        name, sep, url = pin.partition("=")
        if not sep or not _COMMIT.search(url):
            raise RefusedRequirements(f"pin {pin!r} is not NAME=URL@<40-hex commit>")
        by_pin[_canonical(name)] = f"{name} @ {url}"
    result: list[str] = []
    used: set[str] = set()
    for requirement in declared:
        match = _NAME.match(requirement)
        if match is None:
            raise RefusedRequirements(
                f"declared requirement {requirement!r} has no name"
            )
        name = _canonical(match.group(1))
        if name in by_pin:
            used.add(name)
            result.append(by_pin[name])
            continue
        direct = _DIRECT.search(requirement) if " @ " in requirement else None
        if direct is not None and not _COMMIT.search(requirement):
            owner = (
                f" (owner {GATE_SDK_OWNER})"
                if name == _canonical(GATE_SDK_DISTRIBUTION)
                else ""
            )
            raise RefusedRequirements(
                f"declared requirement {requirement!r} names a moving ref; "
                f"pin it with --pin{owner}"
            )
        result.append(requirement)
    unused = sorted(set(by_pin) - used)
    if unused:
        raise RefusedRequirements(f"pins replace no declared requirement: {unused}")
    for requirement in extra:
        if not _EXACT.match(requirement):
            raise RefusedRequirements(f"--with {requirement!r} is not name==version")
        result.append(requirement)
    return result


def installed_set(report: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Every installed distribution from a ``pip install --report`` document, with its source."""
    rows: list[dict[str, Any]] = []
    for item in report.get("install") or []:
        metadata = item.get("metadata") or {}
        info = item.get("download_info") or {}
        row: dict[str, Any] = {
            "name": metadata.get("name"),
            "version": metadata.get("version"),
            "url": info.get("url"),
        }
        if "archive_info" in info:
            row["hashes"] = dict(
                sorted((info["archive_info"].get("hashes") or {}).items())
            )
        if "vcs_info" in info:
            row["vcs"] = info["vcs_info"].get("vcs")
            row["commit"] = info["vcs_info"].get("commit_id")
        rows.append(row)
    return sorted(rows, key=lambda r: _canonical(str(r["name"])))


def build(
    venv: Path, repository_spec: Path, pins: Sequence[str], extra: Sequence[str]
) -> dict[str, Any]:
    if venv.exists():
        raise RefusedRequirements(
            f"{venv} exists; a rehearsal venv is always built fresh"
        )
    reqs = requirements(yaml.safe_load(repository_spec.read_text()), pins, extra)
    subprocess.run([sys.executable, "-m", "venv", str(venv)], check=True)
    python = venv / "bin" / "python"
    report_path = venv / "install-report.json"
    subprocess.run(
        [
            str(python),
            "-m",
            "pip",
            "install",
            "--no-input",
            "--disable-pip-version-check",
            "--report",
            str(report_path),
            *reqs,
        ],
        check=True,
    )
    pip_version = subprocess.run(
        [str(python), "-m", "pip", "--version"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.split()[1]
    interpreter = subprocess.run(
        [str(python), "-c", "import sys; print(sys.version.split()[0])"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
    return {
        "schema": "l9.rehearsal-venv-receipt/candidate-1",
        "python": interpreter,
        "pip": pip_version,
        "requirements": reqs,
        "installed": installed_set(json.loads(report_path.read_text())),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("venv", type=Path)
    parser.add_argument("repository_spec", type=Path)
    parser.add_argument("receipt", type=Path)
    parser.add_argument("--pin", action="append", default=[])
    parser.add_argument("--with", dest="extra", action="append", default=[])
    args = parser.parse_args(argv)
    try:
        receipt = build(args.venv, args.repository_spec, args.pin, args.extra)
    except RefusedRequirements as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 2
    args.receipt.write_text(json.dumps(receipt, indent=1, sort_keys=True) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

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
* the suite runner, ``--with`` exact requirements (``name==version``), e.g. ``pytest==9.1.1``;
* a conformance harness, ``--harness-pin NAME@<40-hex commit>``, e.g.
  ``l9-conformance@b9d8153797f053712443e96b328cd49babe4f856``. A harness is not a product dependency:
  it never replaces or joins the declared runtime requirements (a harness the product itself declares
  is refused), it is installed from its owner's repository (``HARNESS_SOURCES``) at exactly that
  commit, and it is recorded under the receipt's own ``harness`` field. A harness whose installed
  commit is not the pinned one is refused.

The product itself is not installed: the runner puts its declared import root on ``PYTHONPATH``.

The receipt records the exact installed set from ``pip install --report``: every distribution with
its version and its source (archive URL and hashes, or VCS URL and commit), plus the requirement list
(runtime requirements and ``--with`` only), the harnesses, the interpreter and the pip version.
Usage::

    python tools/build_rehearsal_venv.py VENV_DIR REPOSITORY_SPEC RECEIPT_JSON \\
        --pin constellation-node-sdk=git+https://github.com/Quantum-L9/Gate_SDK.git@<sha> \\
        --with pytest==9.1.1 --harness-pin l9-conformance@<sha>
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any

import yaml

_NAME = re.compile(r"^\s*([A-Za-z0-9][A-Za-z0-9._-]*)")
# Finds a direct URL so that a moving one is refused; one before a last line feed is found too.
_DIRECT = re.compile(r"@\s*(\S+)$")
_COMMIT = re.compile(r"@([0-9a-f]{40})\Z")
_EXACT = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*==[A-Za-z0-9.+!_-]+\Z")
# The Gate SDK's moving ref is refused by name: its owner's policy pins the immutable commit, and
# this tool never chooses an SDK channel or a commit itself.
GATE_SDK_DISTRIBUTION = "constellation-node-sdk"
GATE_SDK_OWNER = "Gate_SDK"
# The conformance harnesses a rehearsal venv may carry, by distribution name, and the only source each
# is installed from. A harness pin names one of these and a commit; never a URL of its own.
HARNESS_SOURCES = {
    "l9-conformance": "git+https://github.com/Quantum-L9/l9-conformance.git",
}
_HARNESS_PIN = re.compile(r"^([A-Za-z0-9][A-Za-z0-9._-]*)@([0-9a-f]{40})\Z")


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


def harness_requirements(
    repository: Mapping[str, Any], harness_pins: Sequence[str]
) -> list[dict[str, str]]:
    """The harnesses to install, each at its pinned commit from its owner's source.

    Refuses a pin that is not ``NAME@<40-hex commit>``, a name outside ``HARNESS_SOURCES``, the same
    harness twice, and a harness the product declares among its runtime requirements (a harness is
    never a product dependency, so a declared one would be installed from two sources).
    """
    packaging = repository.get("packaging")
    declared = (
        packaging.get("runtime_dependencies")
        if isinstance(packaging, Mapping)
        else None
    )
    declared_names = {
        _canonical(match.group(1))
        for requirement in declared or []
        if isinstance(requirement, str)
        and (match := _NAME.match(requirement)) is not None
    }
    sources = {_canonical(name): url for name, url in HARNESS_SOURCES.items()}
    result: list[dict[str, str]] = []
    seen: set[str] = set()
    for pin in harness_pins:
        match = _HARNESS_PIN.match(pin)
        if match is None:
            raise RefusedRequirements(
                f"harness pin {pin!r} is not NAME@<40-hex commit>"
            )
        name, commit = _canonical(match.group(1)), match.group(2)
        if name not in sources:
            raise RefusedRequirements(
                f"harness {name!r} is not a known harness: {sorted(sources)}"
            )
        if name in seen:
            raise RefusedRequirements(f"harness {name!r} is pinned more than once")
        if name in declared_names:
            raise RefusedRequirements(
                f"harness {name!r} is a declared runtime requirement of the product; "
                "a harness is never a product dependency"
            )
        seen.add(name)
        result.append(
            {
                "name": name,
                "source": sources[name],
                "commit": commit,
                "requirement": f"{name} @ {sources[name]}@{commit}",
            }
        )
    return result


def harness_record(
    harnesses: Sequence[Mapping[str, str]], installed: Sequence[Mapping[str, Any]]
) -> list[dict[str, Any]]:
    """The receipt's ``harness`` field: each harness as pinned and as actually installed.

    Refuses a harness the install did not report, or one installed at any commit other than its pin.
    """
    by_name = {_canonical(str(row.get("name"))): row for row in installed}
    record: list[dict[str, Any]] = []
    for harness in harnesses:
        row = by_name.get(harness["name"])
        if row is None:
            raise RefusedRequirements(
                f"harness {harness['name']!r} is absent from the installed set"
            )
        if row.get("commit") != harness["commit"]:
            raise RefusedRequirements(
                f"harness {harness['name']!r} installed at commit {row.get('commit')!r}, "
                f"not the pinned {harness['commit']!r}"
            )
        record.append(
            {
                "name": harness["name"],
                "source": harness["source"],
                "pinned_commit": harness["commit"],
                "commit": row.get("commit"),
                "version": row.get("version"),
                "url": row.get("url"),
            }
        )
    return record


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
    venv: Path,
    repository_spec: Path,
    pins: Sequence[str],
    extra: Sequence[str],
    harness_pins: Sequence[str] = (),
    run: Callable[..., Any] = subprocess.run,
) -> dict[str, Any]:
    """Create the venv, install, and return the receipt. ``run`` executes each command."""
    if venv.exists():
        raise RefusedRequirements(
            f"{venv} exists; a rehearsal venv is always built fresh"
        )
    repository = yaml.safe_load(repository_spec.read_text())
    reqs = requirements(repository, pins, extra)
    harnesses = harness_requirements(repository, harness_pins)
    run([sys.executable, "-m", "venv", str(venv)], check=True)
    python = venv / "bin" / "python"
    report_path = venv / "install-report.json"
    run(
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
            *(harness["requirement"] for harness in harnesses),
        ],
        check=True,
    )
    pip_version = run(
        [str(python), "-m", "pip", "--version"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.split()[1]
    interpreter = run(
        [str(python), "-c", "import sys; print(sys.version.split()[0])"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
    installed = installed_set(json.loads(report_path.read_text()))
    return {
        "schema": "l9.rehearsal-venv-receipt/candidate-1",
        "python": interpreter,
        "pip": pip_version,
        "requirements": reqs,
        "harness": harness_record(harnesses, installed),
        "installed": installed,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("venv", type=Path)
    parser.add_argument("repository_spec", type=Path)
    parser.add_argument("receipt", type=Path)
    parser.add_argument("--pin", action="append", default=[])
    parser.add_argument("--with", dest="extra", action="append", default=[])
    parser.add_argument(
        "--harness-pin",
        dest="harness_pins",
        action="append",
        default=[],
        help="NAME@<40-hex commit> of a conformance harness (see HARNESS_SOURCES)",
    )
    args = parser.parse_args(argv)
    try:
        receipt = build(
            args.venv, args.repository_spec, args.pin, args.extra, args.harness_pins
        )
    except RefusedRequirements as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 2
    args.receipt.write_text(json.dumps(receipt, indent=1, sort_keys=True) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

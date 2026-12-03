"""tools/build_rehearsal_venv.py --harness-pin: the harness is installed, pinned and recorded apart.

No network: ``build`` runs every command through its ``run`` parameter. The stub below stands in
only for the processes (venv creation, ``pip install --report``, the version probes); the
requirement composition, the report parsing and the receipt are the builder's own code.
"""

from __future__ import annotations

import importlib.util
import json
import subprocess
from pathlib import Path
from typing import Any

import pytest
import yaml

_SPEC = importlib.util.spec_from_file_location(
    "build_rehearsal_venv",
    Path(__file__).resolve().parents[1] / "tools" / "build_rehearsal_venv.py",
)
tool = importlib.util.module_from_spec(_SPEC)  # type: ignore[arg-type]
_SPEC.loader.exec_module(tool)  # type: ignore[union-attr]

SDK_SHA = "bc1c74c06d70126e82eba73c47df8f2f2af4bc2b"
HARNESS_SHA = "b9d8153797f053712443e96b328cd49babe4f856"
SDK = "git+https://github.com/Quantum-L9/Gate_SDK.git"
HARNESS_URL = "https://github.com/Quantum-L9/l9-conformance.git"
REPOSITORY = {
    "packaging": {
        "runtime_dependencies": [
            f"constellation-node-sdk @ {SDK}@v1",
            "rfc8785==0.1.4",
        ]
    }
}
SDK_PIN = f"constellation-node-sdk={SDK}@{SDK_SHA}"
HARNESS_PIN = f"l9-conformance@{HARNESS_SHA}"


def _vcs_row(name: str, version: str, url: str, commit: str) -> dict[str, Any]:
    return {
        "metadata": {"name": name, "version": version},
        "download_info": {"url": url, "vcs_info": {"vcs": "git", "commit_id": commit}},
    }


class _Processes:
    """Stands in for the processes ``build`` starts; records each command line."""

    def __init__(self, report: dict[str, Any]) -> None:
        self.report = report
        self.commands: list[list[str]] = []

    def __call__(
        self, command: list[str], **kwargs: Any
    ) -> subprocess.CompletedProcess:
        self.commands.append(command)
        stdout = ""
        if command[1:3] == ["-m", "venv"]:
            Path(command[3], "bin").mkdir(parents=True)
        elif "--report" in command:
            report_path = Path(command[command.index("--report") + 1])
            report_path.write_text(json.dumps(self.report))
        elif command[1:4] == ["-m", "pip", "--version"]:
            stdout = (
                "pip 26.2.2 from /venv/lib/python3.13/site-packages/pip (python 3.13)\n"
            )
        elif command[1] == "-c":
            stdout = "3.13.18\n"
        return subprocess.CompletedProcess(command, 0, stdout=stdout, stderr="")


def _spec(tmp_path: Path, repository: dict[str, Any] = REPOSITORY) -> Path:
    path = tmp_path / "repository-spec.yaml"
    path.write_text(yaml.safe_dump(repository))
    return path


def _report(harness_commit: str = HARNESS_SHA) -> dict[str, Any]:
    return {
        "install": [
            _vcs_row(
                "constellation-node-sdk", "1.3.2", SDK.removeprefix("git+"), SDK_SHA
            ),
            _vcs_row("l9-conformance", "0.2.0", HARNESS_URL, harness_commit),
            {
                "metadata": {"name": "rfc8785", "version": "0.1.4"},
                "download_info": {
                    "url": "https://files.example/rfc8785-0.1.4-py3-none-any.whl",
                    "archive_info": {"hashes": {"sha256": "ab" * 32}},
                },
            },
        ]
    }


def test_a_pin_that_replaces_no_declared_requirement_is_still_refused(tmp_path):
    # The harness is never a --pin: pinning l9-conformance that way replaces nothing.
    processes = _Processes(_report())
    with pytest.raises(
        tool.RefusedRequirements, match="replace no declared requirement"
    ):
        tool.build(
            tmp_path / "venv",
            _spec(tmp_path),
            [SDK_PIN, f"l9-conformance=git+{HARNESS_URL}@{HARNESS_SHA}"],
            [],
            [HARNESS_PIN],
            run=processes,
        )
    assert processes.commands == []


def test_a_harness_pin_is_installed_at_its_commit_and_recorded_apart(tmp_path):
    processes = _Processes(_report())
    receipt = tool.build(
        tmp_path / "venv",
        _spec(tmp_path),
        [SDK_PIN],
        ["pytest==9.1.1"],
        [HARNESS_PIN],
        run=processes,
    )
    install = next(command for command in processes.commands if "--report" in command)
    harness_requirement = f"l9-conformance @ git+{HARNESS_URL}@{HARNESS_SHA}"
    assert install[-1] == harness_requirement
    # Installed, but not as a runtime requirement of the product.
    assert receipt["requirements"] == [
        f"constellation-node-sdk @ {SDK}@{SDK_SHA}",
        "rfc8785==0.1.4",
        "pytest==9.1.1",
    ]
    assert harness_requirement not in receipt["requirements"]
    assert receipt["harness"] == [
        {
            "name": "l9-conformance",
            "source": f"git+{HARNESS_URL}",
            "pinned_commit": HARNESS_SHA,
            "commit": HARNESS_SHA,
            "version": "0.2.0",
            "url": HARNESS_URL,
        }
    ]
    assert {row["name"] for row in receipt["installed"]} == {
        "constellation-node-sdk",
        "l9-conformance",
        "rfc8785",
    }
    assert (receipt["python"], receipt["pip"]) == ("3.13.18", "26.2.2")


def test_a_build_without_a_harness_pin_records_no_harness(tmp_path):
    report = _report()
    report["install"] = [
        row for row in report["install"] if row["metadata"]["name"] != "l9-conformance"
    ]
    receipt = tool.build(
        tmp_path / "venv", _spec(tmp_path), [SDK_PIN], [], run=_Processes(report)
    )
    assert receipt["harness"] == []


def test_a_harness_installed_at_another_commit_is_refused(tmp_path):
    other = "0" * 40
    with pytest.raises(
        tool.RefusedRequirements, match=f"installed at commit '{other}'"
    ):
        tool.build(
            tmp_path / "venv",
            _spec(tmp_path),
            [SDK_PIN],
            [],
            [HARNESS_PIN],
            run=_Processes(_report(harness_commit=other)),
        )


def test_a_harness_absent_from_the_install_report_is_refused(tmp_path):
    report = _report()
    report["install"] = [
        row for row in report["install"] if row["metadata"]["name"] != "l9-conformance"
    ]
    with pytest.raises(tool.RefusedRequirements, match="absent from the installed set"):
        tool.build(
            tmp_path / "venv",
            _spec(tmp_path),
            [SDK_PIN],
            [],
            [HARNESS_PIN],
            run=_Processes(report),
        )


@pytest.mark.parametrize(
    "pins, message",
    [
        ([f"l9-conformance@{HARNESS_SHA[:12]}"], "NAME@<40-hex commit>"),
        ([f"l9-conformance@git+{HARNESS_URL}@{HARNESS_SHA}"], "NAME@<40-hex commit>"),
        ([f"other-harness@{HARNESS_SHA}"], "not a known harness"),
        ([HARNESS_PIN, f"l9_conformance@{HARNESS_SHA}"], "pinned more than once"),
    ],
)
def test_malformed_unknown_and_repeated_harness_pins_are_refused(pins, message):
    with pytest.raises(tool.RefusedRequirements, match=message):
        tool.harness_requirements(REPOSITORY, pins)


def test_a_harness_the_product_declares_is_refused():
    repository = {
        "packaging": {
            "runtime_dependencies": [
                *REPOSITORY["packaging"]["runtime_dependencies"],
                "l9-conformance>=0.2",
            ]
        }
    }
    with pytest.raises(tool.RefusedRequirements, match="never a product dependency"):
        tool.harness_requirements(repository, [HARNESS_PIN])

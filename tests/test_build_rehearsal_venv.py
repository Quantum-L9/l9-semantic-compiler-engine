"""tools/build_rehearsal_venv.py: the requirement list and the receipt, without the network."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

_SPEC = importlib.util.spec_from_file_location(
    "build_rehearsal_venv",
    Path(__file__).resolve().parents[1] / "tools" / "build_rehearsal_venv.py",
)
tool = importlib.util.module_from_spec(_SPEC)  # type: ignore[arg-type]
_SPEC.loader.exec_module(tool)  # type: ignore[union-attr]

SHA = "bc1c74c06d70126e82eba73c47df8f2f2af4bc2b"
SDK = "git+https://github.com/Quantum-L9/Gate_SDK.git"
REPOSITORY = {
    "packaging": {
        "runtime_dependencies": [
            f"constellation-node-sdk @ {SDK}@v1",
            "fastapi>=0.115.0",
            "rfc8785==0.1.4",
        ]
    }
}


def test_a_pin_replaces_the_moving_ref_and_the_rest_stays_as_declared():
    assert tool.requirements(
        REPOSITORY, [f"constellation_node_sdk={SDK}@{SHA}"], ["pytest==9.1.1"]
    ) == [
        f"constellation_node_sdk @ {SDK}@{SHA}",
        "fastapi>=0.115.0",
        "rfc8785==0.1.4",
        "pytest==9.1.1",
    ]


@pytest.mark.parametrize(
    "pins, extra, message",
    [
        ([], [], "moving ref"),
        ([f"constellation-node-sdk={SDK}@v1"], [], "40-hex commit"),
        (
            [f"constellation-node-sdk={SDK}@{SHA}", f"other={SDK}@{SHA}"],
            [],
            "replace no declared requirement",
        ),
        ([f"constellation-node-sdk={SDK}@{SHA}"], ["pytest>=8"], "name==version"),
    ],
)
def test_moving_refs_unused_pins_and_loose_extras_are_refused(pins, extra, message):
    with pytest.raises(tool.RefusedRequirements, match=message):
        tool.requirements(REPOSITORY, pins, extra)


def test_undeclared_runtime_dependencies_are_refused():
    with pytest.raises(tool.RefusedRequirements, match="runtime_dependencies"):
        tool.requirements({"packaging": {}}, [], [])


def test_the_sdk_moving_ref_refusal_names_the_owner_not_a_guess():
    with pytest.raises(tool.RefusedRequirements, match="owner Gate_SDK"):
        tool.requirements(REPOSITORY, [], [])


def test_the_receipt_records_versions_hashes_and_commits():
    report = {
        "install": [
            {
                "metadata": {"name": "rfc8785", "version": "0.1.4"},
                "download_info": {
                    "url": "https://files.example/rfc8785-0.1.4-py3-none-any.whl",
                    "archive_info": {"hashes": {"sha256": "ab" * 32}},
                },
            },
            {
                "metadata": {"name": "constellation-node-sdk", "version": "1.0.0"},
                "download_info": {
                    "url": "https://github.com/Quantum-L9/Gate_SDK.git",
                    "vcs_info": {"vcs": "git", "commit_id": SHA},
                },
            },
        ]
    }
    assert tool.installed_set(report) == [
        {
            "name": "constellation-node-sdk",
            "version": "1.0.0",
            "url": "https://github.com/Quantum-L9/Gate_SDK.git",
            "vcs": "git",
            "commit": SHA,
        },
        {
            "name": "rfc8785",
            "version": "0.1.4",
            "url": "https://files.example/rfc8785-0.1.4-py3-none-any.whl",
            "hashes": {"sha256": "ab" * 32},
        },
    ]

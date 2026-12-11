"""SCE-REPIN: reference_closure leaves pending admission at admitted v3.55.0 (88f6f96c).

Quantum-L9/.github@88f6f96c (#349) admits v3.55.0 (ADR-046), which admits
``l9.selector-model/global@2`` and its ``reference_closure`` operation (ADR-046:32, 51). The
compiler's admission is data (``passes/projection.py`` ``MEMBERSHIP_CLOSURE_ADMISSION``): it names
the admitted selector-model coordinate the governing authority itself declares at 88f6f96c.

These tests prove, offline and through the real CLI with NO ``--pending-admission-gate``:

* ``l9.projection/auditor-execution@2`` produces and ``verify-projection``s 3 artifacts, and
  ``l9.projection/strategic-planner-value@2`` 5, every one ``pass``;
* the invariants closure has 23 and 13 members respectively, the counts ADR-046:52 records;
* each verified closure records the admission, never a pending-admission label.

The authority is ``tests/fixtures/sce_repin/github-88f6f96c``: exactly the 92 git objects the
compiler reads for these two profiles at 88f6f96c, traced from a real run against Quantum-L9/.github
and written as loose objects. The object store verifies every object against its own id, so the
fixture cannot stand in for any other revision.
"""

from __future__ import annotations

import io
from contextlib import redirect_stdout
from pathlib import Path
from typing import Any

import pytest
import yaml

from l9_semantic_compiler.cli import main
from l9_semantic_compiler.passes import projection as projection_pass

_ROOT = Path(__file__).resolve().parents[1]
_AUTHORITY = _ROOT / "tests/fixtures/sce_repin/github-88f6f96c"
_REVISION = "88f6f96c2c1d7b61d7be3ede05df603f2174110b"
_REPOSITORY = "Quantum-L9/.github"
_SELECTOR_MODEL = {
    "ref": "l9.selector-model/global@2",
    "path": "semantics/selector_model_v2.yaml",
    "digest": "sha256:02df02209b11716bc9f9750fc0233921f107ef88bb51cb50b343c7231419633f",
}
# profile -> (artifact count, invariants closure members), ADR-046:52.
_EXPECTED = {
    "l9.projection/auditor-execution@2": (3, 23),
    "l9.projection/strategic-planner-value@2": (5, 13),
}
_COMMON = [
    "--authority-root",
    str(_AUTHORITY),
    "--revision",
    _REVISION,
    "--repository",
    _REPOSITORY,
]


def _cli(argv: list[str]) -> tuple[int, Any]:
    buffer = io.StringIO()
    with redirect_stdout(buffer):
        code = main(argv)
    return code, yaml.safe_load(buffer.getvalue())


def _project(profile: str, out: Path) -> dict[str, Any]:
    code, pins = _cli(["projection-coordinates", *_COMMON, "--profile", profile])
    assert code == 0, pins
    request = out.parent / f"{out.name}.request.yaml"
    request.write_text(
        yaml.safe_dump(
            {
                "schema": "l9.semantic-projection-request/v1",
                "authority": {
                    "repository": _REPOSITORY,
                    "root": str(_AUTHORITY),
                    "revision": _REVISION,
                },
                "projection_profile": pins["projection_profile"],
                "sources": pins["sources"],
                "output_root": str(out),
            },
            sort_keys=True,
        )
    )
    code, report = _cli(["project", str(request)])
    assert code == 0, report
    return report


def test_the_shipped_admission_names_the_admitted_selector_model():
    assert projection_pass.MEMBERSHIP_CLOSURE_ADMISSION == {
        "status": "admitted",
        "repository": _REPOSITORY,
        "revision": _REVISION,
        "selector_model": _SELECTOR_MODEL,
    }
    assert set(_EXPECTED) == projection_pass.MEMBERSHIP_CLOSURE_SUCCESSORS


def test_the_fixture_store_is_the_admitted_revision():
    assert (_AUTHORITY / "HEAD").read_text().strip() == _REVISION
    assert len([p for p in (_AUTHORITY / "objects").rglob("*") if p.is_file()]) == 92


@pytest.mark.parametrize("profile", sorted(_EXPECTED))
def test_an_admitted_successor_projects_and_verifies_without_the_gate(
    profile, tmp_path
):
    artifacts, members = _EXPECTED[profile]
    report = _project(profile, tmp_path / "out")
    assert report["result"] == "pass"
    assert len(report["artifacts"]) == artifacts
    closures = []
    for artifact in report["artifacts"]:
        assert artifact["result"] == "pass", artifact["ref"]
        assert artifact["unresolved_criteria"] == [], artifact["ref"]
        code, verified = _cli(
            ["verify-projection", *_COMMON, "--artifact", artifact["path"]]
        )
        assert code == 0, verified
        closure = verified["criteria"].get("membership_closure")
        if closure is not None:
            closures.append(closure)
    (closure,) = closures
    assert closure["operation"] == "reference_closure"
    assert closure["admission"] == {
        "status": "admitted",
        "repository": _REPOSITORY,
        "revision": _REVISION,
        "selector_model": _SELECTOR_MODEL,
    }
    assert "pending_admission" not in closure
    assert len(closure["members"]) == members
    assert len({m["id"] for m in closure["members"]}) == members


def test_a_non_successor_profile_still_cannot_use_the_operation():
    assert "l9.projection/auditor-execution@1" not in (
        projection_pass.MEMBERSHIP_CLOSURE_SUCCESSORS
    )

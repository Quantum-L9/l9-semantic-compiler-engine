"""SCU P0: witness for the auditor-admission membership regression (campaign scu-2026-12).

ADR-043 (Quantum-L9/.github#299) admitted L9-AUDIT-001 and l9.contract/independent-audit@1.
``l9.projection/contracts-conformance@1`` selects the whole contract catalog (``$.contracts``) but
an enumerated invariant list. The compiler projects that list verbatim, so the projection the
compiler accepts carries ``independent-audit@1`` without the invariant it cites. The second
enforcement point, ``.github`` RC-034 DOMAIN-006, computes the closure and refuses it. Admission
therefore needed hand edits of membership: a successor profile with one more enumerated selector,
its composition successor, two re-rendered /v2 payload schemas and a validator catalog pin
(``docs/campaigns/scu-2026-12/P0-auditor-admission-witness.spec.md`` lists every edit).

The fixture is the exact ``.github`` semantics tree at the pre-edit revision 049b3fe of #299,
which already carried the authored subject and none of those edits.

* ``test_fixture_*`` pass today: the bytes are the recorded source bytes, and they are the
  pre-edit subject.
* ``test_projection_*`` pass today: the compiler accepts the projection, and the citing contract
  is in it, so the witness below cannot pass vacuously.
* ``test_witness_*`` is a strict expected failure of a frozen historical profile. Computed closure
  (lane P2) landed and is admitted for other profiles only (``MEMBERSHIP_CLOSURE_ADMISSION`` in
  ``passes/projection.py``); ``l9.projection/contracts-conformance@1`` is immutable and enumerates its
  invariants. Its only admissible failure is ``MembershipClosureGap`` at the named closure assertion;
  any other error is a real failure. Owner of a successor profile: ``Quantum-L9/.github``.
"""

from __future__ import annotations

import functools
import hashlib
import json
import subprocess
import tarfile
from pathlib import Path
from typing import Any

import pytest
import yaml

from l9_semantic_compiler.engine.canonical import digest
from l9_semantic_compiler.engine.compiler import ProjectionRequest, SemanticCompiler
from l9_semantic_compiler.engine.registry import CanonicalAuthority
from l9_semantic_compiler.passes import projection as projection_pass

FIXTURE = Path(__file__).resolve().parent / "fixtures/scu_2026_12/auditor_admission"
MANIFEST = yaml.safe_load((FIXTURE / "FIXTURE.yaml").read_text("utf-8"))
REPOSITORY = MANIFEST["provenance"]["source_repository"]
PROFILE = MANIFEST["witness"]["projection_profile"]
AUDIT_INVARIANT = "L9-AUDIT-001"
AUDIT_CONTRACT = "l9.contract/independent-audit@1"


class MembershipClosureGap(AssertionError):
    """The projected invariants do not close over the projected contracts' source_invariants."""


def _git(root: Path, *args: str) -> str:
    return subprocess.run(
        [
            "git",
            "-C",
            str(root),
            "-c",
            "user.name=scu-p0-witness",
            "-c",
            "user.email=scu-p0-witness@invalid",
            *args,
        ],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()


def _blob_sha1(data: bytes) -> str:
    # Git object identity, used to compare with the recorded source blob ids.
    return hashlib.sha1(  # nosemgrep: python.lang.security.insecure-hash-algorithms.insecure-hash-algorithm-sha1
        b"blob %d\0" % len(data) + data, usedforsecurity=False
    ).hexdigest()


@functools.cache
def _members() -> dict[str, bytes]:
    """Read the fixture archive's regular-file members; the archive is never extracted in place."""
    with tarfile.open(FIXTURE / MANIFEST["archive"]["path"], "r:gz") as archive:
        members: dict[str, bytes] = {}
        for info in archive.getmembers():
            assert info.isfile(), info.name
            extracted = archive.extractfile(info)
            assert extracted is not None, info.name
            members[info.name] = extracted.read()
    return members


def _records(path: str, key: str) -> dict[str, Any]:
    document = yaml.safe_load(_members()[path].decode("utf-8"))
    return {record["id"]: record for record in document[key]}


@pytest.fixture(scope="module")
def authority(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, str]:
    """Commit the fixture bytes into a temporary repository; never mutate the fixture."""
    root = tmp_path_factory.mktemp("authority")
    for path, data in _members().items():
        target = root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    _git(root, "init", "-q")
    _git(root, "add", "--", "semantics")
    _git(root, "commit", "-q", "-m", "pre-edit auditor admission subject")
    return root, _git(root, "rev-parse", "HEAD")


@pytest.fixture(scope="module")
def projected(
    authority: tuple[Path, str], tmp_path_factory: pytest.TempPathFactory
) -> dict[str, dict[str, Any]]:
    """Project the witness profile with this compiler; return the payload per source ref."""
    root, revision = authority
    out = tmp_path_factory.mktemp("projections")
    pins = projection_pass.projection_coordinates(
        CanonicalAuthority(root, revision, repository=REPOSITORY), PROFILE["ref"]
    )
    result = SemanticCompiler().project(
        ProjectionRequest.from_dict(
            {
                "schema": "l9.semantic-projection-request/v1",
                "authority": {
                    "repository": REPOSITORY,
                    "root": str(root),
                    "revision": revision,
                },
                "projection_profile": pins["projection_profile"],
                "sources": pins["sources"],
                "output_root": str(out),
            }
        )
    )
    assert result.result == "pass", result
    payloads: dict[str, dict[str, Any]] = {}
    for path in out.rglob("*.projection.json"):
        artifact = json.loads(path.read_text("utf-8"))
        payloads[artifact["source_ref"]] = artifact["payload"]
    return payloads


# -- the fixture is the recorded pre-edit subject -----------------------------------------------


def test_fixture_bytes_are_the_recorded_source_bytes() -> None:
    archive = (FIXTURE / MANIFEST["archive"]["path"]).read_bytes()
    assert hashlib.sha256(archive).hexdigest() == MANIFEST["archive"]["sha256"]
    files = MANIFEST["files"]
    assert sorted(_members()) == sorted(files)
    for path, pins in files.items():
        data = _members()[path]
        assert _blob_sha1(data) == pins["git_blob_sha1"], path
        assert hashlib.sha256(data).hexdigest() == pins["sha256"], path


def test_fixture_tree_is_the_source_revision_tree(authority: tuple[Path, str]) -> None:
    root, revision = authority
    assert (
        _git(root, "rev-parse", f"{revision}:semantics")
        == MANIFEST["provenance"]["source_root_tree"]
    )


def test_fixture_reproduces_the_pre_edit_subject() -> None:
    records = {
        "semantics/invariants.yaml": _records(
            "semantics/invariants.yaml", "invariants"
        ),
        "semantics/contracts.yaml": _records("semantics/contracts.yaml", "contracts"),
        "semantics/projection_profiles.yaml": _records(
            "semantics/projection_profiles.yaml", "projection_profiles"
        ),
        "semantics/composition_profiles.yaml": _records(
            "semantics/composition_profiles.yaml", "profiles"
        ),
    }

    def observed(ref: str, file: str) -> str | None:
        if file in records:
            record = records[file].get(ref)
            return None if record is None else digest(record)
        data = _members().get(file)
        if data is None:
            return None
        return "sha256:" + hashlib.sha256(data).hexdigest()

    assert len(MANIFEST["subject"]) == 8
    for member in MANIFEST["subject"]:
        assert observed(member["ref"], member["file"]) == member["pre_edit_digest"], (
            member["ref"]
        )
        assert (member["pre_edit"] == "present") == (
            member["pre_edit_digest"] is not None
        )
        counterpart = member.get("pre_edit_counterpart")
        if counterpart is not None:
            # Every absent successor's predecessor is present and unchanged by the admission.
            assert (
                observed(counterpart["ref"], counterpart["file"])
                == counterpart["digest"]
            )
            assert counterpart["digest"] == counterpart["admitted_digest"]


def test_fixture_pre_edit_profile_enumerates_without_the_cited_invariant() -> None:
    profile = _records("semantics/projection_profiles.yaml", "projection_profiles")[
        PROFILE["ref"]
    ]
    assert digest(profile) == PROFILE["digest"]
    assert profile["sources"]["contracts"]["selectors"] == ["$.contracts"]
    enumerated = profile["sources"]["invariants"]["selectors"]
    assert len(enumerated) == 33
    assert f'$.invariants[?(@.id=="{AUDIT_INVARIANT}")]' not in enumerated
    contract = _records("semantics/contracts.yaml", "contracts")[AUDIT_CONTRACT]
    assert AUDIT_INVARIANT in contract["source_invariants"]
    assert AUDIT_INVARIANT in _records("semantics/invariants.yaml", "invariants")


# -- the compiler accepts the pre-edit projection, citing contract included ---------------------


def test_projection_carries_the_citing_contract(
    projected: dict[str, dict[str, Any]],
) -> None:
    contracts = {c["id"]: c for c in projected["l9.source/contracts@1"]["contracts"]}
    assert AUDIT_CONTRACT in contracts
    assert AUDIT_INVARIANT in contracts[AUDIT_CONTRACT]["source_invariants"]
    # Every enumerated invariant is projected. Closure may add cited ones (P2), never drop these.
    profile = _records("semantics/projection_profiles.yaml", "projection_profiles")[
        PROFILE["ref"]
    ]
    enumerated = {
        selector.split('"')[1]
        for selector in profile["sources"]["invariants"]["selectors"]
    }
    assert len(enumerated) == 33
    projected_ids = {
        invariant["id"]
        for invariant in projected["l9.source/invariants@1"]["invariants"]
    }
    assert enumerated <= projected_ids, sorted(enumerated - projected_ids)


# -- the witness ---------------------------------------------------------------------------------


@pytest.mark.xfail(
    strict=True,
    raises=MembershipClosureGap,
    reason=(
        "l9.projection/contracts-conformance@1 is frozen and enumerates its invariants, so the "
        "compiler projects them verbatim and leaves out L9-AUDIT-001, which its contracts cite. "
        "Computed closure is admitted for other profiles only. Remove this marker with this test "
        "when a successor profile (Quantum-L9/.github) replaces the witness"
    ),
)
def test_witness_projected_invariants_close_over_projected_contracts(
    projected: dict[str, dict[str, Any]],
) -> None:
    selected = {i["id"] for i in projected["l9.source/invariants@1"]["invariants"]}
    cited = {
        invariant
        for contract in projected["l9.source/contracts@1"]["contracts"]
        for invariant in contract.get("source_invariants") or ()
    }
    missing = sorted(cited - selected)
    if missing:
        # Only the recorded gap is the expected failure; any other gap is a real failure.
        assert missing == MANIFEST["witness"]["closure_gap_on_compiler_main"], missing
        raise MembershipClosureGap(missing)

"""SCU P2: computed membership closure (campaign scu-2026-12).

``I_effective = I_explicit ∪ I_required_by_selected_contracts``, bounded to one reference edge:
the contract records a profile's own selectors select (the roots), through each root's
``source_invariants``, into the invariant ledger. The closure runs inside selector execution and
is re-proven by selection equivalence; the receipt names every member with its provenance.

The profile-level opt-in (``membership_closure``) is pending admission at Quantum-L9/.github, so
it is reachable only inside ``pending_admission_membership_closure()``. These tests are the only
callers. The fixture is the exact ``semantics/`` tree of the admitted revision the compiler pins
(``FIXTURE.yaml``); every edit below is made in a temporary repository, never to the fixture.

Spec: ``docs/campaigns/scu-2026-12/P2-computed-closure.spec.md``.
"""

from __future__ import annotations

import functools
import hashlib
import importlib.util
import json
from pathlib import Path
from typing import Any

import pytest
import yaml

from l9_semantic_compiler.engine.compiler import ProjectionRequest, SemanticCompiler
from l9_semantic_compiler.engine.errors import (
    InvalidProfile,
    InvalidRequest,
    StructuralValidationFailed,
    UnknownSemanticOperator,
)
from l9_semantic_compiler.engine.registry import CanonicalAuthority
from l9_semantic_compiler.passes import projection as projection_pass
from l9_semantic_compiler.passes.projection import (
    MEMBERSHIP_CLOSURE_FIELD,
    MEMBERSHIP_CLOSURE_PROTOCOL,
    pending_admission_membership_closure,
)

FIXTURE = Path(__file__).resolve().parent / "fixtures/scu_2026_12/p2"
MANIFEST = yaml.safe_load((FIXTURE / "FIXTURE.yaml").read_text("utf-8"))
REPOSITORY = MANIFEST["provenance"]["source_repository"]
OPT_IN = {MEMBERSHIP_CLOSURE_FIELD: {"protocol": MEMBERSHIP_CLOSURE_PROTOCOL}}

CONFORMANCE_V1 = "l9.projection/contracts-conformance@1"
CONFORMANCE_V2 = "l9.projection/contracts-conformance@2"
AUDIT_INVARIANT = "L9-AUDIT-001"
AUDIT_CONTRACT = "l9.contract/independent-audit@1"
PLANNER_VALUE = "l9.projection/strategic-planner-value@1"
PROBE = "l9.projection/scu-p2-closure-probe@1"


def _load_helper():
    spec = importlib.util.spec_from_file_location(
        "scu_p2_compile_all", FIXTURE / "compile_all.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


helper = _load_helper()


@functools.cache
def _members() -> dict[str, bytes]:
    return helper.members(FIXTURE / MANIFEST["archive"]["path"])


class Authority:
    """The fixture committed into a temporary repository; edits are new commits there."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.revision = helper.materialize(FIXTURE / MANIFEST["archive"]["path"], root)

    def edit(self, name: str, mutate) -> str:
        path = self.root / "semantics" / name
        document = yaml.safe_load(path.read_text("utf-8"))
        mutate(document)
        path.write_text(yaml.safe_dump(document, sort_keys=False), "utf-8")
        helper.git(self.root, "add", "--", "semantics")
        helper.git(self.root, "commit", "-q", "-m", f"edit {name}")
        self.revision = helper.git(self.root, "rev-parse", "HEAD")
        return self.revision

    def opt_in(self, profile_ref: str) -> str:
        """Add only the opt-in to an existing profile: no selector, schema or ledger edit."""

        def mutate(document: dict[str, Any]) -> None:
            (record,) = [
                p for p in document["projection_profiles"] if p["id"] == profile_ref
            ]
            record.update(OPT_IN)

        return self.edit("projection_profiles.yaml", mutate)

    def open(self) -> CanonicalAuthority:
        return CanonicalAuthority(self.root, self.revision, repository=REPOSITORY)

    def project(
        self, profile_ref: str, out: Path, source_classes: list[str] | None = None
    ):
        pins = projection_pass.projection_coordinates(
            self.open(), profile_ref, source_classes
        )
        request = {
            "schema": "l9.semantic-projection-request/v1",
            "authority": {
                "repository": REPOSITORY,
                "root": str(self.root),
                "revision": self.revision,
            },
            "projection_profile": pins["projection_profile"],
            "sources": pins["sources"],
            "output_root": str(out),
        }
        if source_classes is not None:
            request["source_classes"] = pins["source_classes"]
        return SemanticCompiler().project(ProjectionRequest.from_dict(request))


@pytest.fixture
def authority(tmp_path: Path) -> Authority:
    return Authority(tmp_path / "authority")


def _payloads(result) -> dict[str, Any]:
    found = {}
    for emitted in result.artifacts:
        artifact = json.loads(emitted.path.read_text("utf-8"))
        found[artifact["source_ref"]] = artifact["payload"]
    return found


def _receipt(result, source_ref: str) -> dict[str, Any]:
    (emitted,) = [e for e in result.artifacts if e.ref.endswith("#" + source_ref)]
    return json.loads(emitted.receipt_path.read_text("utf-8"))


def _closure_gap(payloads: dict[str, Any]) -> list[str]:
    """Invariants cited by projected contracts but absent from projected invariants (P0 test)."""
    selected = {i["id"] for i in payloads["l9.source/invariants@1"]["invariants"]}
    cited = {
        invariant
        for contract in payloads["l9.source/contracts@1"]["contracts"]
        for invariant in contract.get("source_invariants") or ()
    }
    return sorted(cited - selected)


# -- fixture -------------------------------------------------------------------------------------


def test_fixture_bytes_are_the_recorded_source_bytes() -> None:
    archive = (FIXTURE / MANIFEST["archive"]["path"]).read_bytes()
    assert hashlib.sha256(archive).hexdigest() == MANIFEST["archive"]["sha256"]
    assert len(_members()) == MANIFEST["archive"]["members"]


def test_fixture_tree_is_the_source_revision_tree(authority: Authority) -> None:
    assert (
        helper.git(authority.root, "rev-parse", f"{authority.revision}:semantics")
        == MANIFEST["provenance"]["source_root_tree"]
    )


# -- historical admitted profiles are byte-identical ---------------------------------------------


def test_every_admitted_profile_compiles_byte_identically(tmp_path: Path) -> None:
    """Every projection and composition profile at the admitted revision, outputs and receipts.

    The baseline was captured from compiler ``main`` before this change (``FIXTURE.yaml``). It
    records, per profile, the typed failure or the sha256 of every artifact and receipt byte.
    """
    baseline = json.loads((FIXTURE / MANIFEST["baseline"]["path"]).read_text("utf-8"))
    root = tmp_path / "authority"
    root.mkdir()
    revision = helper.materialize(FIXTURE / MANIFEST["archive"]["path"], root)
    assert revision == baseline["revision"]
    observed = helper.compile_all(root, revision, tmp_path / "out")
    assert observed["projection"] == baseline["projection"]
    assert observed["composition"] == baseline["composition"]
    compiled = [
        ref
        for kind in ("projection", "composition")
        for ref, entry in baseline[kind].items()
        if "artifacts" in entry
    ]
    assert len(compiled) == MANIFEST["baseline"]["compiled_profiles"]


def test_no_admitted_profile_declares_the_opt_in() -> None:
    for catalog, key in (
        ("semantics/projection_profiles.yaml", "projection_profiles"),
        ("semantics/composition_profiles.yaml", "profiles"),
    ):
        document = yaml.safe_load(_members()[catalog].decode("utf-8"))
        assert all(MEMBERSHIP_CLOSURE_FIELD not in p for p in document[key])
    assert MEMBERSHIP_CLOSURE_FIELD.encode() not in b"".join(_members().values())


# -- the opt-in is reachable only through the pending-admission switch ----------------------------


def test_opt_in_is_refused_outside_the_pending_admission_switch(
    authority: Authority, tmp_path: Path
) -> None:
    authority.opt_in(CONFORMANCE_V1)
    with pytest.raises(UnknownSemanticOperator) as raised:
        authority.project(CONFORMANCE_V1, tmp_path / "out")
    assert raised.value.diagnostics["field"] == MEMBERSHIP_CLOSURE_FIELD
    assert "pending_admission" in raised.value.diagnostics
    assert not (tmp_path / "out").exists()


def test_opt_in_with_another_protocol_is_refused(
    authority: Authority, tmp_path: Path
) -> None:
    def mutate(document: dict[str, Any]) -> None:
        (record,) = [
            p for p in document["projection_profiles"] if p["id"] == CONFORMANCE_V1
        ]
        record[MEMBERSHIP_CLOSURE_FIELD] = {
            "protocol": "l9.membership-closure/transitive@1"
        }

    authority.edit("projection_profiles.yaml", mutate)
    with pending_admission_membership_closure():
        with pytest.raises(UnknownSemanticOperator):
            authority.project(CONFORMANCE_V1, tmp_path / "out")


# -- the auditor-admission subject compiles with zero manual membership edits ---------------------


def test_without_closure_the_auditor_subject_has_the_recorded_gap(
    authority: Authority, tmp_path: Path
) -> None:
    """Precondition, the P0 witness's gap at the admitted revision: the default path is open."""
    payloads = _payloads(authority.project(CONFORMANCE_V1, tmp_path / "out"))
    assert _closure_gap(payloads) == [AUDIT_INVARIANT]


def test_closure_admits_the_auditor_subject_with_zero_membership_edits(
    authority: Authority, tmp_path: Path
) -> None:
    """P0 equivalent: the opt-in alone closes contracts-conformance@1 over independent-audit@1.

    The closed selection equals the admitted hand-edited successor @2 byte for byte, so the
    successor's manual membership edit is exactly what the closure computes.
    """
    successor = _payloads(authority.project(CONFORMANCE_V2, tmp_path / "v2"))
    authority.opt_in(CONFORMANCE_V1)
    with pending_admission_membership_closure():
        result = authority.project(CONFORMANCE_V1, tmp_path / "v1")
    assert result.result == "pass"
    payloads = _payloads(result)
    assert _closure_gap(payloads) == []
    assert payloads["l9.source/invariants@1"] == successor["l9.source/invariants@1"]
    members = _receipt(result, "l9.source/invariants@1")["verification_basis"][
        "criteria"
    ]["membership_closure"]["members"]
    added = [m for m in members if m["provenance"] != "explicit"]
    assert added == [
        {"id": AUDIT_INVARIANT, "provenance": f"required_by:{AUDIT_CONTRACT}"}
    ]
    assert len(members) == 34


# -- receipts ------------------------------------------------------------------------------------


def test_receipt_keeps_its_criteria_and_names_every_member_with_provenance(
    authority: Authority, tmp_path: Path
) -> None:
    authority.opt_in(CONFORMANCE_V1)
    with pending_admission_membership_closure():
        result = authority.project(CONFORMANCE_V1, tmp_path / "out")
    receipt = _receipt(result, "l9.source/invariants@1")
    criteria = receipt["verification_basis"]["criteria"]
    for name in ("selection_equivalence", "source_currentness", "projection_digest"):
        assert criteria[name]["status"] == "pass", name
    closure = criteria["membership_closure"]
    assert closure["status"] == "pass"
    assert closure["protocol"] == MEMBERSHIP_CLOSURE_PROTOCOL
    assert closure["edge"] == "source_invariants"
    projected = [
        i["id"] for i in _payloads(result)["l9.source/invariants@1"]["invariants"]
    ]
    assert [m["id"] for m in closure["members"]] == projected
    assert all(
        m["provenance"] == "explicit"
        or m["provenance"].startswith("required_by:l9.contract/")
        for m in closure["members"]
    )
    contracts = authority.open().resolve_source(
        authority.open().resolve_profile(CONFORMANCE_V1).catalog, "contracts"
    )
    assert closure["roots"]["ref"] == contracts.ref
    assert closure["roots"]["digest"] == contracts.document.digest
    inputs = [(i["ref"], i["digest"]) for i in receipt["inputs"]]
    assert (contracts.ref, contracts.document.digest) in inputs
    # The sibling contracts artifact is not a closure target and carries no closure criterion.
    assert (
        "membership_closure"
        not in _receipt(result, "l9.source/contracts@1")["verification_basis"][
            "criteria"
        ]
    )


def test_closure_output_is_deterministic(authority: Authority, tmp_path: Path) -> None:
    authority.opt_in(CONFORMANCE_V1)
    with pending_admission_membership_closure():
        first = authority.project(CONFORMANCE_V1, tmp_path / "a")
        second = authority.project(CONFORMANCE_V1, tmp_path / "b")
    assert [
        (e.digest, e.path.read_bytes(), e.receipt_path.read_bytes())
        for e in first.artifacts
    ] == [
        (e.digest, e.path.read_bytes(), e.receipt_path.read_bytes())
        for e in second.artifacts
    ]


# -- bounded: one edge, no second hop ------------------------------------------------------------


def _add_probe(authority: Authority, *, invariant_edge: bool) -> None:
    """A fixture-only profile: one explicit invariant, one contract root, the opt-in.

    ``l9.contract/authority-boundary@1`` cites L9-AUTH-001 and L9-AUTH-002.
    ``l9.contract/monotonic-subordination@1`` (not selected) also cites L9-AUTH-001, plus
    L9-MONOTONIC-001 and L9-OWNER-001: reaching those would be a second hop through the ledger.
    With ``invariant_edge`` the member L9-AUTH-002 itself carries a ``source_invariants`` edge to
    L9-MONOTONIC-001: following it would be the same edge applied twice.
    """

    def profiles(document: dict[str, Any]) -> None:
        document["projection_profiles"].append(
            {
                "id": PROBE,
                "class": "consumer",
                "consumer": "scu-p2-test",
                "purpose": "Fixture-only probe of the bounded membership closure.",
                "sources": {
                    "invariants": {
                        "selectors": ['$.invariants[?(@.id=="L9-UNKNOWN-001")]']
                    },
                    "contracts": {
                        "selectors": [
                            '$.contracts[?(@.id=="l9.contract/authority-boundary@1")]'
                        ]
                    },
                },
                **OPT_IN,
            }
        )

    authority.edit("projection_profiles.yaml", profiles)
    if invariant_edge:

        def invariants(document: dict[str, Any]) -> None:
            (record,) = [i for i in document["invariants"] if i["id"] == "L9-AUTH-002"]
            record["source_invariants"] = ["L9-MONOTONIC-001"]

        authority.edit("invariants.yaml", invariants)


@pytest.mark.parametrize("invariant_edge", [False, True])
def test_closure_does_not_follow_a_second_hop(
    authority: Authority, tmp_path: Path, invariant_edge: bool
) -> None:
    _add_probe(authority, invariant_edge=invariant_edge)
    with pending_admission_membership_closure():
        result = authority.project(PROBE, tmp_path / "out")
    projected = [
        i["id"] for i in _payloads(result)["l9.source/invariants@1"]["invariants"]
    ]
    ledger = [
        i["id"]
        for i in yaml.safe_load(
            (authority.root / "semantics/invariants.yaml").read_text("utf-8")
        )["invariants"]
    ]
    expected = {"L9-UNKNOWN-001", "L9-AUTH-001", "L9-AUTH-002"}
    assert set(projected) == expected
    assert projected == [i for i in ledger if i in expected]  # canonical ledger order
    for second_hop in ("L9-MONOTONIC-001", "L9-OWNER-001"):
        assert second_hop not in projected
    members = _receipt(result, "l9.source/invariants@1")["verification_basis"][
        "criteria"
    ]["membership_closure"]["members"]
    assert {m["id"]: m["provenance"] for m in members} == {
        "L9-UNKNOWN-001": "explicit",
        "L9-AUTH-001": "required_by:l9.contract/authority-boundary@1",
        "L9-AUTH-002": "required_by:l9.contract/authority-boundary@1",
    }


def test_a_cited_invariant_absent_from_the_ledger_fails_closed(
    authority: Authority, tmp_path: Path
) -> None:
    _add_probe(authority, invariant_edge=False)

    def contracts(document: dict[str, Any]) -> None:
        (record,) = [
            c
            for c in document["contracts"]
            if c["id"] == "l9.contract/authority-boundary@1"
        ]
        record["source_invariants"] = [*record["source_invariants"], "L9-NOT-A-LAW-001"]

    authority.edit("contracts.yaml", contracts)
    with pending_admission_membership_closure():
        with pytest.raises(InvalidProfile, match="missing required selector result"):
            authority.project(PROBE, tmp_path / "out")
    assert not (tmp_path / "out").exists()


def test_a_closure_target_is_never_projected_without_its_root_source(
    authority: Authority, tmp_path: Path
) -> None:
    _add_probe(authority, invariant_edge=False)
    with pending_admission_membership_closure():
        with pytest.raises(InvalidRequest):
            authority.project(PROBE, tmp_path / "out", source_classes=["invariants"])
        # The root alone is not a closure target, so it projects unchanged.
        assert (
            authority.project(PROBE, tmp_path / "roots", ["contracts"]).result == "pass"
        )


# -- no admitted schema constraint is deleted or relaxed ------------------------------------------


def test_closure_does_not_relax_an_admitted_schema_enum(
    authority: Authority, tmp_path: Path
) -> None:
    """strategic-planner-value@1 selects l9.contract/projection@1, which cites L9-DERIVED-001.

    Its admitted v1 payload schema pins the invariant ids by ``enum``. Closure adds the cited
    invariant, and the unchanged schema refuses it: membership is computed, the schema check
    stays, and the projection fails closed instead of either being dropped (P1 census Q1).
    """
    schema = "semantics/strategic_planner_value_projection.schema.yaml"
    before = _members()[schema]
    authority.opt_in(PLANNER_VALUE)
    with pending_admission_membership_closure():
        with pytest.raises(StructuralValidationFailed) as raised:
            authority.project(PLANNER_VALUE, tmp_path / "out")
    assert "enum" in json.dumps(raised.value.diagnostics)
    assert (authority.root / schema).read_bytes() == before
    assert not (tmp_path / "out").exists()

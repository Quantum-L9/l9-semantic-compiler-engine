"""SCU P2: computed membership closure (campaign scu-2026-12).

``I_effective = I_explicit ∪ I_required_by_selected_contracts`` is ONE selector operation, a
placeholder for the operation the Foundation's successor of ``l9.selector-model/global@1`` will
name. A successor profile opts in by listing ``MEMBERSHIP_CLOSURE_SELECTOR`` among its
``invariants`` selectors. The operation takes exactly one hop: from every contract the profile's
``contracts`` selectors select (any selector form), through ``source_invariants``, into the
invariant ledger. It runs inside selector execution, selection equivalence re-proves it, and the
receipt names every member with its provenance.

The operation is pending admission, so it is reachable only inside
``pending_admission_membership_closure()``. Outside tests the one way in is the CLI's named
``--pending-admission-gate`` (PHASE-AUDIT F1-2, tested at the end of this file). The fixture is the
exact ``semantics/`` tree of the admitted revision the compiler pins (``FIXTURE.yaml``). Every
edit below is a new commit in a temporary repository, never a change to the fixture.

Spec: ``docs/campaigns/scu-2026-12/P2-computed-closure.spec.md``.
"""

from __future__ import annotations

import copy
import functools
import hashlib
import importlib.util
import json
from pathlib import Path
from typing import Any

import pytest
import yaml

from l9_semantic_compiler.engine.canonical import normalize
from l9_semantic_compiler.engine.compiler import (
    CompositionRequest,
    ProjectionRequest,
    SemanticCompiler,
)
from l9_semantic_compiler.engine.errors import (
    InvalidProfile,
    InvalidRequest,
    SemanticCompilerError,
    StructuralValidationFailed,
    UnknownSemanticOperator,
)
from l9_semantic_compiler.engine.registry import CanonicalAuthority
from l9_semantic_compiler.engine.selectors import select_records
from l9_semantic_compiler.passes import projection as projection_pass
from l9_semantic_compiler.passes.projection import (
    MEMBERSHIP_CLOSURE_OPERATION,
    MEMBERSHIP_CLOSURE_SELECTOR,
    close_membership,
    pending_admission_membership_closure,
)

FIXTURE = Path(__file__).resolve().parent / "fixtures/scu_2026_12/p2"
MANIFEST = yaml.safe_load((FIXTURE / "FIXTURE.yaml").read_text("utf-8"))
REPOSITORY = MANIFEST["provenance"]["source_repository"]

CONFORMANCE_V1 = "l9.projection/contracts-conformance@1"
CONFORMANCE_V2 = "l9.projection/contracts-conformance@2"
AUDITOR_V1 = "l9.projection/auditor-execution@1"
AUDITOR_PROBE = "l9.projection/auditor-execution@3"  # fixture-only, v1 schema
PLANNER_VALUE_V1 = "l9.projection/strategic-planner-value@1"
PLANNER_VALUE_PROBE = (
    "l9.projection/strategic-planner-value@3"  # fixture-only, v1 schema
)
AUDIT_INVARIANT = "L9-AUDIT-001"
AUDIT_CONTRACT = "l9.contract/independent-audit@1"
PROBE = "l9.projection/scu-p2-closure-probe@1"
#: Admitted profiles that are NOT closed over their selected contracts at the fixture revision,
#: with the invariants closure adds (P1 census §7.1, audit finding F114-1).
NOT_CLOSED = {
    PLANNER_VALUE_V1: ["L9-DERIVED-001"],
    CONFORMANCE_V1: [AUDIT_INVARIANT],
}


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


def _ledger(name: str) -> Any:
    return yaml.safe_load(_members()[f"semantics/{name}"].decode("utf-8"))


def _admitted_profiles() -> dict[str, dict[str, Any]]:
    return {
        p["id"]: p for p in _ledger("projection_profiles.yaml")["projection_profiles"]
    }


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

    def add_profile(self, record: dict[str, Any]) -> str:
        return self.edit(
            "projection_profiles.yaml",
            lambda document: document["projection_profiles"].append(record),
        )

    def add_closure_successor(self, predecessor: str, successor: str) -> str:
        """The opt-in: a successor entry whose invariant selectors add only the operation.

        The predecessor stays byte-identical. The successor keeps every predecessor selector,
        so no selection is removed, and it differs only by id, ``successor_of`` and the one
        operation selector: zero manual membership edits.
        """
        record = copy.deepcopy(_admitted_profiles()[predecessor])
        record["id"] = successor
        record["successor_of"] = predecessor
        record["sources"]["invariants"]["selectors"].append(MEMBERSHIP_CLOSURE_SELECTOR)
        return self.add_profile(record)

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


def _closure_criterion(result) -> dict[str, Any]:
    receipt = _receipt(result, "l9.source/invariants@1")
    return receipt["verification_basis"]["criteria"]["membership_closure"]


def _closure_gap(payloads: dict[str, Any]) -> list[str]:
    """Invariants cited by projected contracts but absent from projected invariants (P0 test)."""
    selected = {i["id"] for i in payloads["l9.source/invariants@1"]["invariants"]}
    cited = {
        invariant
        for contract in payloads["l9.source/contracts@1"]["contracts"]
        for invariant in contract.get("source_invariants") or ()
    }
    return sorted(cited - selected)


def _close_admitted(profile: dict[str, Any]) -> dict[str, Any]:
    """The operation applied to an admitted profile's own selectors, over the fixture ledgers."""
    return close_membership(
        _ledger("contracts.yaml"),
        profile["sources"]["contracts"]["selectors"],
        _ledger("invariants.yaml"),
        profile["sources"]["invariants"]["selectors"],
    )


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


def test_no_admitted_profile_uses_the_operation() -> None:
    assert MEMBERSHIP_CLOSURE_SELECTOR.encode() not in b"".join(_members().values())
    for profile in _admitted_profiles().values():
        assert not projection_pass.uses_membership_closure(profile), profile["id"]


# -- the operation is reachable only through the pending-admission switch -------------------------


def test_operation_is_refused_outside_the_pending_admission_switch(
    authority: Authority, tmp_path: Path
) -> None:
    authority.add_closure_successor(AUDITOR_V1, AUDITOR_PROBE)
    with pytest.raises(UnknownSemanticOperator) as raised:
        authority.project(AUDITOR_PROBE, tmp_path / "out")
    assert raised.value.diagnostics["operation"] == MEMBERSHIP_CLOSURE_OPERATION
    assert "pending_admission" in raised.value.diagnostics
    assert not (tmp_path / "out").exists()


def test_operation_outside_the_invariants_selectors_is_refused(
    authority: Authority, tmp_path: Path
) -> None:
    record = copy.deepcopy(_admitted_profiles()[AUDITOR_V1])
    record["id"] = AUDITOR_PROBE
    record["successor_of"] = AUDITOR_V1
    record["sources"]["contracts"]["selectors"].append(MEMBERSHIP_CLOSURE_SELECTOR)
    authority.add_profile(record)
    with pending_admission_membership_closure():
        with pytest.raises(InvalidProfile):
            authority.project(AUDITOR_PROBE, tmp_path / "out")


# -- the operation reproduces closed admitted selections, and names the open ones -----------------


def test_operation_reproduces_every_closed_admitted_selection_exactly() -> None:
    """Over every admitted profile with contracts and invariants: closed ones are unchanged.

    For a closed profile the operation adds nothing, and its effective selection equals the
    profile's own selection byte for byte. Exactly the recorded open profiles gain members.
    """
    invariants = _ledger("invariants.yaml")
    opened: dict[str, list[str]] = {}
    checked = 0
    for ref, profile in _admitted_profiles().items():
        sources = profile.get("sources") or {}
        if "contracts" not in sources or "invariants" not in sources:
            continue
        closed = _close_admitted(profile)
        checked += 1
        if closed["added"]:
            opened[ref] = closed["added"]
            continue
        own, _ = select_records(invariants, sources["invariants"]["selectors"])
        effective, _ = select_records(invariants, closed["selectors"])
        assert normalize(effective) == normalize(own), ref
    assert opened == NOT_CLOSED
    assert (
        checked == MANIFEST["closure_census"]["profiles_with_contracts_and_invariants"]
    )


def test_operation_reports_strategic_planner_value_as_not_closed() -> None:
    closed = _close_admitted(_admitted_profiles()[PLANNER_VALUE_V1])
    assert closed["added"] == ["L9-DERIVED-001"]
    (member,) = [m for m in closed["members"] if m["id"] == "L9-DERIVED-001"]
    assert member["provenance"] == "required_by:l9.contract/projection@1"


# -- the auditor-admission subject compiles with zero manual membership edits ---------------------


def test_without_closure_the_auditor_subject_has_the_recorded_gap(
    authority: Authority, tmp_path: Path
) -> None:
    """Precondition, the P0 witness's gap at the admitted revision: the default path is open."""
    payloads = _payloads(authority.project(CONFORMANCE_V1, tmp_path / "out"))
    assert _closure_gap(payloads) == [AUDIT_INVARIANT]


def test_closure_reproduces_the_admitted_hand_edited_auditor_successor(
    authority: Authority, tmp_path: Path
) -> None:
    """P0 equivalent: the operation over contracts-conformance@1 needs no membership edit.

    The admitted successor @2 is @1 plus one hand-added exact-id selector for L9-AUDIT-001.
    The operation applied to @1's own selectors yields @2's projected invariant selection byte
    for byte, with L9-AUDIT-001 required by independent-audit@1. (contracts-conformance@1 binds
    a payload schema to its own exact ref, so an opt-in successor of it needs its own schema at
    the Foundation; the selection is what this compiler computes, and it matches.)
    """
    successor = _payloads(authority.project(CONFORMANCE_V2, tmp_path / "v2"))
    closed = _close_admitted(_admitted_profiles()[CONFORMANCE_V1])
    effective, _ = select_records(_ledger("invariants.yaml"), closed["selectors"])
    assert normalize(effective) == successor["l9.source/invariants@1"]
    added = [m for m in closed["members"] if m["provenance"] != "explicit"]
    assert added == [
        {"id": AUDIT_INVARIANT, "provenance": f"required_by:{AUDIT_CONTRACT}"}
    ]
    assert len(closed["members"]) == 34


def test_auditor_execution_successor_compiles_through_the_operation(
    authority: Authority, tmp_path: Path
) -> None:
    """End to end on a CTO-named first candidate: auditor-execution@3 = @1 + the operation (a fixture-only probe; the candidate @2 is tested below).

    auditor-execution@1 is closed, so its successor projects the same invariants, now proven
    by the operation rather than by hand enumeration.
    """
    own = _payloads(authority.project(AUDITOR_V1, tmp_path / "v1"))
    authority.add_closure_successor(AUDITOR_V1, AUDITOR_PROBE)
    with pending_admission_membership_closure():
        result = authority.project(AUDITOR_PROBE, tmp_path / "v2")
    assert result.result == "pass"
    payloads = _payloads(result)
    assert payloads["l9.source/invariants@1"] == own["l9.source/invariants@1"]
    assert _closure_gap(payloads) == []
    assert {m["provenance"] for m in _closure_criterion(result)["members"]} == {
        "explicit"
    }


# -- receipts ------------------------------------------------------------------------------------


def test_receipt_keeps_its_criteria_and_names_every_member_with_provenance(
    authority: Authority, tmp_path: Path
) -> None:
    _add_probe(authority, invariant_edge=False)
    with pending_admission_membership_closure():
        result = authority.project(PROBE, tmp_path / "out")
    receipt = _receipt(result, "l9.source/invariants@1")
    criteria = receipt["verification_basis"]["criteria"]
    for name in ("selection_equivalence", "source_currentness", "projection_digest"):
        assert criteria[name]["status"] == "pass", name
    closure = criteria["membership_closure"]
    assert closure["status"] == "pass"
    assert closure["operation"] == MEMBERSHIP_CLOSURE_OPERATION
    assert closure["edge"] == "source_invariants"
    projected = [
        i["id"] for i in _payloads(result)["l9.source/invariants@1"]["invariants"]
    ]
    assert [m["id"] for m in closure["members"]] == projected
    opened = authority.open()
    contracts = opened.resolve_source(
        opened.resolve_profile(PROBE).catalog, "contracts"
    )
    assert closure["roots"]["ref"] == contracts.ref
    assert closure["roots"]["digest"] == contracts.document.digest
    assert closure["roots"]["selected"] == ["l9.contract/authority-boundary@1"]
    inputs = [(i["ref"], i["digest"]) for i in receipt["inputs"]]
    assert (contracts.ref, contracts.document.digest) in inputs
    # The sibling contracts artifact is not a closure target and carries no closure criterion.
    sibling = _receipt(result, "l9.source/contracts@1")["verification_basis"][
        "criteria"
    ]
    assert "membership_closure" not in sibling


def test_closure_output_is_deterministic(authority: Authority, tmp_path: Path) -> None:
    _add_probe(authority, invariant_edge=False)
    with pending_admission_membership_closure():
        first = authority.project(PROBE, tmp_path / "a")
        second = authority.project(PROBE, tmp_path / "b")

    def emitted(result) -> list[tuple[str, bytes, bytes]]:
        return [
            (e.digest, e.path.read_bytes(), e.receipt_path.read_bytes())
            for e in result.artifacts
        ]

    assert emitted(first) == emitted(second)


# -- bounded: one hop, no second hop -------------------------------------------------------------


def _add_probe(authority: Authority, *, invariant_edge: bool) -> None:
    """A fixture-only profile: one explicit invariant, one contract root, the operation.

    ``l9.contract/authority-boundary@1`` cites L9-AUTH-001 and L9-AUTH-002.
    ``l9.contract/monotonic-subordination@1`` (not selected) also cites L9-AUTH-001, plus
    L9-MONOTONIC-001 and L9-OWNER-001: reaching those would be a second hop through the ledger.
    With ``invariant_edge`` the member L9-AUTH-002 itself carries a ``source_invariants`` edge to
    L9-MONOTONIC-001: following it would be the same edge applied twice.
    """
    authority.add_profile(
        {
            "id": PROBE,
            "class": "consumer",
            "consumer": "scu-p2-test",
            "purpose": "Fixture-only probe of the bounded membership-closure operation.",
            "sources": {
                "invariants": {
                    "selectors": [
                        '$.invariants[?(@.id=="L9-UNKNOWN-001")]',
                        MEMBERSHIP_CLOSURE_SELECTOR,
                    ]
                },
                "contracts": {
                    "selectors": [
                        '$.contracts[?(@.id=="l9.contract/authority-boundary@1")]'
                    ]
                },
            },
        }
    )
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
    assert {
        m["id"]: m["provenance"] for m in _closure_criterion(result)["members"]
    } == {
        "L9-UNKNOWN-001": "explicit",
        "L9-AUTH-001": "required_by:l9.contract/authority-boundary@1",
        "L9-AUTH-002": "required_by:l9.contract/authority-boundary@1",
    }


def test_whole_collection_contract_selection_supplies_every_root() -> None:
    """Roots are every selected contract, whatever the selector form (F114-1)."""
    contracts = _ledger("contracts.yaml")
    closed = close_membership(
        contracts, ["$.contracts"], _ledger("invariants.yaml"), []
    )
    assert closed["roots"] == [c["id"] for c in contracts["contracts"]]
    assert AUDIT_INVARIANT in closed["added"]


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


def test_a_non_string_citation_fails_closed() -> None:
    contracts = copy.deepcopy(_ledger("contracts.yaml"))
    contracts["contracts"][0]["source_invariants"] = [7]
    with pytest.raises(InvalidProfile, match="not an exact identifier"):
        close_membership(contracts, ["$.contracts"], _ledger("invariants.yaml"), [])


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
    """strategic-planner-value@3 = @1 + the operation (fixture-only, keeps the v1 schema): closure adds L9-DERIVED-001.

    The admitted v1 payload schema it shares with @1 pins the invariant ids by ``enum``. The
    unchanged schema refuses the closed selection: membership is computed, the schema check
    stays, and the projection fails closed instead of either being dropped (P1 census Q1).
    """
    schema = "semantics/strategic_planner_value_projection.schema.yaml"
    authority.add_closure_successor(PLANNER_VALUE_V1, PLANNER_VALUE_PROBE)
    with pending_admission_membership_closure():
        with pytest.raises(StructuralValidationFailed) as raised:
            authority.project(PLANNER_VALUE_PROBE, tmp_path / "out")
    assert "enum" in json.dumps(raised.value.diagnostics)
    assert (authority.root / schema).read_bytes() == _members()[schema]
    assert not (tmp_path / "out").exists()


# -- the F1 candidate (Quantum-L9/.github#312 @31e848d, NOT admitted) -----------------------------

CANDIDATE_DIR = FIXTURE / "candidate"
CANDIDATE_SELECTOR_MODEL = "F1-selector-model-successor.candidate.yaml"
CANDIDATE_PROFILES = "F1-successor-profiles.candidate.yaml"
CANDIDATE_AUDITOR = "l9.projection/auditor-execution@2"
CANDIDATE_PLANNER_VALUE = "l9.projection/strategic-planner-value@2"
CANDIDATE_PLANNER_VALUE_COMPOSE = "l9.compose/strategic-planner-value@2"


def _candidate(name: str) -> dict[str, Any]:
    return yaml.safe_load((CANDIDATE_DIR / name).read_text("utf-8"))


def _apply_candidate(authority: Authority) -> None:
    """Append the candidate's successor entries, exactly as the candidate lists them."""
    append = _candidate(CANDIDATE_PROFILES)["append"]
    authority.edit(
        "projection_profiles.yaml",
        lambda document: document["projection_profiles"].extend(
            copy.deepcopy(append["projection_profiles"])
        ),
    )
    authority.edit(
        "composition_profiles.yaml",
        lambda document: document["profiles"].extend(
            copy.deepcopy(append["composition_profiles"])
        ),
    )


def test_candidate_files_are_the_pinned_candidate_bytes() -> None:
    pin = projection_pass.MEMBERSHIP_CLOSURE_CANDIDATE
    assert pin["status"] == "candidate_pending_admission"
    assert pin["revision"] == MANIFEST["candidate"]["revision"]
    for path, expected in pin["files"].items():
        data = (CANDIDATE_DIR / Path(path).name).read_bytes()
        assert "sha256:" + hashlib.sha256(data).hexdigest() == expected, path
    for name in (CANDIDATE_SELECTOR_MODEL, CANDIDATE_PROFILES):
        document = _candidate(name)
        assert document["canonical"] is False
        assert document["admission"] == "not_granted"


def test_compiler_names_are_the_candidate_binding_names() -> None:
    """The names the compiler binds to are exactly the candidate's, and nothing else."""
    model = _candidate(CANDIDATE_SELECTOR_MODEL)
    names = model["binding_names"]
    assert names["operation_id"] == MEMBERSHIP_CLOSURE_OPERATION
    assert names["opt_in"] == {
        "field": "sources.invariants.selectors",
        "value": MEMBERSHIP_CLOSURE_SELECTOR,
    }
    successor = model["successor_document"]
    assert successor["artifact_id"] == "l9.selector-model/global@2"
    assert MEMBERSHIP_CLOSURE_OPERATION in successor["operations"]
    assert (
        projection_pass.MEMBERSHIP_CLOSURE_CANDIDATE["selector_model"]
        == successor["artifact_id"]
    )


def _candidate_members(authority: Authority, ref: str) -> list[dict[str, str]]:
    opened = authority.open()
    profile = projection_pass.resolve_projection_profile(opened, ref)
    closure = projection_pass.membership_closure(opened, profile)
    assert closure is not None
    return closure["members"]


def test_candidate_auditor_execution_derives_the_same_23_invariants_as_its_predecessor(
    authority: Authority,
) -> None:
    _apply_candidate(authority)
    predecessor = _admitted_profiles()[AUDITOR_V1]["sources"]["invariants"]["selectors"]
    own, _ = select_records(_ledger("invariants.yaml"), predecessor)
    with pending_admission_membership_closure():
        members = _candidate_members(authority, CANDIDATE_AUDITOR)
    assert [m["id"] for m in members] == [i["id"] for i in own["invariants"]]
    assert len(members) == 23
    explicit = sorted(m["id"] for m in members if m["provenance"] == "explicit")
    assert explicit == ["L9-INTEGRATION-001", "L9-SCOPE-001"]


def test_candidate_strategic_planner_value_derives_its_12_plus_l9_derived_001(
    authority: Authority,
) -> None:
    _apply_candidate(authority)
    predecessor = _admitted_profiles()[PLANNER_VALUE_V1]["sources"]["invariants"]
    own, _ = select_records(_ledger("invariants.yaml"), predecessor["selectors"])
    with pending_admission_membership_closure():
        members = _candidate_members(authority, CANDIDATE_PLANNER_VALUE)
    derived = [m["id"] for m in members]
    assert len(own["invariants"]) == 12 and len(derived) == 13
    assert set(derived) == {i["id"] for i in own["invariants"]} | {"L9-DERIVED-001"}
    ledger = [i["id"] for i in _ledger("invariants.yaml")["invariants"]]
    assert derived == [i for i in ledger if i in set(derived)]
    (added,) = [m for m in members if m["id"] == "L9-DERIVED-001"]
    assert added["provenance"] == "required_by:l9.contract/projection@1"


def test_candidate_successors_preserve_their_predecessor_selections(
    authority: Authority,
) -> None:
    """PROJECTION-014: dropping enumerated selectors the closure derives removes no selection.

    The candidate @2 entries drop exact-id invariant selectors and declare no breaking_changes.
    That holds because every dropped record is still selected, by the closure.
    """
    _apply_candidate(authority)
    opened = authority.open()
    with pending_admission_membership_closure():
        for ref in (CANDIDATE_AUDITOR, CANDIDATE_PLANNER_VALUE):
            profile = projection_pass.resolve_projection_profile(opened, ref)
            assert "breaking_changes" not in profile.record
        composition = projection_pass.resolve_composition_profile(
            opened, CANDIDATE_PLANNER_VALUE_COMPOSE
        )
    assert (
        composition.record["composes"]["projection_profile"] == CANDIDATE_PLANNER_VALUE
    )


def test_a_dropped_selection_the_closure_does_not_reach_is_still_a_removal(
    authority: Authority,
) -> None:
    """Dropping L9-SCOPE-001 (cited by no selected contract) still requires breaking_changes."""
    _apply_candidate(authority)

    def drop(document: dict[str, Any]) -> None:
        (record,) = [
            p for p in document["projection_profiles"] if p["id"] == CANDIDATE_AUDITOR
        ]
        record["sources"]["invariants"]["selectors"].remove(
            '$.invariants[?(@.id=="L9-SCOPE-001")]'
        )

    authority.edit("projection_profiles.yaml", drop)
    with pending_admission_membership_closure():
        with pytest.raises(InvalidProfile, match="breaking_changes"):
            projection_pass.resolve_projection_profile(
                authority.open(), CANDIDATE_AUDITOR
            )


def test_candidate_successors_are_refused_without_the_pending_admission_switch(
    authority: Authority,
) -> None:
    _apply_candidate(authority)
    for ref in (CANDIDATE_AUDITOR, CANDIDATE_PLANNER_VALUE):
        with pytest.raises(UnknownSemanticOperator):
            projection_pass.resolve_projection_profile(authority.open(), ref)


# -- /v2 payload schemas rendered by the compiler (D7 route; candidate only) ----------------------

RENDERED_DIR = FIXTURE / "rendered"


def _render_helper():
    spec = importlib.util.spec_from_file_location(
        "scu_p2_render_v2", FIXTURE / "render_v2.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_rendered_v2_schemas_are_reproduced_byte_identically(tmp_path: Path) -> None:
    """The committed /v2 files are what the compiler renders: grammars, catalog, synthesis,
    registration, at the pinned engine identity. Nothing in them is hand-written."""
    render = _render_helper()
    root = tmp_path / "authority"
    root.mkdir()
    helper.materialize(FIXTURE / MANIFEST["archive"]["path"], root)
    render.apply_candidate(root, helper.git, _candidate(CANDIDATE_PROFILES))
    rendered = render.render(root, helper.git, tmp_path)
    pinned = MANIFEST["rendered"]["files"]
    assert sorted(rendered) == sorted(pinned)
    for name, data in rendered.items():
        assert data == (RENDERED_DIR / name).read_bytes(), name
        assert hashlib.sha256(data).hexdigest() == pinned[name], name
    assert render.RENDER_ENGINE == MANIFEST["rendered"]["engine"]


def _register_rendered(authority: Authority) -> None:
    for name in MANIFEST["rendered"]["files"]:
        (authority.root / "semantics" / name).write_bytes(
            (RENDERED_DIR / name).read_bytes()
        )
    manifest = authority.root / "semantics/generic_compiler_manifest.yaml"
    anchor = "  - strategic_planner_value_composition.schema.yaml\n"
    text = manifest.read_text("utf-8")
    assert text.count(anchor) == 1
    added = "".join(f"  - {name}\n" for name in MANIFEST["rendered"]["files"])
    manifest.write_text(text.replace(anchor, anchor + added), "utf-8")
    helper.git(authority.root, "add", "--", "semantics")
    helper.git(authority.root, "commit", "-q", "-m", "register rendered /v2 schemas")
    authority.revision = helper.git(authority.root, "rev-parse", "HEAD")


def test_candidate_strategic_planner_value_v2_projects_and_composes(
    authority: Authority, tmp_path: Path
) -> None:
    """End to end: @2 projects through reference_closure, its rendered /v2 schema validates
    the closed payload (L9-DERIVED-001 included), and l9.compose/strategic-planner-value@2
    composes it."""
    _apply_candidate(authority)
    _register_rendered(authority)
    with pending_admission_membership_closure():
        result = authority.project(CANDIDATE_PLANNER_VALUE, tmp_path / "out")
        assert result.result == "pass"
        receipt = _receipt(result, "l9.source/invariants@1")
        criteria = receipt["verification_basis"]["criteria"]
        assert criteria["payload_schema"]["status"] == "pass"
        assert criteria["payload_schema"]["schema"] == (
            "l9.projection.strategic-planner-value/v2"
        )
        invariants = _payloads(result)["l9.source/invariants@1"]["invariants"]
        assert "L9-DERIVED-001" in [i["id"] for i in invariants]
        assert len(invariants) == 13
        opened = authority.open()
        composition = projection_pass.resolve_composition_profile(
            opened, CANDIDATE_PLANNER_VALUE_COMPOSE
        )
        composed = SemanticCompiler().compose(
            CompositionRequest.from_dict(
                {
                    "schema": "l9.semantic-composition-request/v1",
                    "authority": {
                        "repository": REPOSITORY,
                        "root": str(authority.root),
                        "revision": authority.revision,
                    },
                    "composition_profile": {
                        "ref": composition.ref,
                        "digest": composition.digest,
                    },
                    "components": [str(e.path) for e in result.artifacts],
                    "output_root": str(tmp_path / "composed"),
                }
            )
        )
    assert composed.result == "pass"


@pytest.mark.parametrize("kind", ["projection", "composition"])
def test_rendered_v2_carries_v1_normative_consts_at_their_sites(kind: str) -> None:
    """CTO decisions on F117-1/F117-2, location-precise: each v1 NORMATIVE const is on its v1
    field in /v2, the invariant and contract record scope/owner consts included."""
    rendered = yaml.safe_load(
        (RENDERED_DIR / f"strategic_planner_value_{kind}_v2.schema.yaml").read_text(
            "utf-8"
        )
    )
    shapes = {s["source_class"]: s["descriptor"] for s in rendered["source_shapes"]}
    record = shapes["contracts"]["fields"]["contracts"]["items"]["fields"]
    assert record["scope"]["const"] == "global"
    assert record["owner"]["const"] == "Quantum-L9/.github"
    authority = shapes["authority_model"]["fields"]["strategic_cognition_authority"][
        "fields"
    ]
    assert authority["global_semantics_owner"]["const"] == "Quantum-L9/.github"
    assert authority["strategic_plan_owner"]["const"] == "plan_keeper"
    assert (
        authority["strategic_plan_reasoning_analysis_owner"]["const"]
        == "strategic_plan_metacognitive_reasoner"
    )
    invariant = shapes["invariants"]["fields"]["invariants"]["items"]["fields"]
    assert invariant["scope"]["const"] == "global"
    assert invariant["owner"]["const"] == "Quantum-L9/.github"


def test_v2_refuses_a_closure_that_pulls_in_a_non_global_invariant(
    authority: Authority, tmp_path: Path
) -> None:
    """F117-2: the successor keeps refusing what v1 refuses. Fail closed, never weaken.

    INV-VALIDATION-MONOTONICITY (pinned archive: scope semantic_foundation_release, no owner)
    is made a citation of l9.contract/projection@1, a contract strategic-planner-value@2
    selects. reference_closure then pulls it into the selection, and the rendered /v2
    schema's invariant-record constraints (required owner, scope/owner consts) refuse the
    payload: nothing is emitted.
    """
    monotonicity = "INV-VALIDATION-MONOTONICITY"
    (record,) = [
        i for i in _ledger("invariants.yaml")["invariants"] if i["id"] == monotonicity
    ]
    assert record["scope"] != "global" and "owner" not in record
    _apply_candidate(authority)
    _register_rendered(authority)

    def cite(document: dict[str, Any]) -> None:
        (contract,) = [
            c for c in document["contracts"] if c["id"] == "l9.contract/projection@1"
        ]
        contract["source_invariants"] = [*contract["source_invariants"], monotonicity]

    authority.edit("contracts.yaml", cite)
    with pending_admission_membership_closure():
        opened = authority.open()
        members = projection_pass.membership_closure(
            opened,
            projection_pass.resolve_projection_profile(opened, CANDIDATE_PLANNER_VALUE),
        )["members"]
        assert {
            "id": monotonicity,
            "provenance": "required_by:l9.contract/projection@1",
        } in (members)
        with pytest.raises(SemanticCompilerError) as raised:
            authority.project(CANDIDATE_PLANNER_VALUE, tmp_path / "out")
    # The record has no owner: /v2 now carries v1's record `required` (F117-3), which v1, too,
    # checks before any field const, so the refusal names the missing owner of that record.
    diagnostics = raised.value.diagnostics
    assert diagnostics["reason"] == "required_field_missing"
    index = [m["id"] for m in members].index(monotonicity)
    assert diagnostics["path"] == f"payload/invariants/{index}/owner"
    assert not (tmp_path / "out").exists()


# F117-3: the only v1 constraints /v2 may drop. Each is a P1 census §6 SELECTION-MEMBERSHIP row
# (ids or counts that reference_closure now computes), the v1 payload-identity marker, or the
# composition namespace coverage the dispatch protocol enforces itself. Paths are payload paths
# from a source class's root; "*" matches one key; () is a payload root. Kept independent of
# tools/build_schema_grammar_candidate.py on purpose: this list is the test's, not the tool's.
V2_DROPPED_V1_CONSTRAINTS = {
    (("invariants", "[*]", "id"), "enum"): "P1 §6 invariants[].id enum (membership)",
    (("invariants",), "min_items"): "P1 §6 invariants min_items (membership count)",
    (("governed_by", "invariants", "[*]"), "enum"): "P1 §6 governed_by.invariants enum",
    (
        (
            "relocated_additional_candidate_semantics",
            "*",
            "governing_invariants",
            "[*]",
        ),
        "enum",
    ): "P1 §6 nested governing_invariants enum (referential membership)",
}
_V2_PRESERVED_KEYWORDS = (
    "required",
    "const",
    "additional_properties",
    "type",
    "pattern",
    "enum",
    "min_items",
)


def _dropped(path: tuple, keyword: str) -> bool:
    return any(
        kw == keyword
        and len(pattern) == len(path)
        and all(p in ("*", k) for p, k in zip(pattern, path, strict=True))
        for pattern, kw in V2_DROPPED_V1_CONSTRAINTS
    )


def _v1_sites(node: Any, path: tuple = ()):
    """Yield (path, v1 node) for every descriptor node under a v1 schema-definition node."""
    if not isinstance(node, dict):
        return
    yield path, node
    for key, child in (node.get("properties") or node.get("fields") or {}).items():
        yield from _v1_sites(child, (*path, key))
    if isinstance(node.get("items"), dict):
        yield from _v1_sites(node["items"], (*path, "[*]"))


def _v2_site(descriptor: dict[str, Any], path: tuple) -> dict[str, Any] | None:
    node: Any = descriptor
    for key in path:
        if not isinstance(node, dict):
            return None
        if key == "[*]":
            if node.get("type") == "string_list":
                # A v1 string-item array is a v2 string_list: its item is a non-empty string.
                node = {"type": "string"}
            else:
                node = node.get("items")
        else:
            node = (node.get("fields") or {}).get(key)
    return node if isinstance(node, dict) else None


def _v1_type(node: dict[str, Any]) -> str | None:
    declared = node.get("type")
    if declared == "array" and (node.get("items") or {}).get("type") == "string":
        return "string_list"
    if declared is None and ("properties" in node or "fields" in node):
        return "object"
    return declared


def _v1_effective(node: dict[str, Any], keyword: str) -> Any:
    if keyword == "type":
        return _v1_type(node)
    if keyword == "additional_properties" and _v1_type(node) == "object":
        # v1 schema_violations ignores keys it does not declare: every v1 object is open.
        return node.get("additional_properties", True)
    return node.get(keyword)


def _v2_effective(node: dict[str, Any], keyword: str) -> Any:
    if keyword == "additional_properties" and node.get("type") == "object":
        return node.get("additional_properties", True)
    return node.get(keyword)


@pytest.mark.parametrize("kind", ["projection", "composition"])
def test_v2_preserves_every_non_membership_v1_constraint_at_its_site(kind: str) -> None:
    """F117-3, generic: walk the whole v1 schema and require /v2 to keep, at the same record and
    site, every required, const, additional_properties, type, pattern, enum and min_items it
    states, except the listed SELECTION-MEMBERSHIP drops. v1 required may only grow in /v2."""
    v1 = yaml.safe_load(
        _members()[f"semantics/strategic_planner_value_{kind}.schema.yaml"].decode(
            "utf-8"
        )
    )
    rendered = yaml.safe_load(
        (RENDERED_DIR / f"strategic_planner_value_{kind}_v2.schema.yaml").read_text(
            "utf-8"
        )
    )
    shapes = {s["source_class"]: s["descriptor"] for s in rendered["source_shapes"]}
    roots: list[tuple[str, tuple, dict[str, Any]]] = []
    for field, node in v1["properties"].items():
        if field == "schema":
            continue  # v1 payload identity marker; dispatch binds the schema from the profile
        if kind == "composition":
            roots.append((field, (), node))
        else:
            (owner,) = [
                c for c, d in shapes.items() if field in (d.get("fields") or {})
            ]
            roots.append((owner, (field,), node))
    checked = 0
    failures: list[str] = []
    for source_class, prefix, root in roots:
        for sub, node in _v1_sites(root):
            path = (*prefix, *sub)
            for keyword in _V2_PRESERVED_KEYWORDS:
                expected = _v1_effective(node, keyword)
                if expected is None or _dropped(path, keyword):
                    continue
                checked += 1
                site = _v2_site(shapes[source_class], path)
                actual = None if site is None else _v2_effective(site, keyword)
                ok = (
                    actual is not None and set(expected) <= set(actual)
                    if keyword == "required"
                    else actual == expected
                )
                if not ok:
                    failures.append(
                        f"{source_class}:{'.'.join(path) or '<root>'} {keyword}: "
                        f"v1 {expected!r} /v2 {actual!r}"
                    )
    assert checked > 300
    assert not failures, "\n".join(failures)


def test_every_dropped_v1_constraint_exists_in_v1() -> None:
    """Every listed drop names a constraint v1 really states, so the list cannot hide a typo."""
    v1 = yaml.safe_load(
        _members()["semantics/strategic_planner_value_projection.schema.yaml"].decode(
            "utf-8"
        )
    )
    stated = {
        (path, keyword)
        for path, node in _v1_sites(v1)
        for keyword in _V2_PRESERVED_KEYWORDS
        if keyword in node
    }
    for pattern, keyword in V2_DROPPED_V1_CONSTRAINTS:
        assert any(
            kw == keyword
            and len(path) == len(pattern)
            and all(p in ("*", k) for p, k in zip(pattern, path, strict=True))
            for path, kw in stated
        ), (pattern, keyword)


# -- PHASE-AUDIT F1-2: the named opt-in outside tests ---------------------------------------------
# A caller outside tests reaches the operation through the CLI's --pending-admission-gate on the
# projection commands, never through pending_admission_membership_closure(). These tests use
# only the CLI. Spec: docs/campaigns/scu-2026-12/PHASE-F1-2.spec.md.


def _cli(argv: list[str], capsys: pytest.CaptureFixture[str]) -> tuple[int, Any]:
    from l9_semantic_compiler.cli import main

    capsys.readouterr()
    code = main(argv)
    return code, yaml.safe_load(capsys.readouterr().out)


def _gate_args(gate: str | None) -> list[str]:
    return [] if gate is None else ["--pending-admission-gate", gate]


def _cli_request(
    authority: Authority,
    profile_ref: str,
    out: Path,
    capsys: pytest.CaptureFixture[str],
    gate: str | None,
) -> Path:
    """A projection request built only from the CLI's own projection-coordinates output."""
    code, pins = _cli(
        [
            "projection-coordinates",
            "--authority-root",
            str(authority.root),
            "--revision",
            authority.revision,
            "--repository",
            REPOSITORY,
            "--profile",
            profile_ref,
            *_gate_args(gate),
        ],
        capsys,
    )
    assert code == 0, pins
    request = {
        "schema": "l9.semantic-projection-request/v1",
        "authority": {
            "repository": REPOSITORY,
            "root": str(authority.root),
            "revision": authority.revision,
        },
        "projection_profile": pins["projection_profile"],
        "sources": pins["sources"],
        "output_root": str(out),
    }
    path = out.parent / f"{out.name}.request.yaml"
    path.write_text(yaml.safe_dump(request, sort_keys=True), "utf-8")
    return path


def test_cli_gate_names_the_pending_admission_state() -> None:
    assert projection_pass.MEMBERSHIP_CLOSURE_PENDING_ADMISSION_GATE == (
        "l9.semantic-compiler.gate/membership-closure-pending-foundation-admission@1"
    )


def test_cli_projects_a_candidate_profile_through_the_named_gate(
    authority: Authority, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """No test-only hook: the CLI flag alone compiles the candidate, labelled pending admission."""
    gate = projection_pass.MEMBERSHIP_CLOSURE_PENDING_ADMISSION_GATE
    label = projection_pass.MEMBERSHIP_CLOSURE_PENDING_ADMISSION
    authority.add_closure_successor(AUDITOR_V1, AUDITOR_PROBE)
    out = tmp_path / "out"
    request = _cli_request(authority, AUDITOR_PROBE, out, capsys, gate)
    code, report = _cli(["project", str(request), *_gate_args(gate)], capsys)
    assert code == 0, report
    assert report["result"] == "pass"
    assert report["pending_admission"] == {
        "gate": gate,
        "operation": MEMBERSHIP_CLOSURE_OPERATION,
        "status": label,
    }
    (invariants,) = [
        a for a in report["artifacts"] if a["ref"].endswith("#l9.source/invariants@1")
    ]
    receipt = json.loads(Path(invariants["receipt_path"]).read_text("utf-8"))
    closure = receipt["verification_basis"]["criteria"]["membership_closure"]
    assert closure["pending_admission"] == label
    assert closure["candidate"]["status"] == "candidate_pending_admission"
    assert {m["provenance"] for m in closure["members"]} == {"explicit"}
    # The receipt keeps the admitted selector model as its governing coordinate; nothing in
    # the output claims the candidate operation is admitted.
    assert receipt["governing_coordinates"]["selector_model"]["ref"] == (
        "l9.selector-model/global@1"
    )
    # The candidate selector model is named only inside the labelled closure criterion.
    assert closure["candidate"]["selector_model"] == "l9.selector-model/global@2"
    rest = copy.deepcopy(receipt)
    del rest["verification_basis"]["criteria"]["membership_closure"]
    emitted = json.dumps(rest) + "".join(
        Path(a[key]).read_text("utf-8")
        for a in report["artifacts"]
        for key in ("path", "receipt_path")
        if a is not invariants or key == "path"
    )
    assert "global@2" not in emitted
    # The opt-in is scoped to the call: the switch is off again afterwards.
    with pytest.raises(UnknownSemanticOperator):
        projection_pass.resolve_projection_profile(authority.open(), AUDITOR_PROBE)
    # verify-projection re-derives the closure only under the same gate.
    verify = [
        "verify-projection",
        "--authority-root",
        str(authority.root),
        "--revision",
        authority.revision,
        "--repository",
        REPOSITORY,
        "--artifact",
        invariants["path"],
    ]
    code, verified = _cli([*verify, *_gate_args(gate)], capsys)
    assert code == 0, verified
    assert verified["criteria"]["membership_closure"]["pending_admission"] == label
    code, refused = _cli(verify, capsys)
    assert code == 2
    assert refused["typed_failure"].endswith("/UNKNOWN_SEMANTIC_OPERATOR")


def test_cli_refuses_the_candidate_profile_without_the_gate(
    authority: Authority, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The default is today's refusal, at every projection command."""
    gate = projection_pass.MEMBERSHIP_CLOSURE_PENDING_ADMISSION_GATE
    authority.add_closure_successor(AUDITOR_V1, AUDITOR_PROBE)
    out = tmp_path / "out"
    request = _cli_request(authority, AUDITOR_PROBE, out, capsys, gate)
    code, failure = _cli(["project", str(request)], capsys)
    assert code == 2
    assert failure["typed_failure"].endswith("/UNKNOWN_SEMANTIC_OPERATOR")
    assert (
        failure["diagnostic_coordinates"]["operation"] == MEMBERSHIP_CLOSURE_OPERATION
    )
    assert not out.exists()
    code, failure = _cli(
        [
            "projection-coordinates",
            "--authority-root",
            str(authority.root),
            "--revision",
            authority.revision,
            "--repository",
            REPOSITORY,
            "--profile",
            AUDITOR_PROBE,
        ],
        capsys,
    )
    assert code == 2
    assert failure["typed_failure"].endswith("/UNKNOWN_SEMANTIC_OPERATOR")


def test_cli_refuses_an_unknown_gate_value(
    authority: Authority, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    gate = projection_pass.MEMBERSHIP_CLOSURE_PENDING_ADMISSION_GATE
    authority.add_closure_successor(AUDITOR_V1, AUDITOR_PROBE)
    out = tmp_path / "out"
    request = _cli_request(authority, AUDITOR_PROBE, out, capsys, gate)
    for wrong in ("", "admitted", gate + " "):
        code, failure = _cli(["project", str(request), *_gate_args(wrong)], capsys)
        assert code == 2, wrong
        assert failure["typed_failure"].endswith("/INVALID_REQUEST"), wrong
        assert not out.exists()


def test_cli_admitted_output_is_unchanged_by_the_gate(
    authority: Authority, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """An admitted profile compiles to the same bytes with or without the gate, and the default
    report carries no pending-admission key."""
    gate = projection_pass.MEMBERSHIP_CLOSURE_PENDING_ADMISSION_GATE
    emitted: dict[str | None, list[tuple[str, bytes, bytes]]] = {}
    for run, flag in (("plain", None), ("gated", gate)):
        out = tmp_path / run
        request = _cli_request(authority, AUDITOR_V1, out, capsys, None)
        code, report = _cli(["project", str(request), *_gate_args(flag)], capsys)
        assert code == 0, report
        assert ("pending_admission" in report) is (flag is not None)
        emitted[flag] = [
            (
                a["digest"],
                Path(a["path"]).read_bytes(),
                Path(a["receipt_path"]).read_bytes(),
            )
            for a in report["artifacts"]
        ]
    assert emitted[None] == emitted[gate]

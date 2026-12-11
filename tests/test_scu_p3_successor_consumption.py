"""SCU P3: the F1 successors consume reference_closure, proven by an independent check.

The successor profiles ``auditor-execution@2`` and ``strategic-planner-value@2`` keep only the
explicit invariant roots the closure does not derive (F1-D2), and take every other member
from ``reference_closure``. This module proves three things.

* **Independent equivalence.** ``_independent_membership`` evaluates each successor from the
  raw ledger bytes with its own ten-line evaluator. It imports nothing from the compiler and
  shares no code with ``close_membership``. Its result, the compiler's computed membership, and
  the literal intended membership (``fixtures/scu_2026_12/p3/FIXTURE.yaml``) must all be equal.
* **Admission is data.** With ``MEMBERSHIP_CLOSURE_ADMISSION`` set, the successors compile
  without the pending-admission switch, but only for the exact admitted successors, and only
  against an authority that declares the admitted selector model at its pinned digest.
* **Nothing else moves.** The predecessors and the six contract-only stage profiles compile
  byte-identically to the P2 baseline in admitted mode too, and the successor ``/v2`` schemas
  restate no closure-derived membership as an enum.

Until the operator's F-ADMIT PR merges, admitted mode is exercised against the F1 candidate
bytes; after admission the pin names the admitted revision and digests.
"""

from __future__ import annotations

import copy
import importlib.util
import inspect
import re
import tarfile
from pathlib import Path
from typing import Any

import pytest
import yaml

from l9_semantic_compiler.engine.errors import UnknownSemanticOperator
from l9_semantic_compiler.engine.selectors import select_records
from l9_semantic_compiler.passes import projection as projection_pass
from l9_semantic_compiler.passes.projection import (
    MEMBERSHIP_CLOSURE_SELECTOR,
    pending_admission_membership_closure,
)

HERE = Path(__file__).resolve().parent
P3 = HERE / "fixtures/scu_2026_12/p3"
FIXTURE = yaml.safe_load((P3 / "FIXTURE.yaml").read_text("utf-8"))
ARCHIVE = (P3 / FIXTURE["authority"]["archive"]).resolve()
CANDIDATE_DIR = (P3 / FIXTURE["candidate"]["files"]).resolve()
INTENDED = FIXTURE["intended_membership"]
AUDITOR = "l9.projection/auditor-execution@2"
PLANNER_VALUE = "l9.projection/strategic-planner-value@2"
SUCCESSORS = (AUDITOR, PLANNER_VALUE)


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# The P2 fixture machinery (temporary authority repository, candidate application, /v2
# registration, payload access). Loaded under a private name so pytest does not re-collect it.
p2 = _load("_scu_p3_uses_p2_fixture", HERE / "test_scu_p2_computed_closure.py")


# -- the independent evaluator -------------------------------------------------------------
# Raw ledger bytes in, ids out. Deliberately minimal: it understands only the selector forms
# the two successors use (exact id, and the closure token) and refuses anything else, so it
# can never silently agree with the compiler on a form it does not evaluate.
_EXACT_ID = re.compile(r'^\$\.(contracts|invariants)\[\?\(@\.id=="([^"\\]+)"\)\]$')


def _independent_membership(
    ledgers: dict[str, Any], profile: dict[str, Any]
) -> list[str]:
    roots: set[str] = set()
    for selector in profile["sources"]["contracts"]["selectors"]:
        match = _EXACT_ID.match(selector)
        assert match, selector
        assert match.group(1) == "contracts", selector
        roots.add(match.group(2))
    wanted: set[str] = set()
    for selector in profile["sources"]["invariants"]["selectors"]:
        if (
            selector
            == "$.invariants[?(@.id in $sources.contracts[*].source_invariants)]"
        ):
            for contract in ledgers["contracts"]:
                if contract["id"] in roots:
                    wanted.update(contract["source_invariants"])
            continue
        match = _EXACT_ID.match(selector)
        assert match, selector
        assert match.group(1) == "invariants", selector
        wanted.add(match.group(2))
    ledger_ids = [record["id"] for record in ledgers["invariants"]]
    assert wanted <= set(ledger_ids), sorted(wanted - set(ledger_ids))
    return [i for i in ledger_ids if i in wanted]


def _archive_ledgers(archive: Path = ARCHIVE) -> dict[str, Any]:
    with tarfile.open(archive) as tar:

        def read(name: str) -> Any:
            member = tar.extractfile(f"semantics/{name}")
            assert member is not None
            return yaml.safe_load(member.read())

        return {
            "contracts": read("contracts.yaml")["contracts"],
            "invariants": read("invariants.yaml")["invariants"],
            "profiles": {
                p["id"]: p
                for p in read("projection_profiles.yaml")["projection_profiles"]
            },
        }


def _candidate_profiles() -> dict[str, dict[str, Any]]:
    document = yaml.safe_load(
        (CANDIDATE_DIR / "F1-successor-profiles.candidate.yaml").read_text("utf-8")
    )
    return {p["id"]: p for p in document["append"]["projection_profiles"]}


def _authority_ledgers(authority) -> dict[str, Any]:
    root = authority.root / "semantics"
    return {
        "contracts": yaml.safe_load((root / "contracts.yaml").read_text("utf-8"))[
            "contracts"
        ],
        "invariants": yaml.safe_load((root / "invariants.yaml").read_text("utf-8"))[
            "invariants"
        ],
    }


def test_the_independent_evaluator_shares_no_code_with_the_closure() -> None:
    """The check is independent: it neither calls nor imports the compiler's closure code."""
    source = inspect.getsource(_independent_membership)
    for name in (
        "close_membership",
        "closure_execution_selectors",
        "membership_closure",
        "select_records",
        "select(",
        "projection_pass",
    ):
        assert name not in source, name
    assert _independent_membership.__module__ == __name__


# -- intended membership --------------------------------------------------------------------


def test_intended_membership_restates_each_predecessor_plus_its_declared_addition() -> (
    None
):
    """The literal intended sets are @1's exact-id selections, plus only the named addition."""
    ledgers = _archive_ledgers()
    for successor, intended in INTENDED.items():
        predecessor = ledgers["profiles"][intended["predecessor"]]
        own = [
            _EXACT_ID.match(s).group(2)  # type: ignore[union-attr]
            for s in predecessor["sources"]["invariants"]["selectors"]
        ]
        assert set(intended["invariants"]) == set(own) | set(
            intended["added_over_predecessor"]
        ), successor
        assert len(intended["invariants"]) == len(set(intended["invariants"]))
    assert len(INTENDED[AUDITOR]["invariants"]) == 23
    assert INTENDED[AUDITOR]["added_over_predecessor"] == []
    assert len(INTENDED[PLANNER_VALUE]["invariants"]) == 13
    assert INTENDED[PLANNER_VALUE]["added_over_predecessor"] == ["L9-DERIVED-001"]


@pytest.mark.parametrize("successor", SUCCESSORS)
def test_independent_evaluation_of_each_successor_equals_its_intended_membership(
    successor: str,
) -> None:
    computed = _independent_membership(
        _archive_ledgers(), _candidate_profiles()[successor]
    )
    assert computed == INTENDED[successor]["invariants"]


@pytest.mark.parametrize("successor", SUCCESSORS)
def test_compiler_membership_equals_the_independent_and_the_intended_membership(
    successor: str, tmp_path: Path
) -> None:
    authority = p2.Authority(tmp_path / "authority")
    p2._apply_candidate(authority)
    opened = authority.open()
    with pending_admission_membership_closure():
        profile = projection_pass.resolve_projection_profile(opened, successor)
        closure = projection_pass.membership_closure(opened, profile)
    assert closure is not None
    compiled = [m["id"] for m in closure["members"]]
    independent = _independent_membership(_authority_ledgers(authority), profile.record)
    assert compiled == independent == INTENDED[successor]["invariants"]


def test_the_independent_check_detects_a_membership_divergence(tmp_path: Path) -> None:
    """Discrimination: break the citation that supplies L9-DERIVED-001. Compiler and
    independent evaluator still agree with each other, and both now differ from the intended
    membership, so the equivalence check fails exactly where it should."""
    authority = p2.Authority(tmp_path / "authority")
    p2._apply_candidate(authority)

    def uncite(document: dict[str, Any]) -> None:
        for contract in document["contracts"]:
            if contract["id"] == "l9.contract/projection@1":
                contract["source_invariants"] = [
                    i for i in contract["source_invariants"] if i != "L9-DERIVED-001"
                ]

    authority.edit("contracts.yaml", uncite)
    opened = authority.open()
    with pending_admission_membership_closure():
        profile = projection_pass.resolve_projection_profile(opened, PLANNER_VALUE)
        closure = projection_pass.membership_closure(opened, profile)
    assert closure is not None
    compiled = [m["id"] for m in closure["members"]]
    independent = _independent_membership(_authority_ledgers(authority), profile.record)
    assert compiled == independent
    assert compiled != INTENDED[PLANNER_VALUE]["invariants"]
    assert set(INTENDED[PLANNER_VALUE]["invariants"]) - set(compiled) == {
        "L9-DERIVED-001"
    }


# -- successor schemas ----------------------------------------------------------------------

_DERIVED_MEMBERSHIP_SITES = ("invariants", "governing_invariants")


def _enum_sites(node: Any, path: tuple = ()) -> list[tuple[tuple, list]]:
    found: list[tuple[tuple, list]] = []
    if isinstance(node, dict):
        for key, child in node.items():
            if key == "enum":
                found.append((path, child))
            else:
                found.extend(_enum_sites(child, (*path, str(key))))
    elif isinstance(node, list):
        for index, child in enumerate(node):
            found.extend(_enum_sites(child, (*path, str(index))))
    return found


@pytest.mark.parametrize("kind", ["projection", "composition"])
def test_successor_schema_restates_no_closure_derived_membership_as_an_enum(
    kind: str,
) -> None:
    """No /v2 enum constrains invariant membership, which reference_closure now owns. The one
    remaining membership enum is the explicit contract root set, which the closure does not
    derive (F1-D2) and P2's preservation test keeps."""
    schema = yaml.safe_load(
        (p2.RENDERED_DIR / f"strategic_planner_value_{kind}_v2.schema.yaml").read_text(
            "utf-8"
        )
    )
    sites = _enum_sites(schema)
    derived = [
        path
        for path, _ in sites
        if any(part in _DERIVED_MEMBERSHIP_SITES for part in path)
    ]
    assert derived == []
    contract_roots = [
        values
        for path, values in sites
        if path[-4:] == ("contracts", "items", "fields", "id")
    ]
    assert len(sites) == len(contract_roots) == 1
    candidate = _candidate_profiles()[PLANNER_VALUE]
    assert sorted(contract_roots[0]) == sorted(
        _EXACT_ID.match(s).group(2)  # type: ignore[union-attr]
        for s in candidate["sources"]["contracts"]["selectors"]
    )


# -- admission is data ----------------------------------------------------------------------

SELECTOR_MODEL_V2_PATH = "semantics/selector_model_v2.yaml"


def _admit_selector_model(authority) -> None:
    """Apply F1-D1 to the fixture authority: a new selector_model_v2.yaml, listed after
    selector_model.yaml among the compiler catalogs. Bytes are the candidate's successor
    document; after admission the admitted file replaces them."""
    model = yaml.safe_load(
        (CANDIDATE_DIR / "F1-selector-model-successor.candidate.yaml").read_text(
            "utf-8"
        )
    )["successor_document"]
    (authority.root / SELECTOR_MODEL_V2_PATH).write_text(
        yaml.safe_dump(model, sort_keys=False), "utf-8"
    )
    manifest = authority.root / "semantics/generic_compiler_manifest.yaml"
    anchor = "  - selector_model.yaml\n"
    text = manifest.read_text("utf-8")
    assert text.count(anchor) == 1
    manifest.write_text(
        text.replace(anchor, anchor + "  - selector_model_v2.yaml\n"), "utf-8"
    )
    p2.helper.git(authority.root, "add", "--", "semantics")
    p2.helper.git(authority.root, "commit", "-q", "-m", "admit selector_model_v2")
    authority.revision = p2.helper.git(authority.root, "rev-parse", "HEAD")


def _admission_for(authority) -> dict[str, Any]:
    declared = authority.open().compiler_catalog(projection_pass.SELECTOR_MODEL_V2_REF)
    return {
        "status": "admitted",
        "repository": p2.REPOSITORY,
        "revision": authority.revision,
        "selector_model": declared.coordinate(),
    }


@pytest.fixture
def admitted(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    authority = p2.Authority(tmp_path / "authority")
    p2._apply_candidate(authority)
    p2._register_rendered(authority)
    _admit_selector_model(authority)
    monkeypatch.setattr(
        projection_pass, "MEMBERSHIP_CLOSURE_ADMISSION", _admission_for(authority)
    )
    return authority


def test_the_admitted_selector_model_is_the_shipped_state() -> None:
    """SCE-REPIN: v3.55.0 is admitted at Quantum-L9/.github@88f6f96c (ADR-046:32, 51), and the pin
    names that revision and the selector-model digest it declares there
    (tests/test_sce_repin_reference_closure_admitted.py proves it against those objects)."""
    assert projection_pass.MEMBERSHIP_CLOSURE_ADMISSION == {
        "status": "admitted",
        "repository": "Quantum-L9/.github",
        "revision": "88f6f96c2c1d7b61d7be3ede05df603f2174110b",
        "selector_model": {
            "ref": projection_pass.SELECTOR_MODEL_V2_REF,
            "path": "semantics/selector_model_v2.yaml",
            "digest": "sha256:02df02209b11716bc9f9750fc0233921f107ef88bb51cb50b343c7231419633f",
        },
    }
    assert frozenset(SUCCESSORS) == projection_pass.MEMBERSHIP_CLOSURE_SUCCESSORS


def test_admitted_successors_project_without_the_switch(
    admitted, tmp_path: Path
) -> None:
    result = admitted.project(PLANNER_VALUE, tmp_path / "out")
    assert result.result == "pass"
    payload = p2._payloads(result)["l9.source/invariants@1"]["invariants"]
    assert [i["id"] for i in payload] == INTENDED[PLANNER_VALUE]["invariants"]
    assert [i["id"] for i in payload] == _independent_membership(
        _authority_ledgers(admitted), _candidate_profiles()[PLANNER_VALUE]
    )
    receipt = p2._receipt(result, "l9.source/invariants@1")
    criterion = receipt["verification_basis"]["criteria"]["membership_closure"]
    assert criterion["admission"]["status"] == "admitted"
    assert criterion["admission"]["selector_model"]["path"] == SELECTOR_MODEL_V2_PATH
    assert "pending_admission" not in criterion
    assert "candidate" not in criterion
    assert (
        receipt["verification_basis"]["criteria"]["payload_schema"]["schema"]
        == "l9.projection.strategic-planner-value/v2"
    )
    opened = admitted.open()
    profile = projection_pass.resolve_projection_profile(opened, AUDITOR)
    closure = projection_pass.membership_closure(opened, profile)
    assert closure is not None
    assert [m["id"] for m in closure["members"]] == INTENDED[AUDITOR]["invariants"]


def test_admission_covers_only_the_exact_successors(admitted) -> None:
    """A profile outside the admitted successor set that uses the operation stays refused."""
    admitted.add_closure_successor(p2.AUDITOR_V1, p2.AUDITOR_PROBE)
    opened = admitted.open()
    with pytest.raises(UnknownSemanticOperator) as raised:
        projection_pass.resolve_projection_profile(opened, p2.AUDITOR_PROBE)
    assert raised.value.diagnostics["profile_ref"] == p2.AUDITOR_PROBE
    assert sorted(SUCCESSORS) == raised.value.diagnostics["admitted_successors"]


@pytest.mark.parametrize("defect", ["undeclared", "digest", "syntax"])
def test_admitted_mode_requires_the_authority_to_declare_the_admitted_selector_model(
    defect: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    authority = p2.Authority(tmp_path / "authority")
    p2._apply_candidate(authority)
    _admit_selector_model(authority)
    admission = _admission_for(authority)
    if defect == "undeclared":
        authority = p2.Authority(tmp_path / "plain")
        p2._apply_candidate(authority)
    elif defect == "digest":
        admission = copy.deepcopy(admission)
        admission["selector_model"]["digest"] = "sha256:" + "0" * 64
    else:

        def resyntax(document: dict[str, Any]) -> None:
            document["operations"]["reference_closure"]["syntax"] = "$.items[*]"

        authority.edit("selector_model_v2.yaml", resyntax)
        # Re-pin the new bytes so only the declared syntax is wrong.
        admission = _admission_for(authority)
    monkeypatch.setattr(projection_pass, "MEMBERSHIP_CLOSURE_ADMISSION", admission)
    opened = authority.open()
    with pytest.raises(UnknownSemanticOperator) as raised:
        projection_pass.resolve_projection_profile(opened, AUDITOR)
    assert raised.value.diagnostics["operation"] == "reference_closure"


def test_successors_are_refused_while_pending_and_outside_the_switch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # SCE-REPIN shipped the admission; the pending state is still the behaviour of a None
    # admission, so it is set explicitly here rather than read from the shipped value.
    monkeypatch.setattr(projection_pass, "MEMBERSHIP_CLOSURE_ADMISSION", None)
    authority = p2.Authority(tmp_path / "authority")
    p2._apply_candidate(authority)
    opened = authority.open()
    for successor in SUCCESSORS:
        with pytest.raises(UnknownSemanticOperator) as raised:
            projection_pass.resolve_projection_profile(opened, successor)
        assert "pending admission" in str(raised.value)


def test_the_shipped_admission_refuses_an_authority_not_declaring_the_admitted_model(
    tmp_path: Path,
) -> None:
    # The shipped admission binds the 88f6f96c selector-model digest; the F1 candidate authority
    # does not declare it, so outside the switch the successors are refused, never compiled.
    authority = p2.Authority(tmp_path / "authority")
    p2._apply_candidate(authority)
    opened = authority.open()
    for successor in SUCCESSORS:
        with pytest.raises(UnknownSemanticOperator) as raised:
            projection_pass.resolve_projection_profile(opened, successor)
        assert "does not declare the admitted reference_closure selector model" in str(
            raised.value
        )


def test_the_successor_closure_selector_is_the_bound_name() -> None:
    for successor in SUCCESSORS:
        selectors = _candidate_profiles()[successor]["sources"]["invariants"][
            "selectors"
        ]
        assert selectors.count(MEMBERSHIP_CLOSURE_SELECTOR) == 1


# -- nothing else moves ---------------------------------------------------------------------


def test_unchanged_profiles_compile_byte_identically_in_admitted_mode(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The predecessors and the six contract-only stage profiles, with the operation admitted,
    reproduce the P2 baseline (captured from compiler main before P2) byte for byte."""
    import json

    baseline = json.loads(
        (p2.FIXTURE / p2.MANIFEST["baseline"]["path"]).read_text("utf-8")
    )
    monkeypatch.setattr(
        projection_pass,
        "MEMBERSHIP_CLOSURE_ADMISSION",
        {
            "status": "admitted",
            "repository": p2.REPOSITORY,
            "revision": "0" * 40,
            "selector_model": {
                "ref": projection_pass.SELECTOR_MODEL_V2_REF,
                "path": SELECTOR_MODEL_V2_PATH,
                "digest": "sha256:" + "0" * 64,
            },
        },
    )
    root = tmp_path / "authority"
    root.mkdir()
    revision = p2.helper.materialize(ARCHIVE, root)
    assert revision == baseline["revision"]
    observed = _compile_subset(root, revision, tmp_path / "out")
    for kind in ("projection", "composition"):
        for ref in FIXTURE["unchanged_profiles"][kind]:
            assert "artifacts" in baseline[kind][ref], ref
            assert observed[kind][ref] == baseline[kind][ref], ref


def _compile_subset(root: Path, revision: str, out: Path) -> dict[str, Any]:
    """P2's compile_all report shape, for the unchanged profiles only (same request form)."""
    import hashlib

    from l9_semantic_compiler.engine.compiler import (
        CompositionRequest,
        ProjectionRequest,
        SemanticCompiler,
    )
    from l9_semantic_compiler.engine.registry import CanonicalAuthority

    def sha(path: Path) -> str:
        return hashlib.sha256(path.read_bytes()).hexdigest()

    def entry(result) -> dict[str, Any]:
        return {
            "result": result.result,
            "artifacts": {
                e.ref: {
                    "artifact_sha256": sha(e.path),
                    "digest": e.digest,
                    "receipt_sha256": sha(e.receipt_path),
                }
                for e in result.artifacts
            },
        }

    spec = {"repository": p2.REPOSITORY, "root": str(root), "revision": revision}
    report: dict[str, Any] = {"projection": {}, "composition": {}}
    projected: dict[str, list[Path]] = {}
    for ref in FIXTURE["unchanged_profiles"]["projection"]:
        pins = projection_pass.projection_coordinates(
            CanonicalAuthority(root, revision, repository=p2.REPOSITORY), ref
        )
        result = SemanticCompiler().project(
            ProjectionRequest.from_dict(
                {
                    "schema": "l9.semantic-projection-request/v1",
                    "authority": spec,
                    "projection_profile": pins["projection_profile"],
                    "sources": pins["sources"],
                    "output_root": str(out / "projection" / ref.replace("/", "_")),
                }
            )
        )
        report["projection"][ref] = entry(result)
        projected[ref] = [e.path for e in result.artifacts]
    for ref in FIXTURE["unchanged_profiles"]["composition"]:
        resolved = CanonicalAuthority(
            root, revision, repository=p2.REPOSITORY
        ).resolve_profile(ref)
        component = resolved.record["composes"]["projection_profile"]
        result = SemanticCompiler().compose(
            CompositionRequest.from_dict(
                {
                    "schema": "l9.semantic-composition-request/v1",
                    "authority": spec,
                    "composition_profile": {
                        "ref": resolved.ref,
                        "digest": resolved.digest,
                    },
                    "components": [str(c) for c in projected[component]],
                    "output_root": str(out / "composition" / ref.replace("/", "_")),
                }
            )
        )
        report["composition"][ref] = entry(result)
    return report


def test_strategic_planner_value_v2_membership_delta_is_exactly_l9_derived_001(
    tmp_path: Path,
) -> None:
    """strategic-planner-value@2's membership is NOT unchanged: compiled @2 minus compiled @1
    is exactly {L9-DERIVED-001}, added by its selected contract l9.contract/projection@1, and
    nothing is removed. auditor-execution@2's membership equals @1's exactly."""
    authority = p2.Authority(tmp_path / "authority")
    p2._apply_candidate(authority)
    opened = authority.open()
    with pending_admission_membership_closure():
        deltas = {}
        for successor in SUCCESSORS:
            profile = projection_pass.resolve_projection_profile(opened, successor)
            closure = projection_pass.membership_closure(opened, profile)
            assert closure is not None
            successor_ids = {m["id"]: m["provenance"] for m in closure["members"]}
            predecessor = projection_pass.resolve_projection_profile(
                opened, INTENDED[successor]["predecessor"]
            )
            selected, _ = select_records(
                yaml.safe_load(
                    (authority.root / "semantics/invariants.yaml").read_text("utf-8")
                ),
                predecessor.record["sources"]["invariants"]["selectors"],
            )
            predecessor_ids = {i["id"] for i in selected["invariants"]}
            deltas[successor] = (
                sorted(set(successor_ids) - predecessor_ids),
                sorted(predecessor_ids - set(successor_ids)),
                successor_ids,
            )
    added, removed, members = deltas[PLANNER_VALUE]
    assert added == ["L9-DERIVED-001"]
    assert removed == []
    assert members["L9-DERIVED-001"] == "required_by:l9.contract/projection@1"
    assert added == INTENDED[PLANNER_VALUE]["added_over_predecessor"]
    assert deltas[AUDITOR][:2] == ([], [])


# -- provisional F1 relay (preparation only) --------------------------------------------------

PROVISIONAL = yaml.safe_load((P3 / "F1-provisional.yaml").read_text("utf-8"))


def _canonical_sha256(value: Any) -> str:
    import hashlib
    import json

    return hashlib.sha256(
        json.dumps(
            value, sort_keys=True, separators=(",", ":"), ensure_ascii=False
        ).encode("utf-8")
    ).hexdigest()


def test_provisional_f1_names_are_the_names_the_compiler_binds() -> None:
    assert PROVISIONAL["status"] == "provisional_not_admitted"
    assert PROVISIONAL["selector_model"]["id"] == projection_pass.SELECTOR_MODEL_V2_REF
    assert PROVISIONAL["selector_model"]["path"] == SELECTOR_MODEL_V2_PATH
    assert (
        PROVISIONAL["operation"]["id"] == projection_pass.MEMBERSHIP_CLOSURE_OPERATION
    )
    assert (
        PROVISIONAL["operation"]["syntax"]
        == projection_pass.MEMBERSHIP_CLOSURE_OPERATION_SYNTAX
    )
    assert PROVISIONAL["opt_in_selector"] == MEMBERSHIP_CLOSURE_SELECTOR
    projections = {
        ref for ref in PROVISIONAL["profiles"] if ref.startswith("l9.projection/")
    }
    assert projections == projection_pass.MEMBERSHIP_CLOSURE_SUCCESSORS


def test_provisional_profile_digests_equal_the_candidate_records_p3_consumes() -> None:
    """The three successor records P3 is built against are byte-for-byte (canonical JSON) the
    ones relayed provisionally, so no profile content changes between candidate and relay."""
    document = yaml.safe_load(
        (CANDIDATE_DIR / "F1-successor-profiles.candidate.yaml").read_text("utf-8")
    )["append"]
    records = {
        r["id"]: r
        for r in document["projection_profiles"] + document["composition_profiles"]
    }
    for ref, pin in PROVISIONAL["profiles"].items():
        assert _canonical_sha256(records[ref]) == pin["canonical_json_sha256"], ref
        assert records[ref]["output"]["schema"] == pin["output"], ref


def test_a_provisional_admission_pin_refuses_the_candidate_selector_model_bytes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The relayed selector-model file digest differs from the candidate successor_document,
    so a pin built from the relay (file sha256, which is the compiler's document digest) binds
    only the admitted bytes: candidate bytes are refused."""
    authority = p2.Authority(tmp_path / "authority")
    p2._apply_candidate(authority)
    _admit_selector_model(authority)
    pin = PROVISIONAL["selector_model"]
    monkeypatch.setattr(
        projection_pass,
        "MEMBERSHIP_CLOSURE_ADMISSION",
        {
            "status": "admitted",
            "repository": p2.REPOSITORY,
            "revision": authority.revision,
            "selector_model": {
                "ref": pin["id"],
                "path": pin["path"],
                # The compiler's document digest is the sha256 of the file bytes.
                "digest": "sha256:" + pin["file_sha256"],
            },
        },
    )
    declared = authority.open().compiler_catalog(projection_pass.SELECTOR_MODEL_V2_REF)
    assert declared.digest != "sha256:" + pin["file_sha256"]
    opened = authority.open()
    with pytest.raises(UnknownSemanticOperator):
        projection_pass.resolve_projection_profile(opened, AUDITOR)

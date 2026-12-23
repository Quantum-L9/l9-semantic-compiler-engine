"""Reading and judging one ``l9.behavior-contract/v1`` document (docs/adr/0019).

The schema, the binding catalog and the specimens are the exact bytes of the Foundation candidate named
in ``tests/fixtures/synthetic_behavior_node/candidate/PROVENANCE.yaml``; nothing here is admitted.
"""

from __future__ import annotations

import copy
import hashlib
from pathlib import Path

import pytest
import yaml
from synthetic_behavior_node import (
    CANDIDATE,
    FIXTURE,
    PRODUCTS,
    SPECIMENS,
    contract_file,
    document,
    sha256,
    write_product,
)

from l9_semantic_compiler.engine.canonical import digest
from l9_semantic_compiler.engine.errors import InvalidSpec, StructuralValidationFailed
from l9_semantic_compiler.passes import behavior_contract as bc

SCHEMA = yaml.safe_load((CANDIDATE / "behavior_contract.schema.yaml").read_text())
PROVENANCE = yaml.safe_load((FIXTURE / "candidate/PROVENANCE.yaml").read_text())
SPECIMEN_INDEX = yaml.safe_load((SPECIMENS / "index.yaml").read_text())["specimens"]


def _rules(found) -> set[str]:
    return {v.rule for v in bc.behavior_contract_violations(found, SCHEMA)}


# ── the carried candidate ────────────────────────────────────────────────────


def test_every_carried_byte_is_the_recorded_candidate_blob():
    base = FIXTURE / "candidate"
    assert PROVENANCE["source"]["authority_status"] == "candidate_not_admitted"
    for name, record in PROVENANCE["files"].items():
        raw = (base / name).read_bytes()
        blob = hashlib.sha1(b"blob %d\0" % len(raw) + raw).hexdigest()
        assert (blob, sha256(raw)) == (record["git_blob_sha1"], record["sha256"])
    carried = {p.relative_to(base).as_posix() for p in base.rglob("*") if p.is_file()}
    assert carried == {*PROVENANCE["files"], "PROVENANCE.yaml"}


def test_every_rule_of_the_schema_is_implemented_and_no_other():
    assert set(SCHEMA["semantic_rules"]) == bc.IMPLEMENTED_RULES


def test_a_rule_this_compiler_does_not_implement_is_a_violation():
    amended = {**SCHEMA, "semantic_rules": [*SCHEMA["semantic_rules"], "a_new_rule"]}
    (found,) = bc.behavior_contract_violations(document("slot.revise"), amended)
    assert found.rule == "a_new_rule"
    with pytest.raises(InvalidSpec):
        bc.behavior_contract_violations(
            document("slot.revise"), {**SCHEMA, "artifact_id": "l9.schema/other@1"}
        )


@pytest.mark.parametrize("entry", SPECIMEN_INDEX, ids=lambda e: e["document"])
def test_each_specimen_is_accepted_with_the_digests_the_candidate_records(entry):
    raw = (SPECIMENS / entry["document"]).read_bytes()
    found = bc.load_behavior_document(raw, source="s")
    assert _rules(found) == set()
    assert digest(found) == entry["semantic_digest"]
    assert sha256(raw) == entry["file_digest"]


# ── loading ──────────────────────────────────────────────────────────────────


def _nested(levels: int) -> bytes:
    return b"a: " + b"[" * (levels - 1) + b"]" * (levels - 1)


def _doubling(lines: int) -> bytes:
    """2^lines nodes: each alias counts at each use."""
    rows = [b"a0: &a0 [1, 1]\n"]
    rows += [
        b"a%d: &a%d [*a%d, *a%d]\n" % (i, i, i - 1, i - 1) for i in range(1, lines)
    ]
    return b"".join(rows)


@pytest.mark.parametrize(
    ("raw", "rule"),
    [
        pytest.param(b"a: 1\na: 2\n", bc.R_NAMES, id="duplicate-key"),
        pytest.param(_nested(bc.MAX_DEPTH + 1), bc.R_LIMITS, id="too-deep"),
        pytest.param(_nested(5_000), bc.R_LIMITS, id="far-too-deep"),
        pytest.param(_doubling(20), bc.R_LIMITS, id="alias-expansion"),
        pytest.param(b"a: &x [*x]\n", bc.SHAPE, id="recursive-alias"),
        pytest.param(b"a: 2026-01-01\n", bc.SHAPE, id="timestamp"),
        pytest.param(b"a: .nan\n", bc.SHAPE, id="not-finite"),
        pytest.param(b"a: !!python/name:os.system x\n", bc.SHAPE, id="python-tag"),
        pytest.param(b"a: !!binary aGk=\n", bc.SHAPE, id="binary"),
        pytest.param(b"<<: {a: 1}\n", bc.SHAPE, id="merge-key"),
        pytest.param(b"? [a]\n: 1\n", bc.SHAPE, id="key-not-scalar"),
        pytest.param(b'a: "\\ud800"\n', bc.SHAPE, id="lone-surrogate"),
        pytest.param(b"a: 1\n---\nb: 1\n", bc.SHAPE, id="two-documents"),
        pytest.param(b"- 1\n", bc.SHAPE, id="not-a-mapping"),
        pytest.param(b"", bc.SHAPE, id="empty"),
        pytest.param(b"a: [1\n", bc.SHAPE, id="not-yaml"),
        pytest.param(b"\xff\xfe", bc.SHAPE, id="not-utf-8"),
    ],
)
def test_ambiguous_oversized_and_non_json_documents_are_refused(raw, rule):
    with pytest.raises(InvalidSpec) as refused:
        bc.load_behavior_document(raw, source="doc.yaml")
    assert refused.value.diagnostics["rule"] == rule
    assert refused.value.diagnostics["source"] == "doc.yaml"


def test_nodes_are_counted_once_each(monkeypatch):
    # One mapping, one list and three scalars. A key is not a node of its own.
    monkeypatch.setattr(bc, "MAX_NODES", 5)
    assert bc.load_behavior_document(b"a: [1, 2, 3]", source="d") == {"a": [1, 2, 3]}
    with pytest.raises(InvalidSpec):
        bc.load_behavior_document(b"a: [1, 2, 3, 4]", source="d")


def test_a_document_at_the_depth_limit_is_read():
    assert bc.load_behavior_document(_nested(bc.MAX_DEPTH), source="d")["a"]


def test_a_refusal_names_every_broken_rule():
    found = document("order.perform")
    found["outcomes"][0]["reason_code"] = "X"
    found["idempotency"]["mode"] = "none"
    with pytest.raises(StructuralValidationFailed) as refused:
        bc.require_behavior_contract(found, SCHEMA, source="order.perform.yaml")
    rules = {v["rule"] for v in refused.value.diagnostics["violations"]}
    assert rules == {bc.R_REASON, bc.R_IDEMPOTENCY}


def test_a_grant_field_is_named_by_its_own_rule():
    found = document("slot.revise")
    found["contract"]["admission"] = "granted"
    assert _rules(found) == {bc.R_AUTHORITY}


def test_an_optional_field_stated_as_null_breaks_the_shape():
    found = document("slot.revise")
    found["outcomes"][0]["reason_code"] = None
    assert _rules(found) == {bc.SHAPE}


def test_the_guard_that_selects_an_external_effect_is_not_the_guard_before_it():
    """The proof of a durable intent stands between the read and the call, not at the call."""
    found = document("order.perform")
    found["steps"] = [found["steps"][0], copy.deepcopy(found["steps"][2])]
    found["steps"][1]["guard"]["otherwise"] = {"effect": "perform"}
    found["finish"] = {"outcome": "not_prepared"}
    assert bc.R_PREPARED in _rules(found)


# ── content_admission ────────────────────────────────────────────────────────

_REVISE = "example.behavior/slot-revise@1"
_RECONCILE = "example.behavior/slot-reconcile@1"


def _resolve(root: Path) -> bc.BehaviorResolution:
    return bc.resolve_behavior_contracts(
        topology=yaml.safe_load((root / "product-topology.yaml").read_text()),
        repository=yaml.safe_load((root / "repository-spec.yaml").read_text()),
        repo_root=root,
        schema=SCHEMA,
    )


def test_the_documents_a_topology_names_support_generable(tmp_path):
    for name in PRODUCTS:
        write_product(tmp_path / name, name, authority=False)
        found = _resolve(tmp_path / name)
        assert found.refused == {}
        actions = {d["operation"]["ref"] for d in found.contracts.values()}
        assert actions == set(PRODUCTS[name]["actions"])


def _refusal(root, **edits) -> bc.BehaviorRefusal:
    write_product(root / "p", "slots", authority=False, **edits)
    found = _resolve(root / "p")
    assert _REVISE not in found.contracts
    # The other document is judged on its own.
    assert _RECONCILE in found.contracts
    return found.refused[_REVISE]


def _action(topology):
    return topology["interfaces"]["actions"][0]


def _incomplete(found):
    entry = {"obligation": "o", "reason": "r", "owner": "example/slot-owner"}
    found["unresolved"].append(entry)


def _reconciled_elsewhere(found):
    for effect in found["effects"]:
        effect["reconciled_by"] = "slot.unknown"


def _as_public_surface(found):
    found["operation"]["kind"] = "public_programmatic_surface"
    for entry in found["inputs"]:
        if entry["from"] == "context":
            entry.update({"from": "request", "path": ["context", *entry["path"]]})


@pytest.mark.parametrize(
    ("edit", "result", "reason"),
    [
        pytest.param(
            lambda d: d["contract"].update(status="candidate"),
            "unresolved",
            "status is candidate",
            id="candidate",
        ),
        pytest.param(
            _incomplete,
            "unresolved",
            "leaves 1 obligations unresolved",
            id="incomplete",
        ),
        pytest.param(
            lambda d: d["contract"].update(owner="example/other"),
            "incompatible",
            "identity.semantic_owner",
            id="owner",
        ),
        pytest.param(
            lambda d: d["operation"].update(ref="slot.other"),
            "incompatible",
            "the entry's id",
            id="operation",
        ),
        pytest.param(
            _as_public_surface, "incompatible", "operation.kind", id="operation-kind"
        ),
        pytest.param(
            _reconciled_elsewhere,
            "incompatible",
            "is no operation of the product",
            id="reconciled-by",
        ),
        pytest.param(
            lambda d: d["idempotency"].update(mode="none"),
            "unresolved",
            bc.R_IDEMPOTENCY,
            id="invalid-document",
        ),
    ],
)
def test_a_document_that_fails_one_condition_supports_nothing(
    tmp_path, edit, result, reason
):
    refused = _refusal(tmp_path, contracts={"slot.revise": edit})
    assert refused.result == result
    assert reason in refused.reason


@pytest.mark.parametrize(
    ("edit", "reason"),
    [
        pytest.param(
            lambda t: _action(t).update(contract_ref="example.contract/other@1"),
            "operation.request_contract_ref",
            id="request-contract",
        ),
        pytest.param(
            lambda t: _action(t).pop("result_contract_ref"),
            "operation.result_contract_ref",
            id="result-contract",
        ),
        pytest.param(
            lambda t: t["ports"]["outbound"].pop(1),
            "'example.port/clock' is no outbound port",
            id="outbound-port",
        ),
        pytest.param(
            lambda t: t["effects"].update(consequential_operations=[]),
            "is no consequential operation",
            id="consequential",
        ),
        pytest.param(
            lambda t: t["contracts"]["behavior"].pop(0),
            "contracts.behavior does not name the behavior contract",
            id="not-named",
        ),
    ],
)
def test_a_topology_entry_that_disagrees_supports_nothing(tmp_path, edit, reason):
    assert reason in _refusal(tmp_path, topology=edit).reason


def test_file_resolution_failures_are_typed_and_named(tmp_path):
    root = tmp_path / "p"
    write_product(root, "slots", authority=False)
    path = root / contract_file("slot.revise")
    path.write_bytes(path.read_bytes() + b"# one more byte\n")
    assert "product_file_digest_mismatch" in _resolve(root).refused[_REVISE].reason
    path.unlink()
    assert "product_file_ref_unresolved" in _resolve(root).refused[_REVISE].reason

    def entries(repository):
        return repository["source_surfaces"]["authoritative"]["domain"]

    def twice(repository):
        entries(repository).append(
            next(dict(e) for e in entries(repository) if e.get("coordinate") == _REVISE)
        )

    def undeclared(repository):
        for entry in entries(repository):
            if entry.get("coordinate") == _REVISE:
                del entry["coordinate"]

    refused = _refusal(tmp_path / "twice", repository=twice)
    assert "product_file_ref_ambiguous" in refused.reason
    refused = _refusal(tmp_path / "undeclared", repository=undeclared)
    assert "product_file_ref_unresolved" in refused.reason


@pytest.mark.parametrize(
    "edit",
    [
        pytest.param(lambda b: b.append(dict(b[0])), id="repeated"),
        pytest.param(
            lambda b: b.append({"ref": "example.behavior/x@1", "digest": "sha256:0"}),
            id="named-by-no-entry",
        ),
        pytest.param(lambda b: b[0].pop("digest"), id="no-digest"),
        pytest.param(lambda b: b[0].update(path="x.yaml"), id="extra-key"),
        pytest.param(lambda b: b.append("example.behavior/x@1"), id="bare-ref"),
    ],
)
def test_a_malformed_contract_list_refuses_the_whole_topology(tmp_path, edit):
    write_product(
        tmp_path / "p",
        "slots",
        authority=False,
        topology=lambda t: edit(t["contracts"]["behavior"]),
    )
    with pytest.raises(InvalidSpec) as refused:
        _resolve(tmp_path / "p")
    assert refused.value.diagnostics["problems"]


def test_one_contract_for_two_entries_is_ambiguous(tmp_path):
    def shared(topology):
        first, second = topology["interfaces"]["actions"]
        second["behavior_contract_ref"] = first["behavior_contract_ref"]
        topology["contracts"]["behavior"].pop(1)

    write_product(tmp_path / "p", "slots", authority=False, topology=shared)
    found = _resolve(tmp_path / "p")
    assert found.contracts == {}
    assert found.refused[_REVISE].result == "ambiguous"


def test_a_topology_without_behavior_resolves_nothing(tmp_path):
    def none(topology):
        del topology["contracts"]["behavior"]
        for action in topology["interfaces"]["actions"]:
            del action["behavior_contract_ref"]

    write_product(tmp_path / "p", "slots", authority=False, topology=none)
    assert _resolve(tmp_path / "p") == bc.BehaviorResolution({}, {})

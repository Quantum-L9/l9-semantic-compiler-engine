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
        # Git's own object name for the bytes, not a signature.
        blob = hashlib.sha1(
            b"blob %d\0" % len(raw) + raw, usedforsecurity=False
        ).hexdigest()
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
        pytest.param(b"a: .nan\n", bc.SHAPE, id="not-finite"),
        pytest.param(b"a: &x 1\nb: &x 2\n", bc.SHAPE, id="repeated-anchor"),
        pytest.param(b"a: &x [1]\nb: &x {}\n", bc.SHAPE, id="repeated-list-anchor"),
        pytest.param(b"a: \x07\n", bc.SHAPE, id="control-character"),
        pytest.param(b"? [a]\n: 1\n", bc.SHAPE, id="key-not-scalar"),
        pytest.param(b'a: "\\ud800"\n', bc.SHAPE, id="lone-surrogate"),
        pytest.param(b"a: 1\n---\nb: 1\n", bc.SHAPE, id="two-documents"),
        pytest.param(b"- 1\n", bc.SHAPE, id="not-a-mapping"),
        pytest.param(b"", bc.SHAPE, id="empty"),
        pytest.param(b"a: [1\n", bc.SHAPE, id="not-yaml"),
        pytest.param(b"\xff\xfe", bc.SHAPE, id="not-utf-8"),
        pytest.param("a: 1\n".encode("utf-16"), bc.SHAPE, id="utf-16"),
        pytest.param("a: 1\n".encode("utf-16-le"), bc.SHAPE, id="utf-16-le"),
        pytest.param(b"\xef\xbb\xbfa: 1\n", bc.SHAPE, id="byte-order-mark"),
        pytest.param(b'"\\udc00": 1\n', bc.SHAPE, id="lone-surrogate-in-a-key"),
        pytest.param(b"a: 0001-01-01 00:00:00+23:00\n", bc.R_ONE_READING, id="no-date"),
        pytest.param(b"a: 2030-13-45\n", bc.R_ONE_READING, id="no-such-day"),
    ],
)
def test_ambiguous_oversized_and_non_json_documents_are_refused(raw, rule):
    with pytest.raises(InvalidSpec) as refused:
        bc.load_behavior_document(raw, source="doc.yaml")
    assert refused.value.diagnostics["rule"] == rule
    assert refused.value.diagnostics["source"] == "doc.yaml"


@pytest.mark.parametrize(
    "text",
    [
        *("yes", "No", "on", "OFF"),
        *("010", "-0b1", "0o17", "1_000", "08", "-0x1F", "1:30", "9" * 5000),
        *("1e3", "1.5e3", "1_0.5", "1:30.5"),
        *("2026-01-01", "2026-01-01 10:00:00", "<<", "="),
    ],
)
def test_a_plain_scalar_with_two_readings_is_refused_until_it_is_quoted(text):
    for raw in (f"a: {text}\n", f"- {text}\n", f"{text}: 1\n"):
        with pytest.raises(InvalidSpec) as refused:
            bc.load_behavior_document(raw.encode(), source="d")
        assert refused.value.diagnostics["rule"] == bc.R_ONE_READING
    if len(text) < 100:
        found = bc.load_behavior_document(f"'{text}': \"{text}\"".encode(), source="d")
        assert found == {text: text}


@pytest.mark.parametrize(
    ("text", "value"),
    [
        *(("~", None), ("", None), ("null", None), ("true", True), ("False", False)),
        *(("0", 0), ("-7", -7), ("+7", 7), ("00", 0), ("0x1F", 31)),
        *(("1.5", 1.5), (".5", 0.5), ("1.5e+3", 1500.0), ("y", "y"), ("1.2.3", "1.2.3")),
        *(("a=b", "a=b"), ("n", "n"), ("nil", "nil"), ("example.port/x", "example.port/x")),
    ],
)  # fmt: skip
def test_a_plain_scalar_with_one_reading_keeps_it(text, value):
    found = bc.load_behavior_document(f"a: {text}\n".encode(), source="d")
    assert repr(found) == repr({"a": value})


@pytest.mark.parametrize(
    "stated",
    [
        *("!!str x", "!!int 1", "!!int x", "!!int ''", "!!bool maybe", "!!float ''"),
        *("!!map {}", "!!seq []", "!!set {}", "!!binary aGk=", "!!null x"),
        *("! x", "!local x", "!<tag:yaml.org,2002:str> x", "!!python/name:os.system x"),
    ],
)
def test_an_explicit_tag_is_refused(stated):
    for raw in (f"a: {stated}\n", f"- {stated}\n", f"{stated}: 1\n"):
        with pytest.raises(InvalidSpec) as refused:
            bc.load_behavior_document(raw.encode(), source="d")
        assert refused.value.diagnostics["rule"] in (bc.R_ONE_READING, bc.SHAPE)
    with pytest.raises(InvalidSpec) as refused:
        bc.load_behavior_document(f"a: {stated}\n".encode(), source="d")
    assert refused.value.diagnostics["rule"] == bc.R_ONE_READING


def test_the_text_is_read_with_the_pure_python_loader():
    """The C loader reads some texts differently; a verdict never depends on which one is installed."""
    reader = bc._DocumentReader("a: 1", "d")
    assert type(reader.loader) is yaml.SafeLoader
    assert not issubclass(type(reader.loader), getattr(yaml, "CSafeLoader", ()))


@pytest.mark.parametrize("char", ["\x85", "\u2028", "\u2029"])
def test_a_raw_line_break_of_yaml_1_1_is_refused_until_it_is_escaped(char):
    for raw in (f"a: x{char}y\n", f'a: "x{char}y"\n', f"a: 1 #{char}\n"):
        with pytest.raises(InvalidSpec) as refused:
            bc.load_behavior_document(raw.encode(), source="d")
        assert refused.value.diagnostics["rule"] == bc.R_ONE_READING
    escaped = f'a: "x\\u{ord(char):04x}y"'
    found = bc.load_behavior_document(escaped.encode(), source="d")
    assert found == {"a": f"x{char}y"}


_LARGE, _SMALL = {"const": 2**53}, {"const": 1}
_CONDITION = {"op": "lt", "args": [_LARGE, _SMALL]}


@pytest.mark.parametrize(
    ("value", "refused"),
    [
        (_LARGE, True),
        ({"record": {"a": {"list": [_LARGE]}}}, True),
        ({"op": "add", "args": [_SMALL, _LARGE]}, True),
        ({"op": "sub", "args": [_LARGE, _SMALL]}, True),
        ({"op": "ite", "args": [_CONDITION, _SMALL, _LARGE]}, True),
        ({"op": "ite", "args": [_CONDITION, {"op": "add", "args": [_LARGE, _SMALL]}, _SMALL]}, True),
        ({"op": "ite", "args": [_CONDITION, _SMALL, {"const": 1 - 2**53}]}, False),
        (_CONDITION, False),
    ],
)  # fmt: skip
def test_the_rfc_8785_limit_covers_each_constant_that_can_be_digested(value, refused):
    found = document("slot.revise")
    (derive,) = [
        s["derive"]
        for s in found["steps"]
        if isinstance(s.get("derive", {}).get("value"), dict)
        and s["derive"]["value"].get("op") == "digest"
    ]
    record = derive["value"]["of"]["record"]
    derive["value"]["of"] = {"record": {**record, "extra": value}}
    assert _rules(found) == ({bc.R_DIGEST} if refused else set())


def test_a_parsed_document_past_the_limits_is_refused_without_recursion():
    for value in (
        [0] * bc.MAX_NODES,
        _nested_value(bc.MAX_DEPTH),
        _nested_value(99_999),
    ):
        found = {**document("slot.revise"), "steps": value}
        assert _rules(found) == {bc.R_LIMITS}


def _nested_value(levels: int) -> list:
    value: list = []
    for _ in range(levels):
        value = [value]
    return value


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


def _set(found, path, value):
    for step in path[:-1]:
        found = found[step]
    found[path[-1]] = value


@pytest.mark.parametrize("char", ["\x00", "\t", "\n", "\x1f", "\x7f"])
@pytest.mark.parametrize(
    "path",
    [
        ("contract", "ref"),
        ("contract", "owner"),
        ("contract", "source", "locator"),
        ("operation", "ref"),
        ("operation", "problem_contract_ref"),
        ("ports", 0, "port_ref"),
        ("effects", 0, "reconciled_by"),
    ],
)
def test_a_coordinate_holds_no_control_character(path, char):
    found = document("slot.revise")
    _set(found, path, f"example{char}x")
    assert _rules(found) == {bc.SHAPE}


def test_free_text_and_constants_may_hold_a_control_character():
    found = document("slot.revise")
    found["contract"]["statement"] = "one\n\x00\x7f two"
    invalid = next(o for o in found["outcomes"] if o["id"] == "invalid_request")
    invalid["result"]["record"]["note\n"] = {"const": "\t\x00"}
    assert _rules(found) == set()


@pytest.mark.parametrize(
    ("path", "value"),
    [
        (("contract", "statement"), "a\ud800"),
        (("contract", "ref"), "example.behavior/a\udfff@1"),
        (("outcomes", 0, "result"), {"record": {"\ud800": {"const": 1}}}),
        (("outcomes", 0, "result"), {"const": "\ud83d"}),
        (("contract", "\udc00"), 1),
    ],
)
def test_no_text_of_a_document_holds_a_lone_surrogate(path, value):
    """Judged on a parsed document too: it could not be digested."""
    found = document("slot.revise")
    _set(found, path, value)
    assert _rules(found) == {bc.SHAPE}


def test_an_external_effect_is_not_settled_by_its_own_operation():
    """Its document holds no commit, so it is not the operation that records what happened."""
    found = document("order.perform")
    (effect,) = found["effects"]
    assert _rules(found) == set() and effect["boundary"] == "external"
    effect["settled_by"] = found["operation"]["ref"]
    assert _rules(found) == {bc.R_SETTLED_ELSEWHERE}


def test_a_read_named_like_the_operation_still_proves_the_intent():
    """``prepared_by`` names a read step, never an operation, so an equal text says nothing."""
    found = document("order.perform")
    (effect,) = found["effects"]
    found["operation"]["ref"] = effect["prepared_by"]
    assert _rules(found) == set()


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


# ── what a refusal says: the branch, the place and the cause ─────────────────

_BASE = (FIXTURE / "candidate/falsifying/base.atomic.yaml").read_bytes()


def _base() -> dict:
    return bc.load_behavior_document(_BASE, source="base")


def _found(found) -> list[bc.Violation]:
    return bc.behavior_contract_violations(found, SCHEMA)


def _causes(found) -> list[tuple[str, str]]:
    return [(v.rule, v.path) for v in _found(found) if v.follows is None]


def _following(found) -> dict[str, tuple[str, str]]:
    """path -> (the rule it breaks, the rule it only follows from)."""
    return {
        v.path: (v.rule, v.cause.rule) for v in _found(found) if v.follows is not None
    }


def test_a_missing_undigestible_names_the_step_and_each_value_that_needs_it():
    found = _base()
    del found["steps"][0]["derive"]["undigestible"]
    (violation,) = _found(found)
    of = "$.steps[0].derive.value.of.record"
    assert violation.record() == {
        "rule": bc.R_UNDIGESTIBLE,
        "path": "$.steps[0].derive",
        "detail": "undigestible is missing: RFC 8785 can refuse input.amount (int), input.body (opaque), "
        "so the step states the outcome of that case",
        "failure_branch": {
            "step": "fingerprint",
            "branch": "undigestible",
            "state": "missing",
            # Never input.note: a text is never refused.
            "refusable_values": [
                {"path": f"{of}.amount", "value": "input.amount", "sort": "int"},
                {"path": f"{of}.body", "value": "input.body", "sort": "opaque"},
            ],
        },
    }
    found["steps"][0]["derive"]["undigestible"] = {"outcome": "invalid"}
    assert _found(found) == []


def _only_text(found) -> dict:
    derive = found["steps"][0]["derive"]
    derive["value"]["of"] = {
        "record": {"tenant": {"var": "input.tenant"}, "size": {"const": 1}}
    }
    return derive


def test_a_superfluous_undigestible_is_to_be_removed():
    found = _base()
    derive = _only_text(found)
    (violation,) = _found(found)
    assert violation.path == "$.steps[0].derive.undigestible"
    assert violation.record()["failure_branch"] == {
        "step": "fingerprint",
        "branch": "undigestible",
        "state": "superfluous",
        "selects": "invalid",
        "selected_nowhere_else": False,
    }
    del derive["undigestible"]
    assert _found(found) == []


def test_an_outcome_only_a_superfluous_branch_selects_goes_with_it():
    """Without it the author would remove the branch and be refused again, for the outcome."""
    found = _base()
    derive = _only_text(found)
    unread = {**copy.deepcopy(found["outcomes"][-1]), "id": "unread"}
    found["outcomes"].append(unread)
    derive["undigestible"] = {"outcome": "unread"}
    (violation,) = _found(found)
    assert violation.record()["failure_branch"]["selected_nowhere_else"] is True
    assert "outcome unread" in violation.detail
    del derive["undigestible"]
    assert {v.rule for v in _found(found)} == {bc.R_USED}
    found["outcomes"].remove(unread)
    assert _found(found) == []


def test_an_undigestible_beside_no_digest_is_superfluous():
    found = _base()
    found["steps"].insert(
        1,
        {
            "derive": {
                "name": "large",
                "sort": "bool",
                "value": {"op": "ge", "args": [{"var": "input.amount"}, {"const": 9}]},
                "undigestible": {"outcome": "nowhere"},
            }
        },
    )
    path = "$.steps[1].derive.undigestible"
    # What is wrong inside the branch goes with the branch.
    assert _causes(found) == [(bc.R_UNDIGESTIBLE, path)]
    assert _following(found) == {path: (bc.R_NAMES, bc.R_UNDIGESTIBLE)}
    (cause, _) = _found(found)
    assert cause.branch is not None and cause.branch.state == bc.SUPERFLUOUS


def test_the_names_of_a_refused_read_follow_from_it():
    found = _base()
    found["steps"][1]["read"]["operation"] = "look_up"
    assert _causes(found) == [(bc.R_CALLED, "$.steps[1].read")]
    assert _following(found) == {
        "$.steps[2].guard.require.args[0]": (bc.R_NAMES, bc.R_CALLED),
        "$.finish -> $.effects.put.arguments.expected_revision": (
            bc.R_DEFINED,
            bc.R_CALLED,
        ),
    }


def test_the_fields_of_a_read_that_never_continues_follow_from_it():
    found = _base()
    found["steps"][1]["read"]["outcome_map"]["looked_up"] = {"outcome": "missing"}
    # A name the read never had is a mistake of its own.
    found["steps"][3]["guard"]["require"]["args"][0] = {"var": "current.sum"}
    assert _causes(found) == [
        (bc.R_CONTINUE, "$.steps[1].read.outcome_map"),
        (bc.R_NAMES, "$.steps[3].guard.require.args[0]"),
    ]
    assert set(_following(found).values()) == {
        (bc.R_NAMES, bc.R_CONTINUE),
        (bc.R_DEFINED, bc.R_CONTINUE),
    }


def test_a_branch_is_not_called_superfluous_over_a_value_nobody_can_read():
    """The digest covers a field of a refused read, so whether it can be refused is not known."""
    found = _base()
    found["steps"].append(found["steps"].pop(0))
    found["steps"][0]["read"]["operation"] = "look_up"
    derive = found["steps"][-1]["derive"]
    derive["value"]["of"] = {"record": {"revision": {"var": "current.revision"}}}
    path = "$.steps[3].derive"
    assert (bc.R_UNDIGESTIBLE, f"{path}.undigestible") not in _causes(found)
    assert _following(found)[f"{path}.undigestible"] == (
        bc.R_UNDIGESTIBLE,
        bc.R_CALLED,
    )
    assert all(v.branch is None for v in _found(found))


def test_a_mismatch_with_an_undeclared_sort_follows_from_the_declaration():
    found = _base()
    found["ports"][0]["operations"][0]["outcomes"][0]["fields"][0]["sort"] = "state"
    (cause,) = _causes(found)
    assert cause[0] == bc.R_SORTS and cause[1].endswith("fields[0].sort")
    assert _following(found) == {
        "$.steps[2].guard.require": (bc.R_EXPRESSION, bc.R_SORTS)
    }


def _records_performs_and_settles() -> dict:
    """order.perform, stated whole in one document: a commit that leads to the external call."""
    found = document("order.perform")
    put = _base()["ports"][0]["operations"][1]
    text = {"sort": "string", "optional": False, "nullable": False}
    prepare = {
        **put,
        "operation": "prepare",
        "parameters": [{"name": "order_id", "role": "identity", **text}],
        "writes": [{"record": "intent", "fields": [{"name": "order_id", **text}]}],
        "outcomes": [
            {"outcome": "committed", "class": "committed", "fields": []},
            {"outcome": "known", "class": "already_applied", "fields": []},
            {"outcome": "refused", "class": "not_committed", "fields": []},
            {"outcome": "undecided", "class": "unknown", "fields": []},
        ],
    }
    found["ports"][0]["operations"].append(prepare)
    order_id = {"order_id": {"var": "input.order_id"}}
    found["effects"].insert(
        0,
        {
            "id": "prepare",
            "boundary": "atomic",
            "port_ref": found["ports"][0]["port_ref"],
            "operation": "prepare",
            "arguments": order_id,
            "writes": [{"record": "intent", "fields": order_id}],
            "outcome_map": {
                "committed": "perform",
                "known": "already_performed",
                "refused": "not_prepared",
                "undecided": "undecided",
            },
            "reconciled_by": "order.settle",
        },
    )
    found["outcomes"][1]["result"] = {"record": order_id}
    found["effects"][1]["settled_by"] = found["operation"]["ref"]
    found["finish"] = {"effect": "prepare"}
    return found


def test_an_effect_that_leads_to_another_names_the_rule_that_forbids_it():
    """SCE-5: the first broken rule was a consequence, and the one that matters was not shown."""
    found = _records_performs_and_settles()
    first = _found(found)[0]
    # In reading order the consequence still comes first; it says so, and names its cause.
    assert first.rule == bc.R_NAMES and "it is an effect" in first.detail
    assert first.record()["follows_from"] == {
        "rule": bc.R_ONE_BOUNDARY,
        "path": "$.effects",
    }
    mapped = "$.finish -> $.effects.prepare"
    assert _causes(found) == [(bc.R_ONE_BOUNDARY, "$.effects")]
    assert _following(found) == {
        f"{mapped}.outcome_map.committed": (bc.R_NAMES, bc.R_ONE_BOUNDARY),
        mapped: (bc.R_CONSISTENCY, bc.R_ONE_BOUNDARY),
        "$.effects[1].settled_by": (bc.R_SETTLED_ELSEWHERE, bc.R_ONE_BOUNDARY),
    }
    with pytest.raises(StructuralValidationFailed) as refused:
        bc.require_behavior_contract(found, SCHEMA, source="d")
    assert refused.value.diagnostics["rule"] == bc.R_ONE_BOUNDARY


def test_what_a_violation_keeps_from_being_judged_is_said():
    assert bc.judge_behavior_contract(_base(), SCHEMA) == bc.Judgement()
    found = _base()
    found["inputs"].append(found["inputs"][0])
    judged = bc.judge_behavior_contract(found, SCHEMA)
    assert {v.rule for v in judged.violations} == {bc.R_NAMES}
    assert judged.not_judged is not None and "steps" in judged.not_judged
    del found["inputs"]
    judged = bc.judge_behavior_contract(found, SCHEMA)
    assert {v.rule for v in judged.violations} == {bc.SHAPE}
    assert judged.not_judged is not None and "shape" in judged.not_judged


def test_a_refused_document_reports_every_rule_with_its_line(tmp_path):
    def breaks(found):
        found["idempotency"]["mode"] = "none"
        found["finish"] = {"outcome": "nowhere"}

    refused = _refusal(tmp_path, contracts={"slot.revise": breaks})
    record = refused.record()
    text = (tmp_path / "p" / contract_file("slot.revise")).read_text().splitlines()
    assert record["source"] == contract_file("slot.revise")
    stated = {v["rule"]: text[v["line"] - 1] for v in record["violations"]}
    assert set(stated) == {bc.R_IDEMPOTENCY, bc.R_NAMES}
    assert stated[bc.R_IDEMPOTENCY].startswith("idempotency:")
    assert stated[bc.R_NAMES].startswith("finish:")
    for rule in stated:
        assert rule in refused.reason
    assert bc.R_USED in record["not_judged"]


def test_a_place_that_is_not_in_the_text_has_the_line_of_the_nearest_that_is():
    lines = _BASE.decode().splitlines()

    def at(path: str) -> str:
        return lines[bc.source_lines(_BASE, [path])[path] - 1].strip()

    assert at("$.steps[0].derive.undigestible").startswith("undigestible:")
    assert at("$.steps[1].derive.undigestible").startswith("- read:")
    assert at("$.steps[99].derive") == "steps:"
    assert at("$.finish -> $.effects.put.outcome_map.known").startswith("outcome_map:")
    assert at("$.finish -> $.outcomes.moved.result").startswith("result:")
    assert at("$") == lines[1]

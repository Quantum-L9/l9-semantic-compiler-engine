"""``engine.law_ir`` refuses what the Foundation reference validator refuses, under the same rules.

It refuses one thing more, stated in
``test_a_final_line_feed_is_refused_where_the_reference_accepts_it``.

The reference is ``Quantum-L9/.github`` ``scripts/law_ir.py`` at 218057b0, run from its exact pinned
bytes. The subjects are the Foundation's own positive, falsifying and ceiling cases (the suite
``.github/workflows/law-ir-suite.yml`` runs), and seeded random edits of its two specimens.
"""

from __future__ import annotations

import copy
import datetime
import random
import sys

import law_ir_authority as authority
import pytest

from l9_semantic_compiler.engine import law_ir
from l9_semantic_compiler.engine.canonical import digest

SPECIMENS = ("l9_revision_001", "state_fence_001")
SCHEMA = authority.law_ir_schema()
REFERENCE = authority.reference_validator()


def _specimen(name: str) -> dict:
    return authority.foundation(f"positive/{name}.law_ir.yaml")


def _cases(directory: str):
    for relative in sorted(authority.BLOBS):
        if not relative.startswith(f"{directory}/"):
            continue
        group = authority.foundation(relative)
        for case in group["cases"]:
            document = REFERENCE._apply(
                _specimen(case.get("document", group.get("document"))),
                case.get("mutation") or [],
            )
            if case.get("redigest", True) and isinstance(document, dict):
                document["law_ir_digest"] = REFERENCE.law_ir_digest(document)
            yield pytest.param(document, case, id=f"{relative}#{case['id']}")


def _where(violations) -> list[tuple[str, str]]:
    return [(rule, location) for rule, location, _ in violations]


def _agree(document) -> list[tuple[str, str]]:
    """Both verdicts on one document; the reference raising counts as its refusal."""
    ours = law_ir.law_ir_violations(document, SCHEMA)
    try:
        theirs = REFERENCE.law_ir_violations(document, SCHEMA)
    except (TypeError, ValueError):
        assert ours, (
            "the reference cannot read the document and the compiler accepts it"
        )
        return _where(ours)
    assert _where(ours) == _where(theirs)
    return _where(ours)


def test_the_rule_catalog_is_the_schema_rule_catalog():
    rules = {v for k, v in vars(law_ir).items() if k.startswith("R_")}
    assert rules == set(SCHEMA["semantic_rules"])
    assert SCHEMA["artifact_id"] == law_ir.LAW_IR_SCHEMA_ID
    assert digest(SCHEMA) == (
        "sha256:cdff2b0a9e2c66f6614b8876dd1dbb0cfd64cb0130108d6a01af78c86b386ac1"
    )


def test_operators_and_query_kinds_are_the_schema_tables():
    declared = set(SCHEMA["operators"]) - {"not_in_fragment"}
    assert set(law_ir.OPERATORS) == declared
    kinds = set(SCHEMA["query_kinds"]) - {"placement", "instance_rule"}
    assert set(law_ir.QUERY_PARAMETERS) == kinds
    assert law_ir.PROVING_KINDS | law_ir.WITNESS_KINDS < kinds
    assert law_ir.UNRESOLVED_REASONS == set(SCHEMA["unresolved_reasons"])


@pytest.mark.parametrize("name", SPECIMENS)
def test_the_positive_specimens_are_accepted_with_their_own_digest(name):
    document = _specimen(name)
    assert _agree(document) == []
    assert law_ir.law_ir_digest(document) == document["law_ir_digest"]
    for key in ("variables", "sorts", "invariants", "queries", "unresolved"):
        document[key].reverse()
    assert law_ir.law_ir_digest(document) == document["law_ir_digest"]


@pytest.mark.parametrize(("document", "case"), list(_cases("negative")))
def test_every_foundation_falsifying_case_is_refused_under_its_rule(document, case):
    assert case["violates"] in {rule for rule, _ in _agree(document)}


@pytest.mark.parametrize(("document", "case"), list(_cases("ceiling")))
def test_law_ceilings_are_the_reference_ceilings(document, case):
    ceiling, reasons = REFERENCE.verdict_ceiling(document, SCHEMA)
    assert ceiling == case["expect"]
    if ceiling == "INVALID":
        assert law_ir.law_ir_violations(document, SCHEMA)
    else:
        assert law_ir.pass_blockers(document) == reasons


def _paths(node, prefix=()):
    children = (
        node.items()
        if isinstance(node, dict)
        else enumerate(node)
        if isinstance(node, list)
        else ()
    )
    for key, child in children:
        yield (*prefix, key)
        yield from _paths(child, (*prefix, key))


_VALUES = (
    None, True, False, 0, 1, -1, 7, 2.5, "", "x", "pre", "post", "int", "bool", "and", "ite",
    "q_reach", "unbounded_domain", [], ["x"], {}, {"const": 1}, {"const": True}, {"var": "x"},
    {"op": "scale", "k": 2, "args": [{"const": 1}]}, {"op": "mul", "args": []},
)  # fmt: skip


def _edited(document: dict, seed: int) -> dict:
    choose = random.Random(seed)
    for _ in range(choose.randint(1, 2)):
        paths = list(_paths(document))
        *parents, last = choose.choice(paths)
        node = document
        for key in parents:
            node = node[key]
        action = choose.choice(["delete", "set", "move", "repeat", "add"])
        if action == "delete":
            del node[last]
        elif action == "set":
            node[last] = copy.deepcopy(choose.choice(_VALUES))
        elif action == "move":  # a well-formed subtree in the wrong place
            source = document
            for key in choose.choice(paths):
                source = source[key]
                if choose.random() < 0.1:
                    break
            node[last] = copy.deepcopy(source)
        elif action == "repeat" and isinstance(node, list):
            node.append(copy.deepcopy(node[last]))
        elif isinstance(node, dict):
            node[choose.choice(["extra", "at", "k", "guard", "bounds"])] = 1
    try:
        document["law_ir_digest"] = REFERENCE.law_ir_digest(document)
    except (
        TypeError,
        AttributeError,
    ):  # too malformed to normalize; the shape check refuses it
        pass
    return document


@pytest.mark.parametrize("name", SPECIMENS)
def test_random_edits_get_the_reference_verdict(name):
    base = _specimen(name)
    refused = accepted = 0
    rules = set()
    for seed in range(150):
        found = _agree(_edited(copy.deepcopy(base), seed))
        rules |= {rule for rule, _ in found}
        refused, accepted = refused + bool(found), accepted + (not found)
    # Not vacuous: both verdicts occur, and the edits reach far beyond the shape check.
    assert refused > 100 and accepted >= 3
    assert len(rules) >= 12


def test_values_that_are_not_json_are_refused_not_raised():
    for value in (datetime.date(2026, 12, 23), "\ud800", {1: "x"}, {"x": (1, 2)}):
        document = _specimen(SPECIMENS[0])
        document["law"]["statement"] = value
        assert _agree(document)[0][0] == law_ir.STRUCTURAL
    for document in (None, [], "text", 1):
        assert _agree(document)[0][0] == law_ir.STRUCTURAL


@pytest.mark.parametrize("sign", [1, -1])
def test_an_integer_too_long_to_write_is_refused_with_its_place(sign):
    """Python refuses to write more than 4300 digits, so such a document has no digest."""
    longest, too_long = sign * (10**4300 - 1), sign * 10**4300
    places = {
        "$.variables[1].bounds.max": lambda d: d["variables"][1]["bounds"],
        "$.queries[3].k": lambda d: d["queries"][3],
        "$.initial.const": lambda d: d["initial"],
    }
    for place, holder in places.items():
        document = _specimen(SPECIMENS[0])
        key = place.rpartition(".")[2]
        assert key == "const" or key in holder(document)
        holder(document)[key] = too_long
        assert _agree(document) == [(law_ir.STRUCTURAL, "$")]
        ((_, _, detail),) = law_ir.law_ir_violations(document, SCHEMA)
        assert detail == f"{place}: an integer has more than 4300 digits"
        holder(document)[key] = longest
        document["law_ir_digest"] = REFERENCE.law_ir_digest(document)
        assert law_ir.STRUCTURAL not in {rule for rule, _ in _agree(document)}


def test_the_digit_limit_follows_a_stricter_interpreter():
    document = _specimen(SPECIMENS[0])
    document["queries"][3]["k"] = 10**1000
    limit = sys.get_int_max_str_digits()
    sys.set_int_max_str_digits(700)
    try:
        ((rule, _, detail),) = law_ir.law_ir_violations(document, SCHEMA)
    finally:
        sys.set_int_max_str_digits(limit)
    assert (rule, detail) == (
        law_ir.STRUCTURAL,
        "$.queries[3].k: an integer has more than 700 digits",
    )


_HOSTILE = (
    10**4299, -(10**4299), 10**4300, 16**5000, float("nan"), float("inf"), "x\n", "\ud800",
    datetime.date(2026, 12, 23), {1: 2}, {"\ud800": 1}, (1, 2), b"x",
)  # fmt: skip


@pytest.mark.parametrize("name", SPECIMENS)
def test_every_accepted_document_has_a_digest_and_no_check_raises(name):
    base = _specimen(name)
    paths = list(_paths(base))
    # Half of the edits go where the schema takes an integer, or no long one would be accepted.
    integers = [p for p in paths if p[-1] in ("min", "max", "const", "k")]
    accepted = refused = 0
    for seed in range(400):
        choose = random.Random(seed)
        document = copy.deepcopy(base)
        *parents, last = choose.choice(choose.choice([paths, integers]))
        node = document
        for key in parents:
            node = node[key]
        node[last] = choose.choice([*_HOSTILE, *_VALUES])
        try:
            document["law_ir_digest"] = law_ir.law_ir_digest(document)
        except (TypeError, ValueError, AttributeError):
            pass
        if law_ir.law_ir_violations(document, SCHEMA):
            refused += 1
        else:
            accepted += 1
            assert law_ir.is_semantic_digest(law_ir.law_ir_digest(document))
    assert refused > 300 and accepted >= 10


_LINE_FEED_CASES = {
    "obligation_id": (0, lambda d: d["law"]["obligations"][0], "id", law_ir.R_NAMES),
    "unresolved_id": (0, lambda d: d["unresolved"][0], "id", law_ir.R_NAMES),
    "revision": (0, lambda d: d["law"]["source"], "revision", law_ir.R_SOURCE),
    "digest": (0, lambda d: d["law"]["source"], "digest", law_ir.R_SOURCE),
    "supporting_revision": (
        1, lambda d: d["law"]["supporting"][1], "revision", law_ir.R_SOURCE,
    ),
    "supporting_digest": (
        1, lambda d: d["law"]["supporting"][1], "digest", law_ir.R_SOURCE,
    ),
}  # fmt: skip


@pytest.mark.parametrize("case", _LINE_FEED_CASES)
def test_a_final_line_feed_is_refused_where_the_reference_accepts_it(case):
    """The one known difference from the reference, whose patterns end in ``$``.

    The schema asks for a full revision and a semantic digest, and a value with a line feed is
    neither. It states no grammar for ids; the reference's pattern is the only one there is.
    """
    specimen, holder, key, rule = _LINE_FEED_CASES[case]
    document = _specimen(SPECIMENS[specimen])
    old = holder(document)[key]
    holder(document)[key] = old + "\n"
    if key == "id":  # the references to it follow, so nothing dangles
        for obligation in document["law"]["obligations"]:
            obligation["realized_by"] = [
                ref + "\n" if ref.endswith(f":{old}") else ref
                for ref in obligation["realized_by"]
            ]
    document["law_ir_digest"] = REFERENCE.law_ir_digest(document)
    assert REFERENCE.law_ir_violations(document, SCHEMA) == []
    assert rule in {r for r, _, _ in law_ir.law_ir_violations(document, SCHEMA)}


def test_an_operator_without_an_operand_list_is_refused_not_raised():
    for args in (7, True, "x", {"var": "p"}, None):
        document = _specimen(SPECIMENS[0])
        document["initial"] = {
            "op": "and",
            "args": [document["initial"], {"op": "and"}],
        }
        document["initial"]["args"][1]["args"] = args
        assert law_ir.R_TYPE in {rule for rule, _ in _agree(document)}


def test_hostile_sizes_are_refused_with_bounded_work():
    deep: list = []
    for _ in range(5000):
        deep = [deep]
    assert _agree({"schema": deep})[0][0] == law_ir.R_DEPTH
    wide: list = ["x"] * 10
    for _ in range(9):
        wide = [wide] * 10  # 10**10 nodes when every alias is counted
    document = {"schema": wide}
    assert _agree(document)[0][0] == law_ir.R_SIZE
    assert law_ir.law_ir_digest(document) == law_ir.SIZE_UNAVAILABLE

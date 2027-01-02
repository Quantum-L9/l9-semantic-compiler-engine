"""What a commit may answer with, and which rows it may write at once (docs/adr/0050).

Documents only; nothing is run. The store runs on real databases in ``tests/test_store_lowerings_postgres.py`` and
``tests/test_store_lowerings_mongodb.py``.
"""

from __future__ import annotations

import ast
import copy
import subprocess
import sys
from collections.abc import Callable
from types import SimpleNamespace
from typing import Any

import pytest
import synthetic_behavior_node as sbn
import synthetic_shelf_store as shelves
import synthetic_slot_store as sss
import yaml

from l9_semantic_compiler.passes import port_realization as pr
from l9_semantic_compiler.passes.behavior_contract import behavior_contract_violations

PROVIDERS = ("postgresql", "mongodb")


@pytest.fixture
def given() -> SimpleNamespace:
    """The declaration and the operations, for a test that changes them."""
    return SimpleNamespace(
        store=copy.deepcopy(shelves.STORE), called=shelves.operations()
    )


def _build(given: SimpleNamespace, provider: str) -> tuple[str, dict[str, Any]]:
    files, record = shelves.build(given.store, given.called, provider)
    return files[shelves.STORE_FILE].decode(), record


def _every(g: SimpleNamespace, name: str = "clear_shelf") -> dict[str, Any]:
    return g.store["operations"][name]["every"]["book"]


def _fields(g: SimpleNamespace, name: str, outcome: str) -> list[dict[str, Any]]:
    (found,) = (o for o in g.called[name]["outcomes"] if o["outcome"] == outcome)
    return found["fields"]


@pytest.mark.parametrize("provider", PROVIDERS)
def test_the_record_says_what_a_commit_answers_and_writes(given, provider):
    _, record = _build(given, provider)
    found = record["operations"]
    assert found["add_book"]["answers_with"] == ["back", "hint", "number"]
    assert "writes_every_row" not in found["add_book"]
    assert found["clear_shelf"]["writes_every_row"] == {"book": {"most": 5}}
    assert found["dust_shelf"]["writes_every_row"] == {"book": {"most": 2**63 - 2}}


def test_every_statement_names_the_tenant_and_the_part(given):
    sql, _ = _build(given, "postgresql")
    table = '"example_shelves"."book"'
    assert f'FROM {table} WHERE scope = %s AND "shelf" = %s LIMIT 6) AS counted' in sql
    assert (
        f'UPDATE {table} SET "mark" = %s, "about" = %s::json, "turns" = "turns" + 1'
        ' WHERE scope = %s AND "shelf" = %s' in sql
    )
    documents, _ = _build(given, "mongodb")
    assert '("count", "book", ("shelf",), 6)' in documents
    assert '("every", "book", ("shelf",), ("mark", "about"), "turns")' in documents
    # Two operations look for the rows of a shelf, and one index serves both.
    index = 'getCollection("book").createIndex({"scope": 1, "shelf": 1});'
    assert documents.count(index) == 1


def test_the_answer_of_a_commit_is_an_admitted_form():
    """The specimen of the Foundation with one field more in the answer of its commit, and in that of a repeat."""
    document = sbn.document("slot.revise")
    revision = {"name": "revision", "sort": "int", "optional": False, "nullable": False}
    (commit,) = (
        o
        for p in document["ports"]
        for o in p["operations"]
        if o["operation"] == "commit_revision"
    )
    for outcome in commit["outcomes"]:
        if outcome["class"] in ("committed", "already_applied"):
            outcome["fields"].append(dict(revision))
    schema = yaml.safe_load(
        (sbn.ADMITTED / "behavior_contract.schema.yaml").read_text()
    )
    assert behavior_contract_violations(document, schema) == []
    store = copy.deepcopy(sss.STORE)
    for name in ("commit_revision", "commit_refusal"):
        store["operations"][name] = copy.deepcopy(store["operations"][name])
    store["operations"]["commit_revision"]["committed"] = {
        "revision": {"written": ["slot", "revision"]}
    }
    # One identity counts for both operations, so a repeat of either has to be answered alike.
    called = pr._port_operations([document, sbn.document("slot.reconcile")], sss.PORT)
    with pytest.raises(pr._Problem, match="the answer to a repeat"):
        pr._record_store(store, called, "")


def _also_by_its_key(g: SimpleNamespace) -> None:
    """The commit that marks every book of a shelf also marks the one it names, and answers its count."""
    number = {"name": "number", "role": "value", "sort": "int"}
    text = {"name": "mark", "sort": "string", "optional": False, "nullable": False}
    called = g.called["clear_shelf"]
    called["parameters"].append({**number, "optional": False, "nullable": False})
    called["writes"].insert(0, {"record": "book", "fields": [text]})
    turned = {
        "op": "add",
        "args": [
            {"record": ["book", "turns"], "otherwise": {"const": 0}},
            {"const": 1},
        ],
    }
    g.store["operations"]["clear_shelf"]["committed"]["books"] = turned


def test_a_row_without_a_counter_may_be_written_both_ways(given):
    """Then the one by its key comes after the others, and nothing of it is counted twice."""
    _also_by_its_key(given)
    del given.store["records"]["book"]["counter"]
    given.store["operations"]["clear_shelf"]["committed"]["books"] = {"wrote": "book"}
    for provider in PROVIDERS:
        _build(given, provider)


@pytest.mark.parametrize("provider", PROVIDERS)
def test_a_generated_store_imports_what_its_product_declares(given, provider):
    """Any other module has no distribution in a product, and then no node with such a store can be built."""
    files, record = shelves.build(given.store, given.called, provider)
    imported = {
        name.split(".")[0]
        for path, raw in files.items()
        if path.endswith(".py")
        for node in ast.walk(ast.parse(raw))
        for name in (
            [a.name for a in node.names]
            if isinstance(node, ast.Import)
            else [node.module or ""]
            if isinstance(node, ast.ImportFrom) and not node.level
            else []
        )
    }
    driver = {"postgresql": {"psycopg", "psycopg_pool"}, "mongodb": {"pymongo"}}
    assert imported - set(sys.stdlib_module_names) == driver[provider]
    assert len(record["requires"]) == 1


NUMBERS = """
import sys
from record_store_core import _NotCommitted, _is_of, _stored

class Number(int):
    "What a driver or a function of the product may give: not exactly an int."

def taken(value):
    try:
        return _stored(value, "int") == value
    except _NotCommitted:
        return False

edge = 2**63
for kind in (int, Number):
    for value in (0, 5, 2**31 - 1, 2**31, 2**53 + 1, edge - 1, -edge):
        assert taken(kind(value)), (kind, value)
    for value in (edge, -edge - 1, 2**70):
        assert not taken(kind(value)), (kind, value)
    assert _is_of(kind(2**40), {"least": 1}) and not _is_of(kind(0), {"least": 1})
assert not taken(True) and not taken(1.0)
"""


def test_a_number_that_is_not_exactly_an_int_is_judged_at_once(given, tmp_path):
    """``value in range(...)`` counts up to such a value from the lower end, and nothing interrupts it."""
    files, _ = shelves.build(given.store, given.called, "mongodb")
    core = files[f"{shelves.SOURCE}/record_store_core.py"]
    (tmp_path / "record_store_core.py").write_bytes(core)
    (tmp_path / "numbers_probe.py").write_text(NUMBERS)
    done = subprocess.run(
        [sys.executable, "numbers_probe.py"],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=20,
        check=False,
    )
    assert done.returncode == 0, done.stderr[-2000:]


Change = Callable[[SimpleNamespace], Any]
REFUSED: dict[str, tuple[Change, str]] = {
    "an answer with a field the outcome does not have": (
        lambda g: g.store["operations"]["add_book"]["committed"].update(
            page={"const": 1}
        ),
        "add_book.committed: ['page'] are no fields of committed",
    ),
    "an answer with a field nobody states": (
        lambda g: g.store["operations"]["add_book"].pop("committed"),
        "add_book.committed.number: nothing says where it comes from",
    ),
    "an answer with a value that is none of this commit": (
        lambda g: g.store["operations"]["add_book"]["committed"].update(
            number={"record": ["book", "last"]}
        ),
        "book has no column last",
    ),
    "an answer with a row nobody reads": (
        lambda g: g.store["operations"]["add_book"]["committed"].update(
            number={"record": ["lamp", "number"]}
        ),
        "the operation reads no row lamp",
    ),
    "an answer with rows nobody writes": (
        lambda g: g.store["operations"]["add_book"]["committed"].update(
            number={"wrote": "book"}
        ),
        "the operation does not write every row of book",
    ),
    "an answer of another sort": (
        lambda g: g.store["operations"]["add_book"]["committed"].update(
            number={"parameter": "title"}
        ),
        "add_book.known.number: its value does not fit it",
    ),
    "a repeat that is answered with less": (
        lambda g: _fields(g, "add_book", "known").pop(0),
        "add_book.committed.number: known has no such field",
    ),
    "a repeat that is answered with another sort": (
        lambda g: _fields(g, "add_book", "known")[0].update(sort="string"),
        "add_book.committed.number: known has no such field",
    ),
    "one value that is stated twice": (
        lambda g: g.store["operations"]["add_book"].update(
            answer={"number": {"const": 1}}
        ),
        "is stated under answer too",
    ),
    "an answer with a field only a repeat has": (
        lambda g: g.store["operations"]["add_book"].update(
            answer={"hint": g.store["operations"]["add_book"]["committed"].pop("hint")}
        ),
        "add_book.committed.hint: is stated only under answer",
    ),
    "a counter of a row the contract writes by its key": (
        lambda g: _also_by_its_key(g),
        "clear_shelf.every.book: this commit also writes a row of it by its key, and turns would",
    ),
    "a counter of a row the store writes by its key": (
        lambda g: g.store["operations"]["add_book"].update(
            every={"book": {**_every(g), "optional": True}}
        ),
        "add_book.every.book: this commit also writes a row of it by its key, and turns would",
    ),
    "a part that is unique": (
        lambda g: g.store["records"]["book"].update(unique=[["shelf"]]),
        "clear_shelf.every.book.by: is unique, which names one row at most",
    ),
    "a limit no server counts to": (
        lambda g: _every(g).update(most=shelves.MOST_ROWS + 1),
        "clear_shelf.every.book.most: no server counts beyond 9223372036854775806",
    ),
    "a part that is the whole key": (
        lambda g: _every(g)["by"].update(number={"const": 1}),
        "clear_shelf.every.book.by: is the whole key",
    ),
    "a part of nothing": (
        lambda g: _every(g).update(by={}),
        "clear_shelf.every.book.by: names no part of the key",
    ),
    "a part that is not of the key": (
        lambda g: _every(g).update(by={"title": {"parameter": "mark"}}),
        "clear_shelf.every.book.by: ['title'] are not of the key",
    ),
    "a part of another sort": (
        lambda g: _every(g).update(by={"number": {"parameter": "mark"}}),
        "clear_shelf.every.book.by.number: another sort than the column",
    ),
    "a written column of the key": (
        lambda g: _every(g)["set"].update(number={"const": 1}),
        "clear_shelf.every.book: number is of the key",
    ),
    "a cleared column of the key": (
        lambda g: _every(g).update(clear=["shelf"]),
        "clear_shelf.every.book: shelf is of the key",
    ),
    "a column that is not there": (
        lambda g: _every(g)["set"].update(page={"const": 1}),
        "book has no column page",
    ),
    "the counter of a record": (
        lambda g: _every(g)["set"].update(turns={"const": 1}),
        "book has no column turns",
    ),
    "a column that is unique": (
        lambda g: (
            g.store["records"]["book"].update(unique=[["shelf", "title"]])
            or _every(g)["set"].update(title={"parameter": "mark"})
        ),
        "title is unique, and these rows would have one value",
    ),
    "a needed column that is cleared": (
        lambda g: _every(g).update(clear=["title"]),
        "book.title is needed and can be absent",
    ),
    "a column of another sort": (
        lambda g: _every(g)["set"].update(mark={"clock": "now"}),
        "book.mark gets a value of sort int",
    ),
    "a column that is set and cleared": (
        lambda g: _every(g).update(clear=["mark"]),
        "set and clear name each column once",
    ),
    "no column at all": (
        lambda g: [_every(g).pop("set"), _every(g).pop("clear")],
        "no column is written",
    ),
    "no limit": (
        lambda g: _every(g).pop("most"),
        "clear_shelf.every.book: expected",
    ),
    "a limit of none": (
        lambda g: _every(g).update(most=0),
        "clear_shelf.every.book.most: is no positive number of rows",
    ),
    "a record nobody declares": (
        lambda g: g.store["operations"]["clear_shelf"]["every"].update(lamp=_every(g)),
        "record lamp is not declared",
    ),
    "a record that is kept once": (
        lambda g: [
            g.store["records"].update(
                seal={
                    "key": ["shelf", "operation_id"],
                    "once": True,
                    "columns": {"mark": {"sort": "string", "optional": True}},
                }
            ),
            g.store["operations"]["clear_shelf"]["every"].update(
                seal={**_every(g), "clear": []}
            ),
        ],
        "a record that is kept once is not changed",
    ),
    "none, where none is allowed": (
        lambda g: g.store["operations"]["dust_shelf"]["refused"].append(
            {"none": "book", "outcome": "too_full"}
        ),
        "none of it only where it is not optional",
    ),
    "too many of a record nobody writes so": (
        lambda g: g.store["operations"]["clear_shelf"]["refused"].append(
            {"most": "shelf", "outcome": "too_full"}
        ),
        "names one record of every",
    ),
    "a refusal that says how many it wrote": (
        lambda g: [
            _fields(g, "clear_shelf", "too_full").append(
                {"name": "n", "sort": "int", "optional": False, "nullable": False}
            ),
            g.store["operations"]["clear_shelf"]["refused"][1].update(
                fields={"n": {"wrote": "book"}}
            ),
        ],
        "a refusal wrote no row",
    ),
    "a condition on what will be written": (
        lambda g: [
            g.called["clear_shelf"]["parameters"].append(
                {"name": "n", "role": "condition", "compares": "book.number"}
                | {"sort": "int", "optional": False, "nullable": False}
            ),
            g.store["operations"]["clear_shelf"].update(
                conditions={"n": {"wrote": "book"}}
            ),
        ],
        "the operation does not write every row of book",
    ),
}


def _reading(g: SimpleNamespace, word: str) -> None:
    """An operation that only reads, with a word that is of a commit."""
    looked = {"outcome": "looked", "class": "returned", "fields": []}
    g.called["look"] = {
        **g.called["dust_shelf"],
        "operation": "look",
        "class": "read",
        "writes": [],
        "outcomes": [looked],
    }
    of_a_commit = g.store["operations"]["dust_shelf"][word]
    g.store["operations"]["look"] = {"found": "looked", word: of_a_commit}


for _word in ("every", "committed"):
    REFUSED[f"{_word} where nothing is written"] = (
        lambda g, word=_word: _reading(g, word),
        f"look: {_word} is of a commit, and this operation only reads",
    )


@pytest.mark.parametrize("provider", PROVIDERS)
@pytest.mark.parametrize("name", REFUSED)
def test_a_wrong_use_is_refused_by_name(given, name, provider):
    change, reason = REFUSED[name]
    _build(given, provider)
    change(given)
    with pytest.raises(pr._Problem) as refused:
        _build(given, provider)
    assert reason in str(refused.value)


def test_no_function_of_the_product_says_which_rows_are_written(given):
    _every(given)["by"] = {"shelf": {"query": ["back", "shelf"]}}
    with pytest.raises(pr._Problem, match="says which rows are written"):
        _build(given, "postgresql")


# What the compiler gave these stores before a commit could say either word (main at 6ea0fa53).
BEFORE = {
    "postgresql": "sha256:75b4c4ea6349d1398f8445e12d35301aba8e8c5a8df80734366f4a5bea441c9c",
    "mongodb": "sha256:4cb6e7eeb99d2095469812f06f3b508d1d8db7997681ee2bf0cd2d552e728f5c",
}


@pytest.mark.parametrize("provider", PROVIDERS)
def test_a_store_that_says_neither_word_keeps_its_schema_and_its_plans(provider):
    """So a store that holds data still opens."""
    store = copy.deepcopy(shelves.STORE)
    called = shelves.operations()
    for name in ("clear_shelf", "dust_shelf", "weigh"):
        del store["operations"][name], called[name]
    del store["records"]["weight"]
    del store["operations"]["add_book"]["committed"], store["functions"]
    for outcome in called["add_book"]["outcomes"]:
        outcome["fields"] = [f for f in outcome["fields"] if f["name"] == "body"]
    files, record = shelves.build(store, called, provider)
    assert record["database_schema_digest"] == BEFORE[provider]
    written = files[shelves.STORE_FILE].decode()
    assert '"says"' not in written and '"every"' not in written
    assert set(record["operations"]["add_book"]) == {
        "class",
        "product_functions",
        "identity_within",
    }

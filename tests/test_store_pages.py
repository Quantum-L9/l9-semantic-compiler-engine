"""Which pages a store may be declared to answer with (docs/adr/0051).

Documents only; nothing is run. The store runs on real databases in ``tests/test_store_pages_postgres.py`` and
``tests/test_store_pages_mongodb.py``.
"""

from __future__ import annotations

import copy
import subprocess
import sys
from collections.abc import Callable
from types import SimpleNamespace
from typing import Any

import pytest
import synthetic_task_store as tasks

from l9_semantic_compiler.passes import port_realization as pr

PROVIDERS = ("postgresql", "mongodb")


@pytest.fixture
def given() -> SimpleNamespace:
    """The declaration and the operations, for a test that changes them."""
    return SimpleNamespace(store=copy.deepcopy(tasks.STORE), called=tasks.operations())


def _build(given: SimpleNamespace, provider: str) -> tuple[str, dict[str, Any]]:
    files, record = tasks.build(given.store, given.called, provider)
    return files[tasks.STORE_FILE].decode(), record


def _page(
    g: SimpleNamespace, name: str = "list_open", page: str = "open"
) -> dict[str, Any]:
    return g.store["operations"][name]["pages"][page]


def _schema(text: str) -> list[str]:
    tree = pr.ast.parse(text)
    return next(
        pr.ast.literal_eval(node.value)
        for node in tree.body
        if isinstance(node, pr.ast.Assign)
        and getattr(node.targets[0], "id", "") == "DATABASE_SCHEMA"
    )


@pytest.mark.parametrize("provider", PROVIDERS)
def test_the_record_says_which_pages_a_read_answers_with(given, provider):
    _, record = _build(given, provider)
    found = record["operations"]
    assert found["list_open"]["pages"] == {
        "open": {"record": "task", "order": ["task"], "most": 3}
    }
    assert set(found["read_journal"]["pages"]) == {"entry", "first"}
    assert "pages" not in found["put_task"]


def test_a_page_names_the_tenant_its_order_and_its_limit(given):
    text, _ = _build(given, "postgresql")
    for line in text.splitlines():
        if "ORDER BY" in line:
            assert "WHERE scope = %s AND " in line
            assert line.rstrip("',\" ").endswith("LIMIT %s")
    assert 'ORDER BY "project" COLLATE "C", "task" COLLATE "C"' in text
    documents, _ = _build(given, "mongodb")
    assert documents.count('"page",') >= 4


@pytest.mark.parametrize("provider", PROVIDERS)
def test_each_form_of_a_page_has_one_index(given, provider):
    """Two pages of the journal look for the same rows in the same order."""
    schema = _schema(_build(given, provider)[0])
    indexes = [line for line in schema if "INDEX" in line or "createIndex" in line]
    assert len(indexes) == len(set(indexes)) == 3
    assert sum("it's 50%" in i or "it''s 50%" in i for i in indexes) == 1


@pytest.mark.parametrize("provider", PROVIDERS)
def test_a_store_without_the_word_keeps_its_schema_and_its_plans(given, provider):
    with_pages, _ = _build(given, provider)
    for name in ("list_open", "list_chosen", "read_journal"):
        del given.store["operations"][name], given.called[name]
    without, _ = _build(given, provider)
    assert "page" not in without.lower()
    plain = [
        x for x in _schema(with_pages) if "INDEX" not in x and "createIndex" not in x
    ]
    ends = ("INSERT INTO", 'db.getCollection("l9_store")')
    assert [x for x in plain if not x.startswith(ends)] == [
        x for x in _schema(without) if not x.startswith(ends)
    ]


@pytest.mark.parametrize("provider", PROVIDERS)
def test_what_is_written_passes_a_strict_type_check(tmp_path, provider):
    tasks.write(tmp_path, provider)
    done = subprocess.run(
        [sys.executable, "-m", "mypy", "--strict", "--config-file", "/dev/null"]
        + ["--follow-imports=silent", "--ignore-missing-imports"]
        + [str(tmp_path / tasks.STORE_FILE)],
        cwd=tmp_path / "src",
        capture_output=True,
        text=True,
        check=False,
    )
    assert done.returncode == 0, done.stdout


def _set(path: str, value: Any) -> Callable[[SimpleNamespace], Any]:
    """Change one member of the page of open tasks."""
    return lambda g: _page(g).update({path: value})


Change = Callable[[SimpleNamespace], Any]
REFUSED: dict[str, tuple[Change, str]] = {
    "pages of a commit": (
        lambda g: g.store["operations"]["put_task"].update(
            pages=g.store["operations"]["list_open"]["pages"]
        ),
        "put_task: pages are of a read",
    ),
    "no page": (
        lambda g: g.store["operations"]["list_open"].update(pages={}),
        "list_open.pages: names no page",
    ),
    "no limit": (lambda g: _page(g).pop("most"), "expected"),
    "a limit that is none": (_set("most", 0), "most: is no positive number"),
    "a limit that is true": (_set("most", True), "most: is no positive number"),
    "no position": (lambda g: _page(g).pop("after"), "expected"),
    "a position without a column of the order": (
        lambda g: _page(g, "list_chosen", "task")["after"].pop("task"),
        "list_chosen.pages.task.after: expected",
    ),
    "an order that leaves two rows in one place": (
        lambda g: _page(g).pop("by"),
        "by and order name each column of the key of task once",
    ),
    "an order by a column that can change": (
        lambda g: _page(g).update(order=["kind"], after={"kind": {"const": ""}}),
        "by and order name each column of the key of task once",
    ),
    "a column named twice": (
        lambda g: _page(g).update(order=["task", "task"]),
        "by and order name each column of the key of task once",
    ),
    "an order that is no list": (_set("order", "task"), "by and order name each"),
    "a record that is not there": (_set("of", "nothing"), "nothing is not declared"),
    "a part with another sort": (_set("by", {"project": {"const": 1}}), "another sort"),
    "a part that can be absent": (
        _set("by", {"project": {"parameter": "after"}}),
        "can be absent, and it says which rows are read",
    ),
    "a value of the key among the others": (
        _set("where", {"task": {"const": "a"}}),
        "is of the key, so it stands under by or order",
    ),
    "a column that is not there": (
        _set("where", {"colour": {"const": "a"}}),
        "expected",
    ),
    "an opaque value to compare": (
        _set("where", {"about": {"const": "a"}}),
        "an opaque value is not compared",
    ),
    "a value to compare that can be absent": (
        _set("where", {"kind": {"parameter": "after"}}),
        "can be absent, and it says which rows are read",
    ),
    "no value of a set": (
        _set("where", {"state": {"one_of": []}}),
        "no different values",
    ),
    "a value of a set twice": (
        _set("where", {"state": {"one_of": ["a", "a"]}}),
        "no different values",
    ),
    "a value of a set with another sort": (
        _set("where", {"state": {"one_of": ["a", 1]}}),
        "no different values",
    ),
    "a number no column holds": (
        _set("where", {"turns": {"one_of": [2**63]}}),
        "no different values",
    ),
    "a text that is no plain one": (
        _set("where", {"state": {"one_of": ["a\0"]}}),
        "no different values",
    ),
    "a set that is one text": (
        _set("where", {"state": {"one_of": {"parameter": "project"}}}),
        "one_of is a list, or an opaque value that is always there",
    ),
    "a size that is a text": (
        _set("limit", {"parameter": "project"}),
        "is no number that is always there",
    ),
    "a size that can be absent": (
        lambda g: g.called["list_open"]["parameters"][3].update(optional=True),
        "is no number that is always there",
    ),
    "a set that can be absent": (
        lambda g: g.called["list_chosen"]["parameters"][2].update(optional=True),
        "one_of is a list, or an opaque value that is always there",
    ),
    "an entry that can be absent": (
        _set("each", {"record": ["open", "about"]}),
        "can be absent, and an entry is a value",
    ),
    "an entry made of another page": (
        lambda g: _page(g, "read_journal", "entry").update(
            each={"page": ["first", "last", "number"]}
        ),
        "reads no page first",
    ),
    "a function of the product in an entry": (
        lambda g: (
            g.store.update(functions={"f": f"{tasks.SOURCE}/q.py::f"}),
            _page(g).update(each={"query": ["f", "x"]}),
        ),
        "no function of the product is asked for a page",
    ),
    "no form of an entry": (
        lambda g: _page(g).pop("each"),
        "each is stated exactly when a field holds its rows",
    ),
    "a name that a row has": (
        lambda g: g.store["operations"]["list_open"].update(
            rows={"open": {"of": "project"}}, missing="listed"
        ),
        "a row has this name",
    ),
    "an answer that hides its end": (
        lambda g: (
            g.called["list_open"]["outcomes"][0]["fields"].__delitem__(slice(1, None)),
            [
                g.store["operations"]["list_open"]["fields"].pop(f)
                for f in ("more", "last")
            ],
        ),
        "no field says whether more follow or where it ended",
    ),
    "a part of a page that is none": (
        lambda g: g.store["operations"]["list_open"]["fields"].update(
            more={"page": ["open", "size"]}
        ),
        "a page says its rows, whether more follow, and the last of ['task']",
    ),
    "the last of a column that is not of the order": (
        lambda g: g.store["operations"]["list_open"]["fields"].update(
            last={"page": ["open", "last", "state"]}
        ),
        "the last of ['task']",
    ),
    "a last place that is needed": (
        lambda g: g.called["list_open"]["outcomes"][0]["fields"][2].update(
            optional=False
        ),
        "list_open.last: is needed, and its value can be absent",
    ),
    "a page of another operation": (
        lambda g: g.store["operations"]["read_journal"]["fields"].update(
            more={"page": ["open", "more"]}
        ),
        "reads no page open",
    ),
}


@pytest.mark.parametrize("provider", PROVIDERS)
@pytest.mark.parametrize("name", REFUSED)
def test_what_a_page_cannot_be(given, name, provider):
    change, says = REFUSED[name]
    change(given)
    with pytest.raises(pr._Problem) as refused:
        _build(given, provider)
    assert says in str(refused.value)

"""Which pages a store may be declared to answer with (docs/adr/0051).

Documents only; nothing is run. The store runs on real databases in ``tests/test_store_pages_postgres.py`` and
``tests/test_store_pages_mongodb.py``.
"""

from __future__ import annotations

import copy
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
        "open": {
            "record": "task",
            "order": ["task"],
            "most": 3,
            "position": "one_pass",
        }
    }
    assert found["read_journal"]["pages"]["entry"]["position"] == "follow"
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


def test_the_name_of_an_index_says_which_one_it_is(given):
    """A database keeps the indexes of the declaration before. None of them may have the name of another one."""

    def named() -> dict[str, str]:
        found = {}
        for line in _schema(_build(given, "mongodb")[0]):
            if '"name": "' in line:
                name = line.split('"name": "')[1].split('"')[0]
                found[name] = line
        return found

    before = named()
    _page(given)["where"]["state"]["one_of"].append("held")
    after = named()
    assert len(before) == len(after) == 3
    assert all(after[name] == before[name] for name in set(before) & set(after))
    assert len(set(before) & set(after)) == 2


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


def _set(path: str, value: Any) -> Callable[[SimpleNamespace], Any]:
    """Change one member of the page of open tasks."""
    return lambda g: _page(g).update({path: value})


def _entry(g: SimpleNamespace) -> dict[str, Any]:
    return g.store["operations"]["put_task"]["set"]["entry"]


def _another_writer(g: SimpleNamespace, **sets: Any) -> None:
    """A second operation that commits, and writes what *sets* says."""
    g.called["move_task"] = {
        **copy.deepcopy(g.called["put_task"]),
        "operation": "move_task",
    }
    g.store["operations"]["move_task"] = {
        **copy.deepcopy(g.store["operations"]["put_task"]),
        **copy.deepcopy(sets),
    }


def _counter_of_the_store(g: SimpleNamespace) -> None:
    """The number is the counter that the store itself raises, once for each commit of the tenant."""
    g.store["records"]["ledger"] = {"counter": "revision", "absent": {"revision": 0}}
    given = {"op": "add", "args": [{"record": ["ledger", "revision"]}, {"const": 1}]}
    operation = g.store["operations"]["put_task"]
    operation["rows"]["ledger"] = {"optional": True}
    operation["raises"] = ["ledger"]
    _entry(g)["number"] = given


def _numbered_by_task(g: SimpleNamespace) -> None:
    """A counter for each task of a project, and a second commit that writes all counters of a project."""
    one = {"project": {"parameter": "project"}, "task": {"const": "a"}}
    g.store["records"]["project"]["key"] = ["project", "task"]
    g.store["records"]["entry"]["key"] = ["project", "task", "number"]
    journal = g.store["operations"]["read_journal"]
    journal["rows"]["project"]["by"] = one
    for page in journal["pages"].values():
        page["by"] = one
    _another_writer(g, set={})
    g.called["move_task"]["writes"].pop(0)
    g.store["operations"]["move_task"]["every"] = {
        "project": {
            "by": {"project": {"parameter": "project"}},
            "set": {"newest": {"const": 0}},
            "most": 5,
        }
    }


def _numbered_from(g: SimpleNamespace, row: str, step: int) -> None:
    """The number is what *row* has and *step* more, and the counter gets it."""
    before = {"record": [row, "newest"], "otherwise": {"const": 0}}
    number = {"op": "add", "args": [before, {"const": step}]}
    _entry(g)["number"] = number
    g.store["operations"]["put_task"]["set"]["project"]["newest"] = number


def test_a_counter_of_every_tenant_numbers_nothing_that_is_followed(given):
    """A commit holds its own scope, and not the one that all of them read."""
    _counter_of_the_store(given)
    given.store["shared_scope"] = "everybody"
    given.store["operations"]["put_task"]["rows"]["ledger"]["shared"] = True
    with pytest.raises(pr._Problem, match="does not take entry.number from a counter"):
        _build(given, "postgresql")


def _second_counter(g: SimpleNamespace) -> None:
    """The second writer takes its numbers from a counter of its own."""
    operation = g.store["operations"]["move_task"]
    g.store["records"]["other"] = {"counter": "revision", "absent": {"revision": 0}}
    operation["rows"]["other"] = {"optional": True}
    operation["raises"] = ["other"]
    taken = {"op": "add", "args": [{"record": ["other", "revision"]}, {"const": 1}]}
    operation["set"]["entry"]["number"] = taken


@pytest.mark.parametrize("provider", PROVIDERS)
def test_a_number_of_the_counter_that_the_store_raises_can_be_followed(given, provider):
    _counter_of_the_store(given)
    _, record = _build(given, provider)
    page = record["operations"]["read_journal"]["pages"]["entry"]
    assert page["position"] == "follow"


def _numbered_in_two_parts(g: SimpleNamespace) -> None:
    """A page of the journal has the rows of a project and a task, and the counter is one for each project."""
    entry = g.store["records"]["entry"]
    entry["key"] = ["project", "task", "number"]
    journal = g.store["operations"]["read_journal"]
    for page in journal["pages"].values():
        page["by"] = {"project": {"parameter": "project"}, "task": {"const": "a"}}


def _the_other_way_round(g: SimpleNamespace) -> None:
    """A second writer finds the counter by the same value, and writes it in the other column of the entry."""
    _numbered_in_two_parts(g)
    _another_writer(g)
    g.store["operations"]["move_task"]["set"]["entry"] |= {
        "project": {"parameter": "task"},
        "task": {"parameter": "project"},
    }


def _alike_in_one_part(g: SimpleNamespace, alike: bool = False) -> None:
    """The key of the counter has two columns. Both writers find the first alike, and the second only if *alike*."""
    g.store["records"]["project"]["key"] = ["project", "task"]
    entry = g.store["records"]["entry"]
    entry["key"] = ["project", "task", "about", "number"]
    entry["columns"]["about"] = {"sort": "string"}
    by = {"project": {"parameter": "project"}, "task": {"const": "a"}}
    journal = g.store["operations"]["read_journal"]
    journal["rows"]["project"]["by"] = by
    for page in journal["pages"].values():
        page["by"] = {**by, "about": {"const": "b"}}
    _entry(g)["about"] = {"const": "b"}
    _another_writer(g)
    if not alike:
        g.store["operations"]["move_task"]["set"]["entry"] |= {
            "task": {"const": "b"},
            "about": {"parameter": "task"},
        }


def _by_a_name_that_moves(g: SimpleNamespace, key: str = "task") -> None:
    """The counter is found by a unique column and not by its key."""
    g.store["records"]["project"] = {
        "key": [key],
        "unique": [["project"]],
        "columns": {"newest": {"sort": "int"}, "project": {"sort": "string"}},
    }
    put = g.store["operations"]["put_task"]
    put["rows"]["project"] = {"by": {"project": {"parameter": "project"}}}
    put["set"]["project"]["project"] = {"parameter": "project"}
    g.store["operations"]["read_journal"]["rows"]["project"] = {
        "by": {"project": {"parameter": "project"}},
        "optional": True,
    }


def _begins_elsewhere(g: SimpleNamespace, **absent: Any) -> None:
    """The number of the first row is 6, and the store raises its counter to 1."""
    _counter_of_the_store(g)
    g.store["records"]["ledger"]["absent"] = absent
    before = {"record": ["ledger", "revision"], "otherwise": {"const": 5}}
    _entry(g)["number"] = {"op": "add", "args": [before, {"const": 1}]}


def _steps_differ(g: SimpleNamespace) -> None:
    """Two writers of one counter that the store raises by 1, and the second one goes 3 ahead of it."""
    _counter_of_the_store(g)
    _another_writer(g)
    _, by = g.store["operations"]["move_task"]["set"]["entry"]["number"]["args"]
    by["const"] = 3


def _reads_another_counter(g: SimpleNamespace) -> None:
    """The row has the name of the counter that is raised, and is of another one."""
    _counter_of_the_store(g)
    g.store["records"]["other"] = {"counter": "revision", "absent": {"revision": 0}}
    g.store["operations"]["put_task"]["rows"]["ledger"] = {
        "of": "other",
        "optional": True,
    }


def _reads_another_row(g: SimpleNamespace) -> None:
    """The counter of one project is read, and that of another one is written."""
    rows = g.store["operations"]["put_task"]["rows"]
    rows["project"] = {"by": {"project": {"parameter": "task"}}, "optional": True}


@pytest.mark.parametrize("provider", PROVIDERS)
@pytest.mark.parametrize("parts", [1, 2])
def test_writers_that_find_the_counter_alike_can_be_followed(given, provider, parts):
    if parts == 2:
        _alike_in_one_part(given, alike=True)
    else:
        _numbered_in_two_parts(given)
        _another_writer(given)
    _, record = _build(given, provider)
    page = record["operations"]["read_journal"]["pages"]["entry"]
    assert page["position"] == "follow"


@pytest.mark.parametrize("provider", PROVIDERS)
def test_a_counter_of_a_record_that_is_written_by_its_key_can_be_followed(
    given, provider
):
    """The store raises it with each write of the project."""
    given.store["records"]["project"]["counter"] = "turns"
    turn = {"record": ["project", "turns"], "otherwise": {"const": 0}}
    _entry(given)["number"] = {"op": "add", "args": [turn, {"const": 1}]}
    _, record = _build(given, provider)
    page = record["operations"]["read_journal"]["pages"]["entry"]
    assert page["position"] == "follow"


@pytest.mark.parametrize("provider", PROVIDERS)
def test_a_counter_that_has_to_be_there_can_be_followed(given, provider):
    _begins_elsewhere(given)
    given.store["operations"]["put_task"]["rows"]["ledger"] = {}
    _, record = _build(given, provider)
    page = record["operations"]["read_journal"]["pages"]["entry"]
    assert page["position"] == "follow"


@pytest.mark.parametrize("provider", PROVIDERS)
def test_a_counter_that_says_twice_where_it_begins_can_be_followed(given, provider):
    """What `absent` says is what the row has, so `otherwise` is never asked."""
    _begins_elsewhere(given, revision=0)
    _, record = _build(given, provider)
    page = record["operations"]["read_journal"]["pages"]["entry"]
    assert page["position"] == "follow"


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
    "a limit no answer can hold": (
        _set("most", 16_000_001),
        "most: is no positive number of rows that one answer can hold",
    ),
    "a limit that is true": (_set("most", True), "most: is no positive number"),
    "no position": (lambda g: _page(g).pop("after"), "expected"),
    "a position nobody says the use of": (
        lambda g: _page(g).pop("position"),
        "expected",
    ),
    "a position of another use": (_set("position", "feed"), "is one_pass or follow"),
    "a text that is followed": (
        _set("position", "follow"),
        "only an order by one number can be followed",
    ),
    "rows that can come to be wanted, followed": (
        lambda g: (
            g.store["records"]["entry"].pop("once"),
            _page(g, "read_journal", "entry").update(where={"kind": {"const": "a"}}),
            g.store["records"]["entry"]["columns"].update(
                kind={"sort": "string", "optional": True}
            ),
        ),
        "can get a wanted value behind a position",
    ),
    "a followed number that the caller gives": (
        lambda g: (
            g.called["put_task"]["parameters"].append(
                {"name": "n", "sort": "int", "optional": False}
                | {"nullable": False, "role": "value"}
            ),
            _entry(g).update(number={"parameter": "n"}),
        ),
        "put_task does not take entry.number from a counter",
    ),
    "a followed number of a counter that stays": (
        lambda g: g.store["operations"]["put_task"]["set"]["project"].update(
            newest={"record": ["project", "newest"], "otherwise": {"const": 0}}
        ),
        "put_task does not take entry.number from a counter",
    ),
    "a followed number of a counter that is raised by nothing": (
        lambda g: _numbered_from(g, "project", 0),
        "put_task does not take entry.number from a counter",
    ),
    "a followed number of a row that another name reads": (
        lambda g: (
            g.store["operations"]["put_task"]["rows"].update(
                mine={"of": "project", "optional": True}
            ),
            _numbered_from(g, "mine", 1),
        ),
        "put_task does not take entry.number from a counter",
    ),
    "a followed number of a counter that is raised only sometimes": (
        lambda g: (
            _counter_of_the_store(g),
            g.store["operations"]["put_task"].pop("raises"),
            g.store["operations"]["put_task"].update(
                raises_when_changed={"counters": ["ledger"], "columns": ["task.state"]}
            ),
        ),
        "put_task does not take entry.number from a counter",
    ),
    "a followed number of a counter for other rows": (
        lambda g: (
            g.store["records"]["entry"].update(key=["number"]),
            _page(g, "read_journal", "entry").pop("by"),
            _page(g, "read_journal", "first").pop("by"),
        ),
        "put_task does not take entry.number from a counter of these rows",
    ),
    "a followed number of two counters": (
        lambda g: (_another_writer(g), _second_counter(g)),
        "comes from more than one counter",
    ),
    "a followed number of two rows of one counter": (
        _the_other_way_round,
        "comes from more than one counter",
    ),
    "a followed number of two rows of one counter that are alike in one column": (
        _alike_in_one_part,
        "comes from more than one counter",
    ),
    "a followed number of a counter that is found by what can change": (
        _by_a_name_that_moves,
        "put_task does not take entry.number from a counter of these rows",
    ),
    "a followed number that begins elsewhere than its counter": (
        _begins_elsewhere,
        "put_task does not take entry.number from a counter",
    ),
    "a followed number of a counter that is read for one row and raised for another": (
        _reads_another_row,
        "is not the row of project this commit is about",
    ),
    "a followed number that goes ahead of its counter": (
        _steps_differ,
        "move_task does not take entry.number from a counter",
    ),
    "a followed number of a row with the name of the counter": (
        _reads_another_counter,
        "put_task does not take entry.number from a counter",
    ),
    "a followed number of a counter that is set back": (
        lambda g: (
            _another_writer(g, set={"project": {"newest": {"const": 0}}}),
            g.called["move_task"]["writes"].__delitem__(slice(0, 1)),
        ),
        "move_task sets project.newest, which has to grow",
    ),
    "a followed number of counters that are all set back": (
        _numbered_by_task,
        "move_task sets project.newest, which has to grow",
    ),
    "a followed number that this store does not write": (
        lambda g: g.store["operations"]["put_task"]["set"].pop("entry"),
        "no operation of this store writes entry",
    ),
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

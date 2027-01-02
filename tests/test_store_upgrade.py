"""Which changes of a store only add, and what its database gets for them (docs/adr/0052).

Documents only; no script is run. The scripts run on real databases in ``tests/test_store_upgrade_postgres.py`` and
``tests/test_store_upgrade_mongodb.py``.
"""

from __future__ import annotations

import copy
from collections.abc import Callable
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
import synthetic_slot_store as sss
import synthetic_store_upgrade as upgrades
import synthetic_task_store as tasks
import test_port_realization as port_tests
import test_slot_store as slot_tests
import yaml

from l9_semantic_compiler.cli import main
from l9_semantic_compiler.passes import port_realization as pr
from l9_semantic_compiler.passes import store_upgrade as su

PROVIDERS = ("postgresql", "mongodb")


@pytest.mark.parametrize("provider", PROVIDERS)
def test_what_is_added_is_named(provider):
    found = upgrades.compared(upgrades.before(), upgrades.after(), provider)
    told = found.record()
    assert told["adds"] == {
        "records": ["note"],
        "columns": ["task.owner"],
        "commits": ["assign_task"],
        "indexes": told["adds"]["indexes"],
    }
    assert len(told["adds"]["indexes"]) == 3
    assert "indexes_that_stay_unused" not in told and "retired" not in told
    add, retire = su.scripts(found).values()
    assert found.new.digest in add and found.old.digest in add
    assert "identity assign_task [" in add
    for word in ("DROP", "TRUNCATE", "drop", "remove", "DELETE", "delete"):
        assert word not in add
    assert found.old.digest in retire


@pytest.mark.parametrize("provider", PROVIDERS)
def test_where_nothing_changes_there_is_nothing_to_run(tmp_path, provider):
    found = upgrades.compared(upgrades.after(), upgrades.after(), provider)
    assert not found.needed
    assert su.write_upgrades([found], tmp_path) == [] and not list(tmp_path.iterdir())


@pytest.mark.parametrize("provider", PROVIDERS)
def test_a_new_commit_alone_writes_what_its_identity_means(tmp_path, provider):
    """The schema stays, and so does its digest. There is no old program to keep from starting."""
    old, new = upgrades.before(), upgrades.before()
    new.called["move_task"] = {**new.called["put_task"], "operation": "move_task"}
    new.store["operations"]["move_task"] = new.store["operations"]["put_task"]
    found = upgrades.compared(old, new, provider)
    assert found.old.digest == found.new.digest and found.needed
    (name,) = su.write_upgrades([found], tmp_path)
    assert "identity move_task" in (tmp_path / name).read_text()


@pytest.mark.parametrize("provider", PROVIDERS)
def test_an_index_nobody_needs_any_more_stays_and_is_named(provider):
    old, new = upgrades.after(), upgrades.after()
    where = new.store["operations"]["list_open"]["pages"]["open"]["where"]
    where["state"]["one_of"].append("held")
    found = upgrades.compared(old, new, provider)
    (left,) = found.record()["indexes_that_stay_unused"]
    assert "50%" in left and "held" not in left
    add = next(iter(su.scripts(found).values()))
    assert "No longer used, and left where it is" in add


@pytest.mark.parametrize("provider", PROVIDERS)
def test_what_the_old_program_does_not_write_is_told(provider):
    old, new = upgrades.before(), upgrades.after()
    new.called["put_task"] = {
        **copy.deepcopy(new.called["assign_task"]),
        "operation": "put_task",
    }
    found = upgrades.compared(old, new, provider)
    assert found.record()["not_written_by_the_old_program"] == {
        "put_task": ["task.owner", "note"]
    }


@pytest.mark.parametrize("provider", PROVIDERS)
def test_a_commit_is_retired_by_its_name_and_by_no_other(provider):
    old, new = upgrades.after(), upgrades.retired()
    (problem,) = upgrades.refusal(old, new, provider)
    assert "assign_task: is gone" in problem and "--retired assign_task" in problem
    assert upgrades.refusal(old, new, provider, "assign_*")
    found = upgrades.compared(old, new, provider, "assign_task")
    assert found.retired == ["assign_task"]
    (problem,) = upgrades.refusal(old, upgrades.after(), provider, "assign_task")
    assert (
        "are no commits of the old declaration that the new one leaves out" in problem
    )


Change = Callable[[SimpleNamespace], Any]


def _record(name: str, **more: Any) -> Change:
    return lambda g: g.store["records"][name].update(more)


def _columns(name: str, **more: Any) -> Change:
    return lambda g: g.store["records"][name].setdefault("columns", {}).update(more)


def _field(g: SimpleNamespace, name: str) -> dict[str, Any]:
    (found,) = (
        f for f in g.called["put_task"]["writes"][0]["fields"] if f["name"] == name
    )
    return found


REFUSED: dict[str, tuple[Change, str]] = {
    "another database": (
        lambda g: g.store.update(database_schema="example_more"),
        "database_schema: was example_tasks and is example_more",
    ),
    "a record that is gone": (
        lambda g: (
            g.store["records"].pop("entry"),
            g.store["operations"]["put_task"]["set"].pop("entry"),
        ),
        "records.entry: is gone, and its rows are not",
    ),
    "another key": (
        lambda g: (
            g.store["records"]["task"].update(key=["task"]),
            _columns("task", project={"sort": "string"})(g),
            g.store["operations"]["put_task"]["set"].update(
                task={"project": {"parameter": "project"}}
            ),
        ),
        "records.task.key: was ['project', 'task'] and is ['task']",
    ),
    "a counter": (_record("project", counter="turns"), "records.project.counter"),
    "a counter that is gone": (_record("task", counter=None), "records.task.counter"),
    "rows that may change now": (
        lambda g: g.store["records"]["entry"].pop("once"),
        "records.entry.once",
    ),
    "a key that counts for every tenant": (
        _record("entry", exclusive=True),
        "records.entry.exclusive",
    ),
    "another value for a row that is not there": (
        _record("task", absent={"turns": 5}),
        "records.task.absent",
    ),
    "another unique": (_record("entry", unique=[["number"]]), "records.entry.unique"),
    "a needed column": (
        lambda g: (
            _columns("task", owner={"sort": "string"})(g),
            g.store["operations"]["put_task"]["set"].update(
                task={"owner": {"parameter": "project"}}
            ),
        ),
        "records.task.owner: is new and needed",
    ),
    "another sort": (
        lambda g: _field(g, "kind").update(sort="opaque"),
        "records.task.kind: was string and is opaque",
    ),
    "a column that may be missing now": (
        lambda g: _field(g, "kind").update(optional=True),
        "records.task.kind: was needed and is optional",
    ),
    "a column that is needed now": (
        lambda g: _field(g, "about").update(optional=False),
        "records.task.about: was optional and is needed",
    ),
    "a column that is gone": (
        lambda g: g.called["put_task"]["writes"][0]["fields"].pop(),
        "records.task.about: is gone",
    ),
    "an identity that counts within something else": (
        lambda g: g.store["operations"]["put_task"].update(identity_within=["project"]),
        "put_task: what its identity counts within was",
    ),
    "a commit with another name": (
        lambda g: (
            g.called.update(
                keep_task={**g.called.pop("put_task"), "operation": "keep_task"}
            ),
            g.store["operations"].update(
                keep_task=g.store["operations"].pop("put_task")
            ),
        ),
        "put_task: is gone. If it has another name now, its used identities would count as new",
    ),
    "a commit that compares what a repeat says": (
        lambda g: (
            g.store["operations"]["put_task"].update(
                identity_says={
                    "values": {"kind": {"parameter": "project"}},
                    "otherwise": "differs",
                },
                not_committed="aborted",
            ),
            g.called["put_task"]["outcomes"].append(
                {"outcome": "differs", "class": "not_committed", "fields": []}
            ),
        ),
        "receipts hold more than the answer now",
    ),
}


@pytest.mark.parametrize("provider", PROVIDERS)
@pytest.mark.parametrize("name", REFUSED)
def test_what_does_not_only_add_is_refused(name, provider):
    change, says = REFUSED[name]
    new = upgrades.before()
    change(new)
    problems = upgrades.refusal(upgrades.before(), new, provider)
    assert any(says in p for p in problems), problems


def test_another_provider_is_another_database():
    given = upgrades.before()
    with pytest.raises(su.InvalidSpec) as refused:
        su.compare(
            tasks.PORT,
            upgrades.lowered(given, "postgresql"),
            upgrades.lowered(given, "mongodb"),
        )
    assert "provider_binding_ref" in refused.value.diagnostics["problems"][0]


def _shared(given: SimpleNamespace, read: bool) -> SimpleNamespace:
    given.store["shared_scope"] = "everybody"
    if read:
        given.called["look"] = {
            **given.called["put_task"],
            **{"operation": "look", "class": "read", "writes": []},
            "parameters": [
                p
                for p in given.called["put_task"]["parameters"]
                if p["role"] == "value"
            ],
            "outcomes": [
                {
                    "outcome": "seen",
                    "class": "returned",
                    "fields": [tasks._maybe("newest", "int")],
                }
            ],
        }
        given.store["operations"]["look"] = {
            "rows": {"project": {"shared": True, "optional": True}},
            "found": "seen",
            "fields": {"newest": {"record": ["project", "newest"]}},
        }
    return given


def test_rows_written_for_one_scope_are_not_opened_to_all():
    old, new = _shared(upgrades.before(), False), _shared(upgrades.before(), True)
    (problem,) = upgrades.refusal(old, new, "postgresql")
    assert "['project'] can be read by every scope now" in problem


# ── a store whose receipts say more than the answer ──────────────────────────


def _slot_store(change: Change | None = None) -> su.LoweredStore:
    given = SimpleNamespace(
        store=copy.deepcopy(sss.STORE), contracts=slot_tests._contracts()
    )
    if change is not None:
        change(given)
    called = pr._port_operations(given.contracts, sss.PORT)
    return pr.lower_store(given.store, called)


@pytest.mark.parametrize("name", slot_tests._meant_otherwise())
def test_receipts_that_are_there_keep_their_meaning(name):
    """Every change under which a used identity would count as new, or a repeat as another request."""
    changed = _slot_store(slot_tests._meant_otherwise()[name])
    with pytest.raises(su.InvalidSpec) as refused:
        su.compare(sss.PORT, _slot_store(), changed)
    assert refused.value.diagnostics["problems"]


def _differs(change: Callable[[Any, Any], Any], variant: str = "plain") -> list[str]:
    """What the store of slots is refused with after *change* of its declaration and of what it is called with."""
    lowered = []
    for changed in (False, True):
        store, contracts = (
            copy.deepcopy(sss.VARIANTS[variant]),
            slot_tests._contracts(),
        )
        if variant == "kept":
            sss._with_budget(contracts[0])
        called = pr._port_operations(contracts, sss.PORT)
        if changed:
            store, called = copy.deepcopy((store, called))
            change(store["operations"], called)
        lowered.append(pr.lower_store(store, called))
    try:
        su.compare(sss.PORT, *lowered)
    except su.InvalidSpec as refused:
        return list(refused.diagnostics["problems"])
    return []


def test_a_new_commit_joins_an_identity_space_only_as_it_is():
    def joins(operations: Any, called: Any, identity: str = "operation_id") -> None:
        operations["commit_third"] = operations["commit_refusal"]
        third = called["commit_third"] = copy.deepcopy(called["commit_refusal"])
        third["operation"] = "commit_third"
        for parameter in third["parameters"]:
            if parameter["role"] == "identity":
                parameter["name"] = identity

    assert _differs(joins) == []
    (problem,) = _differs(lambda o, c: joins(o, c, "another_id"))
    assert "under operations lie receipts that count within" in problem


def test_a_refusal_that_was_kept_is_kept():
    def forgets(operations: Any, called: Any) -> None:
        (refused,) = operations["commit_revision"]["refused"]
        del refused["kept"]
        other = called["commit_refusal"]
        other["outcomes"] = [
            o for o in other["outcomes"] if o["outcome"] != "revision_moved"
        ]

    (problem,) = _differs(forgets, "kept")
    assert "were ['revision_moved'] and are []" in problem


def test_a_receipt_keeps_what_it_holds():
    def holds_more(operations: Any, called: Any) -> None:
        for name in ("commit_revision", "commit_refusal"):
            operations[name]["answer"] = {
                **operations[name]["answer"],
                "more": {"const": "x"},
            }
            for outcome in called[name]["outcomes"]:
                if outcome["class"] == "already_applied":
                    outcome["fields"] = [
                        *outcome["fields"],
                        tasks._maybe("more", "string"),
                    ]

    assert "operations: a receipt holds other values now" in _differs(holds_more)


def _renamed_scope(given: SimpleNamespace) -> SimpleNamespace:
    given.store["scope"] = "owner_ref"
    for operation in given.called.values():
        for parameter in operation["parameters"]:
            if parameter["name"] == "tenant":
                parameter["name"] = "owner_ref"
    return given


@pytest.mark.parametrize("provider", PROVIDERS)
def test_the_scope_and_the_shared_scope_stay(provider):
    old = upgrades.before()
    problems = upgrades.refusal(old, _renamed_scope(upgrades.before()), provider)
    assert "scope: was tenant and is owner_ref" in problems[0]
    if provider == "postgresql":  # the other provider has no shared scope
        (problem,) = upgrades.refusal(old, _shared(upgrades.before(), False), provider)
        assert "shared_scope: was None and is everybody" in problem


# ── a number that is followed, and the program that wrote it ─────────────────


def _tally(given: SimpleNamespace, numbered: bool) -> SimpleNamespace:
    """A second counter of each project. *numbered*: the entries have their number from it."""
    put = given.store["operations"]["put_task"]
    given.store["records"]["tally"] = {
        "key": ["project"],
        "columns": {"count": {"sort": "int"}},
    }
    count = {
        "op": "add",
        "args": [
            {"record": ["tally", "count"], "otherwise": {"const": 0}},
            {"const": 1},
        ],
    }
    put["rows"] = {**put["rows"], "tally": {"optional": True}}
    put["set"]["tally"] = {"count": count}
    if numbered:
        put["set"]["entry"] = {**put["set"]["entry"], "number": count}
    return given


def _follows() -> SimpleNamespace:
    given = upgrades.before()
    after = upgrades.after(follow=True)
    given.called["read_journal"] = after.called["read_journal"]
    given.store["operations"]["read_journal"] = after.store["operations"][
        "read_journal"
    ]
    return given


def test_what_is_followed_was_numbered_alike_by_the_old_program():
    alike = _tally(upgrades.before(), False), _tally(_follows(), False)
    assert upgrades.refusal(*alike, "postgresql") == []
    other = _tally(upgrades.before(), True), _tally(_follows(), False)
    (problem,) = upgrades.refusal(*other, "postgresql")
    assert "entry.number had another counter (in the declaration that runs now)" in (
        problem
    )


def test_the_old_program_found_the_counter_by_the_same_columns():
    """Otherwise the rows of one page were numbered by one row of it before, and by another one now."""
    old, new = upgrades.before(), _follows()
    for given in (old, new):
        given.store["records"]["entry"]["key"] = ["project", "task", "number"]
    for page in new.store["operations"]["read_journal"]["pages"].values():
        page["by"] = {"project": {"parameter": "project"}, "task": {"const": "a"}}
    assert upgrades.refusal(old, new, "postgresql") == []
    put = old.store["operations"]["put_task"]
    put["set"]["entry"] = {
        **put["set"]["entry"],
        "project": {"parameter": "task"},
        "task": {"parameter": "project"},
    }
    (problem,) = upgrades.refusal(old, new, "postgresql")
    assert "entry.number had another counter" in problem


def test_what_the_old_program_numbers_freely_is_not_followed():
    old = upgrades.before()
    number = {"parameter": "number"}
    put = old.store["operations"]["put_task"]
    put["set"]["entry"] = {**put["set"]["entry"], "number": number}
    old.called["put_task"]["parameters"].append(
        tasks._slot("number", "int", role="value")
    )
    (problem,) = upgrades.refusal(old, _follows(), "postgresql")
    assert "(in the declaration that runs now)" in problem


def test_nothing_is_followed_in_a_mongodb_that_has_rows():
    (problem,) = upgrades.refusal(upgrades.before(), _follows(), "mongodb")
    assert "nothing asks a MongoDB" in problem


# ── the command ──────────────────────────────────────────────────────────────


@pytest.fixture
def roots(tmp_path: Path) -> tuple[port_tests.Product, port_tests.Product]:
    """A product as it runs now, and the one that is to replace it."""
    found = port_tests.Product(tmp_path / "old"), port_tests.Product(tmp_path / "new")
    for product in found:
        _write(product)
    return found


def _write(product: port_tests.Product) -> None:
    product.compile()
    for name, document in (
        ("product-topology", product.topology),
        ("repository-spec", product.repository),
    ):
        (product.root / f"{name}.yaml").write_text(yaml.safe_dump(document))


def _run(roots: Any, out: Path, *more: str) -> tuple[int, list[str]]:
    old, new = (str(p.root) for p in roots)
    command = ["store-upgrade", "--deployed-root", old, "--source-root", new]
    code = main([*command, "--output-dir", str(out), *more])
    return code, sorted(p.name for p in out.glob("*"))


def test_the_command_writes_both_scripts_and_says_what_they_add(
    roots, tmp_path, capsys
):
    out = tmp_path / "out"
    assert _run(roots, out) == (0, [])
    assert "nothing_to_run" in capsys.readouterr().out
    register = port_tests._register(roots[1])
    register["records"]["spare"] = {
        "key": ["name"],
        "columns": {"name": {"sort": "string"}},
    }
    _write(roots[1])
    code, files = _run(roots, out)
    space = register["database_schema"]
    assert (code, files) == (
        0,
        [f"{space}.1-add.sql", f"{space}.2-retire-old-program.sql"],
    )
    report = yaml.safe_load(capsys.readouterr().out)
    assert report["files"] == files
    assert report["stores"][0]["adds"]["records"] == ["spare"]


def test_the_command_refuses_and_writes_nothing(roots, tmp_path, capsys):
    out = tmp_path / "out"
    port_tests._register(roots[1])["database_schema"] = "another"
    _write(roots[1])
    assert _run(roots, out) == (2, [])
    report = yaml.safe_load(capsys.readouterr().out)
    (problem,) = report["diagnostics"]["problems"]
    assert "the data lies under the old one" in problem
    roots[1].documents.clear()
    roots[1].documents.update(copy.deepcopy(roots[0].documents))
    _write(roots[1])
    assert _run(roots, out, "--retired", "commit_nothing") == (2, [])
    assert "commit_nothing" in capsys.readouterr().out

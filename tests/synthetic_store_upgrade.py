"""The store of ``tests/synthetic_task_store.py`` before and after its declaration adds something (docs/adr/0052).

``before`` has the tasks and the journal, and one commit. ``after`` has everything else: the pages, a column of the
tasks, a record of notes, and a second commit that writes both.
"""

from __future__ import annotations

import copy
from types import SimpleNamespace
from typing import Any

import synthetic_task_store as tasks

from l9_semantic_compiler.passes import port_realization as pr
from l9_semantic_compiler.passes import store_upgrade as su

READS = ("list_open", "list_chosen", "read_journal")


def after(follow: bool = False) -> SimpleNamespace:
    """The new declaration and the operations its port is called with."""
    store, called = copy.deepcopy(tasks.STORE), tasks.operations()
    journal = store["operations"]["read_journal"]["pages"]["entry"]
    journal["position"] = "follow" if follow else "one_pass"
    assign = copy.deepcopy(called["put_task"])
    assign["operation"] = "assign_task"
    owner = tasks._slot("owner", "string", optional=True)
    assign["writes"][0]["fields"].append(owner)
    assign["writes"].insert(
        1, {"record": "note", "fields": [tasks._slot("text", "string")]}
    )
    called["assign_task"] = assign
    store["records"]["note"] = {"key": ["project", "task"]}
    store["operations"]["assign_task"] = copy.deepcopy(store["operations"]["put_task"])
    each = store["operations"]["list_open"]["pages"]["open"]["each"]["make"]
    each["owner"] = {"record": ["open", "owner"]}
    return SimpleNamespace(store=store, called=called)


def retired() -> SimpleNamespace:
    """``after`` without its second commit, and with one index more. What that commit wrote stays declared."""
    given = after()
    del given.store["operations"]["assign_task"], given.called["assign_task"]
    records = given.store["records"]
    records["note"]["columns"] = {"text": {"sort": "string"}}
    records["task"]["columns"] = {"owner": {"sort": "string", "optional": True}}
    chosen = given.store["operations"]["list_chosen"]["pages"]["task"]
    chosen["where"]["owner"] = {"one_of": ["ann", "bob"]}
    return given


def before() -> SimpleNamespace:
    """What runs now: a store with the tasks and the journal, and nothing that lists them."""
    store, called = copy.deepcopy(tasks.STORE), tasks.operations()
    for name in READS:
        del store["operations"][name], called[name]
    return SimpleNamespace(store=store, called=called)


def lowered(given: SimpleNamespace, provider: str) -> pr.LoweredStore:
    return pr.lower_store(
        {**given.store, "provider_binding_ref": f"l9.binding/provider/{provider}@1"},
        given.called,
    )


def compared(
    old: SimpleNamespace, new: SimpleNamespace, provider: str, *retired: str
) -> su.Upgrade:
    return su.compare(
        tasks.PORT, lowered(old, provider), lowered(new, provider), retired
    )


def refusal(
    old: SimpleNamespace, new: SimpleNamespace, provider: str, *retired: str
) -> list[Any]:
    """The problems it is refused with. None when it is not."""
    try:
        compared(old, new, provider, *retired)
    except su.InvalidSpec as exc:
        return list(exc.diagnostics["problems"])
    return []

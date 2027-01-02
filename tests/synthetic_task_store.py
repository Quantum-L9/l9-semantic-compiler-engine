"""A synthetic store whose reads answer with pages (docs/adr/0051).

``example.tasks``: a project has tasks that are open or done, and a journal that says what happened to them. The port
operations are written as ``port_realization._port_operations`` gives them, so that a probe can call the store itself.
Nothing names a real product.
"""

from __future__ import annotations

import copy
from pathlib import Path
from typing import Any

from l9_semantic_compiler.passes import port_realization as pr

PORT = "example.port/task-store"
SOURCE = "src/example_tasks"
STORE_FILE = f"{SOURCE}/task_store.py"


def _slot(name: str, sort: str, **more: Any) -> dict[str, Any]:
    return {"name": name, "sort": sort, "optional": False, "nullable": False, **more}


def _maybe(name: str, sort: str) -> dict[str, Any]:
    return _slot(name, sort, optional=True)


def _read(
    name: str, parameters: list[dict[str, Any]], fields: list[dict[str, Any]]
) -> dict[str, Any]:
    return {
        "operation": name,
        "class": "read",
        "parameters": [
            {**p, "role": "value"} for p in [_slot("tenant", "string"), *parameters]
        ],
        "writes": [],
        "outcomes": [
            {"outcome": "listed", "class": "returned", "fields": fields},
            {"outcome": "unavailable", "class": "unavailable", "fields": []},
        ],
    }


def operations() -> dict[str, dict[str, Any]]:
    """What the port is called with."""
    page = [_slot("found", "opaque"), _slot("more", "bool")]
    found = [
        {
            "operation": "put_task",
            "class": "commit",
            "parameters": [
                _slot("tenant", "string", role="value"),
                _slot("operation_id", "string", role="identity"),
                _slot("project", "string", role="value"),
                _slot("task", "string", role="value"),
            ],
            "writes": [
                {
                    "record": "task",
                    "fields": [
                        _slot("state", "string"),
                        _slot("kind", "string"),
                        _maybe("about", "opaque"),
                    ],
                },
                {"record": "receipt", "fields": [_slot("body", "opaque")]},
            ],
            "outcomes": [
                {"outcome": "committed", "class": "committed", "fields": []},
                {"outcome": "known", "class": "already_applied", "fields": []},
                {"outcome": "aborted", "class": "not_committed", "fields": []},
                {"outcome": "undecided", "class": "unknown", "fields": []},
            ],
        },
        _read(
            "list_open",
            [
                _slot("project", "string"),
                _maybe("after", "string"),
                _slot("limit", "int"),
            ],
            [*page, _maybe("last", "string")],
        ),
        _read(
            "list_chosen",
            [
                _slot("state", "string"),
                _slot("kinds", "opaque"),
                _maybe("after_project", "string"),
                _maybe("after_task", "string"),
            ],
            [*page, _maybe("last_project", "string"), _maybe("last_task", "string")],
        ),
        _read(
            "read_journal",
            [_slot("project", "string"), _slot("after", "int"), _slot("limit", "int")],
            [
                *page,
                _slot("last", "int"),
                _slot("newest", "int"),
                _maybe("oldest", "int"),
            ],
        ),
    ]
    return {o["operation"]: o for o in found}


_NEXT = {
    "op": "add",
    "args": [
        {"record": ["project", "newest"], "otherwise": {"const": 0}},
        {"const": 1},
    ],
}
STORE: dict[str, Any] = {
    "schema": "l9.record-store/v1",
    "port_ref": PORT,
    "implementation_ref": f"{STORE_FILE}::TaskStore",
    "provider_binding_ref": "l9.binding/provider/postgresql@1",
    "database_schema": "example_tasks",
    "scope": "tenant",
    "records": {
        "task": {"key": ["project", "task"], "counter": "turns"},
        "project": {"key": ["project"], "columns": {"newest": {"sort": "int"}}},
        "entry": {
            "key": ["project", "number"],
            "once": True,
            "columns": {"number": {"sort": "int"}, "says": {"sort": "opaque"}},
        },
    },
    "operations": {
        "put_task": {
            "set": {
                "project": {"newest": _NEXT},
                "entry": {
                    "number": _NEXT,
                    "says": {
                        "make": {
                            "number": _NEXT,
                            "task": {"parameter": "task"},
                            "state": {"written": ["task", "state"]},
                        }
                    },
                },
            },
            "rows": {"project": {"optional": True}},
            "interrupted": "aborted",
        },
        "list_open": {
            "pages": {
                "open": {
                    "of": "task",
                    "by": {"project": {"parameter": "project"}},
                    "where": {"state": {"one_of": ["new", "it's 50%"]}},
                    "order": ["task"],
                    "position": "one_pass",
                    "after": {"task": {"parameter": "after"}},
                    "limit": {"parameter": "limit"},
                    "most": 3,
                    "each": {
                        "make": {
                            "task": {"record": ["open", "task"]},
                            "state": {"record": ["open", "state"]},
                            "about": {"record": ["open", "about"]},
                            "turns": {"record": ["open", "turns"]},
                        }
                    },
                }
            },
            "found": "listed",
            "fields": {
                "found": {"page": ["open", "rows"]},
                "more": {"page": ["open", "more"]},
                "last": {"page": ["open", "last", "task"]},
            },
        },
        "list_chosen": {
            "pages": {
                "task": {
                    "where": {
                        "state": {"parameter": "state"},
                        "kind": {"one_of": {"parameter": "kinds"}},
                    },
                    "order": ["project", "task"],
                    "position": "one_pass",
                    "after": {
                        "project": {"parameter": "after_project"},
                        "task": {"parameter": "after_task"},
                    },
                    "most": 4,
                    "each": {"record": ["task", "task"]},
                }
            },
            "found": "listed",
            "fields": {
                "found": {"page": ["task", "rows"]},
                "more": {"page": ["task", "more"]},
                "last_project": {"page": ["task", "last", "project"]},
                "last_task": {"page": ["task", "last", "task"]},
            },
        },
        "read_journal": {
            "rows": {"project": {"optional": True}},
            "pages": {
                "entry": {
                    "by": {"project": {"parameter": "project"}},
                    "order": ["number"],
                    "position": "follow",
                    "after": {"number": {"parameter": "after"}},
                    "limit": {"parameter": "limit"},
                    "most": 1000,
                    "each": {"record": ["entry", "says"]},
                },
                "first": {
                    "of": "entry",
                    "by": {"project": {"parameter": "project"}},
                    "order": ["number"],
                    "position": "one_pass",
                    "after": {"number": {"const": 0}},
                    "most": 1,
                },
            },
            "found": "listed",
            "fields": {
                "found": {"page": ["entry", "rows"]},
                "more": {"page": ["entry", "more"]},
                "last": {
                    "page": ["entry", "last", "number"],
                    "otherwise": {"parameter": "after"},
                },
                "newest": {"record": ["project", "newest"], "otherwise": {"const": 0}},
                "oldest": {"page": ["first", "last", "number"]},
            },
        },
    },
}


def build(
    store: dict[str, Any], called: dict[str, dict[str, Any]], provider: str
) -> tuple[dict[str, bytes], dict[str, Any]]:
    """The generated files, by path, and what the manifest says of them."""
    declared = {**store, "provider_binding_ref": f"l9.binding/provider/{provider}@1"}
    return pr._record_store(declared, called, "")


def write(root: Path, provider: str) -> None:
    for path, raw in build(copy.deepcopy(STORE), operations(), provider)[0].items():
        (root / path).parent.mkdir(parents=True, exist_ok=True)
        (root / path).write_bytes(raw)
    (root / SOURCE / "__init__.py").write_text("")

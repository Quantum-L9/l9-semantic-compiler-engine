"""A synthetic store for what one commit can answer and write at once (docs/adr/0050).

``example.shelves``: a shelf gives its next number to whoever asks, and a commit changes every book of a shelf. The port
operations are written as ``port_realization._port_operations`` gives them, so that a probe can call the store itself.
Nothing names a real product.
"""

from __future__ import annotations

import copy
from pathlib import Path
from typing import Any

from l9_semantic_compiler.passes import port_realization as pr

PORT = "example.port/shelf-store"
SOURCE = "src/example_shelves"
# The most a commit may be allowed: the servers of both probes count up to it.
MOST_ROWS = pr._MOST_ROWS
STORE_FILE = f"{SOURCE}/shelf_store.py"
QUERIES = '''"""What a book is called on its back: the product's own rule."""


async def back(reader, parameters, rows, written, settings):
    about = parameters["about"]
    return {"text": about["back"]} if "back" in about else {}
'''


def _slot(name: str, sort: str, **more: Any) -> dict[str, Any]:
    return {"name": name, "sort": sort, "optional": False, "nullable": False, **more}


def _commit(
    name: str,
    parameters: list[dict[str, Any]],
    writes: list[dict[str, Any]],
    answers: list[dict[str, Any]],
    refuses: tuple[str, ...] = (),
) -> dict[str, Any]:
    none = [
        {"outcome": o, "class": "not_committed", "fields": []}
        for o in (*refuses, "aborted")
    ]
    return {
        "operation": name,
        "class": "commit",
        "parameters": [
            _slot("tenant", "string", role="value"),
            _slot("operation_id", "string", role="identity"),
            _slot("shelf", "string", role="value"),
            *parameters,
        ],
        "writes": [
            *writes,
            {"record": "receipt", "fields": [_slot("body", "opaque")]},
        ],
        "outcomes": [
            {
                "outcome": "committed",
                "class": "committed",
                "fields": copy.deepcopy(answers),
            },
            {
                "outcome": "known",
                "class": "already_applied",
                "fields": [*copy.deepcopy(answers), _slot("body", "opaque")],
            },
            *none,
            {"outcome": "undecided", "class": "unknown", "fields": []},
        ],
    }


def operations() -> dict[str, dict[str, Any]]:
    """What the port is called with."""
    note = [{"record": "shelf", "fields": [_slot("note", "string")]}]
    found = [
        _commit(
            "add_book",
            [
                _slot("title", "string", role="value"),
                _slot("about", "opaque", role="value"),
            ],
            [{"record": "shelf", "fields": [_slot("note", "string")]}],
            [
                _slot("number", "int"),
                _slot("back", "string"),
                {**_slot("hint", "string"), "optional": True},
            ],
        ),
        _commit(
            "clear_shelf",
            [_slot("mark", "string", role="value")],
            note,
            [_slot("books", "int")],
            ("empty", "too_full"),
        ),
        _commit(
            "dust_shelf",
            [_slot("words", "opaque", role="value")],
            note,
            [_slot("books", "int")],
            ("too_full",),
        ),
    ]
    return {o["operation"]: o for o in found}


STORE: dict[str, Any] = {
    "schema": "l9.record-store/v1",
    "port_ref": PORT,
    "implementation_ref": f"{STORE_FILE}::ShelfStore",
    "provider_binding_ref": "l9.binding/provider/postgresql@1",
    "database_schema": "example_shelves",
    "scope": "tenant",
    "functions": {"back": f"{SOURCE}/shelf_queries.py::back"},
    "records": {
        "shelf": {
            "key": ["shelf"],
            "columns": {"last": {"sort": "int"}},
        },
        "book": {
            "key": ["shelf", "number"],
            "counter": "turns",
            "columns": {
                "number": {"sort": "int"},
                "title": {"sort": "string"},
                "about": {"sort": "opaque", "optional": True},
                "mark": {"sort": "string", "optional": True},
                "dusted_at": {"sort": "int", "optional": True},
            },
        },
    },
    "operations": {
        "add_book": {
            "rows": {"shelf": {"optional": True}},
            "set": {
                "shelf": {
                    "last": {
                        "op": "add",
                        "args": [
                            {"record": ["shelf", "last"], "otherwise": {"const": 0}},
                            {"const": 1},
                        ],
                    }
                },
                "book": {
                    "number": {
                        "op": "add",
                        "args": [
                            {"record": ["shelf", "last"], "otherwise": {"const": 0}},
                            {"const": 1},
                        ],
                    },
                    "title": {"parameter": "title"},
                    "about": {"parameter": "about"},
                },
            },
            "committed": {
                "number": {
                    "op": "add",
                    "args": [
                        {"record": ["shelf", "last"], "otherwise": {"const": 0}},
                        {"const": 1},
                    ],
                },
                "back": {"query": ["back", "text"]},
                "hint": {"parameter": ["about", "hint"]},
            },
            "interrupted": "aborted",
        },
        "clear_shelf": {
            "set": {
                "shelf": {
                    "last": {"record": ["shelf", "last"], "otherwise": {"const": 0}}
                }
            },
            "every": {
                "book": {
                    "by": {"shelf": {"parameter": "shelf"}},
                    "set": {"mark": {"parameter": "mark"}},
                    "clear": ["about"],
                    "most": 5,
                }
            },
            "committed": {"books": {"wrote": "book"}},
            "not_committed": "aborted",
            "interrupted": "aborted",
            "refused": [
                {"none": "book", "outcome": "empty", "kept": True},
                {"most": "book", "outcome": "too_full"},
            ],
        },
        "dust_shelf": {
            "set": {
                "shelf": {
                    "last": {"record": ["shelf", "last"], "otherwise": {"const": 0}}
                }
            },
            "every": {
                "book": {
                    "by": {"shelf": {"parameter": "shelf"}},
                    "set": {
                        "dusted_at": {"clock": "now"},
                        "title": {"parameter": ["words", "title"]},
                    },
                    "most": MOST_ROWS,
                    "optional": True,
                }
            },
            "committed": {"books": {"wrote": "book"}},
            "not_committed": "aborted",
            "interrupted": "aborted",
            "refused": [{"most": "book", "outcome": "too_full"}],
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
    (root / SOURCE / "shelf_queries.py").write_text(QUERIES)

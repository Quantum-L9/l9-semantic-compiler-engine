"""A declared store in MongoDB: the statements that take the place of those for PostgreSQL (docs/adr/0049).

The declaration, its checks and the commit protocol are those of every store (``passes/port_realization.py``,
``resources/record_store_core.py.txt``). Here a statement is a tuple of names, which
``resources/document_store_runtime.py.txt`` carries out. It uses only what ``l9.binding/provider/mongodb@1`` states:
transactions with snapshot reads and majority commits, a unique key, the signal of a commit without an answer, and
the server's time.

A record is one document. Its ``_id`` holds the scope and the key, so the server itself keeps them unique.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable, Mapping, Sequence
from typing import Any

from .port_realization import Provider, _Lowering, _Problem, _Record, _Typed

MONGODB = "l9.binding/provider/mongodb@1"
DOCUMENT_RUNTIME = "document_store_runtime"


class _DocumentLowering(_Lowering):
    """One record-store document, lowered to statements on documents."""

    def __init__(
        self, document: Mapping[str, Any], operations: Mapping[str, Mapping[str, Any]]
    ):
        super().__init__(document, operations)
        # The parts of a key whose rows a commit looks for. The key itself is no index for them.
        self.parts: list[tuple[str, tuple[str, ...]]] = []
        if self.shared is not None:
            raise _Problem(
                "shared_scope: a transaction of this provider cannot keep a row it only reads from changing"
            )

    def _read_receipt(self, said: Sequence[str], answer: Sequence[str]) -> Any:
        return ("receipt", tuple(said), tuple(answer))

    def _read_row(self, record: _Record, named: Sequence[str]) -> Any:
        return (
            "row",
            record.name,
            sorted(named) == sorted(record.key),
            record.exclusive,
            tuple(named),
            tuple((c, record.sort(c) == "opaque") for c in record.stored),
        )

    def _count_rows(self, record: _Record, by: Sequence[str], most: int) -> Any:
        self.parts.append((record.name, tuple(by)))
        return ("count", record.name, tuple(by), most + 1)

    def _write_rows(
        self, record: _Record, by: Sequence[str], columns: Sequence[str]
    ) -> Any:
        return ("every", record.name, tuple(by), tuple(columns), record.counter)

    def _read_page(
        self,
        record: _Record,
        compared: Sequence[str],
        sets: Sequence[tuple[str, Sequence[Any]]],
        given_sets: Sequence[str],
        order: Sequence[str],
        shown: Sequence[str],
    ) -> Any:
        columns = dict.fromkeys([*order, *shown])
        return (
            "page",
            record.name,
            tuple(compared),
            tuple((c, tuple(v)) for c, v in sets),
            tuple(given_sets),
            tuple(order),
            tuple((c, record.sort(c) == "opaque") for c in columns),
        )

    def _raise_counter(self, record: _Record, first: int) -> Any:
        return ("raise", record.name, record.counter, first)

    def _write(
        self,
        record: _Record,
        values: Mapping[str, tuple[_Typed, bool]],
        watched: Sequence[str],
    ) -> tuple[Any, ...]:
        plain = [c for c in values if c not in record.key]
        needed = {c for c, v in record.columns.items() if not v.optional}
        whole = needed <= set(values)
        if record.once and not whole:
            raise _Problem(
                f"{record.name}: {sorted(needed - set(values))} are not stated"
            )
        if not plain and not record.counter and not whole:
            raise _Problem(f"{record.name}: nothing is written")

        def sent(columns: Iterable[str]) -> list[Any]:
            return [(values[c][0].code, record.columns[c].sort) for c in columns]

        # A record that is not stated whole has to be there, and then it says its own key.
        key = (
            sent(record.key)
            if whole
            else [(("row", record.name, c), record.columns[c].sort) for c in record.key]
        )
        columns = [*record.key, *plain]
        given = [(("parameter", self.scope), "string"), *key, *sent(plain)]
        if record.counter:
            # The commit holds its scope, so the row it has read is the row it raises.
            one_more = ("add", ("row", record.name, record.counter), ("const", 1))
            first = ("const", record.absent.get(record.counter, 0) + 1)
            columns.append(record.counter)
            given.append((("else", one_more, first), "int"))
        unique = self.document["records"][record.name].get("unique", [])
        kind = "once" if record.once else "put" if whole else "change"
        return (
            record.name,
            (
                kind,
                record.name,
                tuple(record.key),
                record.exclusive,
                tuple(columns),
                tuple(c for c in columns if c in needed),
                tuple(map(tuple, unique)),
            ),
            given,
            kind == "change" or record.exclusive,
            [(c, 1 + columns.index(c)) for c in watched],
        )

    def schema(self) -> str:
        """The collections and their indexes, as a script for mongosh."""
        out = [f"db = db.getSiblingDB({json.dumps(self.document['database_schema'])});"]
        for name in ("l9_scope", "l9_receipt", *self.records):
            out.append(f"db.createCollection({json.dumps(name)});")
            held = (
                self.document["records"][name].get("unique", [])
                if name in self.records
                else []
            )
            for unique in held:
                keys = json.dumps({"scope": 1, **dict.fromkeys(unique, 1)})
                out.append(
                    f"db.getCollection({json.dumps(name)}).createIndex({keys}, {{unique: true}});"
                )
        for name, part in dict.fromkeys(self.parts):
            keys = json.dumps({"scope": 1, **dict.fromkeys(part, 1)})
            out.append(f"db.getCollection({json.dumps(name)}).createIndex({keys});")
        for index in self.page_indexes:
            keys = json.dumps({"scope": 1, **dict.fromkeys(index.columns, 1)})
            # Two of the same columns differ only in the rows they hold, so the server cannot name them. The name
            # is of what the index is, so that it means the same after the declaration has changed.
            what = json.dumps([index.columns, index.sets]).encode()
            more: dict[str, Any] = {
                "name": f"page_{hashlib.sha256(what).hexdigest()[:12]}"
            }
            if index.sets:
                only = {c: {"$in": list(v)} for c, v in index.sets}
                more["partialFilterExpression"] = only
            out.append(
                f"db.getCollection({json.dumps(index.record)}).createIndex({keys}, {json.dumps(more)});"
            )
        if self.receipts_say_more:
            # Its receipts hold more than those of a store that does not, and the two do not mix.
            out.append("// receipts hold what was said and the refusal that was kept")
            out.append(f"// {self.what_receipts_mean()}")
        columns = {
            r.name: [
                [c, r.sort(c), c in r.columns and r.columns[c].optional]
                for c in r.stored
            ]
            for r in self.records.values()
        }
        # No collection states its fields, so the digest of this script has to cover them.
        out.append(f"// {json.dumps(columns)}")
        return "\n".join(out) + "\n"

    def ready(self, digest: str) -> str:
        return "".join(
            f'db.getCollection("l9_store").insertOne({{_id: {json.dumps(text)}}});\n'
            for text in (digest, *self.identities.values())
        )


MONGODB_PROVIDER = Provider(
    "MongoDB",
    _DocumentLowering,
    DOCUMENT_RUNTIME,
    ("pymongo>=4.13",),
    tenants="kept apart by the scope in every statement of the generated store, not by the server",
)

__all__ = ["DOCUMENT_RUNTIME", "MONGODB", "MONGODB_PROVIDER"]

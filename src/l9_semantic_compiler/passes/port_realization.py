"""The source of an outbound adapter that a product declares instead of writing (docs/adr/0036).

A port contract already states a commit completely: its identity, the stored values it compares, the records
it writes and what every answer means (``l9.schema/behavior-contract@1``). A ``l9.record-store/v1`` document
adds what the port contract cannot know: the key of each record and where each field of a read comes from.
From both, this module writes the adapter for PostgreSQL: its schema with row security, its statements, and
one method for each operation.

Two smaller forms use the same route. A store that names a ``credential`` answers a sign-in port: who the
caller is comes from a verified access token, and what they may do is a record. A ``l9.unbound-port/v1``
document gives a port no provider: every call of it raises, so the calling behavior answers as if nobody had
answered.

The adapter stays product source that ``implementation_ref`` binds and Stage 14 verifies, as
``l9.binding/python-http-service@1`` requires of every adapter without a composition. So nothing here is a
target binding, and the record of it says ``compiler_owned``. What the declaration does not
determine is a function the product owns, and is named by it.
"""

from __future__ import annotations

import ast
import copy
import hashlib
import json
import re
from collections.abc import (
    Callable,
    Collection,
    Iterable,
    Iterator,
    Mapping,
    Sequence,
)
from dataclasses import dataclass, field
from importlib import resources
from pathlib import Path, PurePosixPath
from typing import Any

import yaml

from ..engine.canonical import atomic_write_if_changed_bytes, date_places
from ..engine.errors import (
    InvalidSpec,
    OutputPathForbidden,
    RevisionMismatch,
    UnquotedDate,
    UnresolvedReference,
)
from .behavior_contract import load_behavior_document
from .python_node import _assign, _docstring, _emit_module, _name, split_coordinate

REALIZATIONS = "port_realizations"
# The groups of ProductTopology `adapters` whose entries can stand behind an outbound port.
_ADAPTER_GROUPS = ("outbound", "provider", "integration")
REALIZATIONS_SCHEMA = "l9.port-realizations/v1"
RECORD_STORE_SCHEMA = "l9.record-store/v1"
UNBOUND_PORT_SCHEMA = "l9.unbound-port/v1"
AUTHORITY_STATUS = "compiler_owned"
POSTGRESQL = "l9.binding/provider/postgresql@1"
STORE_CORE = "record_store_core"
STORE_RUNTIME = "record_store_runtime"
TOKEN_RUNTIME = "access_token_runtime"
_NAME = re.compile(r"[a-z][a-z0-9_]{0,47}")
_TYPES = {"int": "bigint", "bool": "boolean", "opaque": "json"}
_RECEIPT = "receipt"
# A setting that is limited, and the sort of its value.
_LIMITED = {"one_of": "string", "least": "int"}
_STORE_REQUIRES = ["psycopg[binary,pool]>=3.2"]
# Counting stops one row after the most a commit may write, and both servers take that as a signed 64-bit number.
_MOST_ROWS = 2**63 - 2
# PyJWT judges the "crit" header since 2.12.0 (GHSA-752w-5fwx-jx9f).
_TOKEN_REQUIRES = ["PyJWT>=2.12", "cryptography"]
# l9.behavior-contract/v1 does not say what a repeat with other content is.
_IDENTITY_RULE = (
    "an identity counts within the fields an operation names, not for all callers. "
    "A repeat gets the kept answer, and its content is not compared: "
    "whoever issues the identity binds it to the content"
)

_IDENTITY_SAYS = (
    ". An operation with identity_says compares what it names there, and refuses the identity when a repeat "
    "says something else"
)


def _refuse(source: str, problems: Sequence[str]) -> InvalidSpec:
    return InvalidSpec(
        "a declared port realization does not realize its port",
        diagnostics={"document": source, "problems": list(problems)},
    )


# ── what the product's behaviors say of a port ───────────────────────────────


def _read_by_both(
    one: Mapping[str, Any], other: Mapping[str, Any]
) -> dict[str, Any] | None:
    """The read that answers two behaviors that name different fields of one outcome, or None.

    "A returned field the outcome does not declare is not read" (l9.schema/behavior-contract@1), so an answer
    with the fields of both serves each. A field both name is the same in both, but for one that only one of
    them can do without: then it is always there.
    """

    def plain(operation: Mapping[str, Any]) -> Any:
        return {
            **operation,
            "outcomes": [{**o, "fields": []} for o in operation["outcomes"]],
        }

    if one["class"] != "read" or plain(one) != plain(other):
        return None
    outcomes = []
    for first, second in zip(one["outcomes"], other["outcomes"], strict=True):
        fields = {f["name"]: f for f in first["fields"]}
        for f in second["fields"]:
            held = fields.setdefault(f["name"], f)
            if {**held, "optional": None} != {**f, "optional": None}:
                return None
            fields[f["name"]] = {**f, "optional": held["optional"] and f["optional"]}
        outcomes.append({**first, "fields": list(fields.values())})
    return {**one, "outcomes": outcomes}


def _port_operations(
    documents: Iterable[Mapping[str, Any]], port_ref: str
) -> dict[str, dict[str, Any]]:
    """Every operation the behaviors call on the port, with each enum sort as ``enum``."""
    found: dict[str, dict[str, Any]] = {}
    for document in documents:
        enums = {e["id"] for e in document["enums"]}

        def plain(entry: Mapping[str, Any], enums: set[str] = enums) -> dict[str, Any]:
            return {
                **entry,
                "sort": "enum" if entry["sort"] in enums else entry["sort"],
            }

        for port in document["ports"]:
            if port["port_ref"] != port_ref:
                continue
            for operation in port["operations"]:
                stated = {
                    **operation,
                    "parameters": [plain(p) for p in operation["parameters"]],
                    "writes": [
                        {**w, "fields": [plain(f) for f in w["fields"]]}
                        for w in operation.get("writes", [])
                    ],
                    "outcomes": [
                        {**o, "fields": [plain(f) for f in o["fields"]]}
                        for o in operation["outcomes"]
                    ],
                }
                known = found.setdefault(operation["operation"], stated)
                if known != stated:
                    both = _read_by_both(known, stated)
                    if both is not None:
                        found[operation["operation"]] = both
                        continue
                    raise InvalidSpec(
                        "two behaviors declare one port operation differently",
                        diagnostics={
                            "port_ref": port_ref,
                            "operation": operation["operation"],
                        },
                    )
    return found


# ── the declaration ──────────────────────────────────────────────────────────


@dataclass
class _Column:
    sort: str
    optional: bool = False
    # A null that is written is read back as absent. A column holds one of the two, so the product says so.
    null_is_absent: bool = False


@dataclass
class _Record:
    name: str
    key: list[str]
    counter: str | None
    once: bool
    exclusive: bool
    absent: dict[str, Any]
    columns: dict[str, _Column] = field(default_factory=dict)

    @property
    def stored(self) -> list[str]:
        counter = [self.counter] if self.counter else []
        return [*self.key, *(c for c in self.columns if c not in self.key), *counter]

    def sort(self, column: str) -> str | None:
        if column == self.counter:
            return "int"
        return self.columns[column].sort if column in self.columns else None


def _keys(
    value: Any,
    where: str,
    allowed: Collection[str],
    needed: Collection[str] = (),
) -> dict[str, Any]:
    if not isinstance(value, Mapping) or not set(needed) <= set(value) <= set(allowed):
        got = sorted(value) if isinstance(value, Mapping) else type(value).__name__
        raise _Problem(f"{where}: expected {sorted(allowed)}, got {got}")
    return dict(value)


class _Problem(Exception):
    pass


@dataclass(frozen=True)
class _PageIndex:
    """What makes the next page cost what a page costs: the columns of the key in the order of the pages, and
    only of rows with the declared values, so that a few open ones are not looked for among many that are not."""

    record: str
    columns: tuple[str, ...]
    sets: tuple[tuple[str, tuple[Any, ...]], ...]


@dataclass(frozen=True)
class _Typed:
    """A lowered expression, its sort when that is known, and whether it can have no value."""

    code: tuple[Any, ...]
    sort: str | None
    absent: bool
    # A comparison is false when a side of it has no value, so its opposite would be true of nothing.
    unsure: bool = False


_BOOLEAN_OPS = {"lt", "le", "and", "or", "not", "in"}
_TEXTS = {"string", "enum", "digest"}
# What one value of a port outcome holds at most (l9.schema/behavior-contract@1, sort opaque).
_VALUES = 16_000_000


def _reads(code: Any, *starts: tuple[Any, ...]) -> bool:
    """Whether a part of a lowered expression begins like one of *starts*."""
    if isinstance(code, Mapping):
        return any(_reads(part, *starts) for part in code.values())
    return isinstance(code, tuple) and (
        any(code[: len(start)] == start for start in starts)
        or any(_reads(part, *starts) for part in code)
    )


@dataclass
class _Written:
    """What one commit reads and writes, for the question whether a number only grows."""

    rows: dict[str, tuple[str, bool]]
    row_keys: dict[str, dict[str, Any]]
    values: dict[str, dict[str, Any]] = field(default_factory=dict)
    raised: set[str] = field(default_factory=set)
    # Columns that it writes in every row with a part of the key.
    every: set[tuple[str, str]] = field(default_factory=set)


@dataclass(frozen=True)
class _Counter:
    """The number that the rows of another record are numbered by."""

    record: str
    column: str
    # Each column of its key, and the column of those rows that says the same.
    place: tuple[tuple[str, str], ...]


def _one_more(code: Any, alias: str, column: str) -> int | None:
    """By how much *code* is more than what the row has, when it is that row's own number and a constant."""
    if not (isinstance(code, tuple) and len(code) == 3 and code[0] == "add"):
        return None
    base, step = code[1:]
    if base[0] == "else" and base[2][0] == "const":
        base = base[1]
    if base != ("row", alias, column) or step[0] != "const" or step[1] < 1:
        return None
    return int(step[1])


def _otherwise(code: Any) -> Any:
    """What such a number counts from where the row has none. None where it does not say."""
    base = code[1]
    return base[2][1] if base[0] == "else" else None


def _agree(have: str | None, want: str) -> bool:
    return have is None or have == want or want == "opaque" or {have, want} <= _TEXTS


class _Lowering:
    """One record-store document, lowered against the operations its port is called with."""

    def __init__(
        self, document: Mapping[str, Any], operations: Mapping[str, Mapping[str, Any]]
    ):
        self.document = document
        self.operations = operations
        self.problems: list[str] = []
        self.scope = str(document["scope"])
        self.shared = document.get("shared_scope")
        self.receipt = str(document.get("receipt", _RECEIPT))
        self.functions = dict(document.get("functions") or {})
        self.records: dict[str, _Record] = {}
        # Of the operation being lowered.
        self.operation: Mapping[str, Any] = {}
        self.places: dict[str, list[str]] = {}
        self.rows: dict[str, tuple[str, bool]] = {}
        # Identity space -> the sort of each column of its receipts, for the operations that read one.
        self.receipts: dict[str, dict[str, str]] = {}
        self.receipt_rows: dict[str, str] = {}
        self.counts: dict[str, dict[str, Any]] = {}
        self.queried: list[str] = []
        self.located: set[str] = set()
        # The records of which this commit writes every row with a part of the key.
        self.many: set[str] = set()
        # Page -> its record, for the fields of a read. And what every page of the store needs an index for.
        self.paged: dict[str, _Record] = {}
        self.page_indexes: list[_PageIndex] = []
        # The pages whose last place a reader keeps and comes back with, and what each commit writes.
        self.followed: list[tuple[str, str, str]] = []
        # Record and number that is followed -> the counter it comes from.
        self.counted: dict[tuple[str, str], _Counter] = {}
        self.row_keys: dict[str, dict[str, Any]] = {}
        self.many_columns: set[tuple[str, str]] = set()
        self.written_by: dict[str, _Written] = {}

    # -- records ---------------------------------------------------------------

    def declare_records(self) -> None:
        for name, raw in (self.document.get("records") or {}).items():
            where = f"records.{name}"
            body = _keys(
                raw or {},
                where,
                {"key", "counter", "columns", "absent", "once", "exclusive"},
            )
            if not _NAME.fullmatch(str(name)) or str(name).startswith("l9_"):
                raise _Problem(f"{where}: not a record name")
            record = _Record(
                name=name,
                key=[str(k) for k in body.get("key", [])],
                counter=body.get("counter"),
                once=body.get("once", False) is True,
                exclusive=body.get("exclusive", False) is True,
                absent=dict(body.get("absent") or {}),
            )
            for column, spec in (body.get("columns") or {}).items():
                spec = _keys(
                    spec,
                    f"{where}.{column}",
                    {"sort", "optional", "null_is_absent"},
                    {"sort"},
                )
                record.columns[column] = _Column(
                    spec["sort"],
                    spec.get("optional", False),
                    spec.get("null_is_absent", False) is True,
                )
            self.records[name] = record
        for operation in self.operations.values():
            for write in operation["writes"]:
                if write["record"] == self.receipt:
                    continue
                record = self._record(write["record"], operation["operation"])
                if record.once:
                    raise _Problem(
                        f"records.{record.name}: a record a commit writes cannot be kept once"
                    )
                for f in write["fields"]:
                    known = record.columns.setdefault(f["name"], _Column(f["sort"]))
                    if f["nullable"] and f["optional"] and not known.null_is_absent:
                        raise _Problem(
                            f"{write['record']}.{f['name']}: absent and null cannot be told apart"
                        )
                    if known.sort != f["sort"]:
                        raise _Problem(
                            f"{write['record']}.{f['name']}: written with two sorts"
                        )
                    known.optional = known.optional or f["optional"] or f["nullable"]
        parameters = {
            p["name"]: p["sort"]
            for o in self.operations.values()
            for p in o["parameters"]
        }
        for record in self.records.values():
            for column in record.key:
                if column not in record.columns:
                    if column not in parameters:
                        raise _Problem(
                            f"records.{record.name}: key {column} has no sort"
                        )
                    record.columns[column] = _Column(parameters[column])
                if record.columns[column].optional:
                    raise _Problem(f"records.{record.name}: key {column} can be absent")
            if record.exclusive and not (record.once and record.key):
                raise _Problem(
                    f"records.{record.name}: an exclusive record has a key and is once"
                )
            if record.counter in record.columns or (record.counter and record.once):
                raise _Problem(
                    f"records.{record.name}: its counter is written by no operation"
                )
            for column in record.stored:
                if not _NAME.fullmatch(column) or column == "scope":
                    raise _Problem(
                        f"records.{record.name}: {column} is not a column name"
                    )
            if any(record.columns[c].sort == "opaque" for c in record.key):
                raise _Problem(f"records.{record.name}: an opaque value is no key")
            for column, value in record.absent.items():
                kinds = {"int": int, "bool": bool, "opaque": object}
                sort = record.sort(column)
                if sort is None or not (
                    type(value) is kinds.get(sort, str) or sort == "opaque"
                ):
                    raise _Problem(
                        f"records.{record.name}.absent.{column}: no value of this column"
                    )
            for column, value in record.columns.items():
                if value.sort not in {"int", "bool", "opaque"} | _TEXTS:
                    raise _Problem(f"records.{record.name}.{column}: sort {value.sort}")

    def _record(self, name: Any, where: str) -> _Record:
        if name not in self.records:
            raise _Problem(f"{where}: record {name} is not declared")
        return self.records[name]

    # -- expressions -----------------------------------------------------------

    def _parameters(self) -> dict[str, Mapping[str, Any]]:
        return {p["name"]: p for p in self.operation["parameters"]}

    def expression(self, raw: Any, where: str) -> _Typed:
        if not isinstance(raw, Mapping) or not raw:
            raise _Problem(f"{where}: not an expression")
        if "otherwise" in raw:
            inner = self.expression(
                {k: v for k, v in raw.items() if k != "otherwise"}, where
            )
            other = self.expression(raw["otherwise"], where)
            if inner.sort and other.sort and not _agree(inner.sort, other.sort):
                raise _Problem(f"{where}: otherwise has another sort")
            return _Typed(
                ("else", inner.code, other.code),
                inner.sort or other.sort,
                other.absent,
                inner.unsure or other.unsure,
            )
        if "when" in raw:
            inner = self.expression(
                {k: v for k, v in raw.items() if k != "when"}, where
            )
            holds = self.holds(raw["when"], f"{where}.when")
            return _Typed(("if", holds.code, inner.code, ("absent",)), inner.sort, True)
        kinds = set(raw) - {"with", "args", "values"}
        if len(kinds) != 1:
            raise _Problem(f"{where}: exactly one kind, got {sorted(kinds)}")
        (kind,) = kinds
        lower: Callable[..., _Typed] | None = getattr(self, f"_on_{kind}", None)
        if lower is None:
            raise _Problem(f"{where}: unknown expression {kind}")
        extra = (
            set(raw)
            - {kind}
            - {"join": {"with"}, "op": {"args", "values"}}.get(kind, set())
        )
        if extra:
            raise _Problem(f"{where}: unexpected {sorted(extra)}")
        return lower(raw, where)

    def _path(self, raw: Any, where: str, least: int = 1) -> list[str]:
        path = [raw] if isinstance(raw, str) else raw
        if (
            not isinstance(path, list)
            or len(path) < least
            or not all(isinstance(p, str) and p for p in path)
        ):
            raise _Problem(f"{where}: not a path of at least {least} names")
        return path

    def _reached(
        self, sort: str | None, path: Sequence[str], absent: bool, where: str
    ) -> tuple[str | None, bool]:
        if not path:
            return sort, absent
        if sort != "opaque":
            raise _Problem(f"{where}: a member of a value of sort {sort}")
        return None, True

    def _on_parameter(self, raw: Mapping[str, Any], where: str) -> _Typed:
        name, *path = self._path(raw["parameter"], where)
        parameter = self._parameters().get(name)
        if parameter is None:
            raise _Problem(f"{where}: no parameter {name}")
        sort, absent = self._reached(
            parameter["sort"],
            path,
            parameter["optional"] or parameter["nullable"],
            where,
        )
        return _Typed(("parameter", name, *path), sort, absent)

    def _on_written(self, raw: Mapping[str, Any], where: str) -> _Typed:
        record, name, *path = self._path(raw["written"], where, 2)
        fields = {
            (w["record"], f["name"]): f
            for w in self.operation["writes"]
            for f in w["fields"]
        }
        if (record, name) not in fields:
            raise _Problem(f"{where}: the operation does not write {record}.{name}")
        entry = fields[record, name]
        sort, absent = self._reached(
            entry["sort"], path, entry["optional"] or entry["nullable"], where
        )
        return _Typed(("written", record, name, *path), sort, absent)

    def _on_record(self, raw: Mapping[str, Any], where: str) -> _Typed:
        alias, column, *path = self._path(raw["record"], where, 2)
        if alias in self.receipt_rows:
            sorts = self.receipts[self.receipt_rows[alias]]
            if column not in sorts:
                raise _Problem(f"{where}: a receipt does not hold {column}")
            # Never certain: the receipt of a refusal that was kept holds another answer.
            sort, _ = self._reached(sorts[column], path, True, where)
            return _Typed(("row", alias, column, *path), sort, True)
        if alias not in self.rows:
            raise _Problem(f"{where}: the operation reads no row {alias}")
        name, needed = self.rows[alias]
        record = self.records[name]
        sort = record.sort(column)
        if sort is None:
            raise _Problem(f"{where}: {name} has no column {column}")
        empty = column in record.columns and record.columns[column].optional
        missing = not needed and column not in record.absent
        found, absent = self._reached(sort, path, empty or missing, where)
        return _Typed(("row", alias, column, *path), found, absent)

    def _on_exists(self, raw: Mapping[str, Any], where: str) -> _Typed:
        if raw["exists"] not in self.rows and raw["exists"] not in self.receipt_rows:
            raise _Problem(f"{where}: the operation reads no row {raw['exists']}")
        return _Typed(("exists", raw["exists"]), "bool", False)

    def _on_wrote(self, raw: Mapping[str, Any], where: str) -> _Typed:
        if raw["wrote"] not in self.many:
            raise _Problem(
                f"{where}: the operation does not write every row of {raw['wrote']}"
            )
        return _Typed(("wrote", raw["wrote"]), "int", False)

    def _on_page(self, raw: Mapping[str, Any], where: str) -> _Typed:
        alias, what, *column = self._path(raw["page"], where, 2)
        if alias not in self.paged:
            raise _Problem(f"{where}: the operation reads no page {alias}")
        if what in ("rows", "more") and not column:
            return _Typed(
                ("page", alias, what), "opaque" if what == "rows" else "bool", False
            )
        place = self.places[alias]
        if what != "last" or len(column) != 1 or column[0] not in place:
            raise _Problem(
                f"{where}: a page says its rows, whether more follow, and the last of {place}"
            )
        sort = self.paged[alias].sort(column[0])
        return _Typed(("page", alias, "last", column[0]), sort, True)

    def _on_clock(self, raw: Mapping[str, Any], where: str) -> _Typed:
        if raw["clock"] != "now":
            raise _Problem(f"{where}: the clock says now")
        return _Typed(("clock",), "int", False)

    def _on_const(self, raw: Mapping[str, Any], where: str) -> _Typed:
        value = raw["const"]
        sort = {bool: "bool", int: "int", str: "string"}.get(type(value))
        if sort is None:
            raise _Problem(f"{where}: a constant is a bool, an int or a text")
        return _Typed(("const", value), sort, False)

    def _on_setting(self, raw: Mapping[str, Any], where: str) -> _Typed:
        path = raw["setting"] if isinstance(raw["setting"], list) else [raw["setting"]]
        declared: Any = self.document.get("settings") or {}
        names: list[Any] = []
        open_ended = False
        for step in path:
            if isinstance(step, str):
                if not open_ended and (
                    not isinstance(declared, Mapping) or step not in declared
                ):
                    raise _Problem(f"{where}: setting {step} is not declared")
                names.append(step)
                declared = None if open_ended else declared[step]
            else:
                names.append(self.expression(step, where).code)
                if not isinstance(declared, Mapping) or set(declared) != {"each"}:
                    raise _Problem(f"{where}: this setting is not kept for each name")
                declared, open_ended = declared["each"], False
        if isinstance(declared, Mapping):
            declared = next(
                (sort for form, sort in _LIMITED.items() if set(declared) == {form}),
                None,
            )
        sort = declared if isinstance(declared, str) else None
        return _Typed(
            ("setting", *names), sort, any(not isinstance(n, str) for n in names)
        )

    def _on_query(self, raw: Mapping[str, Any], where: str) -> _Typed:
        name, *path = self._path(raw["query"], where, 2)
        if name not in self.functions:
            raise _Problem(f"{where}: function {name} is not declared")
        if name not in self.queried:
            self.queried.append(name)
        return _Typed(("query", name, *path), None, False)

    def _on_claim(self, raw: Mapping[str, Any], where: str) -> _Typed:
        if not self.operation.get("credential"):
            raise _Problem(f"{where}: the operation presents no credential")
        path = self._path(raw["claim"], where)
        return _Typed(
            ("claim", *path), "string" if path == ["sub"] else None, path != ["sub"]
        )

    def _on_make(self, raw: Mapping[str, Any], where: str) -> _Typed:
        if not isinstance(raw["make"], Mapping):
            raise _Problem(f"{where}: make names members")
        members = {
            str(k): self.expression(v, f"{where}.{k}").code
            for k, v in raw["make"].items()
        }
        return _Typed(("make", members), "opaque", False)

    def _on_join(self, raw: Mapping[str, Any], where: str) -> _Typed:
        parts = [self.expression(p, where) for p in raw["join"]]
        return _Typed(
            ("join", str(raw.get("with", "")), *(p.code for p in parts)),
            "string",
            any(p.absent for p in parts),
        )

    def _on_op(self, raw: Mapping[str, Any], where: str) -> _Typed:
        name = raw["op"]
        args = [self.expression(a, where) for a in raw.get("args") or []]
        sorts = {
            "lt": "int",
            "le": "int",
            "add": "int",
            "and": "bool",
            "or": "bool",
            "not": "bool",
        }
        counts = {"lt": 2, "le": 2, "not": 1, "in": 1}
        if name not in {*sorts, "in"} or len(args) != counts.get(
            name, max(2, len(args))
        ):
            raise _Problem(f"{where}: {name} with {len(args)} arguments")
        if name in sorts and any(a.sort not in (None, sorts[name]) for a in args):
            raise _Problem(f"{where}: {name} takes values of sort {sorts[name]}")
        unsure = any(a.unsure or (a.absent and name != "in") for a in args)
        if name == "not" and unsure:
            raise _Problem(
                f"{where}: not, of a comparison with a value that can be absent"
            )
        values = raw.get("values", []) if name == "in" else []
        if (name == "in") != bool(values) or ("values" in raw and name != "in"):
            raise _Problem(f"{where}: in, and only in, has values")
        return _Typed(
            (name, *(a.code for a in args), *values),
            "bool" if name in _BOOLEAN_OPS else "int",
            name == "add" and any(a.absent for a in args),
            unsure and name != "add",
        )

    def holds(self, raw: Any, where: str) -> _Typed:
        found = self.expression(raw, where)
        if found.sort != "bool":
            raise _Problem(f"{where}: not a condition")
        return found

    # -- the statements of PostgreSQL. Another provider replaces these, and _write ----

    def _read_receipt(self, said: Sequence[str], answer: Sequence[str]) -> Any:
        """Reads what a receipt holds, by scope, space and identity."""
        columns = ", ".join(
            f"{source}->'{c}' AS \"{c}\""
            for source, names in (("said::json", said), ("answer", answer))
            for c in names
        )
        return (
            f"SELECT {columns} FROM {self._table('l9_receipt')}"
            " WHERE scope = %s AND operation = %s AND identity = %s"
        )

    def _read_row(self, record: _Record, named: Sequence[str]) -> Any:
        """Reads the row whose columns *named* have the values that follow the scope."""
        columns = ", ".join(f'"{c}"' for c in record.stored) or "1 AS found"
        condition = "".join(f' AND "{c}" = %s' for c in named)
        return f"SELECT {columns} FROM {self._table(record.name)} WHERE scope = %s{condition}"

    def _count_rows(self, record: _Record, by: Sequence[str], most: int) -> Any:
        """Counts the rows with this part of the key, and stops at the first one that is too many."""
        part = "".join(f' AND "{c}" = %s' for c in by)
        return (
            f"SELECT count(*) AS found FROM (SELECT 1 FROM {self._table(record.name)}"
            f" WHERE scope = %s{part} LIMIT {most + 1}) AS counted"
        )

    def _write_rows(
        self, record: _Record, by: Sequence[str], columns: Sequence[str]
    ) -> Any:
        """Writes *columns* of the rows with this part of the key. The new values come first, then the scope."""
        changes = [
            f'"{c}" = %s{"::json" if record.columns[c].sort == "opaque" else ""}'
            for c in columns
        ]
        if record.counter:
            changes.append(f'"{record.counter}" = "{record.counter}" + 1')
        part = "".join(f' AND "{c}" = %s' for c in by)
        return (
            f"UPDATE {self._table(record.name)} SET {', '.join(changes)}"
            f" WHERE scope = %s{part}"
        )

    def _in_order(self, record: _Record, column: str) -> str:
        """A column as pages are ordered by it: text by code point, whatever the language of the database."""
        text = record.sort(column) in _TEXTS
        return f'"{column}" COLLATE "C"' if text else f'"{column}"'

    def _within(self, sets: Iterable[tuple[str, Sequence[Any]]]) -> list[str]:
        """Conditions with declared values. They stand in the statement as they stand in its index."""

        def literal(value: Any) -> str:
            if isinstance(value, str):
                return "'" + value.replace("'", "''") + "'"
            return str(value).lower()

        return [f'"{c}" IN ({", ".join(map(literal, v))})' for c, v in sets]

    def _read_page(
        self,
        record: _Record,
        compared: Sequence[str],
        sets: Sequence[tuple[str, Sequence[Any]]],
        given_sets: Sequence[str],
        order: Sequence[str],
        shown: Sequence[str],
    ) -> Any:
        """Reads the rows from the beginning, and the same after a position. The last value is the limit."""
        places = [self._in_order(record, c) for c in order]
        columns = ", ".join(f'"{c}"' for c in dict.fromkeys([*order, *shown]))
        wanted = [
            "scope = %s",
            # Compared as the index is ordered. Otherwise the server cannot look a text up in it.
            *(f"{self._in_order(record, c)} = %s" for c in compared),
            *(f'"{c}" = ANY(%s)' for c in given_sets),
            *(w.replace("%", "%%") for w in self._within(sets)),
        ]
        behind = f"({', '.join(places)}) > ({', '.join(['%s'] * len(order))})"

        def read(conditions: Sequence[str]) -> str:
            return (
                f"SELECT {columns} FROM {self._table(record.name)}"
                f" WHERE {' AND '.join(conditions)} ORDER BY {', '.join(places)} LIMIT %s"
            )

        return read(wanted), read([*wanted, behind])

    def kind(self, record: _Record, column: str) -> str:
        """The type of a column in the database."""
        return _TYPES.get(str(record.sort(column)), "text")

    def _raise_counter(self, record: _Record, first: int) -> Any:
        """Raises the one counter of its scope, which begins at *first*."""
        return (
            f'INSERT INTO {self._table(record.name)} AS kept (scope, "{record.counter}")'
            f" VALUES (%s, {first}) ON CONFLICT (scope) DO UPDATE SET"
            f' "{record.counter}" = kept."{record.counter}" + 1'
        )

    def ready(self, digest: str) -> str:
        """The last line of the schema: what a store asks for before it starts."""
        space = self.document["database_schema"]
        return "".join(
            f"INSERT INTO \"{space}\".l9_store VALUES ('{text}');\n"
            for text in (digest, *self.identities.values())
        )

    # -- rows ------------------------------------------------------------------

    def _table(self, record: str) -> str:
        return f'"{self.document["database_schema"]}"."{record}"'

    def _locate(
        self, record: _Record, by: Mapping[str, Any], where: str
    ) -> list[tuple[str, _Typed]]:
        """The value of each column that names one row of *record*."""
        if by:
            return [(c, self.expression(v, f"{where}.{c}")) for c, v in by.items()]
        keys = []
        written = {
            f["name"]
            for w in self.operation["writes"]
            if w["record"] == record.name
            for f in w["fields"]
        }
        settable = (self.operation.get("set") or {}).get(record.name) or {}
        for column in record.key:
            if column in settable:
                keys.append(
                    (column, self.expression(settable[column], f"{where}.{column}"))
                )
            elif column in written:
                keys.append(
                    (
                        column,
                        self._on_written({"written": [record.name, column]}, where),
                    )
                )
            elif column in self._parameters():
                keys.append((column, self._on_parameter({"parameter": column}, where)))
            else:
                raise _Problem(f"{where}: nothing says the {column} of {record.name}")
        return keys

    def receipt_row(self, alias: str, raw: Any, where: str) -> tuple[Any, ...]:
        """What was kept under an identity: what its call said and what it was answered."""
        spec = _keys(
            raw,
            where,
            {"receipt_of", "identity", "optional"},
            {"receipt_of", "identity"},
        )
        space = str(spec["receipt_of"])
        if space not in self.receipts:
            raise _Problem(
                f"{where}: {space} is no identity space whose receipts hold what was said"
            )
        if spec.get("optional") is not True or not isinstance(spec["identity"], list):
            raise _Problem(
                f"{where}: a receipt is optional, and its identity is a list"
            )
        parts = [self.expression(p, f"{where}.identity") for p in spec["identity"]]
        said, answer = self.receipt_columns[space]
        if len(parts) != self.identity_parts[space]:
            raise _Problem(
                f"{where}: an identity of {space} has {self.identity_parts[space]} parts"
            )
        self.receipt_rows[alias] = space
        return (
            alias,
            self._read_receipt(said, answer),
            [
                (("parameter", self.scope), "string"),
                (("const", space), "string"),
                (("identity", *(p.code for p in parts)), "string"),
            ],
            False,
            {},
        )

    def row(self, alias: str, raw: Any, where: str) -> tuple[Any, ...]:
        if isinstance(raw, Mapping) and "receipt_of" in raw:
            return self.receipt_row(alias, raw, where)
        spec = _keys(raw or {}, where, {"of", "by", "optional", "shared"})
        record = self._record(spec.get("of", alias), where)
        by = spec.get("by") or {}
        keys = self._locate(record, by, where)
        named = [c for c, _ in keys]
        unique = [record.key, *self.document["records"][record.name].get("unique", [])]
        if sorted(named) not in [sorted(u) for u in unique]:
            raise _Problem(f"{where}: {named} does not name one row of {record.name}")
        for column, value in keys:
            if not _agree(value.sort, str(record.sort(column))):
                raise _Problem(f"{where}.{column}: another sort than the column")
        shared = spec.get("shared", False) is True
        if shared and not isinstance(self.shared, str):
            raise _Problem(f"{where}: no shared_scope is declared")
        needed = not spec.get("optional", False)
        scope = (
            (("const", self.shared), "string")
            if shared
            else (("parameter", self.scope), "string")
        )
        self.rows[alias] = (record.name, needed)
        self.row_keys[alias] = {"": None} if shared else {c: v.code for c, v in keys}
        if alias == record.name and by and needed and not shared:
            self.located.add(alias)
        return (
            alias,
            self._read_row(record, named),
            [scope, *((v.code, record.sort(c)) for c, v in keys)],
            needed,
            record.absent,
        )

    # -- a read ----------------------------------------------------------------

    def begin(self, operation: Mapping[str, Any], raw: Mapping[str, Any]) -> None:
        self.operation = {
            **operation,
            "credential": raw.get("credential"),
            "set": raw.get("set"),
        }
        self.rows, self.queried, self.located = {}, [], set()
        self.many = set()
        self.paged, self.places = {}, {}
        self.row_keys, self.many_columns = {}, set()
        self.receipt_rows = {}
        parameters = self._parameters()
        if self.scope not in parameters or parameters[self.scope]["optional"]:
            raise _Problem(f"{operation['operation']}: does not name its {self.scope}")

    def _by_class(
        self, operation: Mapping[str, Any], name: str
    ) -> list[Mapping[str, Any]]:
        return [o for o in operation["outcomes"] if o["class"] == name]

    def read(self, operation: Mapping[str, Any], raw: Any) -> dict[str, Any]:
        name = operation["operation"]
        if isinstance(raw, Mapping):
            for word in ("committed", "every"):
                if word in raw:
                    raise _Problem(
                        f"{name}: {word} is of a commit, and this operation only reads"
                    )
        raw = _keys(
            raw or {},
            name,
            {"rows", "found", "missing", "fields", "credential", "deadline", "pages"},
            {"found"},
        )
        self.begin(operation, raw)
        returned = {o["outcome"]: o for o in self._by_class(operation, "returned")}
        credential = None
        if raw.get("credential") is not None:
            spec = _keys(
                raw["credential"],
                name,
                {"parameter", "refused"},
                {"parameter", "refused"},
            )
            if (
                spec["parameter"] not in self._parameters()
                or spec["refused"] not in returned
            ):
                raise _Problem(
                    f"{name}: the credential names no parameter or no outcome"
                )
            credential = (spec["parameter"], spec["refused"])
        rows = [
            self.row(a, r, f"{name}.rows.{a}")
            for a, r in (raw.get("rows") or {}).items()
        ]
        pages = self._pages(raw.get("pages"), name)
        found, missing = raw["found"], raw.get("missing")
        if found not in returned:
            raise _Problem(f"{name}: {found} is no outcome that answers")
        if any(row[3] for row in rows) != (missing is not None):
            raise _Problem(f"{name}: missing is stated exactly when a row is needed")
        for outcome in filter(None, (missing, credential and credential[1])):
            if outcome not in returned or any(
                not f["optional"] for f in returned[outcome]["fields"]
            ):
                raise _Problem(
                    f"{name}: {outcome} is no outcome without a field it needs"
                )
        unnamed = set(returned) - {found, missing, credential and credential[1]}
        if unnamed:
            raise _Problem(f"{name}: nothing answers {sorted(unnamed)}")
        slots = {f["name"]: f for f in returned[found]["fields"]}
        stated = raw.get("fields") or {}
        if extra := sorted(set(stated) - set(slots)):
            raise _Problem(f"{name}: {extra} are no fields of {found}")
        fields = {}
        for slot, spec in slots.items():
            where = f"{name}.{slot}"
            if slot not in stated:
                if spec["optional"]:
                    continue
                raise _Problem(f"{where}: nothing says where it comes from")
            value = self.expression(stated[slot], where)
            if not _agree(value.sort, spec["sort"]):
                raise _Problem(
                    f"{where}: is {spec['sort']}, and its value is {value.sort}"
                )
            if value.absent and value.sort is not None and not spec["optional"]:
                raise _Problem(f"{where}: is needed, and its value can be absent")
            fields[slot] = value.code
        for page in pages:
            alias, said = page["name"], tuple(fields.values())
            shown = _reads(said, ("page", alias, "rows"))
            if shown != (page["each"] is not None):
                raise _Problem(
                    f"{name}.pages.{alias}: each is stated exactly when a field holds its rows"
                )
            if not _reads(said, ("page", alias, "more"), ("page", alias, "last")):
                raise _Problem(
                    f"{name}.pages.{alias}: no field says whether more follow or where it ended"
                )
        deadline, late = self._deadline(raw.get("deadline"), name, {"late"})
        if late is not None and late not in {
            o["outcome"] for o in self._by_class(operation, "unavailable")
        }:
            raise _Problem(f"{name}: {late} is no outcome that says no answer")
        return {
            "scope": self.scope,
            "credential": credential,
            "deadline": deadline,
            "late": late,
            "rows": rows,
            "queries": list(self.queried),
            "found": found,
            "missing": missing,
            "fields": fields,
            **({"pages": pages} if pages else {}),
        }

    # -- the pages of a read ---------------------------------------------------

    def _pages(self, raw: Any, name: str) -> list[dict[str, Any]]:
        """Rows of one scope in the order of their key, after a position, and never more than stated."""
        if raw is None:
            return []
        if not isinstance(raw, Mapping) or not raw:
            raise _Problem(f"{name}.pages: names no page")
        found, records = [], {}
        for alias, entry in raw.items():
            where = f"{name}.pages.{alias}"
            if alias in self.rows or alias in self.receipt_rows:
                raise _Problem(f"{where}: a row has this name")
            spec = _keys(
                entry,
                where,
                {"of", "by", "where", "order", "position", "after", "limit", "most"}
                | {"each"},
                {"order", "position", "after", "most"},
            )
            record = self._record(spec.get("of", alias), where)
            found.append(self._page(str(alias), record, spec, where))
            records[str(alias)] = record
            self.places[str(alias)] = list(spec["order"])
        # Only now, so that no page is asked for by another one.
        self.paged = records
        return found

    def _page(
        self, alias: str, record: _Record, spec: Mapping[str, Any], where: str
    ) -> dict[str, Any]:
        order, by = spec["order"], spec.get("by") or {}
        if (
            not isinstance(order, list)
            or not order
            or not isinstance(by, Mapping)
            or sorted([*map(str, order), *map(str, by)]) != sorted(record.key)
        ):
            # A key is never changed, so a row keeps its place. Without all of it two rows could share one.
            raise _Problem(
                f"{where}: by and order name each column of the key of {record.name} once, "
                f"and that is {record.key}"
            )
        if type(spec["most"]) is not int or not 1 <= spec["most"] <= _VALUES:
            raise _Problem(
                f"{where}.most: is no positive number of rows that one answer can hold"
            )
        compared = {c: self._compared(record, c, by[c], f"{where}.by.{c}") for c in by}
        sets: list[tuple[str, tuple[Any, ...]]] = []
        given_sets = {}
        for column, of in _keys(
            spec.get("where") or {}, f"{where}.where", record.stored
        ).items():
            at = f"{where}.where.{column}"
            if column in record.key:
                raise _Problem(f"{at}: is of the key, so it stands under by or order")
            if record.sort(column) == "opaque":
                raise _Problem(f"{at}: an opaque value is not compared")
            if not isinstance(of, Mapping) or "one_of" not in of:
                compared[column] = self._compared(record, column, of, at)
            elif isinstance(_keys(of, at, {"one_of"})["one_of"], list):
                sets.append((column, self._constants(record, column, of["one_of"], at)))
            else:
                value = self._plain(of["one_of"], at)
                if value.sort != "opaque" or value.absent:
                    raise _Problem(
                        f"{at}: one_of is a list, or an opaque value that is always there"
                    )
                given_sets[column] = value
        after = _keys(spec["after"], f"{where}.after", order, order)
        place = {
            c: self._of_column(record, c, after[c], f"{where}.after.{c}") for c in order
        }
        limit = None
        if "limit" in spec:
            limit = self._plain(spec["limit"], f"{where}.limit")
            if limit.sort != "int" or limit.absent:
                raise _Problem(f"{where}.limit: is no number that is always there")
        each, shown = None, []
        if "each" in spec:
            # While the form of one entry is lowered, the name of the page is the name of a row.
            self.rows[alias] = (record.name, True)
            try:
                entry = self._plain(spec["each"], f"{where}.each")
            finally:
                del self.rows[alias]
            if entry.absent:
                raise _Problem(f"{where}.each: can be absent, and an entry is a value")
            each = entry.code
            shown = [c for c in record.stored if _reads(each, ("row", alias, c))]
        if spec["position"] not in ("one_pass", "follow"):
            raise _Problem(f"{where}.position: is one_pass or follow")
        if spec["position"] == "follow":
            if len(order) != 1 or record.sort(order[0]) != "int":
                raise _Problem(f"{where}: only an order by one number can be followed")
            if spec.get("where") and not record.once:
                raise _Problem(
                    f"{where}: a row of {record.name} can get a wanted value behind a position, "
                    "and who follows would never see it"
                )
            self.followed.append((where, record.name, order[0]))
        index = _PageIndex(record.name, (*by, *order), tuple(sets))
        if index not in self.page_indexes:
            self.page_indexes.append(index)
        return {
            "name": alias,
            "record": record.name,
            "statement": self._read_page(
                record, list(compared), sets, list(given_sets), order, shown
            ),
            "compared": [
                (("parameter", self.scope), "string"),
                *((v.code, record.sort(c)) for c, v in compared.items()),
            ],
            "one_of": [(v.code, record.sort(c)) for c, v in given_sets.items()],
            "after": [(c, v.code, record.sort(c)) for c, v in place.items()],
            "limit": limit.code if limit else ("const", spec["most"]),
            "most": spec["most"],
            "position": spec["position"],
            "each": each,
        }

    def _plain(self, raw: Any, where: str) -> _Typed:
        value = self.expression(raw, where)
        if _reads(value.code, ("query",)):
            raise _Problem(f"{where}: no function of the product is asked for a page")
        return value

    def _of_column(self, record: _Record, column: str, raw: Any, where: str) -> _Typed:
        value = self._plain(raw, where)
        if not _agree(value.sort, str(record.sort(column))):
            raise _Problem(f"{where}: another sort than the column")
        return value

    def _compared(self, record: _Record, column: str, raw: Any, where: str) -> _Typed:
        value = self._of_column(record, column, raw, where)
        if value.absent:
            # Nobody could say whether that means every row or none.
            raise _Problem(f"{where}: can be absent, and it says which rows are read")
        return value

    def _constants(
        self, record: _Record, column: str, raw: Sequence[Any], where: str
    ) -> tuple[Any, ...]:
        kind = {"int": int, "bool": bool}.get(str(record.sort(column)), str)
        good = raw and all(type(v) is kind for v in raw) and len(set(raw)) == len(raw)
        if not good or any(isinstance(v, str) and not v.isprintable() for v in raw):
            raise _Problem(f"{where}: one_of names no different values of this column")
        if kind is int and any(not -(2**63) <= v < 2**63 for v in raw):
            raise _Problem(f"{where}: one_of names no different values of this column")
        return tuple(raw)

    def _deadline(
        self, raw: Any, name: str, more: Collection[str] = ()
    ) -> tuple[tuple[str, int] | None, str | None]:
        """The parameter that says how long the call may take, and how much of that is kept back."""
        if raw is None:
            return None, None
        needed = {"parameter", "reserve_ms"}
        spec = _keys(raw, f"{name}.deadline", needed | set(more), needed)
        parameter = self._parameters().get(spec["parameter"])
        if (
            parameter is None
            or parameter["sort"] != "int"
            or parameter["optional"]
            or parameter["nullable"]
        ):
            raise _Problem(f"{name}: the deadline names no int that is always there")
        if type(spec["reserve_ms"]) is not int or spec["reserve_ms"] < 1:
            raise _Problem(f"{name}: reserve_ms is no positive number of milliseconds")
        return (spec["parameter"], spec["reserve_ms"]), spec.get("late")

    # -- a commit --------------------------------------------------------------

    def _values(
        self, record: _Record, raw: Mapping[str, Any], name: str
    ) -> dict[str, tuple[_Typed, bool]]:
        """Column -> (its value, whether it is kept when a condition does not hold)."""
        values: dict[str, tuple[_Typed, bool]] = {}
        if record.name in self.located:
            given = {
                f["name"]
                for w in self.operation["writes"]
                if w["record"] == record.name
                for f in w["fields"]
            }
            if moved := sorted((given | set(raw)) & set(record.key)):
                raise _Problem(
                    f"{name}: {moved} would write another row of {record.name} than the one it read"
                )
            # The operation found this row by another key, so the row says its own.
            for column in record.key:
                values[column] = (
                    self._on_record({"record": [record.name, column]}, name),
                    False,
                )
        else:
            for column, value in self._locate(record, {}, name):
                values[column] = (value, False)
        for write in self.operation["writes"]:
            if write["record"] == record.name:
                for f in write["fields"]:
                    values[f["name"]] = (
                        self._on_written({"written": [record.name, f["name"]]}, name),
                        False,
                    )
        for column, spec in raw.items():
            where = f"{name}.set.{record.name}.{column}"
            if column not in record.columns:
                raise _Problem(f"{where}: no such column")
            # `when` and `otherwise` mean here what they mean inside an expression. Only a column that says
            # `when` and no `otherwise` has a meaning of its own: it is not set, so it keeps its value.
            keeps = (
                isinstance(spec, Mapping) and "when" in spec and "otherwise" not in spec
            )
            if keeps:
                value = self.expression(
                    {k: v for k, v in spec.items() if k != "when"}, where
                )
                holds = self.holds(spec["when"], f"{where}.when")
                old = self._on_record({"record": [record.name, column]}, where)
                # Without a row to keep the old value of, a needed column is empty and the database
                # refuses it, which is answered as not committed.
                value = _Typed(
                    ("if", holds.code, value.code, old.code),
                    value.sort,
                    record.columns[column].optional,
                )
            else:
                value = self.expression(spec, where)
            values[column] = (value, keeps)
        for column, (value, _) in values.items():
            if not _agree(value.sort, record.columns[column].sort):
                raise _Problem(
                    f"{name}: {record.name}.{column} gets a value of sort {value.sort}"
                )
            if (
                value.absent
                and value.sort is not None
                and not record.columns[column].optional
            ):
                raise _Problem(
                    f"{name}: {record.name}.{column} is needed and can be absent"
                )
        return values

    def _write(
        self,
        record: _Record,
        values: Mapping[str, tuple[_Typed, bool]],
        watched: Sequence[str],
    ) -> tuple[Any, ...]:
        table = self._table(record.name)
        scope = (("parameter", self.scope), "string")
        plain = [c for c in values if c not in record.key]

        def sent(columns: Iterable[str]) -> list[Any]:
            return [(values[c][0].code, record.columns[c].sort) for c in columns]

        def mark(column: str) -> str:
            return "%s::json" if record.columns[column].sort == "opaque" else "%s"

        needed = {c for c, v in record.columns.items() if not v.optional}
        columns = [*record.key, *plain]
        names = ", ".join(["scope", *(f'"{c}"' for c in columns)])
        marks = ", ".join(["%s", *map(mark, columns)])
        conflict = ", ".join(
            [*([] if record.exclusive else ["scope"]), *(f'"{c}"' for c in record.key)]
        )
        if record.once:
            if needed - set(values):
                raise _Problem(
                    f"{record.name}: {sorted(needed - set(values))} are not stated"
                )
            insert = f"INSERT INTO {table} ({names}) VALUES ({marks}) ON CONFLICT ({conflict}) DO NOTHING"
            if not record.exclusive:
                return record.name, insert, [scope, *sent(columns)], False, []
            own = " AND ".join(["scope = %s", *(f'"{c}" = %s' for c in record.key)])
            return (
                record.name,
                f"WITH taken AS ({insert} RETURNING 1) SELECT 1 FROM taken"
                f" UNION ALL SELECT 1 FROM {table} WHERE {own}",
                [scope, *sent(columns), scope, *sent(record.key)],
                True,
                [],
            )
        at = [(c, 1 + columns.index(c)) for c in watched]
        if needed <= set(values):
            if record.counter:
                names += f', "{record.counter}"'
                marks += f", {record.absent.get(record.counter, 0) + 1}"
            changes = [f'"{c}" = EXCLUDED."{c}"' for c in plain]
            if record.counter:
                changes.append(f'"{record.counter}" = kept."{record.counter}" + 1')
            action = f"UPDATE SET {', '.join(changes)}" if changes else "NOTHING"
            return (
                record.name,
                f"INSERT INTO {table} AS kept ({names}) VALUES ({marks})"
                f" ON CONFLICT ({conflict}) DO {action}",
                [scope, *sent(columns)],
                False,
                at,
            )
        # The record is not stated whole, so it has to be there.
        changes = [f'"{c}" = {mark(c)}' for c in plain]
        if record.counter:
            changes.append(f'"{record.counter}" = "{record.counter}" + 1')
        if not changes:
            raise _Problem(f"{record.name}: nothing is written")
        own = "".join(f' AND "{c}" = %s' for c in record.key)
        return (
            record.name,
            f"UPDATE {table} SET {', '.join(changes)} WHERE scope = %s{own}",
            [
                *sent(plain),
                scope,
                *(
                    (("row", record.name, c), record.columns[c].sort)
                    for c in record.key
                ),
            ],
            True,
            [(c, plain.index(c)) for c in watched],
        )

    def commit(self, operation: Mapping[str, Any], raw: Any) -> dict[str, Any]:
        name = operation["operation"]
        allowed = {
            "rows",
            "set",
            "conditions",
            "identity_within",
            "raises",
            "raises_when_changed",
            "in_shared_scope",
            "identity_space",
            "identity_says",
            "not_committed",
            "refused",
            "interrupted",
            "deadline",
            "answer",
            "committed",
            "every",
        }
        if isinstance(raw, Mapping) and "pages" in raw:
            raise _Problem(f"{name}: pages are of a read, and this operation commits")
        raw = _keys(raw or {}, name, allowed)
        self.begin(operation, raw)
        parameters = self._parameters()
        identities = [
            p["name"] for p in operation["parameters"] if p["role"] == "identity"
        ]
        if len(identities) != 1:
            raise _Problem(f"{name}: a commit has one identity")
        outcomes = {}
        for kind in ("committed", "already_applied", "unknown"):
            found = self._by_class(operation, kind)
            if len(found) != 1:
                raise _Problem(f"{name}: one outcome of class {kind} is needed")
            outcomes[kind] = found[0]
        rows = {
            a: self.row(a, r, f"{name}.rows.{a}")
            for a, r in (raw.get("rows") or {}).items()
        }
        settable = dict(raw.get("set") or {})
        written = [
            w["record"] for w in operation["writes"] if w["record"] != self.receipt
        ]
        records = [self._record(r, name) for r in dict.fromkeys([*written, *settable])]
        compared = [p for p in operation["parameters"] if p["role"] == "condition"]
        stated = raw.get("conditions") or {}
        if extra := sorted(set(stated) - {p["name"] for p in compared}):
            raise _Problem(f"{name}: {extra} are no conditions")
        named = [
            p["compares"].split(".")[0] for p in compared if p["name"] not in stated
        ]
        guarded = dict.fromkeys([*named, *(r.name for r in records)])
        for record in guarded:
            spec = (raw.get("rows") or {}).get(record) or {}
            if (
                spec.get("of", record) != record
                or spec.get("shared")
                or (spec.get("by") and spec.get("optional"))
            ):
                raise _Problem(
                    f"{name}.rows.{record}: is not the row of {record} this commit is about"
                )
            if record not in rows and not self._record(record, name).once:
                rows[record] = self.row(record, {"optional": True}, f"{name}.{record}")
        conditions = []
        for parameter in compared:
            where = f"{name}.{parameter['name']}"
            raw_value = stated.get(
                parameter["name"], {"record": parameter["compares"].split(".")}
            )
            value = self.expression(raw_value, where)
            if not _reads(value.code, ("row",), ("exists",)) or _reads(
                value.code, ("parameter", parameter["name"])
            ):
                raise _Problem(f"{where}: is not compared with what is stored alone")
            if not _agree(value.sort, parameter["sort"]):
                raise _Problem(
                    f"{where}: is compared with a value of sort {value.sort}"
                )
            conditions.append((parameter["name"], value.code))
        every = self._every(raw.get("every"), name, {r.name for r in records})
        changed = _keys(
            raw.get("raises_when_changed") or {}, name, {"counters", "columns"}
        )
        watched = [str(c).split(".", 1) for c in changed.get("columns", [])]
        writes = []
        written_here = _Written(dict(self.rows), dict(self.row_keys))
        for record in records:
            values = self._values(record, settable.get(record.name) or {}, name)
            written_here.values[record.name] = {
                c: v.code for c, (v, _) in values.items()
            }
            watch = [w[-1] for w in watched if w[0] == record.name]
            if set(watch) - set(values) or (watch and record.once):
                raise _Problem(f"{name}: {watch} of {record.name} are not written")
            writes.append(self._write(record, values, watch))
        if {w[0] for w in watched} - {r.name for r in records}:
            raise _Problem(f"{name}: watches a record it does not write")
        counters = []
        for always, names in (
            (True, raw.get("raises") or []),
            (False, changed.get("counters", [])),
        ):
            for counter in names:
                record = self._record(counter, name)
                if (
                    record.key
                    or not record.counter
                    or any(not c.optional for c in record.columns.values())
                ):
                    raise _Problem(f"{name}: {counter} is not one counter of its scope")
                if record in records:
                    raise _Problem(f"{name}: {counter} is raised by being written")
                first = record.absent.get(record.counter, 0) + 1
                counters.append((self._raise_counter(record, first), always))
                if always:
                    written_here.raised.add(record.name)
        within = [str(p) for p in raw.get("identity_within") or []]
        if any(
            p not in parameters
            or parameters[p]["optional"]
            or parameters[p]["sort"] == "opaque"
            for p in within
        ):
            raise _Problem(
                f"{name}: identity_within names a parameter that is always there"
            )
        in_shared = raw.get("in_shared_scope", False) is True
        if in_shared and not isinstance(self.shared, str):
            raise _Problem(f"{name}: no shared_scope is declared")
        repeated = outcomes["already_applied"]
        stated, says = self._committed(outcomes["committed"], repeated, raw, name)
        answer = self._answer(repeated, stated, name)
        refusals = self._refusals(operation, raw, list(rows), compared, name)
        space = raw.get("identity_space", name)
        written_here.every = set(self.many_columns)
        self.written_by[name] = written_here
        self.counts[name] = {
            "space": space,
            "within": [self.scope, *within, *identities],
            "says": refusals["content"],
        }
        return {
            "scope": self.scope,
            "in_shared_scope": in_shared,
            # A function of the product can read every row its scope may see.
            "reads_shared": any(
                spec and spec.get("shared") for spec in (raw.get("rows") or {}).values()
            )
            or (self.shared is not None and bool(self.queried)),
            "identity": [("parameter", p) for p in [*within, *identities]],
            "identity_within": [self.scope, *within],
            "rows": list(rows.values()),
            "conditions": conditions,
            "queries": list(self.queried),
            "writes": writes,
            "counters": counters,
            "answer": answer,
            "committed": outcomes["committed"]["outcome"],
            "already_applied": repeated["outcome"],
            "identity_space": space,
            **refusals,
            **({"says": says} if says else {}),
            **({"every": every} if every else {}),
        }

    # -- a position that somebody comes back with ------------------------------

    def check_followed(self) -> None:
        """Whether no row can come behind a position that is followed. Runs after every operation is lowered.

        It cannot where each commit that writes the record takes the number from one counter for all rows of a
        page, and leaves the counter at that number. A commit holds its scope until it ends, so the one with the
        smaller number has ended before the next one is given.
        """
        for where, name, column in self.followed:
            writers = {o: w for o, w in self.written_by.items() if name in w.values}
            if not writers:
                raise _Problem(
                    f"{where}: no operation of this store writes {name}, so nothing says that its numbers "
                    "come in their order"
                )
            counters: dict[tuple[str, str], list[dict[str, set[str]]]] = {}
            for operation, written in writers.items():
                counter = self._counted(written, name, column)
                if counter is None:
                    raise _Problem(
                        f"{where}: {operation} does not take {name}.{column} from a counter of these rows "
                        "that it raises, so a smaller number can come after a greater one"
                    )
                counted, number, place = counter
                counters.setdefault((counted, number), []).append(place)
            # One row of the counter for all rows of a page, so each writer has to find it by the same columns.
            if len(counters) != 1 or any(
                not set.intersection(*(place[key] for place in places))
                for places in counters.values()
                for key in places[0]
            ):
                raise _Problem(
                    f"{where}: {name}.{column} comes from more than one counter"
                )
            ((counted, number),) = counters
            (places,) = counters.values()
            self.counted[name, column] = _Counter(
                counted,
                number,
                tuple(
                    (key, min(set.intersection(*(place[key] for place in places))))
                    for key in places[0]
                ),
            )
            for operation, written in self.written_by.items():
                given = written.values.get(counted, {})
                grows = (
                    number not in given
                    or _one_more(given[number], counted, number) is not None
                )
                if not grows or (counted, number) in written.every:
                    raise _Problem(
                        f"{where}: {operation} sets {counted}.{number}, which has to grow"
                    )

    def _counted(
        self, written: _Written, name: str, column: str
    ) -> tuple[str, str, dict[str, set[str]]] | None:
        """The counter from which a commit takes this number, and which it raises.

        Its record and column, and for each column of its key those of the numbered row that have the same value.
        """
        value = written.values[name].get(column)
        for counted, (read, needed) in written.rows.items():
            counter, found_by = self.records[read], written.row_keys.get(counted, {})
            # Found by its key, which never changes. A unique alternative can move to another row.
            if read != counted or set(found_by) != set(counter.key):
                continue
            for number in counter.stored:
                if _one_more(value, counted, number) is None:
                    continue
                own = written.values.get(counted)
                raised = own is not None or counted in written.raised
                # Without a row the store begins at what `absent` says, or at 0, whatever else the number says.
                begins = needed or (
                    counter.absent.get(number, _otherwise(value))
                    == counter.absent.get(number, 0)
                )
                if not (
                    (own is not None and own.get(number) == value)
                    or (
                        number == counter.counter
                        and raised
                        and _one_more(value, counted, number) == 1
                        and begins
                    )
                ):
                    continue
                place = {
                    key: {
                        c
                        for c in self.records[name].key
                        if written.values[name].get(c) == of
                    }
                    for key, of in found_by.items()
                }
                if all(place.values()):
                    return counted, number, place
        return None

    def _every(
        self, raw: Any, name: str, by_key: Collection[str]
    ) -> list[tuple[Any, ...]]:
        """What a commit writes in every row with a part of a key: how they are counted, and then written.

        *by_key* are the records of which the same commit writes one row by its key.
        """
        if raw is None:
            return []
        if not isinstance(raw, Mapping) or not raw:
            raise _Problem(f"{name}.every: names no record")
        found = []
        for record_name, entry in raw.items():
            where = f"{name}.every.{record_name}"
            record = self._record(record_name, where)
            spec = _keys(
                entry,
                where,
                {"by", "set", "clear", "most", "optional"},
                {"by", "most"},
            )
            if record.once:
                raise _Problem(f"{where}: a record that is kept once is not changed")
            if record.counter and record.name in by_key:
                # The row written by its key can be one of these, and would count one change as two.
                raise _Problem(
                    f"{where}: this commit also writes a row of it by its key, and {record.counter} "
                    "would be raised twice there"
                )
            by = spec["by"]
            if not isinstance(by, Mapping) or not by:
                raise _Problem(f"{where}.by: names no part of the key")
            if foreign := sorted(set(by) - set(record.key)):
                raise _Problem(f"{where}.by: {foreign} are not of the key")
            if set(by) == set(record.key):
                raise _Problem(
                    f"{where}.by: is the whole key, which names one row and not every one"
                )
            if any(
                set(by) == set(group)
                for group in self.document["records"][record.name].get("unique", [])
            ):
                raise _Problem(
                    f"{where}.by: is unique, which names one row at most and not every one"
                )
            if type(spec["most"]) is not int or spec["most"] < 1:
                raise _Problem(f"{where}.most: is no positive number of rows")
            if spec["most"] > _MOST_ROWS:
                raise _Problem(f"{where}.most: no server counts beyond {_MOST_ROWS}")
            if type(spec.get("optional", False)) is not bool:
                raise _Problem(f"{where}.optional: is true or false")
            part = {c: self.expression(by[c], f"{where}.by.{c}") for c in by}
            for column, value in part.items():
                if not _agree(value.sort, str(record.sort(column))):
                    raise _Problem(f"{where}.by.{column}: another sort than the column")
                if _reads(value.code, ("query",)):
                    raise _Problem(
                        f"{where}.by.{column}: no function of the product says which rows are written"
                    )
            values = self._values_of_every(record, spec, where)
            self.many_columns |= {(record.name, c) for c in values}
            self.many.add(record.name)
            scope = (("parameter", self.scope), "string")
            named = [
                scope,
                *((v.code, record.columns[c].sort) for c, v in part.items()),
            ]
            found.append(
                (
                    record.name,
                    self._count_rows(record, list(by), spec["most"]),
                    self._write_rows(record, list(by), list(values)),
                    named,
                    [
                        (v.code, record.columns[c].sort, not record.columns[c].optional)
                        for c, v in values.items()
                    ],
                    spec["most"],
                    spec.get("optional", False),
                )
            )
        return found

    def _values_of_every(
        self, record: _Record, spec: Mapping[str, Any], where: str
    ) -> dict[str, _Typed]:
        """Column -> its one value in all of these rows."""
        given, cleared = spec.get("set") or {}, spec.get("clear") or []
        if (
            not isinstance(given, Mapping)
            or not isinstance(cleared, list)
            or len({*given, *map(str, cleared)}) != len(given) + len(cleared)
        ):
            raise _Problem(f"{where}: set and clear name each column once")
        if not given and not cleared:
            raise _Problem(f"{where}: no column is written")
        unique = {
            c
            for group in self.document["records"][record.name].get("unique", [])
            for c in group
        }
        values = {}
        for column in [*given, *cleared]:
            if column in record.key:
                raise _Problem(f"{where}: {column} is of the key")
            if column not in record.columns:
                raise _Problem(f"{where}: {record.name} has no column {column}")
            if column in unique:
                raise _Problem(
                    f"{where}: {column} is unique, and these rows would have one value"
                )
            kept = record.columns[column]
            value = (
                self.expression(given[column], f"{where}.set.{column}")
                if column in given
                else _Typed(("absent",), kept.sort, True)
            )
            if not _agree(value.sort, kept.sort):
                raise _Problem(
                    f"{where}: {record.name}.{column} gets a value of sort {value.sort}"
                )
            if value.absent and value.sort is not None and not kept.optional:
                raise _Problem(
                    f"{where}: {record.name}.{column} is needed and can be absent"
                )
            values[column] = value
        return values

    def _committed(
        self,
        committed: Mapping[str, Any],
        repeated: Mapping[str, Any],
        raw: Mapping[str, Any],
        name: str,
    ) -> tuple[dict[str, Any], dict[str, tuple[str, bool]]]:
        """What is said in the answer, and which fields the first answer has too.

        There is one value of each: the receipt keeps it, and a repeat gets it from there.
        """
        slots = {f["name"]: f for f in committed["fields"]}
        answer = dict(raw.get("answer") or {})
        stated = raw.get("committed") or {}
        if not isinstance(stated, Mapping) or set(stated) - set(slots):
            extra = sorted(set(stated) - set(slots))
            raise _Problem(
                f"{name}.committed: {extra} are no fields of {committed['outcome']}"
            )
        again = {f["name"]: f for f in repeated["fields"]}
        says = {}
        for slot, form in slots.items():
            where = f"{name}.committed.{slot}"
            if slot not in stated:
                if slot in answer:
                    raise _Problem(
                        f"{where}: is stated only under answer, so a repeat would say more than the first answer"
                    )
                if form["optional"]:
                    continue
                raise _Problem(f"{where}: nothing says where it comes from")
            if again.get(slot) != form:
                raise _Problem(
                    f"{where}: {repeated['outcome']} has no such field, "
                    "so a repeat would be answered with less"
                )
            if slot in answer:
                raise _Problem(
                    f"{where}: is stated under answer too, and it has one value"
                )
            says[slot] = (form["sort"], not form["optional"])
        return {**answer, **stated}, says

    def _answer(
        self, outcome: Mapping[str, Any], stated: Any, name: str
    ) -> dict[str, tuple[Any, ...]]:
        """What a repeat is answered: of the receipt this commit writes, or as the declaration says."""
        where = f"{name}.{outcome['outcome']}"
        slots = {f["name"]: f for f in outcome["fields"]}
        stated = _keys(stated, f"{name}.answer", set(slots))
        answer = {}
        for slot, spec in slots.items():
            if slot not in stated:
                answer[slot] = self._on_written(
                    {"written": [self.receipt, slot]}, where
                ).code
                continue
            value = self.expression(stated[slot], f"{where}.{slot}")
            if not _agree(value.sort, spec["sort"]) or (
                value.absent and not spec["optional"]
            ):
                raise _Problem(f"{where}.{slot}: its value does not fit it")
            answer[slot] = value.code
        return answer

    def _refusals(
        self,
        operation: Mapping[str, Any],
        raw: Mapping[str, Any],
        rows: Sequence[str],
        compared: Sequence[Mapping[str, Any]],
        name: str,
    ) -> dict[str, Any]:
        """Which outcome each reason for writing nothing has, and which of them are kept."""
        possible = {o["outcome"]: o for o in self._by_class(operation, "not_committed")}
        default = raw.get(
            "not_committed", next(iter(possible)) if len(possible) == 1 else None
        )
        if default is None:
            raise _Problem(
                f"{name}: not_committed says which of {sorted(possible)} is the answer where no other is"
            )
        interrupted = raw.get("interrupted")
        said, otherwise = self._said(raw.get("identity_says"), name)
        if raw.get("identity_space") is not None and said is None:
            raise _Problem(
                f"{name}: an identity that counts for several operations says what a repeat says again"
            )
        deadline, _ = self._deadline(raw.get("deadline"), name)
        if deadline is not None and interrupted is None:
            raise _Problem(
                f"{name}: a deadline needs interrupted, the answer of a call that ran out of time"
            )
        for outcome in filter(None, (default, interrupted, otherwise)):
            if outcome not in possible or any(
                not f["optional"] for f in possible[outcome]["fields"]
            ):
                raise _Problem(
                    f"{name}: {outcome} is no outcome of class not_committed without a field it needs"
                )
        refused: dict[str, tuple[Any, ...]] = {}
        conditions = {p["name"] for p in compared}
        needed = {
            r for r, e in (raw.get("every") or {}).items() if not e.get("optional")
        }
        for index, entry in enumerate(raw.get("refused") or []):
            where = f"{name}.refused[{index}]"
            causes = {
                "row": [a for a in rows if self.rows.get(a, ("", False))[1]],
                "condition": conditions,
                "none": needed,
                "most": self.many,
            }
            spec = _keys(
                entry, where, {*causes, "outcome", "kept", "fields"}, {"outcome"}
            )
            kinds = [k for k in causes if k in spec]
            if {"none", "most"} & set(kinds) and (
                len(kinds) != 1 or spec[kinds[0]] not in causes[kinds[0]]
            ):
                raise _Problem(
                    f"{where}: names one record of every, and none of it only where it is not optional"
                )
            if len(kinds) != 1 or spec[kinds[0]] not in causes[kinds[0]]:
                raise _Problem(f"{where}: names one needed row or one condition")
            (kind,) = kinds
            cause = spec[kind]
            if spec["outcome"] not in possible:
                raise _Problem(
                    f"{where}: {spec['outcome']} is no outcome of class not_committed"
                )
            if f"{kind}:{cause}" in refused:
                raise _Problem(f"{where}: {cause} has an outcome already")
            # A row that is not there ends the loading, so only the rows before it have been read.
            read, receipts = self.rows, self.receipt_rows
            if kind == "row":
                before = rows[: rows.index(cause)]
                self.rows = {a: read[a] for a in before if a in read}
                self.receipt_rows = {a: receipts[a] for a in before if a in receipts}
            try:
                stated = self._answer_of(possible[spec["outcome"]], spec, where)
            finally:
                self.rows, self.receipt_rows = read, receipts
            refused[f"{kind}:{cause}"] = (
                spec["outcome"],
                spec.get("kept", False) is True,
                stated,
            )
        answered = {default, interrupted, otherwise, *(r[0] for r in refused.values())}
        answered |= self.kept_in[raw.get("identity_space", name)]
        if idle := sorted(set(possible) - answered):
            raise _Problem(f"{name}: nothing answers {idle}")
        return {
            "not_committed": default,
            "interrupted": interrupted,
            "content": said,
            "said_otherwise": otherwise,
            "refused": refused,
            "deadline": deadline,
        }

    def _answer_of(
        self, outcome: Mapping[str, Any], spec: Mapping[str, Any], where: str
    ) -> dict[str, tuple[Any, ...]]:
        slots = {f["name"]: f for f in outcome["fields"]}
        stated = _keys(spec.get("fields") or {}, f"{where}.fields", set(slots))
        fields = {}
        for slot, form in slots.items():
            if slot not in stated:
                if form["optional"]:
                    continue
                raise _Problem(f"{where}.{slot}: nothing says where it comes from")
            value = self.expression(stated[slot], f"{where}.{slot}")
            if not _agree(value.sort, form["sort"]):
                raise _Problem(
                    f"{where}.{slot}: is {form['sort']}, and its value is {value.sort}"
                )
            if value.absent and value.sort is not None and not form["optional"]:
                raise _Problem(
                    f"{where}.{slot}: is needed, and its value can be absent"
                )
            if _reads(value.code, ("query",)):
                raise _Problem(
                    f"{where}.{slot}: no function of the product is asked before a refusal"
                )
            if _reads(value.code, ("wrote",)):
                raise _Problem(f"{where}.{slot}: a refusal wrote no row")
            fields[slot] = value.code
        return fields

    def _said(
        self, raw: Any, name: str
    ) -> tuple[dict[str, tuple[Any, str]] | None, str | None]:
        """What a repeat of the identity has to say again, and the answer when it says something else."""
        if raw is None:
            return None, None
        spec = _keys(
            raw,
            f"{name}.identity_says",
            {"values", "otherwise"},
            {"values", "otherwise"},
        )
        if not isinstance(spec["values"], Mapping) or not spec["values"]:
            raise _Problem(f"{name}: identity_says names no value")
        values = {}
        for column, of in spec["values"].items():
            where = f"{name}.identity_says.{column}"
            if not _NAME.fullmatch(str(column)):
                raise _Problem(f"{where}: is not a column name")
            value = self.expression(of, where)
            if value.sort in (None, "opaque"):
                raise _Problem(
                    f"{where}: is compared, so it is a value of one sort, such as a digest"
                )
            if not _reads(value.code, ("parameter",), ("const",)) or _reads(
                value.code,
                *(("row",), ("exists",), ("query",), ("clock",), ("setting",)),
                ("wrote",),
            ):
                raise _Problem(f"{where}: is not what the caller said")
            values[str(column)] = (value.code, value.sort)
        return values, str(spec["otherwise"])

    # -- identities that several operations share ------------------------------

    def declare_receipts(self, mapped: Mapping[str, Any]) -> None:
        """What the receipts of each identity space hold. Runs before any operation is lowered."""
        self.receipt_columns: dict[str, tuple[list[str], list[str]]] = {}
        self.identity_parts: dict[str, int] = {}
        self.kept_in: dict[str, set[str]] = {}
        members: dict[str, list[str]] = {}
        for name, operation in self.operations.items():
            raw = mapped[name]
            if operation["class"] != "commit" or not isinstance(raw, Mapping):
                continue
            space = str(raw.get("identity_space", name))
            if space != name and (
                not _NAME.fullmatch(space) or space in self.operations
            ):
                raise _Problem(f"{name}: {space} is not the name of an identity space")
            members.setdefault(space, []).append(name)
        for space, names in members.items():
            held = [self._receipt_of(name, mapped[name]) for name in names]
            if any(h != held[0] for h in held):
                raise _Problem(
                    f"{names}: one identity counts for them, so what is said and the answer to a repeat "
                    "have to be the same"
                )
            said, answer, parts = held[0]
            self.kept_in[space] = self._kept_refusals(names, mapped)
            if said:
                if both := sorted(set(said) & set(answer)):
                    raise _Problem(f"{space}: {both} is said and answered")
                self.receipts[space] = {**said, **answer}
                self.receipt_columns[space] = (list(said), list(answer))
                self.identity_parts[space] = parts

    def _receipt_of(
        self, name: str, raw: Mapping[str, Any]
    ) -> tuple[dict[str, str], dict[str, str], int]:
        operation = self.operations[name]
        self.begin(operation, raw)
        said, _ = self._said(raw.get("identity_says"), name)
        return (
            {column: sort for column, (_, sort) in (said or {}).items()},
            {
                f["name"]: f["sort"]
                for o in self._by_class(operation, "already_applied")
                for f in o["fields"]
            },
            1 + len(raw.get("identity_within") or []),
        )

    def _kept_refusals(
        self, names: Sequence[str], mapped: Mapping[str, Any]
    ) -> set[str]:
        """The refusals a receipt of these operations can hold. Each of them can be asked to repeat one."""
        kept = {
            str(e.get("outcome"))
            for name in names
            for e in mapped[name].get("refused") or []
            if isinstance(e, Mapping) and e.get("kept") is True
        }
        for outcome in sorted(kept):
            forms = [
                [
                    o["fields"]
                    for o in self._by_class(self.operations[n], "not_committed")
                    if o["outcome"] == outcome
                ]
                for n in names
            ]
            if any(form != forms[0] or not form for form in forms):
                raise _Problem(
                    f"{names}: {outcome} is kept under an identity that counts for them, so each of them "
                    "has this outcome, with the same fields"
                )
        return kept

    @property
    def receipts_say_more(self) -> bool:
        """Whether a receipt holds more than the answer. Only then does the schema of the store have a place."""
        return bool(self.receipts) or any(self.kept_in.values())

    # -- what a stored identity means ------------------------------------------

    def what_receipts_mean(self) -> str:
        """What every stored receipt rests on, for the digest of a store whose receipts say more than the answer.

        With another space, other parts or other values a used identity would count as new, or a true repeat as
        another request.
        """
        held = {s: [*map(list, c)] for s, c in self.receipt_columns.items()}
        kept = {s: sorted(outcomes) for s, outcomes in self.kept_in.items()}
        return json.dumps([self.counts, held, kept], sort_keys=True)

    @property
    def identities(self) -> dict[str, str]:
        """Operation -> what its identity counts within, beside the digest of a store that says no more.

        The digest of such a store is older than this and stays what it is, so that the ones that hold data open.
        """
        if self.receipts_say_more:
            return {}
        return {
            name: f"identity {name} {json.dumps(counts['within'])}"
            for name, counts in self.counts.items()
        }

    # -- the schema ------------------------------------------------------------

    def schema(self) -> str:
        """What the database is made with, as one script. Its digest is what a store asks for before it starts."""
        return "\n".join(self.statements()) + "\n"

    def read_by_all(self) -> set[Any]:
        """The records of which every scope may read the rows of the shared one."""
        return {
            spec.get("of", alias)
            for op in (self.document.get("operations") or {}).values()
            for alias, spec in ((op or {}).get("rows") or {}).items()
            if spec and spec.get("shared")
        }

    def statements(self) -> list[str]:
        """The tables, each under row security."""
        space = self.document["database_schema"]
        out = [f'CREATE SCHEMA "{space}";']
        if self.receipts_say_more:
            out.append(f"-- {self.what_receipts_mean()}")
        tables = {
            "l9_scope": (["scope text PRIMARY KEY"], False),
            "l9_receipt": (
                [
                    "scope text NOT NULL",
                    "operation text NOT NULL",
                    "identity text NOT NULL",
                    "answer json NOT NULL",
                    *(["said text", "refused text"] if self.receipts_say_more else []),
                    "PRIMARY KEY (scope, operation, identity)",
                ],
                False,
            ),
        }
        read_by_all = self.read_by_all()
        for record in self.records.values():
            lines = ["scope text NOT NULL"]
            for column in record.stored:
                free = column in record.columns and record.columns[column].optional
                lines.append(
                    f'"{column}" {self.kind(record, column)}{"" if free else " NOT NULL"}'
                )
            key = [
                *([] if record.exclusive else ["scope"]),
                *(f'"{k}"' for k in record.key),
            ]
            lines.append(f"PRIMARY KEY ({', '.join(key)})")
            for unique in self.document["records"][record.name].get("unique", []):
                lines.append(
                    f"UNIQUE (scope, {', '.join(chr(34) + u + chr(34) for u in unique)})"
                )
            tables[record.name] = (lines, record.name in read_by_all)
        own = "scope = current_setting('l9.scope', true)"
        for name, (lines, shared) in tables.items():
            table = f'"{space}"."{name}"'
            out.append(f"CREATE TABLE {table} (\n  " + ",\n  ".join(lines) + "\n);")
            out.append(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY;")
            out.append(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY;")
            out.append(
                f"CREATE POLICY own ON {table} USING ({own}) WITH CHECK ({own});"
            )
            if shared:
                text = str(self.shared).replace("'", "''")
                out.append(
                    f"CREATE POLICY shared ON {table} FOR SELECT USING (scope = '{text}');"
                )
        for index in self.page_indexes:
            record = self.records[index.record]
            columns = ", ".join(
                ["scope", *(self._in_order(record, c) for c in index.columns)]
            )
            only = " AND ".join(self._within(index.sets))
            out.append(
                f"CREATE INDEX ON {self._table(record.name)} ({columns})"
                f"{f' WHERE {only}' if only else ''};"
            )
        out.append(f'CREATE TABLE "{space}".l9_store (digest text PRIMARY KEY);')
        return out


# ── the generated module ─────────────────────────────────────────────────────


def _tree(value: Any) -> ast.expr:
    if isinstance(value, Mapping):
        return ast.Dict(
            keys=[ast.Constant(value=k) for k in value],
            values=[_tree(v) for v in value.values()],
        )
    if isinstance(value, _Function):
        return _name(value.name)
    if isinstance(value, (list, tuple)):
        return ast.Tuple(elts=[_tree(v) for v in value], ctx=ast.Load())
    return ast.Constant(value=value)


@dataclass(frozen=True)
class _Function:
    name: str


def _any(value: str) -> ast.expr:
    return ast.parse(value, mode="eval").body


def _method(
    operation: Mapping[str, Any],
    body: list[ast.stmt],
    *,
    absent: str = "_ABSENT",
    returns: str = "Answer",
) -> ast.AsyncFunctionDef:
    names = [(p["name"], p["optional"]) for p in operation["parameters"]]
    names += [("writes", False)] if operation["class"] == "commit" else []
    return ast.AsyncFunctionDef(
        name=operation["operation"],
        args=ast.arguments(
            posonlyargs=[],
            args=[ast.arg(arg="self")],
            kwonlyargs=[ast.arg(arg=n, annotation=_name("Any")) for n, _ in names],
            kw_defaults=[
                _name("_ABSENT") if optional else None for _, optional in names
            ],
            defaults=[],
        ),
        body=body,
        decorator_list=[],
        returns=_name(returns),
    )


def _store_method(operation: Mapping[str, Any]) -> ast.AsyncFunctionDef:
    name = operation["operation"]
    commits = operation["class"] == "commit"
    given = ", ".join(f'"{p["name"]}": {p["name"]}' for p in operation["parameters"])
    optional = any(p["optional"] for p in operation["parameters"])
    values = f"_given({{{given}}})" if optional else f"{{{given}}}"
    call = (
        f"await self._commit(_{name.upper()}, {values}, writes)"
        if commits
        else f"await self._read(_{name.upper()}, {values})"
    )
    return _method(operation, [ast.Return(value=_any(call))])


_MARK = "Generated by l9-semantic-compiler port-realize from "
_HEADER = (
    _MARK + "{path}\n"
    "({digest}). Do not edit: change that document and\n"
    "generate again. package-build refuses this file when it differs.\n"
)


@dataclass(frozen=True)
class Realization:
    """One generated adapter: its files, and what the package manifest records of it."""

    port_ref: str
    files: Mapping[str, bytes]
    record: Mapping[str, Any]
    # Operation -> the parameter its access token is read from. Not in the record, which other kinds have too.
    credentials: Mapping[str, str] = field(default_factory=dict)


def _module(coordinate: Any, what: str) -> tuple[PurePosixPath, str]:
    path, symbol = split_coordinate(str(coordinate))
    parts = PurePosixPath(path).parts
    if (
        symbol is None
        or not symbol.isidentifier()
        or not path.endswith(".py")
        or ".." in parts
        or path.startswith("/")
    ):
        raise _Problem(f"{what}: {coordinate} is not <path>.py::<Symbol>")
    return PurePosixPath(path), symbol


def _runtime(name: str) -> bytes:
    source = resources.files("l9_semantic_compiler.resources")
    return source.joinpath(f"{name}.py.txt").read_bytes()


def token_check() -> dict[str, Any]:
    """What the generated check asks of an access token, read from the source that is generated."""
    tree = ast.parse(_runtime(TOKEN_RUNTIME))
    constants = {
        node.targets[0].id: node.value
        for node in tree.body
        if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name)
    }
    types = constants["_TYPES"]
    if not isinstance(types, ast.Call):
        raise TypeError(f"{TOKEN_RUNTIME}: _TYPES is no frozenset(...)")
    (required,) = (
        ast.literal_eval(node.value)["require"]
        for node in ast.walk(tree)
        if isinstance(node, ast.keyword) and node.arg == "options"
    )
    (subject,) = (
        ast.literal_eval(node.value.slice)
        for node in ast.walk(tree)
        if isinstance(node, ast.Assign)
        and isinstance(node.value, ast.Subscript)
        and [ast.unparse(t) for t in node.targets] == ["subject"]
    )
    return {
        "kind": "signed_access_token",
        "algorithms": list(ast.literal_eval(constants["ALGORITHMS"])),
        # As the source lists them; the running check holds a set, which has no order.
        "token_types": [
            ast.literal_eval(e) for a in types.args for e in ast.iter_child_nodes(a)
        ],
        "required_claims": required,
        "subject_claim": subject,
        "clock_skew_seconds": ast.literal_eval(constants["CLOCK_SKEW_SECONDS"]),
        "keys_kept_seconds": ast.literal_eval(constants["KEYS_KEPT_SECONDS"]),
    }


def _text(tree: ast.Module, package: str) -> bytes:
    text = _emit_module(ast.fix_missing_locations(tree), frozenset({package}))
    compile(text, "<port realization>", "exec", dont_inherit=True)
    return text.encode("utf-8")


def _settings(value: Any, where: str) -> None:
    if isinstance(value, Mapping) and set(value) == {"one_of"}:
        texts = value["one_of"]
        if not (
            isinstance(texts, list) and texts and all(isinstance(t, str) for t in texts)
        ):
            raise _Problem(f"{where}: one_of names no texts")
    elif isinstance(value, Mapping) and set(value) == {"least"}:
        if type(value["least"]) is not int:
            raise _Problem(f"{where}: least is no integer")
    elif isinstance(value, Mapping):
        for name, member in value.items():
            _settings(member, f"{where}.{name}")
    elif value not in {"int", "bool", "opaque", "string"}:
        raise _Problem(f"{where}: {value} is no sort of a setting")


@dataclass(frozen=True)
class Provider:
    """What is different for a store in another database: its statements, its runtime module, what it needs."""

    name: str
    lowering: type[_Lowering]
    runtime: str
    requires: tuple[str, ...]
    # What keeps the tenants apart, where the server itself does not.
    tenants: str | None = None


def _providers() -> dict[str, Provider]:
    """Each provider binding a store can name. Every one of them is admitted and states the facts used here."""
    from .document_store import MONGODB, MONGODB_PROVIDER

    return {
        POSTGRESQL: Provider(
            "PostgreSQL", _Lowering, STORE_RUNTIME, tuple(_STORE_REQUIRES)
        ),
        MONGODB: MONGODB_PROVIDER,
    }


@dataclass(frozen=True)
class LoweredStore:
    """A record-store document with everything that is decided before a line of the module is written."""

    document: Mapping[str, Any]
    provider: Provider
    lowering: _Lowering
    plans: Mapping[str, dict[str, Any]]
    # Operation -> the functions of the product it asks.
    owned: Mapping[str, list[str]]
    functions: Mapping[str, tuple[PurePosixPath, str]]
    path: PurePosixPath
    symbol: str
    schema: str
    digest: str


def lower_store(
    document: Mapping[str, Any], operations: Mapping[str, Mapping[str, Any]]
) -> LoweredStore:
    _keys(
        document,
        "document",
        {
            "schema",
            "port_ref",
            "implementation_ref",
            "provider_binding_ref",
            "database_schema",
            "scope",
            "shared_scope",
            "receipt",
            "settings",
            "functions",
            "records",
            "operations",
        },
        {
            "schema",
            "port_ref",
            "implementation_ref",
            "provider_binding_ref",
            "database_schema",
            "scope",
            "operations",
        },
    )
    provider = _providers().get(document["provider_binding_ref"])
    if provider is None:
        raise _Problem(
            f"provider_binding_ref: only {sorted(_providers())} are implemented"
        )
    if not _NAME.fullmatch(str(document["database_schema"])):
        raise _Problem("database_schema: not a schema name")
    shared = document.get("shared_scope")
    if shared is not None and not (isinstance(shared, str) and shared):
        raise _Problem("shared_scope: not the name of a scope")
    _settings(document.get("settings") or {}, "settings")
    declared = {k: dict(v or {}) for k, v in (document.get("records") or {}).items()}
    uniques = {k: v.pop("unique", []) for k, v in declared.items()}
    # The unique alternatives of a key are read beside the record's own grammar.
    lowering = provider.lowering({**document, "records": declared}, operations)
    lowering.declare_records()
    lowering.document = {
        **document,
        "records": {k: {**v, "unique": uniques[k]} for k, v in declared.items()},
    }
    for name, unique in uniques.items():
        for columns in unique:
            if not columns:
                raise _Problem(f"records.{name}.unique: names no column")
            for column in columns:
                kept = lowering.records[name].columns.get(column)
                if kept is None or kept.optional or kept.sort == "opaque":
                    raise _Problem(
                        f"records.{name}.unique: {column} is no column that is always there"
                    )
    mapped = document["operations"] or {}
    if differing := sorted(set(mapped) ^ set(operations)):
        raise _Problem(f"operations: {differing} are not both declared and called")
    if external := sorted(n for n, o in operations.items() if o["class"] == "external"):
        raise _Problem(f"{external}: a store causes nothing outside itself")
    path, symbol = _module(document["implementation_ref"], "implementation_ref")
    functions = {
        str(name): _module(ref, f"functions.{name}")
        for name, ref in lowering.functions.items()
    }
    if any(p.parent != path.parent for p, _ in functions.values()):
        raise _Problem("functions: a function stands beside the generated module")
    lowering.declare_receipts(mapped)
    plans: dict[str, dict[str, Any]] = {}
    owned: dict[str, list[str]] = {}
    for name, operation in operations.items():
        lower = lowering.commit if operation["class"] == "commit" else lowering.read
        plan = lower(operation, mapped[name])
        used = list(plan["queries"])
        plan["queries"] = {q: _Function(functions[q][1]) for q in plan["queries"]}
        plans[name] = plan
        owned[name] = sorted(set(used))
    lowering.check_followed()
    if idle := sorted(set(functions) - {f for names in owned.values() for f in names}):
        raise _Problem(f"functions: {idle} are never used")
    schema = lowering.schema()
    digest = "sha256:" + hashlib.sha256(schema.encode()).hexdigest()
    return LoweredStore(
        document=document,
        provider=provider,
        lowering=lowering,
        plans=plans,
        owned=owned,
        functions=functions,
        path=path,
        symbol=symbol,
        schema=schema + lowering.ready(digest),
        digest=digest,
    )


def _record_store(
    document: Mapping[str, Any],
    operations: Mapping[str, Mapping[str, Any]],
    header: str,
) -> tuple[dict[str, bytes], dict[str, Any]]:
    store = lower_store(document, operations)
    provider, lowering, plans = store.provider, store.lowering, store.plans
    owned, functions, path, symbol = (
        store.owned,
        store.functions,
        store.path,
        store.symbol,
    )
    schema, digest, shared = store.schema, store.digest, document.get("shared_scope")
    optional = any(p["optional"] for o in operations.values() for p in o["parameters"])
    runtime = [n for n in ("_ABSENT", "Answer", "Store") if optional or n != "_ABSENT"]
    tree = ast.Module(
        body=[
            _docstring(
                f"The records behind {document['port_ref']}, in {provider.name}.\n\n{header}"
            ),
            ast.ImportFrom(
                module="__future__", names=[ast.alias(name="annotations")], level=0
            ),
            ast.Import(names=[ast.alias(name="sys")]),
            ast.ImportFrom(module="typing", names=[ast.alias(name="Any")], level=0),
            *(
                ast.ImportFrom(
                    module=stem,
                    names=[
                        ast.alias(name=f)
                        for f in sorted(
                            {f for m, f in functions.values() if m.stem == stem}
                        )
                    ],
                    level=1,
                )
                for stem in sorted({m.stem for m, _ in functions.values()})
            ),
            ast.ImportFrom(
                module=provider.runtime,
                names=[ast.alias(name=n) for n in runtime],
                level=1,
            ),
            _assign("DATABASE_SCHEMA", schema.splitlines()),
            *(
                ast.AnnAssign(
                    target=ast.Name(id=f"_{n.upper()}", ctx=ast.Store()),
                    annotation=_any("dict[str, Any]"),
                    value=_tree(p),
                    simple=1,
                )
                for n, p in plans.items()
            ),
            *(
                ast.parse(
                    "def _given(values: dict[str, Any]) -> dict[str, Any]:\n"
                    "    return {name: value for name, value in values.items() if value is not _ABSENT}\n"
                ).body
                if optional
                else []
            ),
            ast.ClassDef(
                name=symbol,
                bases=[_name("Store")],
                keywords=[],
                body=[
                    _docstring(
                        "One method for each operation the product calls on the port."
                    ),
                    _assign("SCHEMA", document["database_schema"]),
                    _assign("DIGEST", digest),
                    *(
                        [
                            ast.AnnAssign(
                                target=ast.Name(id="IDENTITIES", ctx=ast.Store()),
                                annotation=_any("dict[str, str]"),
                                value=_tree(lowering.identities),
                                simple=1,
                            )
                        ]
                        if lowering.identities
                        else []
                    ),
                    *(
                        [
                            ast.AnnAssign(
                                target=ast.Name(id="SETTINGS", ctx=ast.Store()),
                                annotation=_any("dict[str, Any]"),
                                value=_tree(document["settings"]),
                                simple=1,
                            )
                        ]
                        if document.get("settings")
                        else []
                    ),
                    *([_assign("SHARED_SCOPE", shared)] if shared is not None else []),
                    *(
                        [_assign("RECEIPTS_SAY_MORE", True)]
                        if lowering.receipts_say_more
                        else []
                    ),
                    *(_store_method(o) for o in operations.values()),
                ],
                decorator_list=[],
            ),
            # Not with print(): a repository of the organization has no call of it under src/.
            *ast.parse(
                'if __name__ == "__main__":\n'
                '    sys.stdout.write("\\n".join(DATABASE_SCHEMA) + "\\n")\n'
            ).body,
        ],
        type_ignores=[],
    )
    files = {
        str(path): _text(tree, path.parent.name),
        str(path.parent / f"{STORE_CORE}.py"): _runtime(STORE_CORE),
        str(path.parent / f"{provider.runtime}.py"): _runtime(provider.runtime),
    }
    requires = list(provider.requires)
    if any(p.get("credential") for p in plans.values()):
        requires += _TOKEN_REQUIRES
        files[str(path.parent / f"{TOKEN_RUNTIME}.py")] = _runtime(TOKEN_RUNTIME)
    return files, {
        "provider_binding_ref": document["provider_binding_ref"],
        "database_schema_digest": digest,
        **({"tenants": provider.tenants} if provider.tenants else {}),
        "requires": requires,
        **(
            {
                "commit_identity": _IDENTITY_RULE
                + (_IDENTITY_SAYS if lowering.receipts else "")
            }
            if any(o["class"] == "commit" for o in operations.values())
            else {}
        ),
        "product_functions": {n: str(r) for n, r in lowering.functions.items()},
        # Every scope reads what these commits write in this one, so nobody but its keeper gets a role there.
        **(
            {
                "shared_scope": {
                    "scope": shared,
                    "written_by": sorted(
                        n for n, p in plans.items() if p.get("in_shared_scope")
                    ),
                }
            }
            if shared is not None
            else {}
        ),
        "operations": {
            n: {
                "class": o["class"],
                "product_functions": owned[n],
                **(
                    {"identity_within": plans[n]["identity_within"]}
                    if o["class"] == "commit"
                    else {}
                ),
                **_what_a_commit_adds(plans[n], n),
            }
            for n, o in operations.items()
        },
    }


def _what_a_commit_adds(plan: Mapping[str, Any], name: str) -> dict[str, Any]:
    """For the manifest: what of an operation goes beyond the plain commit protocol. Empty for most."""
    kept = sorted({r[0] for r in (plan.get("refused") or {}).values() if r[1]})
    space = plan.get("identity_space", name)
    return {
        **(
            {
                "identity_says": {
                    "values": sorted(plan["content"]),
                    "otherwise": plan["said_otherwise"],
                }
            }
            if plan.get("content")
            else {}
        ),
        **({"identity_space": space} if space != name else {}),
        **({"kept_refusals": kept} if kept else {}),
        **({"answers_with": sorted(plan["says"])} if plan.get("says") else {}),
        **(
            {"writes_every_row": {e[0]: {"most": e[5]} for e in plan["every"]}}
            if plan.get("every")
            else {}
        ),
        **(
            {
                "pages": {
                    p["name"]: {
                        "record": p["record"],
                        "order": [c for c, _, _ in p["after"]],
                        "most": p["most"],
                        "position": p["position"],
                    }
                    for p in plan["pages"]
                }
            }
            if plan.get("pages")
            else {}
        ),
        **(
            {
                "deadline": dict(
                    zip(("parameter", "reserve_ms"), plan["deadline"], strict=True)
                )
            }
            if plan["deadline"]
            else {}
        ),
    }


def _unbound(
    document: Mapping[str, Any],
    operations: Mapping[str, Mapping[str, Any]],
    header: str,
) -> tuple[dict[str, bytes], dict[str, Any]]:
    """No provider for the port, or for the operations of it that no given object serves."""
    needed = {"schema", "port_ref", "implementation_ref", "reason"}
    _keys(document, "document", needed | {"served"}, needed)
    served = {str(k): str(v) for k, v in (document.get("served") or {}).items()}
    if not set(served) <= set(operations) or not all(
        _NAME.fullmatch(v) for v in served.values()
    ):
        raise _Problem(
            "served: names an operation to the argument whose object serves it"
        )
    path, symbol = _module(document["implementation_ref"], "implementation_ref")
    message = f"{document['port_ref']} has no provider: {document['reason']}"
    given = list(dict.fromkeys(served.values()))

    def method(name: str, operation: Mapping[str, Any]) -> ast.AsyncFunctionDef:
        if name not in served:
            return _method(
                operation,
                ast.parse("raise ConnectionError(REASON)").body,
                absent="None",
                returns="NoReturn",
            )
        if any(p["optional"] for p in operation["parameters"]):
            raise _Problem(f"served: {name} has an optional parameter")
        names = [p["name"] for p in operation["parameters"]]
        names += ["writes"] if operation["class"] == "commit" else []
        passed = ", ".join(f"{n}={n}" for n in names)
        call = f"await self._{served[name]}.{name}({passed})"
        return _method(operation, [ast.Return(value=_any(call))], returns="Any")

    tree = ast.Module(
        body=[
            _docstring(
                f"{'Part of' if served else 'No provider stands behind'} "
                f"{document['port_ref']}{' has no provider' if served else ''}.\n\n{header}"
            ),
            ast.ImportFrom(
                module="__future__", names=[ast.alias(name="annotations")], level=0
            ),
            ast.ImportFrom(
                module="typing",
                names=[
                    ast.alias(name=n)
                    for n in ("Any", "NoReturn")
                    if n == "Any" or set(served) != set(operations)
                ],
                level=0,
            ),
            _assign("REASON", message),
            ast.ClassDef(
                name=symbol,
                bases=[],
                keywords=[],
                body=[
                    _docstring(
                        "A call nobody serves raises, so the calling behavior has no answer and "
                        "causes nothing."
                    ),
                    *(
                        [
                            ast.FunctionDef(
                                name="__init__",
                                args=ast.arguments(
                                    posonlyargs=[],
                                    args=[ast.arg(arg="self")]
                                    + [
                                        ast.arg(arg=g, annotation=_name("Any"))
                                        for g in given
                                    ],
                                    kwonlyargs=[],
                                    kw_defaults=[],
                                    defaults=[],
                                ),
                                body=[
                                    ast.parse(f"self._{g} = {g}").body[0] for g in given
                                ],
                                decorator_list=[],
                                returns=ast.Constant(value=None),
                            )
                        ]
                        if given
                        else []
                    ),
                    *(
                        method(name, operation)
                        for name, operation in operations.items()
                    ),
                ],
                decorator_list=[],
            ),
        ],
        type_ignores=[],
    )
    return {str(path): _text(tree, path.parent.name)}, {
        "reason": document["reason"],
        "unbound_operations": sorted(set(operations) - set(served)),
    }


_FORMS = {RECORD_STORE_SCHEMA: _record_store, UNBOUND_PORT_SCHEMA: _unbound}


# ── the product ──────────────────────────────────────────────────────────────


def _inside(root: Path, name: Any) -> Path:
    path = PurePosixPath(str(name))
    target = root / path
    if (
        path.is_absolute()
        or ".." in path.parts
        or not target.resolve().is_relative_to(root.resolve())
    ):
        raise UnresolvedReference(
            "a port realization names a path outside the product",
            diagnostics={"path": str(name)},
        )
    if not target.is_file():
        raise UnresolvedReference(
            "a port realization names a file that is not there",
            diagnostics={"path": str(name)},
        )
    return target


def _source_surfaces(repository: Mapping[str, Any]) -> list[Mapping[str, Any]]:
    """The declared sources of every group: a product names its groups itself, and a role says what a source is.

    This runs before Stage 13 judges the RepositorySpec.
    """
    found: Any = repository
    path = []
    for key in ("source_surfaces", "authoritative"):
        path.append(key)
        found = found.get(key) or {}
        if not isinstance(found, Mapping):
            raise _misshapen(path, "a mapping")
    for name, group in found.items():
        if group and not (
            isinstance(group, list) and all(isinstance(s, Mapping) for s in group)
        ):
            raise _misshapen([*path, str(name)], "a list of mappings")
    return [surface for group in found.values() for surface in group or []]


def _misshapen(path: Sequence[str], shape: str) -> InvalidSpec:
    return InvalidSpec(
        "a declaration does not have the shape its readers need",
        diagnostics={"problems": [f"repository-spec: {'.'.join(path)} is not {shape}"]},
    )


@dataclass(frozen=True)
class DeclaredDocument:
    """One document of the RepositorySpec's ``port_realizations``, and how the behaviors call its port."""

    name: str
    digest: str
    document: Mapping[str, Any]
    operations: dict[str, dict[str, Any]]

    @property
    def port_ref(self) -> str:
        return str(self.document["port_ref"])


def declared_documents(
    topology: Mapping[str, Any], repository: Mapping[str, Any], repo_root: Path
) -> Iterator[DeclaredDocument]:
    """Each declared document, read and bound to the port that the topology gives its implementation."""
    declared = repository.get(REALIZATIONS)
    if declared is None:
        return
    if (
        not isinstance(declared, Mapping)
        or set(declared) != {"schema", "documents"}
        or declared["schema"] != REALIZATIONS_SCHEMA
        or not isinstance(declared["documents"], list)
        or not declared["documents"]
    ):
        raise InvalidSpec(
            f"{REALIZATIONS} declares schema {REALIZATIONS_SCHEMA} and documents",
            diagnostics={"field": REALIZATIONS},
        )
    surfaces = _source_surfaces(repository)
    behaviors = [
        load_behavior_document(
            _inside(repo_root, s["path"]).read_bytes(), source=s["path"]
        )
        for s in surfaces
        if s.get("semantic_role") == "behavior_contract"
    ]
    declared_adapters = topology.get("adapters") or {}
    adapters = [
        a for group in _ADAPTER_GROUPS for a in declared_adapters.get(group) or []
    ]
    ports = {
        p.get("port_ref"): p
        for p in (topology.get("ports") or {}).get("outbound") or []
    }
    realized: set[Any] = set()
    for name in declared["documents"]:
        raw = _inside(repo_root, name).read_bytes()
        try:
            document = yaml.safe_load(raw)
        except (yaml.YAMLError, ValueError) as exc:
            # A date that does not exist is a ValueError.
            problem = f"not readable as YAML: {' '.join(str(exc).split())}"
            raise _refuse(str(name), [problem]) from exc
        if dates := date_places(document):
            raise _refuse(str(name), UnquotedDate(dates).diagnostics["problems"])
        digest = "sha256:" + hashlib.sha256(raw).hexdigest()
        try:
            form = (
                _FORMS.get(str(document.get("schema")))
                if isinstance(document, Mapping)
                else None
            )
            if form is None:
                raise _Problem(f"schema: expected one of {sorted(_FORMS)}")
            port_ref = document.get("port_ref")
            if port_ref not in ports or port_ref in realized:
                raise _Problem(
                    f"port_ref: {port_ref} is no outbound port, or is realized twice"
                )
            bound = {
                ports[port_ref].get("implementation_ref"),
                *(
                    a.get("implementation_ref")
                    for a in adapters
                    if a.get("realizes_port") == port_ref
                ),
            }
            if document.get("implementation_ref") not in bound:
                raise _Problem(
                    f"implementation_ref: the topology binds {sorted(map(str, bound))} to the port"
                )
            operations = copy.deepcopy(_port_operations(behaviors, port_ref))
        except _Problem as exc:
            raise _refuse(str(name), [str(exc)]) from exc
        realized.add(port_ref)
        yield DeclaredDocument(str(name), digest, document, operations)


def compile_port_realizations(
    topology: Mapping[str, Any], repository: Mapping[str, Any], repo_root: Path
) -> list[Realization]:
    """Every adapter the RepositorySpec's ``port_realizations`` declares, generated in memory."""
    built: list[Realization] = []
    for found in declared_documents(topology, repository, repo_root):
        name, digest, document = found.name, found.digest, found.document
        try:
            files, more = _FORMS[str(document["schema"])](
                document, found.operations, _HEADER.format(path=name, digest=digest)
            )
        except _Problem as exc:
            raise _refuse(str(name), [str(exc)]) from exc
        built.append(
            Realization(
                found.port_ref,
                files,
                {
                    "port_ref": found.port_ref,
                    "document": {
                        "path": str(name),
                        "digest": digest,
                        "schema": document["schema"],
                    },
                    "authority_status": AUTHORITY_STATUS,
                    "files": [
                        {"path": p, "digest": "sha256:" + hashlib.sha256(c).hexdigest()}
                        for p, c in sorted(files.items())
                    ],
                    **more,
                },
                {
                    str(operation): str(plan["credential"]["parameter"])
                    for operation, plan in (document.get("operations") or {}).items()
                    if isinstance(plan, Mapping) and plan.get("credential")
                }
                if document["schema"] == RECORD_STORE_SCHEMA
                else {},
            )
        )
    return built


def stale_files(built: Sequence[Realization], repo_root: Path) -> list[str]:
    """The generated files that are missing or whose bytes differ."""
    return sorted(
        {
            path
            for realization in built
            for path, content in realization.files.items()
            if not (repo_root / path).is_file()
            or (repo_root / path).read_bytes() != content
        }
    )


def write_port_realizations(built: Sequence[Realization], repo_root: Path) -> list[str]:
    """Write the files that are not current; a file nobody generated is never replaced."""
    stale = stale_files(built, repo_root)
    foreign = [
        path
        for path in stale
        if (repo_root / path).exists()
        and not _generated((repo_root / path).read_bytes())
    ]
    if foreign:
        raise OutputPathForbidden(
            "a file that was not generated stands where a port realization is written",
            diagnostics={"files": foreign},
        )
    content = {p: c for realization in built for p, c in realization.files.items()}
    for path in stale:
        atomic_write_if_changed_bytes(repo_root / path, content[path])
    return stale


def _generated(content: bytes) -> bool:
    return any(
        mark in content
        for mark in (
            _MARK.encode(),
            b"Do not\nedit: regenerate.",
            b"Do not edit: regenerate.",
        )
    )


def current_port_realizations(
    topology: Mapping[str, Any], repository: Mapping[str, Any], repo_root: Path
) -> list[Realization]:
    """Every declared realization; a file that is not its generated bytes is refused."""
    built = compile_port_realizations(topology, repository, repo_root)
    if stale := stale_files(built, repo_root):
        raise RevisionMismatch(
            "a generated port realization is not current; run port-realize",
            diagnostics={"files": stale},
        )
    return built


def verified_port_realizations(
    topology: Mapping[str, Any], repository: Mapping[str, Any], repo_root: Path
) -> list[dict[str, Any]]:
    """The record of every declared realization, refused as :func:`current_port_realizations` refuses."""
    return [
        dict(b.record)
        for b in current_port_realizations(topology, repository, repo_root)
    ]


__all__ = [
    "REALIZATIONS",
    "Realization",
    "compile_port_realizations",
    "current_port_realizations",
    "stale_files",
    "token_check",
    "verified_port_realizations",
    "write_port_realizations",
]

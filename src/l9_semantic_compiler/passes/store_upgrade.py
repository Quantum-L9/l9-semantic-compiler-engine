"""What a database that holds data needs when the declaration of its store has changed (docs/adr/0052).

A generated store opens only a database whose ``l9_store`` has its digest. Here the declaration that runs now and the
new one are lowered by the same compiler and compared. Where the new one only adds, this writes a script that the owner
of the database runs. It adds, and then writes the new digest beside the old one. Everything else is refused by name.

Above all a used identity may not become usable again. So what an identity counts within, what a repeat has to say and
the name its receipts lie under stay what they are, and the script asks the database itself and not the old declaration.
"""

from __future__ import annotations

import json
from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ..engine.canonical import atomic_write_if_changed_bytes
from ..engine.errors import InvalidSpec
from .document_store import MONGODB
from .port_realization import (
    POSTGRESQL,
    RECORD_STORE_SCHEMA,
    DeclaredDocument,
    LoweredStore,
    _Counter,
    _Problem,
    _Record,
    declared_documents,
    lower_store,
)

# How long a statement waits for the program that still writes. A store gives up on a lock after three seconds.
LOCK_SECONDS = 5


@dataclass
class Upgrade:
    """What one store adds, and the two scripts for its database."""

    port_ref: str
    database: str
    old: LoweredStore
    new: LoweredStore
    records: list[str] = field(default_factory=list)
    columns: list[tuple[str, str]] = field(default_factory=list)
    commits: list[str] = field(default_factory=list)
    retired: list[str] = field(default_factory=list)
    # Names under which receipts of the new commits will lie, and none may lie yet.
    names: list[str] = field(default_factory=list)
    followed: list[tuple[str, str, _Counter]] = field(default_factory=list)
    unused: list[str] = field(default_factory=list)
    unknown_to_old: dict[str, list[str]] = field(default_factory=dict)

    @property
    def needed(self) -> bool:
        return self.replaces or bool(_identity_lines(self)[1])

    @property
    def replaces(self) -> bool:
        """Whether the old program asks for another digest. Without that nothing tells the two apart."""
        return self.old.digest != self.new.digest

    def record(self) -> dict[str, Any]:
        told: dict[str, Any] = {
            "port_ref": self.port_ref,
            "database_schema": self.database,
            "from_digest": self.old.digest,
            "to_digest": self.new.digest,
            "adds": {
                "records": self.records,
                "columns": [f"{r}.{c}" for r, c in self.columns],
                "commits": self.commits,
                "indexes": [s for s in _added(self) if _is_index(s)],
            },
        }
        if self.retired:
            told["retired"] = self.retired
        if self.unused:
            told["indexes_that_stay_unused"] = self.unused
        if self.unknown_to_old:
            # What the old program commits while it goes on has none of these.
            told["not_written_by_the_old_program"] = self.unknown_to_old
        return told


def compare(
    port_ref: str, old: LoweredStore, new: LoweredStore, retired: Collection[str] = ()
) -> Upgrade:
    """What *new* adds to *old*. Raises with every difference that is no addition."""
    found = Upgrade(port_ref, str(new.document["database_schema"]), old, new)
    wrong = [
        f"{name}: {old.document.get(name)} became {new.document.get(name)}, and that is another database"
        if name == "provider_binding_ref"
        else f"{name}: was {old.document.get(name)} and is {new.document.get(name)}, and the data lies under the old one"
        for name in ("provider_binding_ref", "database_schema", "scope", "shared_scope")
        if old.document.get(name) != new.document.get(name)
    ]
    if wrong:
        raise _refused(port_ref, wrong)
    wrong += _records(found)
    wrong += _identities(found, retired)
    wrong += _followed(found)
    if wrong:
        raise _refused(port_ref, wrong)
    there = set(new.lowering.statements())
    found.unused = [
        s for s in old.lowering.statements() if _is_index(s) and s not in there
    ]
    for name, before in old.lowering.written_by.items():
        now = new.lowering.written_by.get(name)
        if now is None:
            continue
        more = [
            r if r not in before.values else f"{r}.{c}"
            for r, columns in now.values.items()
            for c in columns
            if c not in before.values.get(r, {})
        ]
        if more:
            found.unknown_to_old[name] = list(dict.fromkeys(more))
    return found


def _is_index(statement: str) -> bool:
    return statement.startswith("CREATE INDEX") or ".createIndex(" in statement


def _refused(port_ref: str, problems: Sequence[str]) -> InvalidSpec:
    return InvalidSpec(
        "the schema of a store that holds data changes in a way that does not only add",
        diagnostics={"port_ref": port_ref, "problems": list(problems)},
    )


# ── the records ──────────────────────────────────────────────────────────────


def _records(found: Upgrade) -> list[str]:
    old, new = found.old.lowering, found.new.lowering
    wrong = [
        f"records.{n}: is gone, and its rows are not"
        for n in old.records
        if n not in new.records
    ]
    found.records = [n for n in new.records if n not in old.records]
    for name, was in old.records.items():
        if name not in new.records:
            continue
        record, where = new.records[name], f"records.{name}"
        for what, before, now in (
            ("key", was.key, record.key),
            ("counter", was.counter, record.counter),
            ("once", was.once, record.once),
            ("exclusive", was.exclusive, record.exclusive),
            ("absent", was.absent, record.absent),
            ("unique", _unique(old, name), _unique(new, name)),
        ):
            if before != now:
                wrong.append(
                    f"{where}.{what}: was {before} and is {now}, and the rows were written under the old one"
                )
        wrong += _columns(found, name, was, record)
    if opened := sorted(
        map(str, (new.read_by_all() - old.read_by_all()) & set(old.records))
    ):
        wrong.append(
            f"records: {opened} can be read by every scope now, and the rows were written for one"
        )
    return wrong


def _unique(lowering: Any, name: str) -> Any:
    return lowering.document["records"][name].get("unique", [])


def _columns(found: Upgrade, name: str, was: _Record, now: _Record) -> list[str]:
    wrong = []
    for column, before in was.columns.items():
        where = f"records.{name}.{column}"
        if column not in now.columns:
            wrong.append(f"{where}: is gone, and its values are not")
        elif now.columns[column].sort != before.sort:
            wrong.append(
                f"{where}: was {before.sort} and is {now.columns[column].sort}"
            )
        elif now.columns[column].optional != before.optional:
            wrong.append(
                f"{where}: was {_need(before.optional)} and is {_need(now.columns[column].optional)}"
            )
    for column, spec in now.columns.items():
        if column in was.columns:
            continue
        if not spec.optional:
            wrong.append(
                f"records.{name}.{column}: is new and needed, and the rows that are there have no value for it"
            )
        found.columns.append((name, column))
    return wrong


def _need(optional: bool) -> str:
    return "optional" if optional else "needed"


# ── what an identity means ───────────────────────────────────────────────────


def _identities(found: Upgrade, retired: Collection[str]) -> list[str]:
    old, new = found.old.lowering, found.new.lowering
    wrong = []
    found.commits = [n for n in new.counts if n not in old.counts]
    gone = [n for n in old.counts if n not in new.counts]
    found.retired = sorted(set(gone) & set(retired))
    if idle := sorted(set(retired) - set(gone)):
        wrong.append(
            f"--retired: {idle} are no commits of the old declaration that the new one leaves out"
        )
    for name in sorted(set(gone) - set(retired)):
        wrong.append(
            f"{name}: is gone. If it has another name now, its used identities would count as new. "
            f"If nobody calls it any more, say --retired {name}"
        )
    for name, before in old.counts.items():
        now = new.counts.get(name)
        if now is None or now == before:
            continue
        for what, text in (
            ("within", "what its identity counts within"),
            ("space", "the name its receipts lie under"),
            ("says", "what a repeat has to say again"),
        ):
            if before[what] != now[what]:
                wrong.append(f"{name}: {text} was {before[what]} and is {now[what]}")
    if old.receipts_say_more != new.receipts_say_more:
        wrong.append(
            "receipts hold more than the answer now, or no longer do, and those that are there were written as before"
        )
    spaces = {c["space"] for c in old.counts.values()}
    for name in found.commits:
        mine = new.counts[name]
        others = [
            c["within"] for c in old.counts.values() if c["space"] == mine["space"]
        ]
        if others and mine["within"] not in others:
            wrong.append(
                f"{name}: its identity counts within {mine['within']}, and under {mine['space']} lie receipts that "
                f"count within {others[0]}"
            )
    for space in sorted(spaces & {c["space"] for c in new.counts.values()}):
        was, now_kept = (sorted(o.kept_in.get(space, ())) for o in (old, new))
        if was != now_kept:
            wrong.append(
                f"{space}: the refusals that a receipt can hold were {was} and are {now_kept}"
            )
        if old.receipt_columns.get(space) != new.receipt_columns.get(space):
            wrong.append(f"{space}: a receipt holds other values now")
    found.names = sorted({new.counts[n]["space"] for n in found.commits} - spaces)
    return wrong


# ── a position that somebody comes back with ─────────────────────────────────


def _followed(found: Upgrade) -> list[str]:
    """A followed number of a record that is there: the old program goes on writing it, and wrote what is there."""
    old, new = found.old.lowering, found.new.lowering
    wrong = []
    before = {(record, column) for _, record, column in old.followed}
    for where, record, column in new.followed:
        if record not in old.records or (record, column) in before:
            continue
        if found.new.document["provider_binding_ref"] == MONGODB:
            wrong.append(
                f"{where}: {record} holds rows already, and nothing asks a MongoDB whether their numbers can be followed"
            )
            continue
        old.followed = [(where, record, column)]
        try:
            if any(record in w.values for w in old.written_by.values()):
                old.check_followed()
                if old.counted[record, column] != new.counted[record, column]:
                    raise _Problem(f"{where}: {record}.{column} had another counter")
        except _Problem as problem:
            wrong.append(f"{problem} (in the declaration that runs now)")
        found.followed.append((record, column, new.counted[record, column]))
    return wrong


# ── the scripts ──────────────────────────────────────────────────────────────


def scripts(upgrade: Upgrade) -> dict[str, str]:
    """File name -> text: the script that adds, and the one that lets the old program start no more."""
    write, suffix = {
        POSTGRESQL: (_postgresql, "sql"),
        MONGODB: (_mongodb, "js"),
    }[str(upgrade.new.document["provider_binding_ref"])]
    add, retire = write(upgrade)
    found = {f"{upgrade.database}.1-add.{suffix}": add}
    if upgrade.replaces:
        found[f"{upgrade.database}.2-retire-old-program.{suffix}"] = retire
    return found


def _explained(upgrade: Upgrade, mark: str, second: bool) -> str:
    """What the owner of the database reads before running it."""
    if second:
        lines = [
            f"The second script for {upgrade.database}, and the end of going back.",
            "",
            "Run it when no program of the old declaration runs any more, and none will be started. It takes away",
            f"{upgrade.old.digest},",
            "so that none of them can start again. One that still runs goes on: a database does not show which program",
            "holds a connection. Whoever runs this has to be sure. The first script does not run it.",
        ]
    else:
        lines = [
            f"Adds to {upgrade.database} what its new declaration adds. Nothing is changed, filled in or taken away.",
            "",
            f"from {upgrade.old.digest}",
            f"to   {upgrade.new.digest}",
            "",
            "1. Run this as the owner of the database, while the old program goes on. Run a second time it does nothing.",
            *(
                [
                    f"2. Give the role of the service the same rights on {', '.join(upgrade.records)} as on the other records."
                ]
                if upgrade.records and mark == "--"
                else []
            ),
            "Then start the new program. Before this it refuses to start, and afterwards the old one can still be started.",
        ]
        if mark == "--" and any(map(_is_index, _added(upgrade))):
            lines += [
                "",
                "While it builds an index every commit of a program waits, and reads go on. Measured: one to two seconds for a",
                "million rows of that record. A program gives up after three seconds and answers that nothing was committed.",
            ]
        for name, more in upgrade.unknown_to_old.items():
            lines.append(
                f"What the old program commits with {name} has no {', '.join(more)}."
            )
        for name in upgrade.retired:
            lines.append(
                f"{name} is retired. Its receipts stay, and no new commit can have its name."
            )
        for index in upgrade.unused:
            lines.append(f"No longer used, and left where it is: {index}")
    return "\n".join(f"{mark} {line}".rstrip() for line in lines) + "\n"


def _added(upgrade: Upgrade) -> list[str]:
    """The statements of the new schema that the old one does not have, but for the tables it has."""
    there = set(upgrade.old.lowering.statements())
    names = [*upgrade.old.lowering.records, "l9_scope", "l9_receipt", "l9_store"]
    kept = tuple(
        f'CREATE TABLE "{upgrade.database}"{dot}{name}{quote} ('
        for name in names
        for dot, quote in (('."', '"'), (".", ""))
    )
    return [
        s
        for s in upgrade.new.lowering.statements()
        if s not in there and not s.startswith((*kept, "--", "//"))
    ]


def _identity_lines(upgrade: Upgrade) -> tuple[dict[str, str], dict[str, str]]:
    """The lines of the commits that were there, and those of the new ones."""
    old, new = upgrade.old.lowering.identities, upgrade.new.lowering.identities
    return dict(old), {n: text for n, text in new.items() if n not in old}


def _text(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def _array(values: Iterable[str]) -> str:
    return f"ARRAY[{', '.join(map(_text, values))}]::text[]"


def _raise(message: str, *given: str) -> str:
    return f"RAISE EXCEPTION {', '.join([_text(message), *given])};"


def _postgresql(upgrade: Upgrade) -> tuple[str, str]:
    store = f'"{upgrade.database}".l9_store'
    before, added = _identity_lines(upgrade)
    body = _opened(upgrade, store, before, added)
    if hidden := _checked_rows(upgrade):
        # These tables are closed to everybody while they are read, so that ends before anything is built.
        body += [
            *hidden,
            "COMMIT;",
            *_opened(upgrade, store, before, added),
        ]
    lowering, statements = upgrade.new.lowering, _added(upgrade)
    first: list[str] = []
    last: list[str] = []
    for name, column in upgrade.columns:
        kind = lowering.kind(lowering.records[name], column)
        table = f'"{upgrade.database}"."{name}"'
        # A new column closes its table to readers too, until this ends. So it comes last, unless an index needs it.
        needed = any(f"ON {table} " in s and f'"{column}"' in s for s in statements)
        (first if needed else last).append(
            f'ALTER TABLE {table} ADD COLUMN "{column}" {kind};'
        )
    body += [*first, *statements, *last]
    written = ", ".join(f"({_text(t)})" for t in [*added.values(), upgrade.new.digest])
    body.append(f"INSERT INTO {store} VALUES {written} ON CONFLICT DO NOTHING;")
    if upgrade.records:
        body.append(
            f"RAISE NOTICE 'the role of the service has no rights yet on: {', '.join(upgrade.records)}';"
        )
    retire = [
        f"IF NOT EXISTS (SELECT FROM {store} WHERE digest = {_text(upgrade.new.digest)}) THEN",
        f"  {_raise('the first script did not run here, and nothing was changed')}",
        "END IF;",
        f"DELETE FROM {store} WHERE digest = {_text(upgrade.old.digest)};",
    ]
    return (
        _explained(upgrade, "--", False)
        + "-- One statement, and not inside a transaction of yours. What it adds takes effect together or not at all.\n"
        + _block(["found text;"], body),
        _explained(upgrade, "--", True) + _block([], retire),
    )


def _opened(
    upgrade: Upgrade, store: str, before: Mapping[str, str], added: Mapping[str, str]
) -> list[str]:
    """Whether this is the database that the old declaration made, and says what its identities mean."""
    every = {**before, **added}
    done = _array([*added.values(), upgrade.new.digest])
    body = [
        f"PERFORM set_config('lock_timeout', '{LOCK_SECONDS}s', true);",
        f"IF to_regclass({_text(store)}) IS NULL THEN",
        f"  {_raise(f'there is no store {upgrade.database} in this database, and nothing was changed')}",
        "END IF;",
        "-- Two that run this at once come one after the other. A program can start meanwhile.",
        f"LOCK TABLE {store} IN SHARE ROW EXCLUSIVE MODE;",
        f"IF NOT EXISTS (SELECT unnest({done}) EXCEPT SELECT digest FROM {store}) THEN",
        "  RAISE NOTICE 'this was added already, and nothing was changed';",
        "  RETURN;",
        "END IF;",
        f"IF NOT EXISTS (SELECT FROM {store} WHERE digest = {_text(upgrade.old.digest)}) THEN",
        f"  {_raise('this database was not made by the declaration that this starts from, and nothing was changed')}",
        "END IF;",
    ]
    if every:
        body += [
            "-- What the identities of this database count within is asked of it, and never taken from a declaration.",
            f"SELECT string_agg(digest, '; ') INTO found FROM {store}",
            f"  WHERE digest LIKE 'identity %' AND NOT digest = ANY({_array(every.values())})",
            f"  AND split_part(digest, ' ', 2) = ANY({_array(every)});",
            "IF found IS NOT NULL THEN",
            f"  {_raise('identities of this database count within something else, and nothing was changed: %', 'found')}",
            "END IF;",
        ]
    if before:
        statement = f"format({_text(f'INSERT INTO {store} VALUES (%L);')}, line)"
        body += [
            f"SELECT string_agg({statement}, ' ') INTO found",
            f"  FROM unnest({_array(before.values())}) AS line WHERE line NOT IN (SELECT digest FROM {store});",
            "IF found IS NOT NULL THEN",
            f"  {_raise(_UNSAID + ' %', 'found')}",
            "END IF;",
        ]
    return [
        *body,
        "-- Every commit of a program writes here first. So those that run end before this goes on, and the next ones wait",
        "-- before they hold anything that this could wait for.",
        f'LOCK TABLE "{upgrade.database}"."l9_scope" IN SHARE ROW EXCLUSIVE MODE;',
    ]


_UNSAID = (
    "this database does not say what its identities count within, and nothing was changed. If it was not changed "
    "since the first commit, its owner writes it down, and then runs this again:"
)


def _checked_rows(upgrade: Upgrade) -> list[str]:
    """What only the rows themselves can answer. Nothing where no answer is needed."""
    space = f'"{upgrade.database}"'
    receipts = f'{space}."l9_receipt"'
    tables = [receipts] if upgrade.names or upgrade.retired else []
    for record, _, counter in upgrade.followed:
        tables += [f'{space}."{record}"', f'{space}."{counter.record}"']
    if not tables:
        return []
    tables = list(dict.fromkeys(tables))
    body = [
        "-- Row security hides the rows of every scope from the owner too. It is off for this check and for nobody else:",
        "-- the tables are closed meanwhile. Where it is still on, the check fails and does not see nothing.",
        *(f"ALTER TABLE {t} NO FORCE ROW LEVEL SECURITY;" for t in tables),
        "PERFORM set_config('row_security', 'off', true);",
    ]
    if upgrade.names:
        body += [
            "SELECT string_agg(DISTINCT operation, ', ') INTO found"
            f" FROM {receipts} WHERE operation = ANY({_array(upgrade.names)});",
            "IF found IS NOT NULL THEN",
            f"  {_raise(_USED + ' %', 'found')}",
            "END IF;",
        ]
    for name, lies in _retired_spaces(upgrade).items():
        body += [
            f"SELECT count(*)::text INTO found FROM {receipts} WHERE operation = {_text(lies)};",
            f"RAISE NOTICE '{name} is retired, and % receipts stay under {lies}', found;",
        ]
    for record, column, counter in upgrade.followed:
        on = " AND ".join(
            ["c.scope = r.scope", *(f'c."{k}" = r."{c}"' for k, c in counter.place)]
        )
        above = (
            f"{record} has a row with a number above {counter.record}.{counter.column}, so it cannot be followed, "
            "and nothing was changed"
        )
        body += [
            f'IF EXISTS (SELECT FROM {space}."{record}" AS r LEFT JOIN {space}."{counter.record}" AS c ON {on}',
            f'  WHERE c."{counter.column}" IS NULL OR r."{column}" > c."{counter.column}") THEN',
            f"  {_raise(above)}",
            "END IF;",
        ]
    return [*body, *(f"ALTER TABLE {t} FORCE ROW LEVEL SECURITY;" for t in tables)]


_USED = "receipts lie under the name of a new commit already, and nothing was changed:"


def _retired_spaces(upgrade: Upgrade) -> dict[str, str]:
    """Retired commit -> the name its receipts lie under."""
    counts = upgrade.old.lowering.counts
    return {name: str(counts[name]["space"]) for name in upgrade.retired}


def _block(declared: Sequence[str], body: Sequence[str]) -> str:
    lines = "\n".join(body).splitlines()
    return "\n".join(
        [
            "DO $l9$",
            *(["DECLARE", *(f"  {d}" for d in declared)] if declared else []),
            "BEGIN",
            *(f"  {line}" for line in lines),
            "END",
            "$l9$;",
            "",
        ]
    )


def _mongodb(upgrade: Upgrade) -> tuple[str, str]:
    before, added = _identity_lines(upgrade)
    every = {**before, **added}
    created: list[str] = []
    indexed: list[str] = []
    for statement in _added(upgrade):
        (created if ".createCollection(" in statement else indexed).append(statement)
    place = f"db = db.getSiblingDB({json.dumps(upgrade.database)});"
    script = [
        "(function () {",
        '  const store = db.getCollection("l9_store");',
        '  const kept = store.find().readConcern("majority").toArray().map((line) => line._id);',
        f"  if ({json.dumps([*added.values(), upgrade.new.digest])}.every((line) => kept.includes(line))) {{",
        '    print("this was added already, and nothing was changed");',
        "    return;",
        "  }",
        f"  if (!kept.includes({json.dumps(upgrade.old.digest)})) {{",
        '    throw new Error("this database was not made by the declaration that this starts from, and nothing was changed");',
        "  }",
    ]
    if every:
        script += [
            "  // What the identities of this database count within is asked of it, and never taken from a declaration.",
            f"  const every = {json.dumps(every)};",
            '  const said = kept.filter((line) => line.startsWith("identity "));',
            '  const other = said.filter((line) => (every[line.split(" ")[1]] || line) !== line);',
            "  if (other.length) {",
            '    throw new Error("identities of this database count within something else, and nothing was changed: " + other.join("; "));',
            "  }",
        ]
    if before:
        script += [
            f"  const missing = {json.dumps(list(before.values()))}.filter((line) => !kept.includes(line));",
            "  if (missing.length) {",
            "    const lines = missing.map((line) => "
            + json.dumps(
                f'db.getSiblingDB("{upgrade.database}").getCollection("l9_store").insertOne({{_id: '
            )
            + ' + JSON.stringify(line) + "});");',
            f'    throw new Error({json.dumps(_UNSAID + " ")} + lines.join(" "));',
            "  }",
        ]
    if upgrade.names:
        script += [
            f'  const used = db.getCollection("l9_receipt").findOne({{"_id.space": {{$in: {json.dumps(upgrade.names)}}}}});',
            "  if (used !== null) {",
            f"    throw new Error({json.dumps(_USED + ' ')} + used._id.space);",
            "  }",
        ]
    for name, lies in _retired_spaces(upgrade).items():
        counted = f'db.getCollection("l9_receipt").countDocuments({{"_id.space": {json.dumps(lies)}}})'
        script.append(
            f"  print({json.dumps(f'{name} is retired, and these receipts stay under {lies}:')}, {counted});"
        )
    script += [
        "  // Each step can be done twice. Until the last one the new program does not start, so a run that was stopped is",
        "  // run again from the beginning.",
        "  const create = (name) => {",
        "    try {",
        "      db.createCollection(name);",
        "    } catch (error) {",
        '      if (error.codeName !== "NamespaceExists") throw error;',
        "    }",
        "  };",
        '  const write = (line) => store.updateOne({_id: line}, {$setOnInsert: {}}, {upsert: true, writeConcern: {w: "majority"}});',
    ]
    steps = [s.replace("db.createCollection(", "create(") for s in created]
    steps += indexed
    steps += [f"write({json.dumps(line)});" for line in added.values()]
    steps.append(f"write({json.dumps(upgrade.new.digest)});")
    script += [f"  {s}" for s in steps]
    script += ["})();", ""]
    add = _explained(upgrade, "//", False) + "\n".join([place, *script])
    retire = _explained(upgrade, "//", True) + "\n".join(
        [
            place,
            f'if (db.getCollection("l9_store").findOne({{_id: {json.dumps(upgrade.new.digest)}}}) === null) {{',
            '  throw new Error("the first script did not run here, and nothing was changed");',
            "}",
            f'db.getCollection("l9_store").deleteOne({{_id: {json.dumps(upgrade.old.digest)}}}, {{writeConcern: {{w: "majority"}}}});',
            "",
        ]
    )
    return add, retire


# ── both source roots ────────────────────────────────────────────────────────


def _stores(
    topology: Mapping[str, Any], repository: Mapping[str, Any], root: Path
) -> dict[str, tuple[DeclaredDocument, LoweredStore]]:
    found = {}
    for declared in declared_documents(topology, repository, root):
        if declared.document["schema"] == RECORD_STORE_SCHEMA:
            try:
                lowered = lower_store(declared.document, declared.operations)
            except _Problem as problem:
                raise _refused(
                    declared.port_ref, [f"{declared.name}: {problem}"]
                ) from None
            found[declared.port_ref] = declared, lowered
    return found


def compile_upgrades(
    deployed: tuple[Mapping[str, Any], Mapping[str, Any], Path],
    wanted: tuple[Mapping[str, Any], Mapping[str, Any], Path],
    retired: Collection[str] = (),
) -> list[Upgrade]:
    """For each store that both source roots declare, what the new one adds. Topology, repository spec and root of each."""
    old, new = _stores(*deployed), _stores(*wanted)
    left = set(retired)
    found = []
    for port_ref, (_, store) in new.items():
        if port_ref not in old:
            continue  # it has no database yet, and is created as every new one
        before = old[port_ref][1]
        mine = left & (set(before.lowering.counts) - set(store.lowering.counts))
        left -= mine
        found.append(compare(port_ref, before, store, mine))
    if left:
        raise _refused(
            "",
            [
                f"--retired: {sorted(left)} are no commits of the old declaration that the new one leaves out"
            ],
        )
    return found


def write_upgrades(upgrades: Sequence[Upgrade], directory: Path) -> list[str]:
    """Write both scripts of each store whose schema changes."""
    names = []
    for upgrade in upgrades:
        if upgrade.needed:
            for name, text in scripts(upgrade).items():
                atomic_write_if_changed_bytes(directory / name, text.encode("utf-8"))
                names.append(name)
    return names


__all__ = [
    "Upgrade",
    "compare",
    "compile_upgrades",
    "scripts",
    "write_upgrades",
]

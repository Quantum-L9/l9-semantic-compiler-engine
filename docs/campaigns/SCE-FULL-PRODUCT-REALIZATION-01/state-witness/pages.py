"""The three reads of l9-state that answer with a page, by a generated store, under its own cases (docs/adr/0051).

usage: PYTHONPATH=<node>/src:<as the script asks> L9_STATE_MONGO_URI=<replica set> \\
           python pages.py <folder that generate.py wrote> <judge.py | alike_nine.py> [its arguments]
       python pages.py generate <new folder>      with the compiler on the path, writes the store of pages.yaml

l9-state keeps its store. Before each of the three reads the records of that scope are copied into the generated store, and
both are asked. The two answers have to be equal, field by field, and the generated one goes on into the behavior.
"""

from __future__ import annotations

import asyncio
import collections
import os
import runpy
import sys
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
READS = {
    "read_states": "state.list",
    "read_events": "state.events",
    "read_history": "state.history",
}


def generate(folder: Path) -> None:
    """The store of pages.yaml, for the three operations as their contracts call them."""
    import yaml

    from l9_semantic_compiler.passes import port_realization as pr

    store = yaml.safe_load((HERE / "pages.yaml").read_text())
    called = {}
    for operation, contract in READS.items():
        document = yaml.safe_load((HERE / f"{contract}.yaml").read_text())
        called[operation] = pr._port_operations([document], store["port_ref"])[
            operation
        ]
        called[operation].setdefault("writes", [])
    files, record = pr._record_store(store, called, "")
    for path, raw in files.items():
        (folder / path).parent.mkdir(parents=True, exist_ok=True)
        (folder / path).write_bytes(raw)
    (folder / "src/l9_state_pages/__init__.py").write_text("")
    print({name: o["pages"] for name, o in record["operations"].items()})


asked: collections.Counter[str] = collections.Counter()
rows: collections.Counter[str] = collections.Counter()
different: list[str] = []


def in_step() -> None:
    """Each of the three reads of the adapter is answered by both, from now on."""
    import re

    from l9_state import behavior_ports as bp
    from l9_state_pages import document_store_runtime as runtime
    from l9_state_pages import page_store
    from pymongo import AsyncMongoClient

    address = os.environ["L9_STATE_MONGO_URI"]
    opened: dict[Any, tuple[Any, Any]] = {}

    async def stores() -> tuple[Any, Any]:
        """One client for each event loop, as the cases start one each."""
        loop = asyncio.get_running_loop()
        if loop not in opened:
            client: Any = AsyncMongoClient(address)
            if not opened:
                await client.drop_database("state_pages")
                for line in page_store.DATABASE_SCHEMA:
                    await _carry_out(client.state_pages, line)
            database = runtime.Database(address)
            opened[loop] = client.state_pages, page_store.PageStore(database)
            await database.startup()
        return opened[loop]

    async def _carry_out(database: Any, line: str) -> None:
        import json

        if found := re.fullmatch(r"db\.createCollection\((.*)\);", line):
            await database.create_collection(json.loads(found[1]))
        elif found := re.fullmatch(
            r"db\.getCollection\((.*?)\)\.createIndex\((\{.*?\}), (\{.*\})\);", line
        ):
            keys = list(json.loads(found[2]).items())
            await database[json.loads(found[1])].create_index(
                keys, **json.loads(found[3])
            )
        elif found := re.fullmatch(r".*insertOne\({_id: (.*)}\);", line):
            await database.l9_store.insert_one({"_id": json.loads(found[1])})

    async def copied(own: Any, kept: Any, tenant: str, scope_ref: str) -> None:
        import json

        def row(key: dict[str, Any], **more: Any) -> dict[str, Any]:
            return {
                "_id": {"scope": tenant, **dict(sorted(key.items()))},
                "scope": tenant,
                **key,
                **more,
            }

        wanted = {"tenant_org_id": tenant, "scope_ref": scope_ref}
        objects, events, changes = [], [], []
        async for doc in own._objects.find(wanted):
            objects.append(
                row(
                    {"scope_ref": scope_ref, "object_id": doc["object_id"]},
                    schema_ref=doc["schema_ref"],
                    lifecycle=doc["lifecycle"],
                    revision=int(doc["current_revision"]),
                    state_ref=json.dumps(
                        bp.StateRef.model_validate(doc["state_ref"]).wire_dump()
                    ),
                )
            )
        async for doc in own._events.find(wanted):
            event = own._event_from_document(doc)
            text = json.dumps(event.wire_dump())
            number = {"scope_ref": scope_ref, "journal_seq": event.journal_seq}
            events.append(row(number, event=text))
            place = {
                "object_id": event.state_ref.object_id,
                "revision": event.state_ref.revision,
            }
            changes.append(row({"scope_ref": scope_ref, **place}, event=text))
        newest = await own.current_journal_seq(tenant, scope_ref)
        journal = [row({"scope_ref": scope_ref}, newest=newest)]
        for name, found in (
            ("object", objects),
            ("event", events),
            ("change", changes),
            ("journal", journal),
        ):
            await kept[name].delete_many({"scope": tenant, "scope_ref": scope_ref})
            if found:
                await kept[name].insert_many(found)

    for name in READS:
        real = getattr(bp.StateRecordsAdapter, name)

        async def both(
            self: Any, *, _name: str = name, _real: Any = real, **given: Any
        ) -> Any:
            said = await _real(self, **given)
            if said[0] != "looked_up":
                return said  # the store of l9-state had no answer, so there is nothing to copy either
            kept, store = await stores()
            await copied(self._store, kept, given["tenant"], given["scope_ref"])
            answer = await getattr(store, _name)(**given)
            asked[_name] += 1
            rows[_name] += len(answer[1].get("states") or answer[1].get("events") or ())
            if answer != said:
                different.append(f"{_name}{given}:\n  {answer}\n  instead of {said}")
            return answer

        setattr(bp.StateRecordsAdapter, name, both)


if __name__ == "__main__":
    if sys.argv[1] == "generate":
        generate(Path(sys.argv[2]))
        sys.exit()
    folder, script, *rest = sys.argv[1:]
    sys.path[:0] = [str(Path(folder) / "src")]
    in_step()
    sys.argv = [script, *rest]
    runpy.run_path(str(HERE / script), run_name="__main__")
    print("pages", dict(asked), "entries", dict(rows), "different", len(different))
    print("\n".join(different[:5]))

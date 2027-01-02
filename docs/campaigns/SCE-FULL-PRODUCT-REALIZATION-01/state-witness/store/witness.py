"""Can a declared store keep the ten store rules of a mature product? This asks, on real databases.

    L9_STORE_PYTHON=<python with psycopg[binary,pool] and pymongo> \\
    L9_MONGOD=<mongod of MongoDB 9.0>  (or L9_MONGO_URI=<address of a throwaway replica set>) \\
    uv run python docs/campaigns/SCE-FULL-PRODUCT-REALIZATION-01/state-witness/store/witness.py

It generates the store and the behavior of ``example.objects`` from ``objects.yaml`` and ``contracts.py``, and runs
``checks.py`` on PostgreSQL and on a replica set of MongoDB that it starts itself. Then it breaks one rule at a time, and the
check of that rule has to notice. Last it asks the compiler for what it cannot give, and compares each refusal with the one
that is recorded here. A gap that was closed ends this run as a new one does, because then the record is wrong.
"""

from __future__ import annotations

import copy
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable, Iterator, Mapping
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import yaml

import contracts
from l9_semantic_compiler.engine.errors import SemanticCompilerError
from l9_semantic_compiler.passes.behavior_contract import require_behavior_contract
from l9_semantic_compiler.passes.port_realization import (
    compile_port_realizations,
    write_port_realizations,
)
from l9_semantic_compiler.passes.python_behavior import (
    lower_python_behavior,
    render_python_behavior,
)

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
SCHEMA = ROOT / "authority/admitted/.github/behavior_contract.schema.yaml"
PROVIDERS = {"postgres": "postgresql", "mongo": "mongodb"}
Store = dict[str, Any]
Documents = dict[str, dict[str, Any]]
Edit = Callable[[Store, Documents], None]


def generate(root: Path, provider: str, *edits: Edit) -> None:
    """Judge the contracts and write the whole package ``example_objects`` to *root*, as ``port-realize`` does."""
    store = yaml.safe_load((HERE / "objects.yaml").read_text())
    store["provider_binding_ref"] = f"l9.binding/provider/{provider}@1"
    store, documents = copy.deepcopy(store), copy.deepcopy(contracts.documents())
    for edit in edits:
        edit(store, documents)
    schema = yaml.safe_load(SCHEMA.read_text())
    package = root / "src/example_objects"
    package.mkdir(parents=True)
    (package / "__init__.py").write_text("")
    shutil.copy(HERE / "folded.py", package / "folded.py")
    surfaces = []
    for action, document in documents.items():
        require_behavior_contract(document, schema, source=action)
        text = yaml.safe_dump(document, sort_keys=False)
        (root / f"{action}.yaml").write_text(text)
        surfaces.append(
            {"path": f"{action}.yaml", "semantic_role": "behavior_contract"}
        )
        function = f"behavior_{action.replace('.', '_')}"
        payload = lower_python_behavior(
            document,
            function=function,
            product_ref="example.objects",
            contract_ref=document["contract"]["ref"],
            contract_digest="sha256:" + "0" * 64,
        )
        (package / f"{function}.py").write_bytes(render_python_behavior(payload))
    (root / "objects.yaml").write_text(yaml.safe_dump(store, sort_keys=False))
    port = {
        "port_ref": store["port_ref"],
        "implementation_ref": store["implementation_ref"],
    }
    repository = {
        "source_surfaces": {"authoritative": {"domain": surfaces}},
        "port_realizations": {
            "schema": "l9.port-realizations/v1",
            "documents": ["objects.yaml"],
        },
    }
    topology = {"ports": {"outbound": [port]}, "adapters": {}}
    write_port_realizations(compile_port_realizations(topology, repository, root), root)


# ── what the run breaks: rule -> one change, which its check has to notice ───


def _operation(documents: Documents, action: str) -> dict[str, Any]:
    name = action.partition(".")[2]
    return next(
        o
        for p in documents[action]["ports"]
        for o in p["operations"]
        if o["operation"] == name
    )


def _starts_at_one(store: Store, _: Documents) -> None:
    store["records"]["object"]["absent"] = {"revision": 0}


def _an_ended_object_is_changed(store: Store, _: Documents) -> None:
    change = store["operations"]["change"]
    change["conditions"] = {
        **change["conditions"],
        "lifecycle": {"const": "active", "when": {"exists": "object"}},
    }


def _any_source_will_do(store: Store, documents: Documents) -> None:
    (parameter,) = (
        p
        for p in _operation(documents, "object.restore")["parameters"]
        if p["name"] == "source_revision"
    )
    parameter["role"] = "value"
    del parameter["compares"]
    _drop_refusal(store, documents, "restore", "source_revision", "source_unavailable")


def _payload_stays(_: Store, documents: Documents) -> None:
    (record, *_rest) = _operation(documents, "object.erase")["writes"]
    record["fields"] = [f for f in record["fields"] if f["name"] != "payload"]


def _fence_starts_anew(store: Store, _: Documents) -> None:
    store["operations"]["claim"]["set"]["claim"]["fence"] = {"const": 1}


def _a_claim_is_a_permission(_: Store, documents: Documents) -> None:
    (guard,) = (
        s["guard"]
        for s in documents["object.change"]["steps"]
        if s.get("guard", {}).get("otherwise") == {"outcome": "forbidden"}
    )
    claimed = {"op": "is_present", "var": "input.claim_id"}
    guard["require"] = {"op": "or", "args": [guard["require"], claimed]}


def _the_number_is_not_raised(store: Store, _: Documents) -> None:
    del store["operations"]["change"]["set"]["journal"]


def _one_order_for_the_tenant(store: Store, _: Documents) -> None:
    store["records"]["journal"]["key"] = []


def _a_missing_claim_is_none(store: Store, _: Documents) -> None:
    change = store["operations"]["change"] = copy.deepcopy(
        store["operations"]["change"]
    )
    change["rows"]["claim"] = {"optional": True}
    change["refused"] = [r for r in change["refused"] if r.get("row") != "claim"]


def _any_policy_will_do(store: Store, documents: Documents) -> None:
    operation = _operation(documents, "object.erase")
    operation["parameters"] = [
        p for p in operation["parameters"] if p["name"] != "policy"
    ]
    del documents["object.erase"]["effects"][0]["arguments"]["policy"]
    _drop_refusal(store, documents, "erase", "policy", "policy_differs")


def _drop_refusal(
    store: Store, documents: Documents, name: str, condition: str, outcome: str
) -> None:
    """Without the condition nothing gives this answer, and an answer nothing gives is refused."""
    document = documents[f"object.{name}"]
    operation = _operation(documents, f"object.{name}")
    operation["outcomes"] = [
        o for o in operation["outcomes"] if o["outcome"] != outcome
    ]
    document["outcomes"] = [o for o in document["outcomes"] if o["id"] != outcome]
    del document["effects"][0]["outcome_map"][outcome]
    declared = store["operations"][name]
    declared["refused"] = [
        r for r in declared["refused"] if r.get("condition") != condition
    ]


def _ignores(name: str, parameter: str) -> Edit:
    """An operation that is given a value and does not compare it."""

    def edit(store: Store, documents: Documents) -> None:
        (given,) = (
            p
            for p in _operation(documents, f"object.{name}")["parameters"]
            if p["name"] == parameter
        )
        given["role"] = "value"
        del given["compares"]
        declared = store["operations"][name]
        conditions = declared.get("conditions", {})
        declared["conditions"] = {k: v for k, v in conditions.items() if k != parameter}
        if parameter == "expected_revision":
            _drop_refusal(store, documents, name, parameter, "revision_moved")
        else:  # another condition still gives this answer
            refused = declared["refused"]
            declared["refused"] = [
                r for r in refused if r.get("condition") != parameter
            ]

    return edit


def _a_restore_tells_nobody(store: Store, documents: Documents) -> None:
    for of in (
        _operation(documents, "object.restore"),
        documents["object.restore"]["effects"][0],
    ):
        of["writes"] = [w for w in of["writes"] if w["record"] != "event"]
    store["operations"]["restore"]["set"] = {"journal": {}}


def _an_erasure_leaves_the_claim(store: Store, _: Documents) -> None:
    del store["operations"]["erase"]["set"]["claim"]


def _committed(action: str) -> str:
    """What a check says when *action* went through and had to be refused."""
    return rf"\(\('{action}', .*outcome='committed'"


REV, FENCE = "STATE-REV-001", "STATE-FENCE-001"
OWN = f"{FENCE}, by one holder"
# What is changed -> the check, the change, and a pattern of what the check then says: it is noticed for this reason.
BROKEN: dict[str, tuple[str, Edit, str]] = {
    "the first revision is 1": (REV, _starts_at_one, "the first revision is not 0"),
    **{
        f"{name} ignores the revision": (
            *(REV, _ignores(name, "expected_revision")),
            _committed(name),
        )
        for name in ("tombstone", "restore", "erase")
    },
    "a tombstoned object is changed": (
        *("STATE-LIFECYCLE-001", _an_ended_object_is_changed),
        _committed("change"),
    ),
    "any source is restored": (
        *("STATE-RESTORE-001", _any_source_will_do),
        _committed("restore"),
    ),
    "an erasure leaves the payload": (
        *("STATE-ERASE-001", _payload_stays),
        "a payload is left",
    ),
    "an erasure leaves the claim": (
        *("STATE-ERASE-001", _an_erasure_leaves_the_claim),
        "the claim did not end",
    ),
    "each claim gets fence 1": (
        *(FENCE, _fence_starts_anew),
        "a fence was given out twice",
    ),
    "a claim is given while one holds": (
        *(FENCE, _ignores("claim", "claimed")),
        _committed("claim"),
    ),
    **{
        f"{name} ignores the {parameter}": (
            *(OWN, _ignores(name, parameter)),
            _committed(name),
        )
        for name, parameters in {
            "tombstone": ("fence", "claim_id"),
            "restore": ("fence", "claim_id"),
            "erase": ("fence", "claim_id"),
            "renew": ("fence",),
            "release": ("fence",),
        }.items()
        for parameter in parameters
    },
    "a claim is a permission": (
        *("STATE-CLAIM-001", _a_claim_is_a_permission),
        _committed("change"),
    ),
    "the number is not raised": (
        *("STATE-JOURNAL-001", _the_number_is_not_raised),
        "an event is missing",
    ),
    "a restore writes no event": (
        *("STATE-JOURNAL-001", _a_restore_tells_nobody),
        "an event is missing",
    ),
    "one order for the tenant": (
        *("STATE-EVENT-001", _one_order_for_the_tenant),
        "the space has no event",
    ),
    "a missing claim counts as none": (
        *("STATE-RETENTION-001", _a_missing_claim_is_none),
        _committed("change"),
    ),
    "any policy will do": (
        *("STATE-RETENTION-002", _any_policy_will_do),
        _committed("erase"),
    ),
}


# ── every payload retained: a row for each revision, or all of them in one value ─


def _source_by_row(store: Store, documents: Documents) -> None:
    """What both forms have in common: the source is named, and no condition of the object speaks of it."""
    _any_source_will_do(store, documents)
    del store["operations"]["tombstone"]["set"]["object"]


def history(store: Store, documents: Documents) -> None:
    """A row for each revision, which holds its payload. This is the form l9-state has."""
    _source_by_row(store, documents)
    store["records"]["revision"] = {
        "key": ["space", "object_id", "revision"],
        "columns": {
            "revision": {"sort": "int"},
            "payload": {"sort": "opaque", "optional": True},
        },
    }
    after = store["operations"]["create"]["set"]["event"]["revision"]
    payloads = {
        "create": {"written": ["object", "payload"]},
        "change": {"written": ["object", "payload"]},
        "tombstone": {"record": ["object", "payload"]},
        "restore": {"record": ["source", "payload"]},
        "erase": None,
    }
    for name, payload in payloads.items():
        operation = store["operations"][name] = copy.deepcopy(store["operations"][name])
        row = {"revision": after, **({"payload": payload} if payload else {})}
        operation["set"]["revision"] = row
    restore = store["operations"]["restore"]
    restore["rows"]["source"] = {
        "of": "revision",
        "by": {
            "space": {"parameter": "space"},
            "object_id": {"parameter": "object_id"},
            "revision": {"parameter": "source_revision"},
        },
    }
    restore["set"]["object"] = {"payload": payloads["restore"]}


def folded(store: Store, documents: Documents) -> None:
    """Every payload in one value of the object, which two functions of the product fold and read."""
    _source_by_row(store, documents)
    here = "src/example_objects/folded.py"
    store["functions"] = {"folded": f"{here}::folded", "source": f"{here}::source"}
    columns = store["records"]["object"]["columns"]
    columns["payloads"] = {"sort": "opaque", "optional": True}
    columns["basis"] = {
        "sort": "int"
    }  # needed, so a source that is not there has to refuse
    kept = {"query": ["folded", "payloads"]}
    for name in ("create", "change", "tombstone", "restore"):
        operation = store["operations"][name] = copy.deepcopy(store["operations"][name])
        basis = {"query": ["folded", "revision"]}
        operation["set"]["object"] = {"payloads": kept, "basis": basis}
    store["operations"]["restore"]["set"]["object"] = {
        "payload": {"query": ["source", "payload"]},
        "basis": {"query": ["source", "revision"]},
        "payloads": {"query": ["source", "payloads"]},
    }
    (record, *_rest) = _operation(documents, "object.erase")["writes"]
    record["fields"].append(contracts._slot("payloads", "opaque", optional=True))


def needed(store: Store, _: Documents) -> None:
    """A needed column whose value is a member of what the caller sent, which can be missing."""
    store["records"]["object"]["columns"]["label"] = {"sort": "string"}
    store["operations"]["create"]["set"]["object"] = {
        "label": {"written": ["object", "payload", "label"]}
    }


def unread(store: Store, documents: Documents) -> None:
    """A claim whose contract does not read the fence and does not say it. The store writes it all the same."""
    document, operation = (
        documents["object.claim"],
        _operation(documents, "object.claim"),
    )
    name = "highest_fence"
    operation["parameters"] = [p for p in operation["parameters"] if p["name"] != name]
    (effect,) = document["effects"]
    del effect["arguments"][name]
    del effect["writes"][-1]["fields"]["body"]["record"]["fence"]
    (committed,) = (o for o in document["outcomes"] if o["id"] == "committed")
    committed["result"] = effect["writes"][-1]["fields"]["body"]
    declared = store["operations"]["claim"]
    declared["refused"] = [r for r in declared["refused"] if r.get("condition") != name]


# What these forms cannot do today: (form, database) -> check -> a part of what it says.
READ_FIRST = {"a claim is given after another came and went": "('claim_refused', 1)"}
GAPS: dict[tuple[str, str], dict[str, str]] = {
    ("objects", "postgres"): READ_FIRST,
    ("objects", "mongo"): READ_FIRST,
    ("history", "postgres"): {"an erasure leaves no payload": "left in ['revision']"},
    ("history", "mongo"): {"an erasure leaves no payload": "left in ['revision']"},
    ("folded", "mongo"): {"a source that is not retained is refused": "'committed'"},
    ("needed", "mongo"): {
        "a needed column without a value refuses the commit": "'label': None"
    },
}


# ── what the compiler refuses: what is asked, and its message ────────────────


def _erase_says_the_record_twice(store: Store, documents: Documents) -> None:
    history(store, documents)
    fields = [contracts._slot("payload", "opaque", optional=True)]
    record = {"record": "revision", "fields": fields}
    _operation(documents, "object.erase")["writes"][1:1] = [
        record,
        copy.deepcopy(record),
    ]
    documents["object.erase"]["effects"][0]["writes"][1:1] = [
        {"record": "revision", "fields": {}} for _ in range(2)
    ]


def _erase_names_a_part_of_the_key(store: Store, documents: Documents) -> None:
    history(store, documents)
    store["operations"]["erase"]["set"]["revision"] = {"payload": {"const": "none"}}


def _erase_reads_a_part_of_the_key(store: Store, documents: Documents) -> None:
    history(store, documents)
    store["operations"]["erase"]["rows"]["revision"] = {
        "by": {"space": {"parameter": "space"}, "object_id": {"parameter": "object_id"}}
    }


def _the_commit_says_the_fence(_: Store, documents: Documents) -> None:
    operation = _operation(documents, "object.claim")
    (committed,) = (o for o in operation["outcomes"] if o["outcome"] == "committed")
    committed["fields"] = [contracts._slot("fence", "int")]


def _a_record_ends_by_itself(store: Store, _: Documents) -> None:
    store["records"]["claim"]["expires"] = "expires_at"


REFUSED: dict[str, tuple[Edit, str]] = {
    "a commit writes a record twice": (
        _erase_says_the_record_twice,
        "'revision' is declared twice",
    ),
    "a commit writes every row with a part of the key": (
        _erase_names_a_part_of_the_key,
        "nothing says the revision of revision",
    ),
    "a commit reads the rows with a part of the key": (
        _erase_reads_a_part_of_the_key,
        "['space', 'object_id'] does not name one row of revision",
    ),
    "a commit says a value it made": (
        _the_commit_says_the_fence,
        "committed has a field no declaration gives",
    ),
    "a record that ends by itself": (
        _a_record_ends_by_itself,
        "records.claim: expected",
    ),
}


# ── the databases ────────────────────────────────────────────────────────────


@contextmanager
def postgres(home: Path) -> Iterator[Callable[[int], list[str]]]:
    """A cluster of its own on a socket. Gives each run a database of its own."""
    found = sorted(Path("/usr/lib/postgresql").glob("*/bin"))
    binaries = Path(os.environ.get("L9_POSTGRES_BIN") or (found or ["/nowhere"])[-1])
    as_server = []
    if os.geteuid() == 0:  # the server refuses to run as root
        shutil.chown(home, "postgres")
        as_server = ["runuser", "-u", "postgres", "--"]

    def run(program: str, *words: str) -> None:
        command = [*as_server, str(binaries / program), *words]
        subprocess.run(command, check=True, stdout=subprocess.DEVNULL, cwd=home)

    data, socket_only = str(home / "data"), f"-k {home} -c listen_addresses=''"
    run(
        "initdb",
        "-D",
        data,
        "-A",
        "trust",
        "-U",
        "owner",
        "-E",
        "UTF8",
        "--locale=C.UTF-8",
    )
    options = f"{socket_only} -c fsync=off -c max_connections=300"
    run("pg_ctl", "-D", data, "-w", "-o", options, "-l", str(home / "log"), "start")
    try:
        psql = ("-h", str(home), "-U", "owner", "-d", "postgres", "-qc")
        run("psql", *psql, "CREATE ROLE service LOGIN")

        def address(number: int) -> list[str]:
            run("psql", *psql, f"CREATE DATABASE run{number}")
            here = f"host={home} dbname=run{number}"
            return [f"{here} user=owner", f"{here} user=service"]

        yield address
    finally:
        run("pg_ctl", "-D", data, "-w", "-m", "fast", "stop")


@contextmanager
def mongo(home: Path) -> Iterator[Callable[[int], list[str]]]:
    """A replica set of one member. One database name is in the store, so the runs on it go one after another."""
    home.mkdir()
    if uri := os.environ.get("L9_MONGO_URI"):
        yield lambda _: [uri, uri]
        return
    with socket.socket() as free:
        free.bind(("127.0.0.1", 0))
        port = free.getsockname()[1]
    command = [os.environ["L9_MONGOD"], "--dbpath", str(home), "--port", str(port)]
    command += ["--bind_ip", "127.0.0.1", "--replSet", "rs0", "--quiet"]
    with (home / "log").open("w") as log:
        server = subprocess.Popen(command, stdout=log, stderr=log)
    uri = f"mongodb://127.0.0.1:{port}/?directConnection=true"
    begin = (
        "import sys, time, pymongo\n"
        "c = pymongo.MongoClient(sys.argv[1], serverSelectionTimeoutMS=20000)\n"
        "host = sys.argv[1].split('/')[2]\n"
        "c.admin.command('replSetInitiate', {'_id': 'rs0', 'members': [{'_id': 0, 'host': host}]})\n"
        "while not c.admin.command('hello')['isWritablePrimary']: time.sleep(0.1)\n"
    )
    try:
        python = os.environ["L9_STORE_PYTHON"]
        subprocess.run([python, "-c", begin, uri], check=True, timeout=60)
        yield lambda _: [uri, uri]
    finally:
        server.terminate()
        server.wait(30)


def ask(
    root: Path, database: str, addresses: list[str], form: str, rule: str
) -> dict[str, str]:
    done = subprocess.run(
        [
            os.environ["L9_STORE_PYTHON"],
            str(HERE / "checks.py"),
            database,
            *addresses,
            form,
            rule,
        ],
        env={
            "PATH": os.environ["PATH"],
            "PYTHONPATH": str(root / "src"),
            "TZ": "UTC",
        },
        capture_output=True,
        text=True,
        timeout=240,
        check=False,
    )
    if done.returncode:
        raise RuntimeError(done.stderr[-3000:])
    return json.loads(done.stdout)


# ── the run ──────────────────────────────────────────────────────────────────


def deletes_nothing(root: Path) -> list[str]:
    """Generated files that could remove a record, or let the server do it."""
    words = (
        "DELETE FROM",
        "TRUNCATE",
        "delete_one",
        "delete_many",
        "expireAfterSeconds",
    )
    return [
        f"{path.name}: {word}"
        for path in (root / "src/example_objects").glob("*.py")
        for word in words
        if word in path.read_text()
    ]


def wrong_of(
    found: Mapping[str, str], expected: Mapping[str, str], where: str
) -> list[str]:
    """Each check that did not end as it is recorded."""
    wrong = []
    for name, said in found.items():
        part = expected.get(name)
        if (said != "ok") if part is None else (part not in said):
            wrong.append(
                f"{where}, {name}: {said if part is None else f'no longer: {part}'}"
            )
    return wrong


def last_line(answer: str) -> str:
    return answer.strip().splitlines()[-1][:220]


def main() -> int:
    wrong: list[str] = []
    begun = time.monotonic()
    with tempfile.TemporaryDirectory(dir="/tmp") as made:
        home = Path(made)
        home.chmod(0o755)
        runs: list[tuple[str, str, list[Edit]]] = [("objects", "objects", [])]
        forms = {
            "unread": unread,
            "history": history,
            "folded": folded,
            "needed": needed,
        }
        runs += [(name, name, [edit]) for name, edit in forms.items()]
        runs += [
            (f"broken {what}", "objects", [edit])
            for what, (_, edit, _) in BROKEN.items()
        ]
        for database, provider in PROVIDERS.items():
            for number, (_, _, edits) in enumerate(runs):
                generate(home / f"{database}{number}", provider, *edits)
            wrong += [
                f"{database}: {d}" for d in deletes_nothing(home / f"{database}0")
            ]
        for name, (edit, message) in REFUSED.items():
            said = "accepted"
            try:
                generate(
                    home / f"refused-{len(list(home.iterdir()))}", "postgresql", edit
                )
            except SemanticCompilerError as exc:
                said = f"{exc} {exc.diagnostics}"
            print(f"refused   {name}: {message if message in said else said}")
            if message not in said:
                wrong.append(f"{name}: {said}")

        def one(database: str, number: int, address: Callable[[int], list[str]]) -> Any:
            name, form, _ = runs[number]
            what = name.removeprefix("broken ")
            rule = BROKEN[what][0] if what != name else ""
            return ask(
                home / f"{database}{number}", database, address(number), form, rule
            )

        (home / "pg").mkdir()
        # With an address from outside there is one server, and the runs on it may not meet.
        servers = 1 if os.environ.get("L9_MONGO_URI") else 3

        def every(first: int) -> dict[int, dict[str, str]]:
            with mongo(home / f"mongo-{first}") as mg:
                turns = range(first, len(runs), servers)
                return {n: one("mongo", n, mg) for n in turns}

        with postgres(home / "pg") as pg, ThreadPoolExecutor(3 + servers) as pool:
            shares = [pool.submit(every, first) for first in range(servers)]
            turns = [pool.submit(one, "postgres", n, pg) for n in range(len(runs))]
            by_number = {n: said for s in shares for n, said in s.result().items()}
            answers = {
                "postgres": [turn.result() for turn in turns],
                "mongo": [by_number[n] for n in range(len(runs))],
            }
        for database, found in answers.items():
            for (name, form, _), said in zip(runs, found, strict=True):
                if name.startswith("broken "):
                    rule, _, pattern = BROKEN[name.removeprefix("broken ")]
                    print(f"{database:9} {name}: {last_line(said[rule])}")
                    if not re.search(pattern, said[rule]):
                        wrong.append(f"{database}, {name}: {said[rule]}")
                    continue
                expected = GAPS.get((form, database), {})
                wrong += wrong_of(said, expected, f"{database}, {name}")
                for check, answer in said.items():
                    print(f"{database:9} {name}, {check}: {last_line(answer)}")
    print(f"{time.monotonic() - begun:.0f} s")
    print("\n".join(["", "NOT AS RECORDED", *wrong]) if wrong else "all as recorded")
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main())

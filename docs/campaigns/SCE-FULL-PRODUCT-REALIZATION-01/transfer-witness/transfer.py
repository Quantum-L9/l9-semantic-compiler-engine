#!/usr/bin/env python3
"""What the unchanged source of Advertising-Bot gets from two compilers, side by side.

Builds the product with the compiler at v0.27.0 and with the compiler at a commit you name, runs its own
cases and witnesses on both, and puts the same failures into both stores on a PostgreSQL of the run.

  python transfer.py --new <commit of the compiler> --wip <git dir of l9-wip> \\
    --authority <git dir of Quantum-L9/.github> --conformance <git dir of l9-conformance> <new folder>

Needs git, uv, Python 3.12 and the programs of PostgreSQL 16 (--postgres). Nothing outside the new folder
is written and nothing outside this machine is called but the package index. Ends with exit status 1 when a
file of the product is not the one of its commit, when a step fails, or when a count is not the expected one.
"""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import json
import re
import shutil
import subprocess
import sys
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
COMPILER = HERE.parents[3]
OLD = "v0.27.0"
PRODUCT, FOLDER = "14b5e3e1958474a610c04f672971bb42361e5cb1", "Advertising-Bot"
AUTHORITY = "d00784301547a2e3fd97ff2fbb36b22093d7deff"  # Foundation v3.67.1, as the product says
CONFORMANCE = (
    "d3d06f32e986619b676430e5dc1924a47dffb8d1"  # l9-conformance 0.5.0, the same
)
RUNTIME = [
    "psycopg[binary,pool]==3.3.11",
    "psycopg-pool==3.3.4",
    "PyJWT==2.16.0",
    "cryptography==51.0.1",
    "PyYAML==6.0.5",
]
SIDES = ("old", "new")


# What has to come out. A number that is another one ends the run with an error.
INVENTORY = {
    "core functions": 7,
    "service operations": 17,
    "operations of the ledger port": 22,
    "operations of the sign-in port": 2,
    "commits whose lost answer the behavior calls unknown": 17,
    "of these asked by a person and not by the schedule": 7,
}
CASES = "cases 124 calls 1852 checks 9274 wrong 0"
WITNESSES = "witnesses 56, requirements broken on purpose 46, failed 0"
ALIKE = "witnesses 56 on PostgreSQL, 135708 calls answered alike, failed 0"
LOST_COMMITS = 11347
RESTARTS = 11
# fault, judge -> witnesses, failed with the old store, failed with the new one
FAULTS = {
    ("lost", "compare"): (56, 53, 0),
    ("lost", "served"): (56, 53, 0),
    ("restart", "compare"): (3, 3, 0),
    ("restart", "served"): (3, 2, 0),
    ("unsent", "compare"): (3, 3, 3),
}

FLOW = "flow.from_settings_to_the_end_of_the_watch"
SIGNAL = "signal.kept_once_and_delivered_once"
IDENTITY_LINES = 12  # one for each commit of the ledger
CHANGED = {
    "old": {
        "commits sent again": 1,
        "opens the data": True,
        "answers": ["moved"],  # before the change it was answered as a repeat
        "took effect a second time": False,
    },
    "new": {
        "commits sent again": 1,
        "opens the data": False,
        "took effect a second time": False,
    },
}


class Wrong(Exception):
    pass


def need(holds: bool, what: str) -> None:
    if not holds:
        raise Wrong(what)


def ran(*command: Any, log: Path | None = None, cwd: Path | None = None) -> str:
    """The output of a command that nobody can answer a question of."""
    done = subprocess.run(
        [str(part) for part in command],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        cwd=cwd,
        check=False,
    )
    if log:
        log.write_text(done.stdout, encoding="utf-8")
    need(
        done.returncode == 0,
        f"exit {done.returncode}: {' '.join(map(str, command[:4]))}\n{done.stdout[-1500:]}",
    )
    return done.stdout


def refused(*command: Any) -> bool:
    done = subprocess.run(
        [str(part) for part in command],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        check=False,
    )
    return done.returncode != 0


class Run:
    def __init__(self, given: argparse.Namespace) -> None:
        self.given, self.out = given, given.folder.resolve()
        self.product = self.out / "product" / FOLDER
        self.result: dict[str, Any] = {}
        self.python = self.out / "venv-run" / "bin" / "python"

    def say(self, what: str, found: Any) -> None:
        self.result[what] = found
        print(f"{what}: {json.dumps(found)}", flush=True)

    # --- both sides -----------------------------------------------------------------
    def check_out(self) -> None:
        commits = {}
        for side, revision in (("old", OLD), ("new", self.given.new)):
            folder = self.out / f"compiler-{side}"
            ran("git", "clone", "-q", "--no-checkout", self.given.compiler, folder)
            commit = ran(
                "git", "-C", self.given.compiler, "rev-parse", f"{revision}^{{commit}}"
            ).strip()
            ran("git", "-C", folder, "checkout", "-q", "--detach", commit)
            need(
                not ran("git", "-C", folder, "status", "--porcelain"),
                f"{folder} is not clean",
            )
            venv = self.out / f"venv-{side}"
            ran("uv", "venv", "-q", "-p", "3.12", venv)
            ran("uv", "pip", "install", "-q", "-p", venv / "bin/python", folder)
            commits[side] = commit
        need(commits["old"] != commits["new"], "both sides are the same compiler")
        ran("uv", "venv", "-q", "-p", "3.12", self.out / "venv-run")
        ran("uv", "pip", "install", "-q", "-p", self.python, *RUNTIME)
        (self.out / "product").mkdir()
        archive = self.out / "product.tar"
        ran("git", "-C", self.given.wip, "archive", "-o", archive, PRODUCT, FOLDER)
        ran("tar", "xf", archive, "-C", self.out / "product")
        self.say("compilers", commits)

    def unchanged(self) -> int:
        """Every file of the product is the one of its commit, and there is no other."""
        listed = ran(
            "git", "-C", self.given.wip, "ls-tree", "-r", PRODUCT, f"{FOLDER}/"
        )
        wanted = {}
        for line in listed.splitlines():
            about, name = line.split("\t", 1)
            wanted[name.removeprefix(f"{FOLDER}/")] = about.split()[2]
        found = {}
        for path in self.product.rglob("*"):
            if path.is_file():
                raw = path.read_bytes()
                blob = hashlib.sha1(
                    b"blob %d\0" % len(raw) + raw, usedforsecurity=False
                )
                found[str(path.relative_to(self.product))] = blob.hexdigest()
        other = sorted(
            k for k in wanted.keys() | found.keys() if wanted.get(k) != found.get(k)
        )
        need(not other, f"not the files of {PRODUCT[:8]}: {other[:5]}")
        return len(found)

    def build(self, side: str) -> None:
        out = self.out / f"build-{side}"
        begun = time.time()
        ran(
            self.product / "compile.sh",
            self.out / f"venv-{side}" / "bin/python",
            self.given.authority,
            AUTHORITY,
            self.given.conformance,
            CONFORMANCE,
            out,
            log=self.out / f"compile-{side}.log",
        )
        for made in ("core", "service"):
            report = (out / f"{made}.report.yaml").read_text(encoding="utf-8")
            need(
                "\nunresolved: []\n" in report,
                f"{made} of {side} leaves something unresolved",
            )
            left = (
                out / made / "implementation/implementation-residuals.yaml"
            ).read_text()
            need(
                "\nresidual_obligations: []\n" in left,
                f"{made} of {side} leaves work for a hand",
            )
        self.own_source(out, side)
        folder = self.out / f"side-{side}"
        shutil.copytree(out / "core/package/src", folder)
        shutil.copy(
            out / "core.src/src/advertising_bot/api.py", folder / "advertising_bot"
        )
        for source in ("service/package/src", "service.src/src"):
            shutil.copytree(out / source, folder, dirs_exist_ok=True)
        self.say(f"seconds to compile, {side}", round(time.time() - begun))

    def own_source(self, out: Path, side: str) -> None:
        """What was compiled is the source of the product, but for the files the compiler writes into it."""
        written = set(
            re.findall(r"^- (src/\S+)$", (out / "port-realize.yaml").read_text(), re.M)
        )
        # product-lock writes the lock, and a copy of what it locks.
        skipped = re.compile(
            r"^(\.git/|semantics\.lock\.yaml$|authority/|conformance/fixture-profile-[^/]+\.yaml$)"
        )
        for made, spec in (
            ("core.src", "spec/product"),
            ("service.src", "spec/service"),
        ):
            trees = [
                {
                    str(p.relative_to(root)): p.read_bytes()
                    for p in root.rglob("*")
                    if p.is_file() and not skipped.match(str(p.relative_to(root)))
                }
                for root in (out / made, self.product / spec)
            ]
            names = trees[0].keys() | trees[1].keys()
            other = {n for n in names if trees[0].get(n) != trees[1].get(n)}
            need(
                other <= written,
                f"{made} of {side} is not {spec}: {sorted(other - written)}",
            )

    # --- counting -------------------------------------------------------------------
    def inventory(self) -> None:
        script = self.out / "count.py"
        script.write_text(COUNT, encoding="utf-8")
        found = json.loads(ran(self.python, "-B", script, self.product))
        self.say("inventory", found["counts"])
        need(found["counts"] == INVENTORY, f"another inventory: {found['counts']}")
        self.say("declared by the product", found["declared"])
        digests = {
            name: hashlib.sha256((self.product / name).read_bytes()).hexdigest()
            for name in (
                "spec/product/conformance/fixture-cases.yaml",
                "spec/service/conformance/fixture-cases.yaml",
                "spec/service/witnesses/witnesses.py",
                "spec/service/witnesses/reference_ports.py",
                "authoring/run_witnesses.py",
                "authoring/run_on_postgres.py",
            )
        }
        self.say("sha256 of what judges both sides", digests)

    def baseline(self, side: str) -> None:
        folder, own = self.out / f"side-{side}", self.product / "authoring"
        for wanted, *command in (
            (CASES, own / "run_cases.py", self.product / "spec/product", folder),
            (
                WITNESSES,
                own / "run_witnesses.py",
                self.product / "spec/service/witnesses",
                folder,
            ),
            (ALIKE, own / "run_on_postgres.py", folder, self.given.postgres),
        ):
            name = Path(str(command[0])).stem
            said = ran(self.python, "-B", *command, log=self.out / f"{name}-{side}.log")
            need(wanted in said, f"{name}, {side}: not '{wanted}'")
            self.say(f"{name}, {side}", wanted)

    # --- failures -------------------------------------------------------------------
    def fault(self, fault: str, judge: str) -> None:
        witnesses, *failures = FAULTS[fault, judge]
        found = {}
        for side, failed in zip(SIDES, failures, strict=True):
            out = self.out / f"{fault}-{judge}-{side}.json"
            begun = time.time()
            ran(
                self.python,
                "-B",
                HERE / "store_witness.py",
                "run",
                self.product,
                self.out / f"side-{side}",
                self.given.postgres,
                fault,
                judge,
                out,
                log=out.with_suffix(".log"),
            )
            rows = json.loads(out.read_text(encoding="utf-8"))
            found[side] = {
                "witnesses": len(rows),
                "failed": sum(row["failed"] for row in rows),
                "calls": sum(row["calls"] for row in rows),
                "commits that wrote": sum(row["writes"] for row in rows),
                "failures put in": sum(row["faults"] for row in rows),
                "seconds": round(time.time() - begun),
            }
            need(
                (len(rows), found[side]["failed"]) == (witnesses, failed),
                f"{fault}, {judge}, {side}: {found[side]}",
            )
            silent = {
                row["witness"] for row in rows if not row["faults"] and row["failed"]
            }
            need(not silent, f"failed without a failure put in: {silent}")
        put_in = {"lost": LOST_COMMITS, "restart": RESTARTS}.get(fault)
        need(
            put_in in (None, found["new"]["failures put in"]),
            f"{fault}: {found['new']['failures put in']} failures, not {put_in}",
        )
        self.say(f"{fault}, {judge}", found)

    def on_one_database(
        self, name: str, steps: list[tuple[str, Path]], witness: str
    ) -> tuple[dict[str, Any], str]:
        """Let one store after another work on a database. What the last one found, and what it logged."""
        kept = self.out / f"kept-{name}.json"
        with cluster(self.given.postgres, self.out / f"run-{name}") as home:
            log = Path()
            for number, (mode, side) in enumerate(steps, 1):
                # What the store before it logged is what the owner of the database reads.
                more = {"fill": [witness], "write_down": [log]}.get(mode, [])
                log = self.out / f"{name}-{number}-{mode}.log"
                ran(
                    self.python,
                    "-B",
                    HERE / "store_witness.py",
                    mode,
                    self.product,
                    side,
                    self.given.postgres,
                    home,
                    kept,
                    *more,
                    log=log,
                )
        found = json.loads(kept.with_suffix(".result.json").read_text())
        return found, log.read_text(encoding="utf-8")

    def carried_over(self) -> None:
        """The database one store filled, opened by the other."""
        for first, second, lines in (
            ("old", "new", 0),
            ("old", "new", IDENTITY_LINES),
            ("old", "old", 0),
            ("new", "new", 0),
        ):
            reopen = ("reopen", self.out / f"side-{second}")
            steps = [("fill", self.out / f"side-{first}"), reopen]
            name, then = f"{first}-{second}", ""
            if lines:
                steps += [("write_down", self.out / f"side-{second}"), reopen]
                name, then = f"{name}-said", ", after the statements it named were run"
            found, log = self.on_one_database(name, steps, FLOW)
            need(
                not found["differing_from_the_old_store"]
                and not found["rows_changed"]
                and found["took_effect_then_and_answered_as_a_repeat_now"]
                == found["commits"]
                > 0,
                f"a database of {first} opened by {second}: {found}",
            )
            warned = "does not say what the identity of" in log
            need(
                warned == (first != second and not lines)
                and found["lines_written_down"] == lines,
                f"{name}: warned is {warned}, {found}",
            )
            found["the store warns that the database says too little"] = warned
            self.say(
                f"a database of the {first} store, opened by the {second} one{then}",
                found,
            )

    def changed_declaration(self) -> None:
        """What happens when the product later changes what an identity counts within, under its data."""
        answers = {}
        for side in SIDES:
            source = self.out / f"changed-{side}.src"
            shutil.copytree(self.out / f"build-{side}/service.src", source)
            path = source / "stores/ledger.yaml"
            text = path.read_text(encoding="utf-8")
            # Two commits name two parameters there. The first of them is taken out.
            less, places = re.subn(r"(identity_within: \[)\w+, (\w+\])", r"\1\2", text)
            need(places == 2, "the declaration says it otherwise")
            path.write_text(less, encoding="utf-8")
            ran(
                self.out / f"venv-{side}/bin/python",
                "-m",
                "l9_semantic_compiler",
                "port-realize",
                "--source-root",
                source,
            )
            folder = self.out / f"changed-{side}"
            shutil.copytree(self.out / f"side-{side}", folder)
            shutil.copytree(source / "src", folder, dirs_exist_ok=True)
            steps = [("fill", self.out / f"side-{side}"), ("changed", folder)]
            answers[side], _ = self.on_one_database(f"changed-{side}", steps, SIGNAL)
        need(answers == CHANGED, f"a changed declaration: {answers}")
        self.say("what an identity counts within is changed under the data", answers)

    def edited_adapter(self) -> None:
        """An adapter that is not what its declaration gives is refused (#304 brought this to nodes)."""
        found = {}
        for side in SIDES:
            built, copy = self.out / f"build-{side}", self.out / f"edited-{side}"
            shutil.copytree(built / "service.src", copy, symlinks=True)
            path = copy / "src/advertising_bot_service/ledger_store.py"
            path.write_text(
                path.read_text(encoding="utf-8") + "# edited\n", encoding="utf-8"
            )
            ran(
                "git",
                "-C",
                copy,
                "-c",
                "commit.gpgsign=false",
                "commit",
                "-qam",
                "edited",
            )
            found[side] = refused(
                self.out / f"venv-{side}/bin/python",
                "-m",
                "l9_semantic_compiler",
                "package-build",
                "--source-root",
                copy,
                "--authority-root",
                self.given.authority,
                "--output-dir",
                self.out / f"edited-{side}.out",
                "--consumed-package",
                built / "core/package",
            )
        need(all(found.values()), f"an edited adapter was accepted: {found}")
        self.say("an edited adapter is refused", found)

    def whole(self) -> None:
        begun = time.time()
        self.check_out()
        self.say("files of the product", self.unchanged())
        self.inventory()
        for side in SIDES:
            self.build(side)
        for side in SIDES:
            self.baseline(side)
        for fault, judge in FAULTS:
            self.fault(fault, judge)
        self.carried_over()
        self.changed_declaration()
        self.edited_adapter()
        self.unchanged()
        self.say("minutes", round((time.time() - begun) / 60, 1))


@contextlib.contextmanager
def cluster(binaries: Path, folder: Path) -> Iterator[Path]:
    """A PostgreSQL of its own, reached over a socket only, with the roles the product's harness expects."""
    import os
    import tempfile

    home = Path(tempfile.mkdtemp(prefix="ab-"))  # the path of a socket has to be short
    user = []
    if os.geteuid() == 0:
        shutil.chown(home, "postgres")
        user = ["runuser", "-u", "postgres", "--"]
    data, options = home / "data", f"-k {home} -c listen_addresses='' -c fsync=off"

    def run(program: str, *arguments: Any) -> None:
        ran(*user, binaries / program, *arguments, cwd=home)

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
    subprocess.run(
        [
            *user,
            *map(str, (binaries / "pg_ctl", "-D", data, "-w")),
            *("-o", options, "-l", str(home / "log"), "start"),
        ],
        check=True,
        cwd=home,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
    )
    try:
        for statement in ("CREATE ROLE service LOGIN", "CREATE DATABASE w0"):
            run("psql", "-h", home, "-U", "owner", "postgres", "-qc", statement)
        yield home
    finally:
        run("pg_ctl", "-D", data, "-m", "immediate", "-w", "stop")
        shutil.move(home, folder)


# Runs with the interpreter that has PyYAML. It reads the product's own documents and nothing built.
COUNT = """
import json, pathlib, sys
import yaml

product = pathlib.Path(sys.argv[1])
def load(path):
    return yaml.safe_load((product / path).read_text())
def documents(folder):
    return [yaml.safe_load(p.read_text()) for p in sorted((product / folder).glob("*.yaml"))]

core, service = documents("spec/product/behavior"), documents("spec/service/behavior")
stores = {path.stem: yaml.safe_load(path.read_text())
          for path in sorted((product / "spec/service/stores").glob("*.yaml"))}
ledger = stores["ledger"]["port_ref"]
unknown = {(d["operation"]["ref"], e["id"]) for d in service for e in d["effects"]
           if e["port_ref"] == ledger and e.get("reconciled_by")}

def words(node):
    if isinstance(node, dict):
        for child in node.values():
            yield from words(child)
    elif isinstance(node, list):
        for child in node:
            yield from words(child)
    elif isinstance(node, str):
        yield node.split(" ")[0]
scheduled = set(words(load("spec/service/schedule.yaml")["jobs"]))
by_person = {(operation, effect) for operation, effect in unknown if operation.split(".")[-1] not in scheduled}
repository = load("spec/service/repository-spec.yaml")
topology = load("spec/service/product-topology.yaml")
print(json.dumps({
    "counts": {
        "core functions": len(core),
        "service operations": len(service),
        "operations of the ledger port": len(stores["ledger"]["operations"]),
        "operations of the sign-in port": len(stores["identity"]["operations"]),
        "commits whose lost answer the behavior calls unknown": len(unknown),
        "of these asked by a person and not by the schedule": len(by_person),
    },
    "declared": {
        "kind": topology["product"]["kind"],
        "databases": sorted({s["provider_binding_ref"] for s in stores.values() if "provider_binding_ref" in s}),
        "groups of sources": sorted(repository["source_surfaces"]["authoritative"]),
        "forms of ADR-0048 in its stores": sorted(
            {w for s in stores.values() for o in s.get("operations", {}).values() for w in o
             if w in ("identity_says", "identity_space", "refused", "interrupted", "deadline", "late")}),
    },
}))
"""


def main() -> int:
    parse = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parse.add_argument("--new", required=True, help="commit of the compiler of today")
    parse.add_argument(
        "--compiler", type=Path, default=COMPILER, help="git dir of the compiler"
    )
    for name in ("wip", "authority", "conformance"):
        parse.add_argument(f"--{name}", type=Path, required=True)
    parse.add_argument(
        "--postgres", type=Path, default=Path("/usr/lib/postgresql/16/bin")
    )
    parse.add_argument("folder", type=Path)
    given = parse.parse_args()
    given.folder.mkdir()
    run = Run(given)
    try:
        run.whole()
    except (Wrong, OSError, subprocess.SubprocessError) as wrong:
        print(f"WRONG: {wrong}", file=sys.stderr)
        return 1
    finally:
        (run.out / "result.json").write_text(json.dumps(run.result, indent=1) + "\n")
    print("as expected")
    return 0


if __name__ == "__main__":
    sys.exit(main())

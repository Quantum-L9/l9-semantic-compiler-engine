"""The mechanical half of the move from v3.62.0 to the admitted v3.63.0 (blockers.yaml B01).

    python pin_move.py --repo <compiler checkout> --authority <Quantum-L9/.github git dir> \
        --revision <the merge commit of .github#461>

It refuses a revision whose ``semantics/`` tree is not the one the owner signed. It rewrites the pins, the
replay pins, the vendored catalogs, the self-host lock and the authority objects the tests carry. What a
person decides or a compiler run produces is not here: see README.md.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import re
import subprocess
import sys
import textwrap
import zlib
from pathlib import Path

OLD = "218057b03a76f7af51cf51f5cc647831b1de772e"
SIGNED_SEMANTICS_TREE = "df4fd546b830fc64f8b89f1ff216be401998ed04"
CHANGED = {
    "binding_catalog.yaml": "_BINDING_CATALOG",
    "product_topology.schema.yaml": "_PRODUCT_TOPOLOGY_SCHEMA_CATALOG",
    "repository_registry.yaml": "_REPOSITORY_REGISTRY_CATALOG",
}
FIRST = {
    "behavior_contract.schema.yaml": "_BEHAVIOR_CONTRACT_SCHEMA_CATALOG",
    "implementation_ir_v3.schema.yaml": "_IMPLEMENTATION_IR_V3_SCHEMA_CATALOG",
    "structural_requirements_ir.schema.yaml": "_STRUCTURAL_REQUIREMENTS_SCHEMA_CATALOG",
}


class Edit:
    """One file, changed only where each expected text stands exactly as often as expected."""

    def __init__(self, path: Path) -> None:
        self.path, self.text = path, path.read_text()

    def replace(self, old: str, new: str, count: int = 1) -> None:
        found = self.text.count(old)
        if found != count:
            raise SystemExit(
                f"{self.path}: expected {count}, found {found}: {old[:80]}"
            )
        self.text = self.text.replace(old, new)

    def write(self) -> None:
        self.path.write_text(self.text)


class Move:
    def __init__(self, repo: Path, store: Path, revision: str) -> None:
        sys.path.insert(0, str(repo / "src"))
        self.repo, self.store, self.revision = repo, store, revision
        tree = self.git("rev-parse", f"{revision}:semantics").decode().strip()
        if tree != SIGNED_SEMANTICS_TREE:
            raise SystemExit(
                f"{revision} holds semantics/ tree {tree}, not the signed one"
            )
        self.new = {
            name: self.coordinates(revision, name) for name in (*CHANGED, *FIRST)
        }
        self.old = {name: self.coordinates(OLD, name) for name in CHANGED}

    def git(self, *argv: str) -> bytes:
        command = ["git", "-C", str(self.store), *argv]
        return subprocess.run(command, check=True, capture_output=True).stdout

    def coordinates(self, revision: str, name: str) -> tuple[bytes, tuple[str, ...]]:
        from l9_semantic_compiler.engine.canonical import digest
        from l9_semantic_compiler.engine.loader import load_document_bytes

        raw = self.git("cat-file", "blob", f"{revision}:semantics/{name}")
        document = load_document_bytes(name, raw).document
        # A git blob id is SHA-1 by the object format; it names bytes and signs nothing.
        blob = hashlib.sha1(b"blob %d\0" % len(raw) + raw, usedforsecurity=False)
        sha256 = hashlib.sha256(raw).hexdigest()
        return raw, (
            document["artifact_id"],
            blob.hexdigest(),
            digest(document),
            sha256,
        )

    def catalogs(self) -> None:
        admitted = self.repo / "authority/admitted/.github"
        replay = self.repo / "authority/replay" / OLD[:8]
        replay.mkdir(exist_ok=True)
        for name, (raw, _) in self.old.items():
            if (admitted / name).read_bytes() != raw:
                raise SystemExit(f"{admitted / name} is not the v3.62.0 file")
            (replay / name).write_bytes(raw)
        for name, (raw, _) in self.new.items():
            (admitted / name).write_bytes(raw)

    @staticmethod
    def pin(coordinates: tuple[str, ...], indent: str = "    ") -> str:
        lines = "".join(f'{indent}    "{value}",\n' for value in coordinates[:3])
        return f"(\n{lines}{indent})"

    def compiler_pins(self) -> None:
        edit = Edit(self.repo / "src/l9_semantic_compiler/product/compiler.py")
        name = "_CANONICAL_AUTHORITY_REVISION"
        edit.replace(f'{name} = "{OLD}"', f'{name} = "{self.revision}"')
        for file, constant in CHANGED.items():
            old, new = self.pin(self.old[file][1]), self.pin(self.new[file][1])
            edit.replace(f"    {constant}: {old}", f"    {constant}: {new}")
        table = "_HISTORICAL_REPLAY_CATALOG_PINS = {\n"
        kept = "".join(
            f"{constant}_AT_218057B0 = {self.pin(self.old[file][1], '')}\n"
            for file, constant in CHANGED.items()
        )
        edit.replace(table, kept + table)
        shared = "".join(
            f"        {c}: {c}_AT_218057B0,\n"
            for c in (
                "_PRODUCT_TOPOLOGY_SCHEMA_CATALOG",
                "_REPOSITORY_REGISTRY_CATALOG",
            )
        )
        binding = "        _BINDING_CATALOG: _BINDING_CATALOG_AT_"
        edit.replace(f"{binding}575ED15E,\n", f"{shared}{binding}575ED15E,\n", 3)
        last = (
            f"{binding}88F6F96C,\n        _TECHNOLOGY_CAPABILITIES_CATALOG: "
            "_TECHNOLOGY_CAPABILITIES_AT_88F6F96C,\n    },\n"
        )
        prior = (
            "    # 218057b0 (v3.62.0), the pin before this one: the three catalogs that change keep "
            f'their bytes.\n    "{OLD}": {{\n{shared}{binding}218057B0,\n    }},\n'
        )
        edit.replace(f"{last}}}\n", f"{shared}{last}{prior}}}\n")
        constants = "".join(f'{c} = "{file}"\n' for file, c in FIRST.items())
        law = '_LAW_IR_SCHEMA_CATALOG = "law_ir.schema.yaml"\n'
        edit.replace(law, constants + law)
        end = '78448b205e5283ded1521420710ee4261609f7f9ecf680d361492dfeca47dc02",\n    ),\n'
        first = "".join(
            f"    {c}: {self.pin(self.new[f][1])},\n" for f, c in FIRST.items()
        )
        note = (
            "    # First pinned at this revision (v3.63.0): generated behavior, the ImplementationIR that\n"
            "    # carries it for a public surface, and enforcing schemas.\n"
        )
        edit.replace(f"{end}}}\n", f"{end}{note}{first}}}\n")
        found = re.search(
            r"_REPLAY_UNPINNED_CATALOGS = \{\n    revision: frozenset\(\n        \{\n(.*?)        \}\n"
            r"    \)\n    for revision in _HISTORICAL_REPLAY_CATALOG_PINS\n\}\n",
            edit.text,
            re.DOTALL,
        )
        if found is None:
            raise SystemExit("the table of unpinned replay catalogs has another shape")
        before = textwrap.indent(textwrap.dedent(found[1]), "        ")
        added = "".join(f"        {c},\n" for c in FIRST.values())
        edit.replace(
            found[0],
            f"_FIRST_PINNED_AT_V3_63_0 = frozenset(\n    {{\n{added}    }}\n)\n"
            f"_FIRST_PINNED_AT_V3_62_0 = frozenset(\n    {{\n{before}    }}\n)\n"
            f'_V3_62_0_REVISION = "{OLD}"\n'
            "_REPLAY_UNPINNED_CATALOGS = {\n    revision: _FIRST_PINNED_AT_V3_63_0\n"
            "    if revision == _V3_62_0_REVISION\n"
            "    else _FIRST_PINNED_AT_V3_62_0 | _FIRST_PINNED_AT_V3_63_0\n"
            "    for revision in _HISTORICAL_REPLAY_CATALOG_PINS\n}\n",
        )
        edit.write()

    def other_pins(self) -> None:
        source = self.repo / "src/l9_semantic_compiler"
        prior = "88f6f96c2c1d7b61d7be3ede05df603f2174110b"
        both = f'(\n    {{\n        "{prior}",\n        "{OLD}",\n    }}\n)'
        edit = Edit(source / "engine/solver_profile.py")
        name = "SOLVER_PROFILE_AUTHORITY_REVISION"
        edit.replace(f'{name} = "{OLD}"', f'{name} = "{self.revision}"')
        edit.replace(f'(\n    {{"{prior}"}}\n)', both)
        edit.write()
        edit = Edit(source / "passes/pattern_port_obligations.py")
        edit.replace(f'({{"{prior}"}})', both)
        edit.write()

    def lock(self) -> None:
        path = self.repo / "semantics.lock.yaml"
        text = path.read_text().replace(OLD, self.revision)
        for name, (_, old) in self.old.items():
            for before, after in zip(old[1:], self.new[name][1][1:]):
                text = text.replace(before, after)
        for name in FIRST:
            _, blob, semantic, sha256 = self.new[name][1]
            entry = (
                f"    {name}:\n      blob_sha: {blob}\n"
                f"      path: authority/admitted/.github/{name}\n"
                f"      sha256: {sha256}\n      semantic_digest: {semantic}\n"
                f"      source_revision: {self.revision}\n"
                "      admission_note: Byte-exact from Quantum-L9/.github at the merge that admits v3.63.0\n"
                "        (#461), which first admits it.\n"
            )
            # The sources stand in the order of their names.
            later = next(
                found
                for found in re.finditer(r"^    (\S+\.yaml):$", text, re.MULTILINE)
                if found[1] > name
            )
            text = text[: later.start()] + entry + text[later.start() :]
        path.write_text(text)

    def tests(self) -> None:
        """The commit, root tree and semantics/ tree the tests carry, and every literal of the pin."""
        objects = ""
        for spec in ("", "^{tree}", ":semantics"):
            sha = self.git("rev-parse", self.revision + spec).decode().strip()
            kind = self.git("cat-file", "-t", sha).decode().strip()
            raw = self.git("cat-file", kind, sha)
            packed = zlib.compress(f"{kind} {len(raw)}\0".encode() + raw, 9)
            lines = textwrap.wrap(base64.b64encode(packed).decode(), 114)
            body = "".join(f'        "{line}"\n' for line in lines)
            objects += f'    "{sha}": (\n{body}    ),\n'
        edit = Edit(self.repo / "tests/test_product.py")
        start = edit.text.index("_CANONICAL_GIT_OBJECTS = {\n")
        end = edit.text.index("\n}\n", start) + 3
        carried = f"_CANONICAL_GIT_OBJECTS = {{\n{objects}}}\n"
        edit.text = edit.text[:start] + carried + edit.text[end:]
        last = '        "derivation_profiles.yaml",\n    ):\n'
        names = "".join(f'        "{file}",\n' for file in FIRST)
        edit.replace(last, last.replace("    ):\n", f"{names}    ):\n"))
        edit.write()
        for path in sorted((self.repo / "tests").glob("test_*.py")):
            # The module about v3.62.0 keeps the pin it is about.
            if path.name != "test_authority_pin_move_v3_62.py":
                text = path.read_text()
                if OLD in text:
                    path.write_text(text.replace(OLD, self.revision))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=lambda p: Path(p).resolve(), required=True)
    parser.add_argument("--authority", type=lambda p: Path(p).resolve(), required=True)
    parser.add_argument("--revision", required=True)
    args = parser.parse_args()
    move = Move(args.repo, args.authority, args.revision)
    move.catalogs()
    move.compiler_pins()
    move.other_pins()
    move.lock()
    move.tests()
    for name, (_, coordinates) in move.new.items():
        print(name, coordinates[1])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

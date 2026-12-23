"""The commands refuse a declaration of the wrong shape, on a node that is ready to be born.

Slow: each case is one run of a real command on the State specimen. test_declared_shapes.py holds the check itself.
"""

from __future__ import annotations

import copy
import hashlib
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
import yaml
from test_birth_ready import STATE_RUNTIME, _declared

from l9_semantic_compiler.cli import main
from l9_semantic_compiler.passes.declared_shapes import (
    DECLARED_SHAPES,
    REPOSITORY,
    TOPOLOGY,
)

INVALID = "l9.semantic-compiler.error/INVALID_SPEC"
FILES = {TOPOLOGY: "topology_path", REPOSITORY: "repository_path"}
COMMANDS = {
    "product-build": (),
    "repo-contracts": (),
    "node-build": (),
    "birth-closure": ("--source-revision", "1" * 40),
}
GONE = object()


class Product:
    """One written product, and what a command says about it with one declaration changed."""

    def __init__(self, root: Path) -> None:
        self.root = root
        args = _declared(root / "product", runtime=STATE_RUNTIME)
        self.args = {key: Path(value) for key, value in args.items()}
        self.raw = {d: self.args[key].read_bytes() for d, key in FILES.items()}
        self.documents = {d: yaml.safe_load(raw) for d, raw in self.raw.items()}
        self.runs = 0

    def run(self, capsys, command: str, document: str, path: list[Any], value: Any):
        """(exit code, report, files) of *command*; the topology's digest is bound again."""
        changed = copy.deepcopy(self.documents[document])
        node = changed
        for key in path[:-1]:
            node = node[key]
        if value is GONE:
            node.pop(path[-1], None)
        else:
            node[path[-1]] = value
        texts = dict(self.raw)
        texts[document] = yaml.safe_dump(changed, sort_keys=False).encode()
        if document == TOPOLOGY:
            old, new = (
                hashlib.sha256(raw).hexdigest().encode()
                for raw in (self.raw[TOPOLOGY], texts[TOPOLOGY])
            )
            texts[REPOSITORY] = self.raw[REPOSITORY].replace(old, new)
        for name, raw in texts.items():
            self.args[FILES[name]].write_bytes(raw)
        self.runs += 1
        out = self.root / f"out{self.runs}"
        capsys.readouterr()
        code = main(
            [
                command,
                "--topology",
                str(self.args["topology_path"]),
                "--repository-spec",
                str(self.args["repository_path"]),
                "--workflow-spec",
                str(self.args["workflow_path"]),
                "--authority-lock",
                str(self.args["authority_lock_path"]),
                "--output-dir",
                str(out),
                *COMMANDS[command],
            ]
        )
        # node-build writes what Stage 13 made before a later stage reads anything.
        files = sorted(
            p.relative_to(out).as_posix()
            for p in out.rglob("*")
            if p.is_file()
            and (command == "product-build" or p.relative_to(out).parts[0] != "product")
        )
        return code, yaml.safe_load(capsys.readouterr().out), files


@pytest.fixture(scope="module")
def product(tmp_path_factory) -> Product:
    return Product(tmp_path_factory.mktemp("state"))


def _sections() -> Iterator[Any]:
    """Every section and list of the table that is no part of a list entry, with a wrong value."""
    for document in (TOPOLOGY, REPOSITORY):
        for path, shape in DECLARED_SHAPES[document].items():
            if shape == "text" or "[]" in path or "*" in path:
                continue
            value = 5 if shape == "flag" else True
            yield pytest.param(document, path.split("."), value, id=path)


def _declares(document: dict[str, Any], path: list[str]) -> bool:
    node: Any = document
    for key in path[:-1]:
        node = node.get(key) if isinstance(node, dict) else None
    return isinstance(node, dict)


@pytest.mark.parametrize("command", COMMANDS)
@pytest.mark.parametrize(("document", "path", "value"), list(_sections()))
def test_no_command_builds_from_a_section_of_the_wrong_shape(
    product, capsys, command, document, path, value
):
    changed = path
    if not _declares(product.documents[document], path):
        # State declares no parent for it: the parent is the smallest that holds it.
        changed, value = path[:-1], {path[-1]: value}
        assert _declares(product.documents[document], changed)
    code, report, files = product.run(capsys, command, document, changed, value)
    assert (code, report["typed_failure"], files) == (2, INVALID, [])
    assert ".".join(path) in str(report["diagnostics"])


@pytest.mark.parametrize(
    ("document", "path"),
    [
        (REPOSITORY, "mission"),
        (REPOSITORY, "mission.summary"),
        (TOPOLOGY, "adapters.outbound"),
        (TOPOLOGY, "distribution"),
        (TOPOLOGY, "purpose.non_goals"),
    ],
)
def test_an_empty_declaration_is_read_as_an_absent_one(product, capsys, document, path):
    """Same files, same unknowns, in the command that reports them."""
    absent = product.run(capsys, "repo-contracts", document, path.split("."), GONE)
    assert absent[0] == 0 and absent[2]
    for value in (None, "", [], {}):
        code, report, files = product.run(
            capsys, "repo-contracts", document, path.split("."), value
        )
        assert (code, files) == (0, absent[2])
        assert report["unknowns"] == absent[1]["unknowns"]


@pytest.mark.parametrize("index", [0, -1])
@pytest.mark.parametrize("value", [GONE, [[]], {"a": 1}, 5])
@pytest.mark.parametrize(
    "field", ["id", "contract_ref", "result_contract_ref", "effect_class"]
)
def test_the_closure_of_a_node_names_the_field_of_an_action(
    product, capsys, field, value, index
):
    at = index % len(product.documents[TOPOLOGY]["interfaces"]["actions"])
    code, report, files = product.run(
        capsys,
        "birth-closure",
        TOPOLOGY,
        ["interfaces", "actions", at, field],
        copy.deepcopy(value) if value is not GONE else GONE,
    )
    assert (code, report["typed_failure"], files) == (2, INVALID, [])
    assert f"interfaces.actions[{at}].{field}" in str(report["diagnostics"])


@pytest.mark.parametrize("value", [[], {}], ids=repr)
def test_the_closure_of_a_node_refuses_an_action_without_a_name(product, capsys, value):
    path = ["interfaces", "actions", 0, "id"]
    code, report, files = product.run(capsys, "birth-closure", TOPOLOGY, path, value)
    assert (code, report["typed_failure"], files) == (2, INVALID, [])
    assert "interfaces.actions[0].id is not declared" in str(report["diagnostics"])


@pytest.mark.parametrize("value", [False, 0])
@pytest.mark.parametrize(
    ("document", "path"),
    [
        (REPOSITORY, ["unknowns", "material"]),
        (REPOSITORY, ["capabilities"]),
        (REPOSITORY, ["product_binding", "topology"]),
        (REPOSITORY, ["repository_structure", "semantic_roots"]),
        (TOPOLOGY, ["capabilities", "provides", 0, "contract_refs"]),
    ],
    ids=lambda part: str(part[-1]) if isinstance(part, list) else part,
)
def test_false_and_zero_are_no_absent_declaration(
    product, capsys, document, path, value
):
    code, report, files = product.run(capsys, "node-build", document, path, value)
    assert (code, report["typed_failure"], files) == (2, INVALID, [])


@pytest.mark.parametrize("value", [False, 0])
@pytest.mark.parametrize(
    "path",
    [
        ["node_runtime", "objects", 0, "args"],
        ["node_runtime", "objects", 0, "kwargs"],
        ["deployment", "environment"],
    ],
    ids=lambda path: str(path[-1]),
)
def test_a_field_with_a_refusal_of_its_own_refuses_false_too(
    product, capsys, path, value
):
    code, report, files = product.run(capsys, "node-build", REPOSITORY, path, value)
    # Stages 13 and 14 do not read these fields, and what they made is kept; there is no node.
    assert code == 2 and {f.split("/")[0] for f in files} == {"implementation"}
    assert report["typed_failure"].endswith("/UNRESOLVED_REFERENCE")


@pytest.mark.parametrize("command", COMMANDS)
@pytest.mark.parametrize(
    ("path", "value"),
    [
        (["product", "versioning_family"], "l9.version-family/state"),
        (["requirements", "hard_constraints"], [{"id": "c-1", "rule": "x"}, "y"]),
        (["ports", "outbound", 0, "name"], {"en": "Store"}),
        (["unknowns", "material"], []),
    ],
    ids=["another_text", "inline_constraint", "descriptive_field", "no_unknown"],
)
def test_a_document_the_pinned_schema_admits_is_read(
    product, capsys, command, path, value
):
    code, report, files = product.run(capsys, command, TOPOLOGY, path, value)
    assert files and "typed_failure" not in report
    # The specimen holds no sources of its own, so product-build leaves the realization gate open.
    assert code == (2 if command == "product-build" else 0), report

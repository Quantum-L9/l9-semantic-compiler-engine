"""The blocks ``unread_sections`` takes for read are compared with the source of the passes (audit F286-1).

A pass that starts to read a block the list lacks fails here, and does not first show up as a wrong entry in
a report. The comparison follows the name every pass gives a document, ``repository`` or ``topology``; a pass
that gives it another one is not seen.
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

import pytest

from l9_semantic_compiler.passes.unrealized import READ_REPOSITORY, READ_TOPOLOGY

SOURCE = Path(__file__).resolve().parents[1] / "src/l9_semantic_compiler"
# What only says that a value is a mapping, and what takes a document and the path of a declaration in it.
_WRAPPERS = ("_mapping", "dict")
_READERS = ("_section", "_declared", "_declared_text", "_declared_list", "_get")


def _called(node: ast.Call) -> str | None:
    return node.func.id if isinstance(node.func, ast.Name) else None


def _variable(node: ast.expr) -> str | None:
    """The variable *node* is, also as ``x or {}`` and as ``_mapping(x)``."""
    while not isinstance(node, ast.Name | ast.Attribute):
        if isinstance(node, ast.BoolOp):
            node = node.values[0]
        elif isinstance(node, ast.Call) and _called(node) in _WRAPPERS and node.args:
            node = node.args[0]
        else:
            return None
    return node.id if isinstance(node, ast.Name) else node.attr


def _constants(tree: ast.Module) -> dict[str, str]:
    """The texts a module gives a name of its own, ``FIELD = "block"``."""
    found: dict[str, str] = {}
    for node in tree.body:
        targets = (
            node.targets
            if isinstance(node, ast.Assign)
            else [node.target]
            if isinstance(node, ast.AnnAssign)
            else []
        )
        value = getattr(node, "value", None)
        if isinstance(value, ast.Constant) and isinstance(value.value, str):
            found |= {t.id: value.value for t in targets if isinstance(t, ast.Name)}
    return found


def _named_texts(
    tree: ast.Module, constants: dict[str, dict[str, str]]
) -> dict[str, str]:
    """Every name that stands for a text in *tree*: its own constants, and those it imports from a module here."""
    imported = {
        alias.asname or alias.name: held[alias.name]
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom) and node.module
        for held in [constants.get(node.module.rpartition(".")[2], {})]
        for alias in node.names
        if alias.name in held
    }
    return imported | _constants(tree)


def _text(key: ast.expr, names: dict[str, str]) -> str | None:
    if isinstance(key, ast.Name):
        return names.get(key.id)
    return key.value if isinstance(key, ast.Constant) else None


def _blocks_read(variable: str) -> dict[str, set[str]]:
    """Top-level block of the document called *variable* -> the modules that read it.

    A block is read as ``x["block"]`` or ``x.get("block")``, or by a helper that takes the document and a
    path, ``_declared_text(x, "block.field")``. The name can stand in a constant of a module, ``x.get(FIELD)``.
    """
    found: dict[str, set[str]] = {}
    trees = {path: ast.parse(path.read_text()) for path in SOURCE.rglob("*.py")}
    constants: dict[str, dict[str, str]] = {}
    for path, tree in trees.items():
        constants.setdefault(path.stem, {}).update(_constants(tree))
    for path, tree in trees.items():
        names = _named_texts(tree, constants)
        for node in ast.walk(tree):
            if isinstance(node, ast.Subscript):
                holder, key = node.value, node.slice
            elif not isinstance(node, ast.Call) or not node.args:
                continue
            elif isinstance(node.func, ast.Attribute) and node.func.attr == "get":
                holder, key = node.func.value, node.args[0]
            elif _called(node) in _READERS and len(node.args) > 1:
                holder, key = node.args[0], node.args[1]
            else:
                continue
            block = _text(key, names)
            if (
                isinstance(block, str)
                and _variable(holder) == variable
                and re.fullmatch(r"[a-z_]+(\.[a-z_]+)*", block)
            ):
                found.setdefault(block.split(".")[0], set()).add(path.stem)
    return found


@pytest.mark.parametrize(
    ("variable", "listed", "known"),
    [
        (
            "repository",
            READ_REPOSITORY,
            # The second is read through a constant.
            {"deployment": "node_deploy", "local_call_module": "local_call_module"},
        ),
        ("topology", READ_TOPOLOGY, {"adapters": "port_realization"}),
    ],
)
def test_every_block_the_passes_read_is_listed(variable, listed, known):
    read = _blocks_read(variable)
    for block, module in known.items():
        assert module in read[block]
    assert {block: read[block] for block in read.keys() - listed} == {}

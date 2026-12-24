"""A pattern that judges a whole text does not end in ``$``: Python lets that match before a last line feed.

``re.compile(r"^[0-9a-f]{40}$").match(revision)`` accepts the revision and a line feed after it. ``\\Z``, or
``fullmatch``, accepts only the text. The values below are digests, revisions, module names and paths that end
up in lock files, documents and generated sources.
"""

from __future__ import annotations

import ast
import importlib.util
import re
from pathlib import Path

import pytest

from l9_semantic_compiler.engine import registry, selectors
from l9_semantic_compiler.engine.errors import InvalidProfile
from l9_semantic_compiler.passes import (
    birth_requirements,
    driver_factory,
    harness_surface,
    node_distribution,
    repository_operations,
    templated_text,
)

ROOT = Path(__file__).resolve().parents[1]
SHA, DIGEST = "a" * 40, "sha256:" + "a" * 64
# _SEMANTIC_DIGEST of passes/validate.py belongs to the historical schema interpreter, whose behavior is
# frozen (passes/schema_capabilities.py): it accepts the line feed, and stricter readers judge it again.
# _FROM_LINE judges one line at a time and allows white space at its end. _DIRECT finds what is then
# refused, so missing a match there would refuse less.
ALLOWED = {
    ("realization_closure.py", "_FROM_LINE"),
    ("build_rehearsal_venv.py", "_DIRECT"),
    ("validate.py", "_SEMANTIC_DIGEST"),
}


@pytest.mark.parametrize(
    ("pattern", "text"),
    [
        (registry._FULL_SHA, SHA),
        (selectors._FILTER, '$.entries[?(@.id=="x")]'),
        (selectors._SEGMENT, "entries[*]"),
        (birth_requirements._CLASS_NAME, "core"),
        (driver_factory._SPEC, "package.driver:create"),
        (harness_surface._SYMBOL, "Controls"),
        (repository_operations._DIST_NAME, "a-library"),
        (repository_operations._ENTRYPOINT, "package.cli:main"),
        (repository_operations._PACKAGE, "package.core"),
        (repository_operations._RELATIVE_DIR, "src/package"),
        (templated_text._DIGEST, DIGEST),
        (node_distribution._COMMIT_REF, f"sdk @ git+https://example.test/sdk@{SHA}"),
    ],
    ids=lambda v: v.pattern[:30] if isinstance(v, re.Pattern) else "",
)
def test_a_text_is_accepted_and_the_same_text_with_a_line_feed_is_not(pattern, text):
    assert pattern.search(text)
    assert not pattern.search(text + "\n")


def test_the_users_of_those_patterns_refuse_it():
    document = {"entries": [{"id": "x"}]}
    for selector in ("$.entries", '$.entries[?(@.id=="x")]'):
        assert selectors.select(document, selector)
        with pytest.raises(InvalidProfile):
            selectors.select(document, selector + "\n")
    moving = f"sdk @ git+https://example.test/sdk@{SHA}"
    assert node_distribution.dependency_identity(moving)["commit"] == SHA
    assert node_distribution.dependency_identity(moving + "\n")["commit"] is None


def test_a_moving_reference_before_a_line_feed_is_still_refused():
    spec = importlib.util.spec_from_file_location(
        "build_rehearsal_venv", ROOT / "tools/build_rehearsal_venv.py"
    )
    tool = importlib.util.module_from_spec(spec)  # type: ignore[arg-type]
    spec.loader.exec_module(tool)  # type: ignore[union-attr]
    for ref in ("main", "main\n", SHA + "\n"):
        requirement = f"sdk @ git+https://example.test/sdk@{ref}"
        with pytest.raises(tool.RefusedRequirements):
            tool.requirements(
                {"packaging": {"runtime_dependencies": [requirement]}}, [], []
            )


def _text(node: ast.AST) -> str | None:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.JoinedStr):
        return "".join(_text(v) or "" for v in node.values)
    return None


def _compiled(tree: ast.AST) -> dict[str, str]:
    """name -> pattern of every ``name = re.compile(...)`` without MULTILINE that ends in ``$``."""
    found = {}
    for node in ast.walk(tree):
        if not isinstance(node, ast.Assign) or not isinstance(node.value, ast.Call):
            continue
        call = node.value
        pattern = _text(call.args[0]) if call.args else None
        if (
            ast.unparse(call.func) == "re.compile"
            and pattern is not None
            and re.search(r"(?<!\\)\$\Z", pattern)
            and "MULTILINE" not in ast.unparse(call)
            and isinstance(node.targets[0], ast.Name)
        ):
            found[node.targets[0].id] = pattern
    return found


def test_no_pattern_that_ends_in_a_dollar_sign_is_matched_from_the_start_only():
    offenders = []
    for path in [*(ROOT / "src").rglob("*.py"), *(ROOT / "tools").rglob("*.py")]:
        tree = ast.parse(path.read_text("utf-8"))
        names = {n for n in _compiled(tree) if (path.name, n) not in ALLOWED}
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                owner, method = ast.unparse(node.func.value), node.func.attr
                direct = owner == "re" and node.args and _text(node.args[0])
                if method in ("match", "search") and (
                    owner in names or (direct and direct.endswith("$"))
                ):
                    offenders.append(f"{path.relative_to(ROOT)}:{node.lineno} {owner}")
    assert offenders == []

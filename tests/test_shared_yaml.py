"""The shared parse answers what the parser answers, and no caller sees another one's document."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import pytest
import shared_yaml
import yaml

ROOT = Path(__file__).resolve().parents[1]
FILL = "# " + "x" * shared_yaml.SMALLEST + "\n"
PLAIN = FILL + "a: {b: [1, 2.5, null, true, 2026-12-31]}\nc: text\n"


@pytest.fixture
def parsed(monkeypatch) -> list[Any]:
    """The texts the parser itself was asked for, with nothing kept from earlier tests."""
    texts: list[Any] = []

    def parse(stream: Any) -> Any:
        texts.append(stream)
        return yaml.load(stream, Loader=yaml.SafeLoader)

    monkeypatch.setattr(shared_yaml, "_parsed", type(shared_yaml._parsed)())
    monkeypatch.setattr(shared_yaml, "parse", parse)
    return texts


def _same(left: Any, right: Any) -> bool:
    """Equal, of the same types and in the same order: ``==`` takes 1 for 1.0 and for True."""
    if type(left) is not type(right):
        return False
    if isinstance(left, dict):
        return _same(list(left.items()), list(right.items()))
    if isinstance(left, (list, tuple)):
        return len(left) == len(right) and all(map(_same, left, right))
    return left == right or (left != left and right != right)


def test_every_committed_document_is_what_the_parser_reads(parsed):
    shared = 0
    trees = ("authority", "contracts", "examples", "src")
    for path in sorted(p for tree in trees for p in (ROOT / tree).rglob("*.yaml")):
        text = path.read_text(encoding="utf-8")
        try:
            expected = yaml.load(text, Loader=yaml.SafeLoader)
        except yaml.YAMLError:
            continue
        for _ in range(2):
            assert _same(shared_yaml.shared_safe_load(text), expected), path
        shared += (str, text) in shared_yaml._parsed
    assert shared > 40


def test_a_text_is_parsed_once_and_every_caller_gets_its_own_document(parsed):
    first = shared_yaml.shared_safe_load(PLAIN)
    second = shared_yaml.shared_safe_load(PLAIN)
    assert parsed == [PLAIN]
    first["a"]["b"].append("changed")
    second["a"]["more"] = 1
    third = shared_yaml.shared_safe_load(PLAIN)
    assert _same(third, yaml.load(PLAIN, Loader=yaml.SafeLoader))
    assert parsed == [PLAIN]


def test_another_text_or_the_same_text_as_bytes_is_parsed(parsed):
    other = PLAIN.replace("text", "texT")
    for stream in (PLAIN, other, PLAIN.encode()):
        shared_yaml.shared_safe_load(stream)
    assert parsed == [PLAIN, other, PLAIN.encode()]


@pytest.mark.parametrize(
    "text",
    [
        "a: 1\n",
        FILL + "a: &one {b: 1}\nc: *one\n",
        FILL + "a: &one [*one]\n",
        FILL + "a: !!set {b, c}\n",
        FILL + "[" * 70 + "]" * 70 + "\n",
    ],
    ids=["short", "alias", "itself", "set", "deep"],
)
def test_what_is_not_shared_is_parsed_every_time(parsed, text):
    for _ in range(2):
        shared_yaml.shared_safe_load(text)
    assert parsed == [text, text]


def test_a_refused_text_is_refused_every_time(parsed):
    text = FILL + "a: [1\n"
    for _ in range(2):
        with pytest.raises(yaml.YAMLError):
            shared_yaml.shared_safe_load(text)
    assert parsed == [text, text]


def test_a_deep_stack_or_another_limit_asks_the_parser(parsed):
    shared_yaml.shared_safe_load(PLAIN)

    def descend(levels: int) -> Any:
        if levels:
            return descend(levels - 1)
        return shared_yaml.shared_safe_load(PLAIN)

    descend(shared_yaml.STACK)
    assert len(parsed) == 2
    limit = sys.getrecursionlimit()
    sys.setrecursionlimit(limit + 1)
    try:
        shared_yaml.shared_safe_load(PLAIN)
    finally:
        sys.setrecursionlimit(limit)
    assert len(parsed) == 3

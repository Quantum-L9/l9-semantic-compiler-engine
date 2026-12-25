#!/usr/bin/env python3
"""Materialize the falsifying cases of l9.schema/behavior-contract@1.

Self-contained (standard library and PyYAML), so a consumer can vendor this file and the
``falsifying`` directory unchanged. A case names a base document and its edits, applied in
order. A path is a list of mapping keys and list indexes.

  {set: path, value: v}     put v at the path; the last key may be new
  {delete: path}            remove what is at the path
  {insert: path, value: v}  insert v into a list before the index that ends the path
  {nest: path, times: n}    wrap the expression at the path in n negations
  {find: text, replace: text}  replace text that occurs once in the base text

``find`` edits never mix with the others: such a case is judged as text, because its defect
(a repeated key, an alias, an unquoted word) is lost once the text is parsed. A case may name
the ``encoding`` of its file; ``encoded`` gives its bytes.
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from pathlib import Path
from typing import Any

import yaml


def _apply(document: Any, edit: Mapping[str, Any]) -> None:
    (kind,) = {"set", "delete", "insert", "nest"} & set(edit)
    *parents, last = edit[kind]
    node = document
    for key in parents:
        node = node[key]
    if kind == "set":
        node[last] = edit["value"]
    elif kind == "delete":
        del node[last]
    elif kind == "insert":
        node.insert(last, edit["value"])
    else:
        for _ in range(edit["times"]):
            node[last] = {"op": "not", "args": [node[last]]}


def materialize(case: Mapping[str, Any], base_text: str) -> str:
    """The document text of *case*; an edit that cannot apply raises."""
    edits = case["edits"]
    if all("find" in edit for edit in edits):
        text = base_text
        for edit in edits:
            if text.count(edit["find"]) != 1:
                raise ValueError(f"{case['id']}: find text does not occur once")
            text = text.replace(edit["find"], edit["replace"])
        return text
    document = yaml.safe_load(base_text)
    for edit in edits:
        _apply(document, edit)
    return yaml.safe_dump(document, sort_keys=False, allow_unicode=True)


def encoded(case: Mapping[str, Any], text: str) -> bytes:
    """The bytes of the case's file; UTF-8 unless the case is about another encoding."""
    return text.encode(case.get("encoding", "utf-8"))


def materialized(directory: Path) -> Iterator[tuple[dict[str, Any], str]]:
    """(case, document text) for every case of ``directory/cases.yaml``, in order."""
    text = (directory / "cases.yaml").read_text(encoding="utf-8")
    for case in yaml.safe_load(text)["cases"]:
        base = (directory / case["base"]).read_text(encoding="utf-8")
        yield case, materialize(case, base)

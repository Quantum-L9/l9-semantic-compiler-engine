from __future__ import annotations

import json
from collections.abc import Hashable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from .canonical import digest_bytes
from .errors import InvalidSpec

# What the aliases of a document may add to the values and characters of its own text: the limits the
# candidate preflight has for a whole document. Measured on 2026-12-23, the largest document of this
# repository holds 19,044 values and 170,525 characters written out in full, and aliases add at most
# 2,125 values and 15,180 characters to any document that is not a test of this very limit.
MAX_ALIASED_VALUES = 200_000
MAX_ALIASED_TEXT = 4 * 2**20
_PAST_ANY_BOUND = 2**62


class MalformedYAML(ValueError):
    """YAML text that the safe parser refused, or whose aliases stand for more than can be read."""


class AliasExpansion(MalformedYAML):
    """Readable YAML whose aliases stand for more than the bound, or for the document itself."""


def expanded_size(document: Any) -> tuple[int, int]:
    """Values and characters of *document* written out in full, an alias counted at each use.

    Each shared container is visited once, so this costs what the text costs and not what it stands
    for. The counts stop growing past any bound.
    """
    sizes: dict[int, tuple[int, int]] = {}
    open_containers: set[int] = set()

    def size(node: Any) -> tuple[int, int]:
        if isinstance(node, dict):
            children = [*node, *node.values()]
        elif isinstance(node, (list, tuple, set)):
            children = list(node)
        elif isinstance(node, (str, bytes)):
            return 1, len(node)
        else:
            return 1, node.bit_length() // 3 if isinstance(node, int) else 0
        identity = id(node)
        if identity in sizes:
            return sizes[identity]
        if identity in open_containers:
            raise AliasExpansion("its aliases make it contain itself")
        open_containers.add(identity)
        values, text = 1, 0
        for child in children:
            more_values, more_text = size(child)
            values = min(values + more_values, _PAST_ANY_BOUND)
            text = min(text + more_text, _PAST_ANY_BOUND)
        open_containers.remove(identity)
        sizes[identity] = values, text
        return values, text

    return size(document)


def _refuse_alias_expansion(document: Any, length: int) -> None:
    """Bound a document before anything digests it, because a digest writes every alias out.

    Without aliases a document has at most one value and one character for each character of its
    text, and one value more. So the bound refuses no document that is merely long.
    """
    values, text = expanded_size(document)
    if values > MAX_ALIASED_VALUES + length + 1 or text > MAX_ALIASED_TEXT + length:
        raise AliasExpansion(
            f"its aliases stand for more than {MAX_ALIASED_VALUES} values or"
            f" {MAX_ALIASED_TEXT} characters beyond its own text"
        )


def safe_load_yaml(text: str) -> Any:
    """``yaml.safe_load`` with every parser failure normalized to :class:`MalformedYAML`.

    PyYAML's safe constructors do not raise only ``YAMLError``: a malformed explicit tag raises
    whatever its constructor hits, e.g. ``!!timestamp not-a-date`` an ``AttributeError``,
    ``!!bool maybe`` a ``KeyError`` and ``!!int ''`` an ``IndexError``; pathological nesting raises
    ``RecursionError``. All of those are malformed input. The ``try`` holds the one library call
    and nothing of the compiler's, so callers can catch ``ValueError`` narrowly and still let
    their own faults propagate. A document whose aliases expand past the bound is refused here too.
    """
    # nosemgrep: l9.baseline.python.broad-except -- third-party parser boundary: the try holds only yaml.safe_load; any failure is malformed input, re-raised typed
    try:
        document = yaml.safe_load(text)
    except Exception as exc:
        raise MalformedYAML(f"{type(exc).__name__}: {exc}") from exc
    _refuse_alias_expansion(document, len(text))
    return document


@dataclass(frozen=True)
class LoadedDocument:
    path: Path
    document: Any
    digest: str


def load_document(path: str | Path) -> LoadedDocument:
    p = Path(path)
    return load_document_bytes(p, p.read_bytes())


def load_document_bytes(path: str | Path, raw: bytes) -> LoadedDocument:
    """Parse exact *raw* bytes located at *path*; the digest binds the bytes, not the parse."""
    p = Path(path)
    try:
        if p.suffix.lower() == ".json":
            doc = json.loads(raw.decode("utf-8"))
        else:
            doc = safe_load_yaml(raw.decode("utf-8"))
    # Malformed bytes: undecodable UTF-8, invalid JSON and any YAML the parser refuses are
    # ValueError (UnicodeDecodeError, JSONDecodeError, MalformedYAML); pathological JSON nesting
    # is RecursionError.
    except (ValueError, RecursionError) as exc:
        # The path is a diagnostic of the alias refusal alone. Diagnostics are part of a failure
        # record, so those of every other malformed document stay what they were.
        where = {"path": str(path)} if isinstance(exc, AliasExpansion) else None
        raise InvalidSpec(f"malformed document {p}: {exc}", diagnostics=where) from exc
    if doc is None:
        raise InvalidSpec(f"empty document: {p}")
    return LoadedDocument(p, doc, digest_bytes(raw))


def yaml_repeated_key(text: str | bytes) -> tuple[str, int] | None:
    """The first repeated mapping key of *text* and its line.

    Reads the composed nodes, before a merge folds one mapping into another, and without recursion,
    so it reaches every mapping of every document that the parse accepts.
    """
    loader = yaml.SafeLoader(text)
    try:
        waiting = [loader.get_single_node()]
        seen: set[int] = set()
        while waiting:
            node = waiting.pop()
            if id(node) in seen or not isinstance(node, yaml.CollectionNode):
                continue
            seen.add(id(node))
            if isinstance(node, yaml.SequenceNode):
                waiting.extend(reversed(node.value))
                continue
            keys = set()
            for key_node, _ in node.value:
                kind = key_node.tag.removeprefix("tag:yaml.org,2002:")
                if kind in ("merge", "value"):
                    # ``<<`` and ``=`` construct nothing. ``=`` is that text; ``<<`` is no text key.
                    key: Any = key_node.value
                else:
                    key = loader.construct_object(key_node, deep=True)
                if not isinstance(key, Hashable):
                    continue  # An entry of ``!!omap`` or ``!!pairs``: no mapping has such a key.
                if (kind == "merge", key) in keys:
                    return str(key), key_node.start_mark.line + 1
                keys.add((kind == "merge", key))
            waiting.extend(value for _, value in reversed(node.value))
    finally:
        loader.dispose()
    return None


def require_unrepeated_keys(path: Any, declaration: str = "topology") -> None:
    """Refuse a *declaration* that states a mapping key twice: the parser keeps the last one only.

    For what a product author states. The parse a build uses does not change, and neither does the
    reading of pinned authority, whose bytes are bound by digest.
    """
    text = Path(path).read_text(encoding="utf-8")

    def refuse(key: str, **where: Any) -> InvalidSpec:
        return InvalidSpec(
            f"the {declaration} states the mapping key {key!r} twice",
            diagnostics={"repeated_key": key, **where},
        )

    def pairs(found: list[tuple[str, Any]]) -> dict[str, Any]:
        keys: dict[str, Any] = {}
        for key, value in found:
            if key in keys:
                raise refuse(key)
            keys[key] = value
        return keys

    if Path(path).suffix.lower() == ".json":
        try:
            json.loads(text, object_pairs_hook=pairs)
        except RecursionError as exc:
            raise InvalidSpec(
                f"the {declaration} is nested too deeply to look for repeated keys"
            ) from exc
        return
    repeated = yaml_repeated_key(text)
    if repeated is not None:
        raise refuse(repeated[0], line=repeated[1])

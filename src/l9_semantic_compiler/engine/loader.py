from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from .canonical import digest_bytes
from .errors import InvalidSpec


class MalformedYAML(ValueError):
    """YAML text that the safe parser refused, whatever exception the parser raised."""


def safe_load_yaml(text: str) -> Any:
    """``yaml.safe_load`` with every parser failure normalized to :class:`MalformedYAML`.

    PyYAML's safe constructors do not raise only ``YAMLError``: a malformed explicit tag raises
    whatever its constructor hits, e.g. ``!!timestamp not-a-date`` an ``AttributeError``,
    ``!!bool maybe`` a ``KeyError`` and ``!!int ''`` an ``IndexError``; pathological nesting raises
    ``RecursionError``. All of those are malformed input. The ``try`` holds the one library call
    and nothing of the compiler's, so callers can catch ``ValueError`` narrowly and still let
    their own faults propagate.
    """
    # nosemgrep: l9.baseline.python.broad-except -- third-party parser boundary: the try holds only yaml.safe_load; any failure is malformed input, re-raised typed
    try:
        return yaml.safe_load(text)
    except Exception as exc:
        raise MalformedYAML(f"{type(exc).__name__}: {exc}") from exc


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
        raise InvalidSpec(f"malformed document {p}: {exc}") from exc
    if doc is None:
        raise InvalidSpec(f"empty document: {p}")
    return LoadedDocument(p, doc, digest_bytes(raw))

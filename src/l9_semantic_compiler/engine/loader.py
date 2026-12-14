from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from .canonical import digest_bytes
from .errors import InvalidSpec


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
            doc = yaml.safe_load(raw.decode("utf-8"))
    # Malformed bytes: undecodable UTF-8 and invalid JSON are ValueError (UnicodeDecodeError,
    # JSONDecodeError), invalid YAML is YAMLError, pathological nesting is RecursionError.
    except (ValueError, yaml.YAMLError, RecursionError) as exc:
        raise InvalidSpec(f"malformed document {p}: {exc}") from exc
    if doc is None:
        raise InvalidSpec(f"empty document: {p}")
    return LoadedDocument(p, doc, digest_bytes(raw))

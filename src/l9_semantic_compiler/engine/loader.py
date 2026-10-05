from __future__ import annotations
from dataclasses import dataclass
from pathlib import Path
from typing import Any
import json, yaml
from .canonical import digest_bytes
from .errors import InvalidSpec

@dataclass(frozen=True)
class LoadedDocument:
    path: Path
    document: Any
    digest: str


def load_document(path: str | Path) -> LoadedDocument:
    p = Path(path)
    raw = p.read_bytes()
    try:
        if p.suffix.lower() == ".json":
            doc = json.loads(raw.decode("utf-8"))
        else:
            doc = yaml.safe_load(raw.decode("utf-8"))
    except Exception as exc:
        raise InvalidSpec(f"malformed document {p}: {exc}") from exc
    if doc is None:
        raise InvalidSpec(f"empty document: {p}")
    return LoadedDocument(p, doc, digest_bytes(raw))

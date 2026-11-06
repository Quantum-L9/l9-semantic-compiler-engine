from __future__ import annotations

from copy import deepcopy
from pathlib import Path
from typing import Any

import yaml

from ..passes.render import render_markdown


def parse_region_bundle(content: bytes) -> dict[str, Any]:
    doc = yaml.safe_load(content.decode("utf-8"))
    if not isinstance(doc, dict) or not isinstance(doc.get("regions"), dict):
        raise ValueError("markdown-regions artifact must contain regions mapping")
    return doc


def render_region(value: Any) -> str:
    if isinstance(value, str):
        return value.rstrip()
    return render_markdown(value).rstrip()


def marker_block(name: str, body: str) -> str:
    return f"<!-- L9:BEGIN {name} -->\n{body.rstrip()}\n<!-- L9:END {name} -->"


def upsert_marker(text: str, name: str, body: str) -> str:
    start = f"<!-- L9:BEGIN {name} -->"
    end = f"<!-- L9:END {name} -->"
    start_count = text.count(start)
    end_count = text.count(end)
    if start_count != end_count or start_count > 1:
        raise ValueError(f"malformed or duplicate compiler-owned region: {name}")
    block = marker_block(name, body)
    if start_count == 1:
        a = text.index(start)
        end_at = text.index(end)
        if end_at < a:
            raise ValueError(f"malformed compiler-owned region ordering: {name}")
        b = end_at + len(end)
        return text[:a] + block + text[b:]
    suffix = "" if text.endswith("\n") else "\n"
    return text + suffix + "\n" + block + "\n"


def apply_region_bundle(existing: bytes, bundle_content: bytes) -> bytes:
    bundle = parse_region_bundle(bundle_content)
    text = existing.decode("utf-8") if existing else ""
    for name in sorted(bundle["regions"]):
        text = upsert_marker(text, name, render_region(bundle["regions"][name]))
    return text.encode("utf-8")


def materialize_artifact_bytes(*, target: str, content: bytes, path: Path) -> bytes:
    if target != "markdown-regions":
        return content
    existing = path.read_bytes() if path.exists() else b""
    return apply_region_bundle(existing, content)


def owned_regions_current(*, content: bytes, path: Path) -> bool:
    if not path.is_file():
        return False
    try:
        return (
            materialize_artifact_bytes(
                target="markdown-regions", content=content, path=path
            )
            == path.read_bytes()
        )
    except (UnicodeDecodeError, ValueError):
        # Corrupt ownership markers are stale/invalid target state. P11 will fail
        # closed during materialization without mutating the authored file.
        return False


def observe_owned_regions(*, content: bytes, path: Path) -> tuple[bool, dict[str, Any]]:
    if not path.is_file():
        return False, {}
    bundle = parse_region_bundle(content)
    text = path.read_text()
    observed: dict[str, Any] = {"regions": {}}
    for name, value in bundle["regions"].items():
        start = f"<!-- L9:BEGIN {name} -->"
        end = f"<!-- L9:END {name} -->"
        if start not in text or end not in text:
            return False, observed
        a = text.index(start) + len(start)
        b = text.index(end, a)
        observed["regions"][name] = text[a:b].strip("\n")
        if observed["regions"][name] != render_region(value):
            return False, observed
    return True, observed

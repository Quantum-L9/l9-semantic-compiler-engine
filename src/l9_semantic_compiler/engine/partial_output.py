"""The form of a partial output, and its refusal wherever a finished one is read (docs/adr/0040).

A refused build may leave what was sound beside its refusal, in a directory of its own named ``partial``.
Nothing there has the name, the schema or the suffix of a finished output: no product manifest, no receipt,
no closure, no importable module. So a reader that knows nothing of partial outputs finds nothing to read,
and one of this compiler says why it refuses.
"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Any

import yaml

from .canonical import atomic_write_if_changed_text, digest, digest_bytes
from .errors import UnsatisfiedPrecondition

PARTIAL_DIRECTORY = "partial"
PARTIAL_FILE = "partial-build.yaml"
PARTIAL_MODEL_FILE = "product-model.partial.yaml"
PARTIAL_SCHEMA = "l9.semantic-compiler.partial-build/v1"
PARTIAL_MODEL_SCHEMA = "l9.semantic-compiler.partial-product-model/v1"
PARTIAL_SUFFIX = ".partial"
# What a partial output is not, stated in it.
NOT_A_PRODUCT = {
    "status": "partial",
    "consumable": False,
    "admission": "refused",
    "deployment": "refused",
    "realized": False,
}


def is_partial(document: Any) -> bool:
    return isinstance(document, Mapping) and document.get("schema") in (
        PARTIAL_SCHEMA,
        PARTIAL_MODEL_SCHEMA,
    )


def refuse_partial_output(given: Path) -> None:
    """Refuse *given* when it is a partial output, or when a refused build left one in its place."""
    for directory in (given, given / PARTIAL_DIRECTORY):
        if (directory / PARTIAL_FILE).is_file():
            break
    else:
        directory = given.parent / PARTIAL_DIRECTORY
        if given.exists() or not (directory / PARTIAL_FILE).is_file():
            return
    raise UnsatisfiedPrecondition(
        "a partial output is no input: the build that wrote it was refused",
        diagnostics={"problem": "build_is_partial", "partial": str(directory)},
    )


def clear_partial_output(output_dir: Path) -> None:
    """Remove an earlier run's partial output under *output_dir*, and only what such a run wrote."""
    directory = output_dir / PARTIAL_DIRECTORY
    listing = directory / PARTIAL_FILE
    if directory.is_symlink() or not listing.is_file():
        return
    document = yaml.safe_load(listing.read_text(encoding="utf-8"))
    files = document.get("files") if is_partial(document) else None
    root = directory.resolve()
    for entry in files or []:
        path = (directory / str(entry.get("path"))).resolve()
        if root in path.parents:
            path.unlink(missing_ok=True)
    listing.unlink()
    for folder in (directory / "behavior", directory):
        if folder.is_dir() and not any(folder.iterdir()):
            folder.rmdir()


def write_partial_output(
    output_dir: Path,
    *,
    document: Mapping[str, Any],
    model: Mapping[str, Any],
    modules: Mapping[str, bytes],
) -> list[Path]:
    """Write *document* last, naming every other file by digest; return the written paths."""
    clear_partial_output(output_dir)
    directory = output_dir / PARTIAL_DIRECTORY
    files = {
        PARTIAL_MODEL_FILE: yaml.safe_dump(
            {"schema": PARTIAL_MODEL_SCHEMA, **NOT_A_PRODUCT, "model": dict(model)},
            sort_keys=True,
            allow_unicode=True,
        ),
        **{path: body.decode("utf-8") for path, body in sorted(modules.items())},
    }
    body = {
        "schema": PARTIAL_SCHEMA,
        **NOT_A_PRODUCT,
        **document,
        "files": [
            {"path": path, "digest": digest_bytes(text.encode("utf-8"))}
            for path, text in files.items()
        ],
    }
    body["document_digest"] = digest(body)
    files[PARTIAL_FILE] = yaml.safe_dump(body, sort_keys=True, allow_unicode=True)
    written = []
    for path, text in files.items():
        target = directory / path
        target.parent.mkdir(parents=True, exist_ok=True)
        atomic_write_if_changed_text(target, text)
        written.append(target)
    return written


__all__ = [
    "NOT_A_PRODUCT",
    "PARTIAL_DIRECTORY",
    "PARTIAL_FILE",
    "PARTIAL_MODEL_FILE",
    "PARTIAL_MODEL_SCHEMA",
    "PARTIAL_SCHEMA",
    "PARTIAL_SUFFIX",
    "clear_partial_output",
    "is_partial",
    "refuse_partial_output",
    "write_partial_output",
]

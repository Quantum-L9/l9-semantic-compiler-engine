"""The form of a partial output, and its refusal wherever a finished one is read (docs/adr/0040).

A refused build may leave what was sound beside its refusal, in a directory of its own named ``partial``.
Nothing there has the name, the schema or the suffix of a finished output: no product manifest, no receipt,
no closure, no importable module. So a reader that knows nothing of partial outputs finds nothing to read,
and one of this compiler says why it refuses.
"""

from __future__ import annotations

import contextlib
import os
from collections.abc import Iterable, Mapping
from pathlib import Path, PurePosixPath
from typing import Any

import yaml

from .canonical import atomic_write_if_changed_text, digest, digest_bytes
from .errors import (
    OutputPathForbidden,
    SemanticCompilerError,
    UnsatisfiedPrecondition,
)
from .loader import safe_load_yaml

PARTIAL_DIRECTORY = "partial"
PARTIAL_FILE = "partial-build.yaml"
PARTIAL_MODEL_FILE = "product-model.partial.yaml"
PARTIAL_SCHEMA = "l9.semantic-compiler.partial-build/v1"
PARTIAL_MODEL_SCHEMA = "l9.semantic-compiler.partial-product-model/v1"
PARTIAL_STAGES_FILE = "conformance-stages.partial.yaml"
PARTIAL_STAGES_SCHEMA = "l9.semantic-compiler.partial-conformance-stages/v1"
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


class PartialOutputObstructed(OutputPathForbidden):
    """Something that is not the compiler's stands where its partial output would go."""


def _own_listing(listing: Path) -> Mapping[str, Any] | None:
    """The listing of a partial output this compiler wrote, or None for anything else."""
    try:
        if listing.is_symlink() or not listing.is_file():
            return None
        document = safe_load_yaml(listing.read_text(encoding="utf-8"))
    except (OSError, ValueError, SemanticCompilerError):
        return None
    if not is_partial(document) or not isinstance(document.get("files"), list):
        return None
    paths = [
        e.get("path") if isinstance(e, Mapping) else None for e in document["files"]
    ]
    return document if all(isinstance(path, str) for path in paths) else None


def _without_link(directory: Path, relative: str) -> Path | None:
    """*relative* in *directory*, or None when it leaves it or a link stands on the way."""
    parts = PurePosixPath(relative).parts
    if not parts or parts[0] == "/" or ".." in parts:
        return None
    path = directory
    for part in parts:
        path = path / part
        if path.is_symlink():
            return None
    return path


def partial_obstacle(output_dir: Path) -> dict[str, str] | None:
    """What stands under *output_dir* where a partial output goes and is not one, or None. Reads only."""
    directory = output_dir / PARTIAL_DIRECTORY
    listing = directory / PARTIAL_FILE
    if directory.is_symlink():
        path, problem = directory, "it is a link, and none is followed"
    elif directory.exists() and not directory.is_dir():
        path, problem = directory, "it is not a folder"
    elif os.path.lexists(listing) and _own_listing(listing) is None:
        path, problem = listing, "it is not a listing this compiler wrote"
    else:
        return None
    return {"path": str(path), "problem": problem}


def refuse_partial_output(given: Path) -> None:
    """Refuse *given* when it is a partial output, or when a refused build left one in its place.

    A folder named ``partial`` inside *given* counts only when this compiler wrote its listing: what else
    stands there must not keep a finished output beside it from being read.
    """
    nested = given / PARTIAL_DIRECTORY
    if (given / PARTIAL_FILE).is_file():
        directory = given
    elif not nested.is_symlink() and _own_listing(nested / PARTIAL_FILE) is not None:
        directory = nested
    else:
        directory = given.parent / PARTIAL_DIRECTORY
        if given.exists() or not (directory / PARTIAL_FILE).is_file():
            return
    raise UnsatisfiedPrecondition(
        "a partial output is no input: the build that wrote it was refused",
        diagnostics={"problem": "build_is_partial", "partial": str(directory)},
    )


def _remove(directory: Path, relative: list[str]) -> None:
    """Remove the named files and then the folders they leave empty; anything else stays."""
    for name in relative:
        path = _without_link(directory, name)
        if path is not None and path.is_file():
            path.unlink()
    for folder in (directory / "behavior", directory):
        if folder.is_dir() and not folder.is_symlink() and not any(folder.iterdir()):
            folder.rmdir()


def clear_partial_output(output_dir: Path) -> None:
    """Remove an earlier run's partial output under *output_dir*, and only what such a run wrote.

    It never fails: a build must be able to say its own answer whatever stands there. What is left is what
    :func:`partial_obstacle` names, or a folder this process may not change.
    """
    directory = output_dir / PARTIAL_DIRECTORY
    if directory.is_symlink():
        return
    document = _own_listing(directory / PARTIAL_FILE)
    if document is None:
        return
    with contextlib.suppress(OSError):
        _remove(directory, [*(e["path"] for e in document["files"]), PARTIAL_FILE])


def _in_the_way(directory: Path, files: Iterable[str]) -> dict[str, str] | None:
    """The first of *files* that already stands in *directory*, or that something stands on the way to."""
    for path in files:
        target = _without_link(directory, path)
        if target is None or os.path.lexists(target) or target.parent.is_file():
            return {
                "path": str(directory / path),
                "problem": "something this compiler did not write is there or on the way",
            }
    return None


def write_partial_output(
    output_dir: Path,
    *,
    document: Mapping[str, Any],
    model: Mapping[str, Any],
    modules: Mapping[str, bytes],
    conformance_stages: Mapping[str, Any] | None = None,
) -> list[Path]:
    """Write *document* last, naming every other file by digest; return the written paths.

    Raises :class:`PartialOutputObstructed`, leaving nothing of its own behind, when a file, folder or link
    that is not an earlier partial output is in the way. Nothing is written through a link or over a file.
    """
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
    if conformance_stages is not None:
        files[PARTIAL_STAGES_FILE] = yaml.safe_dump(
            {
                "schema": PARTIAL_STAGES_SCHEMA,
                **NOT_A_PRODUCT,
                "conformance_stages": dict(conformance_stages),
            },
            sort_keys=True,
            allow_unicode=True,
        )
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
    written: list[str] = []
    try:
        obstacle = partial_obstacle(output_dir) or _in_the_way(directory, files)
        if obstacle is None:
            for path, text in files.items():
                atomic_write_if_changed_text(directory / path, text)
                written.append(path)
    except OSError as exc:
        with contextlib.suppress(OSError):
            _remove(directory, written)
        obstacle = {"path": str(directory), "problem": str(exc)}
    if obstacle is not None:
        raise PartialOutputObstructed(
            "the partial output was not written", diagnostics=obstacle
        )
    return [directory / path for path in files]


__all__ = [
    "PartialOutputObstructed",
    "partial_obstacle",
    "NOT_A_PRODUCT",
    "PARTIAL_DIRECTORY",
    "PARTIAL_FILE",
    "PARTIAL_MODEL_FILE",
    "PARTIAL_MODEL_SCHEMA",
    "PARTIAL_SCHEMA",
    "PARTIAL_STAGES_FILE",
    "PARTIAL_STAGES_SCHEMA",
    "PARTIAL_SUFFIX",
    "clear_partial_output",
    "is_partial",
    "refuse_partial_output",
    "write_partial_output",
]

"""Verify a candidate Quantum-L9/.github revision for the compiler's canonical authority pin.

SCE-06 (CONSTELLATION-ADVANCE), v0.23.0 groundwork. This tool changes nothing. It answers one
question before any pin move: if ``_CANONICAL_AUTHORITY_REVISION`` moved from its current revision
to TARGET, which ``_CANONICAL_CATALOG_PINS`` keys would change, to which exact coordinates, and which
replay overrides must preserve the current coordinates? A pin move is never a bare SHA swap. This
tool computes the move, and the tests prove it against real git objects.

For every pinned catalog it reads ``semantics/<file>`` at TARGET from a ``.github`` object
database. It uses the compiler's own ``_GitObjectStore``, which checks every object against its
SHA-1, and verifies the candidate exactly as the compiler verifies a pinned catalog
(``product/compiler.py`` ``_pinned_catalog``): git blob identity, semantic digest of the parsed
document, ``artifact_id`` equal to the pin's, and ``canonical: true``.

Each key's outcome is one of:

* ``unchanged``: the target blob is the pinned blob;
* ``changed``: a valid canonical document with the pinned ``artifact_id`` at a different blob, so
  the new ``(artifact_id, blob, semantic_digest)`` is the candidate pin;
* ``missing``: no file at the target, so a move to it is refused;
* ``invalid``: the file is unparseable, or carries a different ``artifact_id``, or is not
  ``canonical: true``, so the move is refused.

``replay_overrides`` holds the current coordinates of exactly the changed keys. That is the entry
``_HISTORICAL_REPLAY_CATALOG_PINS[<current revision>]`` needs once the pin moves, so a lock coherent
at the current revision keeps resolving as a historical replay (the v3.48 -> v3.55 pattern).
``replay_bytes`` names where each changed key's current bytes move,
``authority/replay/<current rev8>/<file>``. The move happens in the same change as the pin move,
never before it: the repository keeps exactly one vendored copy of each pinned blob, the current
pin's under ``authority/admitted/.github/`` (``tests/test_authority_pin_move_v3_47.py``
``_catalog_bytes``).

Admission is not decided here. Whether TARGET is an admitted Foundation release is the packet
runtime's verdict (``.github`` ``verify_released.py`` / ``admission_runtime``), and choosing the
target waits on CA11.

Usage::

    python tools/authority_convergence.py --authority-root <.github checkout> --revision <sha>

Exit status: 0 when every key is unchanged or changed-valid, 2 when any key is missing or invalid,
or when the revision cannot be read. The JSON report is printed either way.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from l9_semantic_compiler.engine.canonical import digest
from l9_semantic_compiler.engine.errors import SemanticCompilerError
from l9_semantic_compiler.engine.loader import load_document_bytes
from l9_semantic_compiler.engine.registry import _GitObjectStore
from l9_semantic_compiler.product.compiler import (
    _CANONICAL_AUTHORITY_REVISION,
    _CANONICAL_CATALOG_PINS,
    _CANONICAL_CATALOG_ROOT,
    _git_blob_sha,
)

SCHEMA = "l9.semantic-compiler.authority-convergence/v1"


def _key_outcome(
    name: str, pin: tuple[str, str, str], raw: bytes | None
) -> dict[str, Any]:
    artifact_id, blob_sha, semantic_digest = pin
    current = {
        "artifact_id": artifact_id,
        "blob_sha": blob_sha,
        "semantic_digest": semantic_digest,
    }
    if raw is None:
        return {"status": "missing", "current": current}
    target_blob = _git_blob_sha(raw)
    if target_blob == blob_sha:
        return {"status": "unchanged", "current": current}
    try:
        document = load_document_bytes(
            f"{_CANONICAL_CATALOG_ROOT}/{name}", raw
        ).document
    except SemanticCompilerError as exc:
        return {
            "status": "invalid",
            "current": current,
            "reason": f"unparseable: {exc}",
            "target_blob_sha": target_blob,
        }
    problems = []
    if not isinstance(document, dict):
        problems.append("not a mapping")
    else:
        if document.get("artifact_id") != artifact_id:
            problems.append(
                f"artifact_id {document.get('artifact_id')!r} is not {artifact_id!r}"
            )
        if document.get("canonical") is not True:
            problems.append("not canonical: true")
    if problems:
        return {
            "status": "invalid",
            "current": current,
            "reason": "; ".join(problems),
            "target_blob_sha": target_blob,
        }
    return {
        "status": "changed",
        "current": current,
        "target": {
            "artifact_id": artifact_id,
            "blob_sha": target_blob,
            "semantic_digest": digest(document),
        },
    }


def convergence_report(authority_root: Path, revision: str) -> dict[str, Any]:
    """Every pinned catalog's outcome at *revision*, plus the replay overrides a move needs."""
    store = _GitObjectStore(Path(authority_root))
    tree = store.commit_tree(revision)
    keys = {
        name: _key_outcome(
            name, pin, store.blob_at(tree, f"{_CANONICAL_CATALOG_ROOT}/{name}")
        )
        for name, pin in sorted(_CANONICAL_CATALOG_PINS.items())
    }
    refused = sorted(
        n for n, k in keys.items() if k["status"] in ("missing", "invalid")
    )
    changed = sorted(n for n, k in keys.items() if k["status"] == "changed")
    return {
        "schema": SCHEMA,
        "current_revision": _CANONICAL_AUTHORITY_REVISION,
        "target_revision": revision,
        "keys": keys,
        "changed": changed,
        "refused": refused,
        "convergent": not refused,
        "replay_overrides": {
            _CANONICAL_AUTHORITY_REVISION: {
                name: [
                    keys[name]["current"]["artifact_id"],
                    keys[name]["current"]["blob_sha"],
                    keys[name]["current"]["semantic_digest"],
                ]
                for name in changed
            }
        },
        "replay_bytes": {
            name: {
                "from": f"authority/admitted/.github/{name}",
                "to": f"authority/replay/{_CANONICAL_AUTHORITY_REVISION[:8]}/{name}",
            }
            for name in changed
        },
        "admission": "not_evaluated_here",
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n", 1)[0])
    parser.add_argument("--authority-root", type=Path, required=True)
    parser.add_argument("--revision", required=True)
    args = parser.parse_args(argv)
    try:
        report = convergence_report(args.authority_root, args.revision)
    except SemanticCompilerError as exc:
        print(json.dumps({"schema": SCHEMA, "refused": str(exc)}, sort_keys=True))
        return 2
    print(json.dumps(report, indent=1, sort_keys=True))
    return 0 if report["convergent"] else 2


if __name__ == "__main__":
    sys.exit(main())

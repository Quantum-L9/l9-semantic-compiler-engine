"""Verify a candidate Quantum-L9/.github revision for the compiler's canonical authority pin.

SCE-06 (CONSTELLATION-ADVANCE), extended to every pinned source by SCE-BEHAVIORAL-REALIZATION-01 C1
(docs/adr/0015). This tool changes nothing. It answers one question before any pin move: if
``_CANONICAL_AUTHORITY_REVISION`` moved from its current revision to TARGET, which pinned sources
would change, to which exact coordinates, and what must move with them? A pin move is never a bare
SHA swap. This tool computes the move, and the tests prove it against real git objects.

Five groups are read from ``semantics/`` at TARGET, through the compiler's own ``_GitObjectStore``,
which checks every object against its SHA-1:

* ``keys``: every revision-bound catalog. ``_CANONICAL_CATALOG_PINS`` (which holds the stage-profile
  catalogs of ``engine/solver_profile.py`` and the first-pinned schemas) and
  ``PATTERN_DERIVATION_CATALOG_PINS`` (``passes/pattern_port_obligations.py``). ``pin_tables`` names
  the table a change must be made in. Every source of the self-host lock is one of these keys.
* ``first_pins``: files named with ``--first-pin`` that the compiler does not pin yet.
* ``packaged_schemas``: the conformance schemas shipped as package data and pinned by the records
  under ``resources/conformance/``. They are not revision-bound: a changed one never moves with the
  pin, it needs a successor binding, so it is reported under ``successor_binding_required``.
* ``assumed_bundle``: the files of the assumed-admitted bundle, compared with TARGET. ``absent`` ones
  stay assumed; a ``byte_identical`` one is carried by TARGET; a ``differs`` one must be reconciled.
* ``admitted_operations``: the selector model ``passes/projection.py`` pins by path and raw sha256.

Each catalog is verified exactly as the compiler verifies a pinned catalog (``product/compiler.py``
``_pinned_catalog``): git blob identity, semantic digest of the parsed document, ``artifact_id`` equal
to the pin's, and ``canonical: true``. Its outcome is one of:

* ``unchanged``: the target blob is the pinned blob;
* ``changed``: a valid canonical document with the pinned ``artifact_id`` at a different blob, so
  the new coordinates are the candidate pin;
* ``missing``: no file at the target, so a move to it is refused;
* ``invalid``: the file is unparseable, or carries a different ``artifact_id``, or is not
  ``canonical: true``, so the move is refused.

``replay_overrides`` holds the current coordinates of the changed keys of the canonical table. That is the entry
``_HISTORICAL_REPLAY_CATALOG_PINS[<current revision>]`` needs once the pin moves, so a lock coherent
at the current revision keeps resolving as a historical replay (the v3.48 -> v3.55 pattern).
``replay_bytes`` names where each changed key's current bytes move,
``authority/replay/<current rev8>/<file>``. The move happens in the same change as the pin move,
never before it: the repository keeps exactly one vendored copy of each pinned blob, the current
pin's under ``authority/admitted/.github/`` (``tests/test_authority_pin_move_v3_47.py``
``_catalog_bytes``). ``replay_unpinned`` is what a first pin adds to ``_REPLAY_UNPINNED_CATALOGS``:
every revision this compiler replays after the move, the current one included, never pinned it.

The stage and pattern catalogs have loaders of their own.
``replay_revisions_to_add`` names the loader whose list must gain the current revision, which keeps an
existing lock loading. The stage loader can also replay other bytes: ``loader_replay_pins`` holds the
entry ``SOLVER_PROFILE_REPLAY_CATALOG_PINS[<current revision>]`` needs for a changed stage catalog.
``no_replay_route`` names a changed pattern catalog: that loader needs replay pins first, or every
existing lock that names it is unresolved.

Admission is not decided here. Whether TARGET is an admitted Foundation release is the packet
runtime's verdict (``.github`` ``verify_released.py`` / ``admission_runtime``).

Usage::

    python tools/authority_convergence.py --authority-root <.github checkout> --revision <sha>
        [--first-pin <file under semantics/>]...

Exit status: 0 when every key, first pin and packaged schema is unchanged or changed-valid, 2 when
any is missing or invalid, or when the revision cannot be read. The JSON report is printed either way.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any, NamedTuple

import yaml

from l9_semantic_compiler.engine.canonical import digest
from l9_semantic_compiler.engine.errors import InvalidRequest, SemanticCompilerError
from l9_semantic_compiler.engine.loader import load_document_bytes
from l9_semantic_compiler.engine.registry import _GitObjectStore
from l9_semantic_compiler.engine.solver_profile import SOLVER_PROFILE_CATALOG_PINS
from l9_semantic_compiler.passes.pattern_port_obligations import (
    PATTERN_DERIVATION_CATALOG_PINS,
)
from l9_semantic_compiler.passes.projection import MEMBERSHIP_CLOSURE_ADMISSION
from l9_semantic_compiler.product.compiler import (
    _CANONICAL_AUTHORITY_REVISION,
    _CANONICAL_CATALOG_PINS,
    _CANONICAL_CATALOG_ROOT,
    _HISTORICAL_REPLAY_CATALOG_PINS,
    _git_blob_sha,
)

SCHEMA = "l9.semantic-compiler.authority-convergence/v2"
# What an entry of the canonical replay table holds. A stage or pattern pin carries a sha256 too.
CANONICAL_COORDINATES = ("artifact_id", "blob_sha", "semantic_digest")
ROOT = Path(__file__).resolve().parents[1]
CONFORMANCE_DIR = "src/l9_semantic_compiler/resources/conformance"
# ADMITTED_RELEASE.yaml names the same files at the pinned release and carries no schema of its own.
PACKAGED_RECORDS = ("BINDING.yaml", "FIXTURE_IR_V2.yaml", "HARNESS_SURFACE_V2.yaml")
BUNDLE_DIR = "authority/admitted/semantic-compiler-foundation/semantics"
CANONICAL_TABLE = "product/compiler.py#_CANONICAL_CATALOG_PINS"
SOLVER_TABLE = "engine/solver_profile.py#SOLVER_PROFILE_CATALOG_PINS"
PATTERN_TABLE = "passes/pattern_port_obligations.py#PATTERN_DERIVATION_CATALOG_PINS"
SELECTOR_TABLE = "passes/projection.py#MEMBERSHIP_CLOSURE_ADMISSION"
# Tables read by a loader of their own, which replays the revisions of a list beside the table.
LOADER_TABLES = (SOLVER_TABLE, PATTERN_TABLE)
# The pattern loader reads one set of bytes, so it replays a revision only while they are identical.
# The stage loader has replay pins for other bytes (SOLVER_PROFILE_REPLAY_CATALOG_PINS).
SINGLE_BYTES_TABLES = (PATTERN_TABLE,)
SOLVER_REPLAY_TABLE = "engine/solver_profile.py#SOLVER_PROFILE_REPLAY_CATALOG_PINS"


class Pin(NamedTuple):
    artifact_id: str
    blob_sha: str
    semantic_digest: str
    # Raw-byte sha256, for the tables that carry one.
    sha256: str | None = None

    def coordinates(self) -> dict[str, str]:
        found = {
            "artifact_id": self.artifact_id,
            "blob_sha": self.blob_sha,
            "semantic_digest": self.semantic_digest,
        }
        return found if self.sha256 is None else {**found, "sha256": self.sha256}


def catalog_pins() -> tuple[dict[str, Pin], dict[str, str]]:
    """Every revision-bound catalog pin, and the table that owns it (one table per catalog)."""
    pins = {name: Pin(*pin) for name, pin in _CANONICAL_CATALOG_PINS.items()}
    tables = dict.fromkeys(pins, CANONICAL_TABLE)
    for table, owned in (
        (SOLVER_TABLE, SOLVER_PROFILE_CATALOG_PINS),
        (PATTERN_TABLE, PATTERN_DERIVATION_CATALOG_PINS),
    ):
        for name, pin in owned.items():
            pins[name] = Pin(*pin)
            tables[name] = table
    return pins, tables


def packaged_schema_pins(root: Path = ROOT) -> dict[str, tuple[Pin, str]]:
    """Each packaged conformance schema's pin and the binding record that carries it, by file name."""
    base = root / CONFORMANCE_DIR
    pins: dict[str, tuple[Pin, str]] = {}
    for record_name in PACKAGED_RECORDS:
        record = yaml.safe_load((base / record_name).read_bytes())
        for entry in record["schemas"].values():
            name = Path(entry["source_path"]).name
            document = load_document_bytes(
                name, (base / entry["path"]).read_bytes()
            ).document
            pin = Pin(
                document["artifact_id"],
                entry["git_blob_sha1"],
                digest(document),
                entry["digest"].removeprefix("sha256:"),
            )
            pins[name] = (pin, f"{CONFORMANCE_DIR}/{record_name}")
    return pins


def _canonical_problems(
    name: str, raw: bytes, artifact_id: str | None
) -> tuple[dict[str, Any], str]:
    """The parsed document and why it is not the canonical *artifact_id* (any, when None)."""
    try:
        document = load_document_bytes(
            f"{_CANONICAL_CATALOG_ROOT}/{name}", raw
        ).document
    except SemanticCompilerError as exc:
        return {}, f"unparseable: {exc}"
    if not isinstance(document, dict):
        return {}, "not a mapping"
    problems = []
    observed = document.get("artifact_id")
    if artifact_id is None:
        if not isinstance(observed, str) or not observed.strip():
            problems.append("no artifact_id")
    elif observed != artifact_id:
        problems.append(f"artifact_id {observed!r} is not {artifact_id!r}")
    if document.get("canonical") is not True:
        problems.append("not canonical: true")
    return document, "; ".join(problems)


def _key_outcome(name: str, pin: Pin, raw: bytes | None) -> dict[str, Any]:
    current = pin.coordinates()
    if raw is None:
        return {"status": "missing", "current": current}
    target_blob = _git_blob_sha(raw)
    if target_blob == pin.blob_sha:
        return {"status": "unchanged", "current": current}
    document, reason = _canonical_problems(name, raw, pin.artifact_id)
    if reason:
        return {
            "status": "invalid",
            "current": current,
            "reason": reason,
            "target_blob_sha": target_blob,
        }
    target = Pin(
        pin.artifact_id,
        target_blob,
        digest(document),
        None if pin.sha256 is None else hashlib.sha256(raw).hexdigest(),
    )
    return {"status": "changed", "current": current, "target": target.coordinates()}


def _first_pin_outcome(name: str, raw: bytes | None) -> dict[str, Any]:
    if raw is None:
        return {"status": "missing"}
    document, reason = _canonical_problems(name, raw, None)
    target_blob = _git_blob_sha(raw)
    if reason:
        return {"status": "invalid", "reason": reason, "target_blob_sha": target_blob}
    target = Pin(
        document["artifact_id"],
        target_blob,
        digest(document),
        hashlib.sha256(raw).hexdigest(),
    )
    return {"status": "first_pin", "target": target.coordinates()}


def _admitted_operation_outcomes(
    at_target: Callable[[str], bytes | None],
) -> dict[str, Any]:
    """The admitted selector model, which passes/projection.py pins by path and digest alone."""
    if MEMBERSHIP_CLOSURE_ADMISSION is None:
        return {}
    pin = MEMBERSHIP_CLOSURE_ADMISSION["selector_model"]
    name = Path(pin["path"]).name
    outcome: dict[str, Any] = {"table": SELECTOR_TABLE, "current": dict(pin)}
    raw = at_target(name)
    if raw is None:
        return {name: {"status": "missing", **outcome}}
    _, reason = _canonical_problems(name, raw, pin["ref"])
    if reason:
        return {name: {"status": "invalid", "reason": reason, **outcome}}
    found = f"sha256:{hashlib.sha256(raw).hexdigest()}"
    if found == pin["digest"]:
        return {name: {"status": "unchanged", **outcome}}
    return {name: {"status": "changed", "target_digest": found, **outcome}}


def _bundle_outcome(path: Path, raw: bytes | None) -> dict[str, Any]:
    blob = _git_blob_sha(path.read_bytes())
    if raw is None:
        return {"status": "absent", "bundle_blob_sha": blob}
    target_blob = _git_blob_sha(raw)
    return {
        "status": "byte_identical" if target_blob == blob else "differs",
        "bundle_blob_sha": blob,
        "target_blob_sha": target_blob,
    }


def convergence_report(
    authority_root: Path, revision: str, first_pins: Sequence[str] = ()
) -> dict[str, Any]:
    """Every pinned source's outcome at *revision*, plus what a move must carry with it."""
    pins, tables = catalog_pins()
    already = sorted(set(first_pins) & set(pins))
    if already:
        raise InvalidRequest(
            "a first pin names a catalog the compiler already pins",
            diagnostics={"catalogs": already},
        )
    store = _GitObjectStore(Path(authority_root))
    tree = store.commit_tree(revision)

    def at_target(name: str) -> bytes | None:
        return store.blob_at(tree, f"{_CANONICAL_CATALOG_ROOT}/{name}")

    keys = {
        name: _key_outcome(name, pin, at_target(name))
        for name, pin in sorted(pins.items())
    }
    first = {
        name: _first_pin_outcome(name, at_target(name))
        for name in sorted(set(first_pins))
    }
    schemas = {
        name: {**_key_outcome(name, pin, at_target(name)), "record": record}
        for name, (pin, record) in sorted(packaged_schema_pins().items())
    }
    bundle = {
        path.name: _bundle_outcome(path, at_target(path.name))
        for path in sorted((ROOT / BUNDLE_DIR).glob("*.yaml"))
    }
    operations = _admitted_operation_outcomes(at_target)
    refused = sorted(
        name
        for group in (keys, first, schemas, operations)
        for name, outcome in group.items()
        if outcome["status"] in ("missing", "invalid")
    )
    changed = sorted(n for n, k in keys.items() if k["status"] == "changed")
    replayable = [name for name in changed if tables[name] not in SINGLE_BYTES_TABLES]
    newly_pinned = [n for n, k in first.items() if k["status"] == "first_pin"]
    replayed = (_CANONICAL_AUTHORITY_REVISION, *_HISTORICAL_REPLAY_CATALOG_PINS)
    return {
        "schema": SCHEMA,
        "current_revision": _CANONICAL_AUTHORITY_REVISION,
        "target_revision": revision,
        "keys": keys,
        "pin_tables": tables,
        "changed": changed,
        "refused": refused,
        "convergent": not refused,
        "replay_overrides": {
            _CANONICAL_AUTHORITY_REVISION: {
                name: [keys[name]["current"][k] for k in CANONICAL_COORDINATES]
                for name in replayable
            }
        },
        "loader_replay_pins": {
            SOLVER_REPLAY_TABLE: {
                _CANONICAL_AUTHORITY_REVISION: {
                    name: list(keys[name]["current"].values())
                    for name in replayable
                    if tables[name] == SOLVER_TABLE
                }
            }
        },
        # A lock at the current revision that names one of these catalogs stops loading it after the
        # move, and is then unresolved, unless its revision joins the loader's own list.
        "replay_revisions_to_add": {
            table: _CANONICAL_AUTHORITY_REVISION
            for table in LOADER_TABLES
            if revision != _CANONICAL_AUTHORITY_REVISION
            and all(
                table not in SINGLE_BYTES_TABLES or key["status"] == "unchanged"
                for name, key in keys.items()
                if tables[name] == table
            )
        },
        # Changed bytes of a single-bytes table have no such route: the loader needs replay pins before the move.
        "no_replay_route": {
            name: tables[name] for name in changed if name not in replayable
        },
        "replay_bytes": {
            name: {
                "from": f"authority/admitted/.github/{name}",
                "to": f"authority/replay/{_CANONICAL_AUTHORITY_REVISION[:8]}/{name}",
            }
            for name in replayable
        },
        "first_pins": first,
        "replay_unpinned": (
            {pinned: newly_pinned for pinned in replayed} if newly_pinned else {}
        ),
        "admitted_operations": operations,
        "packaged_schemas": schemas,
        "successor_binding_required": sorted(
            n for n, k in schemas.items() if k["status"] == "changed"
        ),
        "assumed_bundle": bundle,
        "admission": "not_evaluated_here",
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n", 1)[0])
    parser.add_argument("--authority-root", type=Path, required=True)
    parser.add_argument("--revision", required=True)
    parser.add_argument(
        "--first-pin",
        action="append",
        default=[],
        metavar="FILE",
        help="a semantics/ file the compiler does not pin yet (repeatable)",
    )
    args = parser.parse_args(argv)
    try:
        report = convergence_report(args.authority_root, args.revision, args.first_pin)
    except SemanticCompilerError as exc:
        print(json.dumps({"schema": SCHEMA, "refused": str(exc)}, sort_keys=True))
        return 2
    print(json.dumps(report, indent=1, sort_keys=True))
    return 0 if report["convergent"] else 2


if __name__ == "__main__":
    sys.exit(main())

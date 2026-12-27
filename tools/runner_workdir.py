"""Assemble the independent conformance runner's work directory from a birth closure and a product copy.

``l9-conformance-run`` reads a fixed layout in its current working directory and takes no path from
argv. The layout is the runner's own contract, at the harness pin this repository records
(``l9-conformance@af00129cd6163be41c8fe858baf964fd4424a0f2``, wheel 0.2.0):

* ``l9_conformance/runner.py:809-820``: ``<work>/closure/closure.json`` is "the compiler's
  ``<out>/conformance/``" (``WORK_CLOSURE_FILE``), ``<work>/product`` is "the product checkout
  holding the driver harness" (``WORK_PRODUCT_DIR``), and ``<work>/receipt.json`` is written by the
  run;
* ``l9_conformance/runner.py:849-885`` (``run_work_dir``): a missing ``closure/closure.json`` is
  refused, and the closure runs against ``<work>/product``;
* ``l9_conformance/closure.py:210-252`` (``load``): ``ir``, ``fixture_ir``, ``suite_dir``,
  ``artifact_dir`` and ``artifact_manifest`` resolve against ``closure.json``'s directory, each
  relative and contained (``_rel``/``_inside``, ``closure.py:113-125``), and ``closure.json`` is a
  regular file, not a symlink (``_json``, ``closure.py:128-137``);
* ``l9_conformance/closure.py:360-375`` (``harness_request``): ``product/`` is a directory holding
  ``driver_factory.harness_root``.

The compiler side is ``src/l9_semantic_compiler/product/birth_closure.py:81-88`` and ``:358-372``:
``birth-closure --output-dir OUT`` writes the closure under ``OUT/conformance/``, every path in
``closure.json`` relative to that directory.

A dependency's ``l9.conformance-closure/v3`` (l9-conformance ADR-003, docs/adr/0025; ``v2`` for
a build that read a pending candidate) is laid out the same way. Its subject is inside the closure, so
it names ``subject.dir`` and ``subject.manifest`` where v1 names the node artifact, and it has no driver
harness to look for in the product copy. A ``v3`` closure also holds the compiled package and each
package it consumes.

Usage::

    python tools/runner_workdir.py BIRTH_CLOSURE_OUT PRODUCT_ROOT WORK
    (cd WORK && <rehearsal-venv>/bin/l9-conformance-run --timeout 60)

``BIRTH_CLOSURE_OUT`` is ``birth-closure``'s ``--output-dir``; ``PRODUCT_ROOT`` is the product copy
that birth closure was compiled from (for a specimen, ``tools/rehearse_product.py --prepare-into``);
``WORK`` must not exist. ``closure/`` is a byte copy of ``BIRTH_CLOSURE_OUT/conformance`` and
``product/`` a byte copy of ``PRODUCT_ROOT``: copies, never links, so the runner's containment
checks see the files themselves. ``WORK`` must not lie inside either source
tree. Every check runs before anything is written; a refusal exits 2 and
writes nothing. This tool imports neither l9-conformance nor product code, and it checks only the
layout. The runner still verifies every digest itself.
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path, PurePosixPath
from typing import Any

WORK_CLOSURE_FILE = "closure/closure.json"
WORK_PRODUCT_DIR = "product"
CONFORMANCE_DIR = "conformance"
CLOSURE_SCHEMA = "l9.conformance-closure/v1"
CLOSURE_SCHEMA_V2 = "l9.conformance-closure/v2"
CLOSURE_SCHEMA_V3 = "l9.conformance-closure/v3"
_COMMON_PATH_FIELDS = ("ir", "fixture_ir", "suite_dir")
CLOSURE_PATH_FIELDS = (*_COMMON_PATH_FIELDS, "artifact_dir", "artifact_manifest")
SUBJECT_PATH_FIELDS = ("dir", "manifest")


class Refused(Exception):
    """The inputs would not give the runner a work directory it reads."""


def _contained(base: Path, value: Any, where: str) -> Path:
    if not isinstance(value, str) or not value:
        raise Refused(f"{where}: expected a relative path, got {value!r}")
    rel = PurePosixPath(value)
    if rel.is_absolute() or ".." in rel.parts or "\\" in value:
        raise Refused(f"{where}: path {value!r} must be relative and contained")
    target = base / rel
    if not target.resolve().is_relative_to(base.resolve()):
        raise Refused(f"{where}: {value!r} resolves outside {base}")
    if not target.exists():
        raise Refused(f"{where}: {value!r} does not exist under {base}")
    return target


def _load_json(path: Path) -> Any:
    """Parse one JSON input; any read or decode failure is a typed refusal, never a traceback.

    Like the runner's own reader (``l9_conformance/closure.py:128-137``), a non-finite number
    (``NaN``, ``Infinity``) is refused: it is not canonical JSON.
    """

    def _no_constant(token: str) -> Any:
        raise Refused(f"{path}: non-finite number {token} is not canonical JSON")

    try:
        return json.loads(path.read_bytes(), parse_constant=_no_constant)
    except OSError as exc:
        raise Refused(f"{path}: unreadable: {exc}") from exc
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise Refused(f"{path}: unparseable JSON: {exc}") from exc


def _check_harness_root(document: dict[str, Any], product_root: Path) -> None:
    """The product copy holds the driver harness a node closure names."""
    driver = document.get("driver_factory")
    if not isinstance(driver, dict):
        raise Refused("closure.driver_factory is missing")
    harness_root = _contained(
        product_root, driver.get("harness_root"), "closure.driver_factory.harness_root"
    )
    if not harness_root.is_dir():
        raise Refused(
            f"closure.driver_factory.harness_root: {harness_root} is not a directory"
        )


def check(birth_closure_out: Path, product_root: Path, work: Path) -> Path:
    """Check every input the runner's layout needs; return the closure directory to copy."""
    if work.exists():
        raise Refused(f"work directory {work} already exists")
    closure_dir = birth_closure_out / CONFORMANCE_DIR
    closure_file = closure_dir / "closure.json"
    if not closure_file.is_file() or closure_file.is_symlink():
        raise Refused(f"no regular closure.json at {closure_file}")
    document = _load_json(closure_file)
    schema = document.get("schema") if isinstance(document, dict) else None
    if schema not in (CLOSURE_SCHEMA, CLOSURE_SCHEMA_V2, CLOSURE_SCHEMA_V3):
        raise Refused(
            f"closure.json schema is not {CLOSURE_SCHEMA}, {CLOSURE_SCHEMA_V2} or "
            f"{CLOSURE_SCHEMA_V3}"
        )
    dependency = schema != CLOSURE_SCHEMA
    for field in _COMMON_PATH_FIELDS if dependency else CLOSURE_PATH_FIELDS:
        _contained(closure_dir, document.get(field), f"closure.{field}")
    if not product_root.is_dir():
        raise Refused(f"product root {product_root} is not a directory")
    if dependency:
        subject = document.get("subject")
        if not isinstance(subject, dict):
            raise Refused("closure.subject is missing")
        for field in SUBJECT_PATH_FIELDS:
            _contained(closure_dir, subject.get(field), f"closure.subject.{field}")
        if schema == CLOSURE_SCHEMA_V3:
            package, consumed = (
                document.get("package"),
                document.get("consumed_packages"),
            )
            if not isinstance(consumed, list):
                raise Refused("closure.consumed_packages is missing")
            bound = {"closure.package": package}
            bound.update(
                (f"closure.consumed_packages[{i}]", c) for i, c in enumerate(consumed)
            )
            for where, entry in bound.items():
                if not isinstance(entry, dict):
                    raise Refused(f"{where} is missing")
                _contained(closure_dir, entry.get("dir"), f"{where}.dir")
    else:
        _check_harness_root(document, product_root)
    target = work.resolve()
    for name, source in (
        ("product root", product_root),
        ("closure directory", closure_dir),
    ):
        if target.is_relative_to(source.resolve()):
            # copytree would copy the destination into itself until RecursionError.
            raise Refused(f"work directory {work} is inside the {name} {source}")
    return closure_dir


def assemble(birth_closure_out: Path, product_root: Path, work: Path) -> Path:
    """Write ``work/closure`` and ``work/product`` as the runner reads them; return *work*."""
    closure_dir = check(birth_closure_out, product_root, work)
    work.mkdir(parents=True)
    shutil.copytree(closure_dir, work / "closure", symlinks=False)
    shutil.copytree(product_root, work / WORK_PRODUCT_DIR, symlinks=False)
    return work


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "birth_closure_out", type=Path, help="birth-closure --output-dir"
    )
    parser.add_argument(
        "product_root", type=Path, help="the product copy the closure was built from"
    )
    parser.add_argument("work", type=Path, help="the runner work directory to create")
    args = parser.parse_args(argv)
    try:
        work = assemble(args.birth_closure_out, args.product_root, args.work)
    except Refused as exc:
        print(f"REFUSED: {exc}", file=sys.stderr)
        return 2
    print(work)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

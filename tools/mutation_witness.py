"""Mutation witness: do the compiler-generated conformance tests detect known-bad behavior?

Sprint S4. A generated suite that passes proves little unless it also *fails* when the product is
wrong. This tool measures that, on disposable copies only:

1. prepare the rehearsal copy of the specimen exactly as a rehearsal does
   (``rehearse_product.product_copy``) and compile its pytest/v2 suite once, from the product's
   semantic declarations, through ``l9_semantic_compiler.product.rehearsal.rehearse``;
2. run that suite on the unmodified copy (the baseline) through
   ``tools/run_conformance_suite.run_suite`` (offline, plugins off, driver digest re-verified);
3. for each mutant of the catalog, copy the prepared root, apply one exact, single-occurrence text
   replacement to one product source file, and run the **same** suite bytes again.

A mutant is *killed* when at least one case that passed at the baseline does not pass on the mutant.
The catalog states what each mutant is expected to do (``killed`` or ``survives``); a ``survives``
mutant is a control (e.g. a comment-only edit) that must not change any outcome, so a kill there is
a false alarm and fails the witness.

Boundaries: the specimen, the catalog and the compiled suite are never modified; the suite is not
regenerated per mutant (the semantics did not change, only the implementation); a mutation whose
``old`` text does not occur exactly once is refused before anything runs. This is compiler-local
evidence about the generated suite. It is not independent conformance and issues no receipt.

Usage::

    python tools/mutation_witness.py tests/fixtures/mutation/l9-state-354a177.yaml \\
        --compiler-root . --python VENV/bin/python --venv-receipt VENV.receipt.json \\
        --timeout 900 --out OUT

Exit 0 when the baseline completes and every mutant behaves as the catalog expects; 1 otherwise;
2 when the catalog or an input is refused.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
import tempfile
from pathlib import Path
from typing import Any

import yaml

_TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(_TOOLS))

import rehearse_product  # noqa: E402
import run_conformance_suite  # noqa: E402

CATALOG_SCHEMA = "l9.semantic-compiler-mutation-catalog/candidate-1"
RECORD_SCHEMA = "l9.semantic-compiler-mutation-witness/candidate-1"
EXPECTATIONS = frozenset({"killed", "survives"})


class CatalogRefused(ValueError):
    """The catalog or one of its mutations cannot be applied as declared."""


def _sha256(data: bytes) -> str:
    return "sha256:" + hashlib.sha256(data).hexdigest()


def load_catalog(path: Path) -> dict[str, Any]:
    """Parse and check the catalog's shape; every field is required, ids are unique."""
    catalog = yaml.safe_load(path.read_text())
    if not isinstance(catalog, dict) or catalog.get("schema") != CATALOG_SCHEMA:
        raise CatalogRefused(f"{path}: schema must be {CATALOG_SCHEMA}")
    for key in ("specimen", "driver", "mutants"):
        if not catalog.get(key):
            raise CatalogRefused(f"{path}: {key} is required")
    seen: set[str] = set()
    for i, mutant in enumerate(catalog["mutants"]):
        where = f"{path}: mutants[{i}]"
        if not isinstance(mutant, dict):
            raise CatalogRefused(f"{where} is not a mapping")
        for key in ("id", "path", "old", "new", "expect", "rationale"):
            if not isinstance(mutant.get(key), str) or not mutant[key]:
                raise CatalogRefused(f"{where}.{key} must be a non-empty string")
        if mutant["id"] in seen:
            raise CatalogRefused(f"{where}.id {mutant['id']!r} is repeated")
        seen.add(mutant["id"])
        if mutant["expect"] not in EXPECTATIONS:
            raise CatalogRefused(
                f"{where}.expect must be one of {sorted(EXPECTATIONS)}"
            )
        if mutant["old"] == mutant["new"]:
            raise CatalogRefused(f"{where}: old and new are identical")
        relative = Path(mutant["path"])
        if relative.is_absolute() or ".." in relative.parts:
            raise CatalogRefused(f"{where}.path must be product-relative and contained")
    return catalog


def apply_mutation(root: Path, mutant: dict[str, Any]) -> dict[str, str]:
    """Apply one mutant to the copy at *root*; refuse unless ``old`` occurs exactly once."""
    target = root / mutant["path"]
    if not target.is_file() or target.is_symlink():
        raise CatalogRefused(
            f"mutant {mutant['id']}: {mutant['path']} is not a regular file"
        )
    before = target.read_bytes()
    text = before.decode("utf-8")
    count = text.count(mutant["old"])
    if count != 1:
        raise CatalogRefused(
            f"mutant {mutant['id']}: old text occurs {count} times in {mutant['path']}, not once"
        )
    after = text.replace(mutant["old"], mutant["new"]).encode("utf-8")
    target.write_bytes(after)
    return {"before": _sha256(before), "after": _sha256(after)}


def classify(
    baseline: dict[str, str], mutated: dict[str, str] | None
) -> dict[str, Any]:
    """Which baseline-passing cases stopped passing; a run that did not complete kills nothing."""
    if mutated is None:
        return {
            "completed": False,
            "killed": False,
            "killing_cases": [],
            "kill_kinds": {},
            "changed": {},
        }
    changed = {
        case: {"baseline": outcome, "mutant": mutated.get(case, "missing")}
        for case, outcome in sorted(baseline.items())
        if mutated.get(case, "missing") != outcome
    }
    killing = sorted(
        case for case, change in changed.items() if change["baseline"] == "pass"
    )
    # How each kill showed: "fail" is an evaluated assertion that came out false; "error" is a
    # setup failure or an exception raised by the product while the case ran. Both detect the
    # defect, but only "fail" is evidence that a generated assertion did the detecting.
    kinds: dict[str, int] = {}
    for case in killing:
        kind = changed[case]["mutant"]
        kinds[kind] = kinds.get(kind, 0) + 1
    return {
        "completed": True,
        "killed": bool(killing),
        "killing_cases": killing,
        "kill_kinds": dict(sorted(kinds.items())),
        "changed": changed,
    }


def _laws(fixture_ir: dict[str, Any], cases: list[str]) -> list[str]:
    by_case = {
        str(c.get("id")): c.get("source_law_refs") or []
        for c in fixture_ir.get("fixture_cases", [])
    }
    return sorted({law for case in cases for law in by_case.get(case, [])})


def witness(
    catalog_path: Path,
    *,
    compiler_root: Path,
    python: str,
    venv_receipt: Path,
    timeout: int,
    out: Path,
) -> dict[str, Any]:
    catalog = load_catalog(catalog_path)
    specimen = (compiler_root / catalog["specimen"]).resolve()
    sys.path.insert(0, str(compiler_root / "src"))
    from l9_semantic_compiler.product.rehearsal import rehearse

    mismatch = rehearse_product.installed_set_mismatch(
        python, json.loads(venv_receipt.read_text())
    )
    if mismatch:
        raise CatalogRefused(f"venv_receipt_mismatch: {mismatch}")
    schemas, revision, _ = rehearse_product.derived_inputs(compiler_root)
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        prepared = rehearse_product.product_copy(
            specimen, compiler_root, work / "prepared"
        )
        record = rehearse(
            topology_path=prepared / "product-topology.yaml",
            repository_path=prepared / "repository-spec.yaml",
            workflow_path=prepared / "workflow-spec.yaml",
            authority_lock_path=prepared / "semantics.lock.yaml",
            authority_revision=revision,
            schemas=schemas,
            driver=catalog["driver"],
        )
        if record["refusals"] or "suite" not in record["artifacts"]:
            raise CatalogRefused(
                f"the suite could not be compiled: {record['refusals']}"
            )
        suite_dir = out / "suite"
        suite_dir.mkdir(exist_ok=True)
        for name, content in record["artifacts"]["suite"].items():
            (suite_dir / name).write_bytes(content)
        suite_digest = _sha256(
            b"".join(
                name.encode() + b"\0" + content
                for name, content in sorted(record["artifacts"]["suite"].items())
            )
        )
        factory = record["driver_factory"]
        fixture_ir = record["artifacts"].get("fixture_ir") or {}
        # Every mutation is checked against the prepared copy before anything runs.
        for mutant in catalog["mutants"]:
            probe = work / "probe" / mutant["id"]
            shutil.copytree(prepared, probe)
            apply_mutation(probe, mutant)
            shutil.rmtree(probe)

        baseline, reason = run_conformance_suite.run_suite(
            suite_dir,
            prepared,
            factory,
            timeout,
            python=python,
            log=out / "baseline.log",
        )
        results: list[dict[str, Any]] = []
        if baseline is not None:
            for mutant in catalog["mutants"]:
                root = work / "mutants" / mutant["id"]
                shutil.copytree(prepared, root)
                digests = apply_mutation(root, mutant)
                outcomes, why = run_conformance_suite.run_suite(
                    suite_dir,
                    root,
                    factory,
                    timeout,
                    python=python,
                    log=out / f"mutant-{mutant['id']}.log",
                )
                verdict = classify(baseline, outcomes)
                observed = "killed" if verdict["killed"] else "survives"
                results.append(
                    {
                        "id": mutant["id"],
                        "path": mutant["path"],
                        "digests": digests,
                        "expect": mutant["expect"],
                        "observed": observed if verdict["completed"] else "incomplete",
                        "as_expected": verdict["completed"]
                        and observed == mutant["expect"],
                        "incomplete_reason": None if outcomes is not None else why,
                        "killing_cases": verdict["killing_cases"],
                        "kill_kinds": verdict["kill_kinds"],
                        "killing_laws": _laws(fixture_ir, verdict["killing_cases"]),
                        "changed": verdict["changed"],
                    }
                )
                shutil.rmtree(root)

    counts: dict[str, int] = {}
    for outcome in (baseline or {}).values():
        counts[outcome] = counts.get(outcome, 0) + 1
    expected_kills = [r for r in results if r["expect"] == "killed"]
    document = {
        "schema": RECORD_SCHEMA,
        "catalog": {
            "path": catalog_path.resolve()
            .relative_to(compiler_root.resolve())
            .as_posix()
            if catalog_path.resolve().is_relative_to(compiler_root.resolve())
            else str(catalog_path),
            "digest": _sha256(catalog_path.read_bytes()),
        },
        "specimen": catalog["specimen"],
        "authority_revision": revision,
        "suite_digest": suite_digest,
        "claims": {
            "conformance_verdict": "not_claimed",
            "independent": False,
            "evidence_class": "compiler_local_mutation_witness",
        },
        "baseline": {
            "completed": baseline is not None,
            "incomplete_reason": None if baseline is not None else reason,
            "outcome_counts": dict(sorted(counts.items())),
        },
        "summary": {
            "mutants": len(results),
            "expected_killed": len(expected_kills),
            "killed_as_expected": sum(1 for r in expected_kills if r["as_expected"]),
            "killed_by_assertion": sum(
                1 for r in expected_kills if r["kill_kinds"].get("fail")
            ),
            "controls": len(results) - len(expected_kills),
            "controls_as_expected": sum(
                1 for r in results if r["expect"] == "survives" and r["as_expected"]
            ),
        },
        "mutants": results,
        "status": (
            "witness_passed"
            if baseline is not None
            and results
            and len(results) == len(catalog["mutants"])
            and all(r["as_expected"] for r in results)
            else "witness_failed"
        ),
    }
    (out / "mutation_witness.json").write_text(
        json.dumps(document, sort_keys=True, indent=1) + "\n"
    )
    return document


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n", 1)[0])
    parser.add_argument("catalog", type=Path)
    parser.add_argument("--compiler-root", type=Path, required=True)
    parser.add_argument(
        "--python", required=True, help="rehearsal-only venv interpreter"
    )
    parser.add_argument("--venv-receipt", type=Path, required=True)
    parser.add_argument("--timeout", type=int, default=900)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        document = witness(
            args.catalog,
            compiler_root=args.compiler_root.resolve(),
            python=args.python,
            venv_receipt=args.venv_receipt,
            timeout=args.timeout,
            out=args.out,
        )
    except CatalogRefused as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(document["summary"], sort_keys=True))
    print(document["status"])
    return 0 if document["status"] == "witness_passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())

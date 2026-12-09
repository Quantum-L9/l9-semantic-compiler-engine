"""Governed evolution witness: which artifacts a bounded semantic successor regenerates.

A catalog names a frozen predecessor specimen and bounded successors, each a list of
exactly-once text edits applied to a disposable copy of the prepared predecessor (the
specimen is never written). The existing stages run, in-process, on the predecessor twice
(determinism) and on every successor: ``product-build``, ``implementation-build``,
``repo-contracts`` and the rehearsal suite compilation. Every output is keyed and digested
(each generated case by its ``id``), and the successor's delta is checked against the
catalog's expectations: every ``expect.changed`` key must change and no
``expect.unchanged`` key may.

This is compiler-local evidence of selective regeneration. It claims no conformance
verdict and no independence. The product stages carry no prior-receipt reuse (that
machinery, ``engine.incremental``, serves the projection ``compile`` only), so the witness
measures the delta and does not claim stage reuse.
"""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import io
import json
import shutil
import sys
import tempfile
from pathlib import Path
from typing import Any

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
import rehearse_product  # noqa: E402
from mutation_witness import CatalogRefused, apply_mutation  # noqa: E402

CATALOG_SCHEMA = "l9.semantic-compiler-evolution-catalog/candidate-1"
RECORD_SCHEMA = "l9.semantic-compiler-evolution-witness/candidate-1"
STAGES = ("product-build", "implementation-build", "repo-contracts")
SUITE_CASES = "l9_conformance_cases.json"


def _sha256(data: bytes) -> str:
    return "sha256:" + hashlib.sha256(data).hexdigest()


def load_catalog(path: Path) -> dict[str, Any]:
    catalog = yaml.safe_load(path.read_text())
    if not isinstance(catalog, dict) or catalog.get("schema") != CATALOG_SCHEMA:
        raise CatalogRefused(f"catalog schema must be {CATALOG_SCHEMA}")
    for field in ("specimen", "driver", "successors"):
        if not catalog.get(field):
            raise CatalogRefused(f"catalog field {field!r} is required")
    seen: set[str] = set()
    for successor in catalog["successors"]:
        sid = successor.get("id")
        if not sid or sid in seen:
            raise CatalogRefused(f"successor id missing or repeated: {sid!r}")
        seen.add(sid)
        if not successor.get("rationale"):
            raise CatalogRefused(f"{sid}: rationale is required")
        edits = successor.get("edits")
        if not isinstance(edits, list) or not edits:
            raise CatalogRefused(f"{sid}: at least one edit is required")
        for edit in edits:
            for field in ("path", "old", "new"):
                if not isinstance(edit.get(field), str) or not edit[field]:
                    raise CatalogRefused(f"{sid}: edit field {field!r} is required")
            parts = Path(edit["path"]).parts
            if Path(edit["path"]).is_absolute() or ".." in parts:
                raise CatalogRefused(f"{sid}: edit path escapes the product root")
            if edit["old"] == edit["new"]:
                raise CatalogRefused(f"{sid}: an edit must change its text")
        expect = successor.get("expect") or {}
        changed = set(expect.get("changed") or [])
        unchanged = set(expect.get("unchanged") or [])
        if not changed:
            raise CatalogRefused(f"{sid}: expect.changed must name at least one key")
        codes = expect.get("codes") or {}
        if not isinstance(codes, dict) or set(codes) - {*STAGES, "suite"}:
            raise CatalogRefused(
                f"{sid}: expect.codes may name only {[*STAGES, 'suite']}"
            )
        if changed & unchanged:
            raise CatalogRefused(
                f"{sid}: keys both changed and unchanged: {sorted(changed & unchanged)}"
            )
    return catalog


def _stage_outputs(stage: str, root: Path, out: Path) -> tuple[int, dict[str, str]]:
    from l9_semantic_compiler.cli import main

    with contextlib.redirect_stdout(io.StringIO()):
        code = main([stage, "--source-root", str(root), "--output-dir", str(out)])
    outputs = {
        f"{stage}/{path.relative_to(out).as_posix()}": _sha256(path.read_bytes())
        for path in sorted(out.rglob("*"))
        if path.is_file()
    }
    return code, outputs


def _suite_outputs(record: dict[str, Any]) -> dict[str, str]:
    outputs: dict[str, str] = {}
    for name, content in sorted(record["artifacts"]["suite"].items()):
        outputs[f"suite/{name}"] = _sha256(content)
        if name == SUITE_CASES:
            for case in json.loads(content)["cases"]:
                outputs[f"suite-case/{case['id']}"] = _sha256(
                    json.dumps(case, sort_keys=True).encode()
                )
    return outputs


def compile_all(
    root: Path, work: Path, *, schemas: dict[str, Any], revision: str, driver: str
) -> dict[str, Any]:
    """Run every stage on *root*; return exit codes and keyed output digests."""
    from l9_semantic_compiler.product.rehearsal import rehearse

    codes: dict[str, int] = {}
    outputs: dict[str, str] = {}
    for stage in STAGES:
        code, stage_outputs = _stage_outputs(stage, root, work / stage)
        codes[stage] = code
        outputs.update(stage_outputs)
    record = rehearse(
        topology_path=root / "product-topology.yaml",
        repository_path=root / "repository-spec.yaml",
        workflow_path=root / "workflow-spec.yaml",
        authority_lock_path=root / "semantics.lock.yaml",
        authority_revision=revision,
        schemas=schemas,
        driver=driver,
    )
    codes["suite"] = (
        0 if "suite" in record["artifacts"] and not record["refusals"] else 1
    )
    if codes["suite"] == 0:
        outputs.update(_suite_outputs(record))
    return {"codes": codes, "outputs": outputs}


def delta(before: dict[str, str], after: dict[str, str]) -> dict[str, list[str]]:
    keys = set(before) | set(after)
    return {
        "added": sorted(k for k in keys if k not in before),
        "removed": sorted(k for k in keys if k not in after),
        "changed": sorted(
            k for k in keys if k in before and k in after and before[k] != after[k]
        ),
        "unchanged": sorted(
            k for k in keys if k in before and k in after and before[k] == after[k]
        ),
    }


def judge(expect: dict[str, Any], observed: dict[str, list[str]]) -> list[str]:
    """Problems with *observed* against the successor's expectations; empty means met."""
    moved = set(observed["changed"]) | set(observed["added"]) | set(observed["removed"])
    problems = [
        f"expected_changed_but_unchanged:{k}"
        for k in sorted(set(expect.get("changed") or []) - moved)
    ]
    problems += [
        f"expected_unchanged_but_changed:{k}"
        for k in sorted(set(expect.get("unchanged") or []) & moved)
    ]
    return problems


def _counts(observed: dict[str, list[str]], prefix: str) -> dict[str, int]:
    return {
        kind: sum(k.startswith(prefix) for k in keys) for kind, keys in observed.items()
    }


def witness(catalog_path: Path, *, compiler_root: Path, out: Path) -> dict[str, Any]:
    catalog = load_catalog(catalog_path)
    specimen = (compiler_root / catalog["specimen"]).resolve()
    sys.path.insert(0, str(compiler_root / "src"))
    schemas, revision, _ = rehearse_product.derived_inputs(compiler_root)
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        prepared = rehearse_product.product_copy(
            specimen, compiler_root, work / "prepared"
        )
        # Every edit is checked on a copy before any stage runs.
        for successor in catalog["successors"]:
            probe = work / "probe" / successor["id"]
            shutil.copytree(prepared, probe)
            for edit in successor["edits"]:
                apply_mutation(probe, {**edit, "id": successor["id"]})
            shutil.rmtree(probe)
        kwargs = {"schemas": schemas, "revision": revision, "driver": catalog["driver"]}
        first = compile_all(prepared, work / "pred-1", **kwargs)
        second = compile_all(prepared, work / "pred-2", **kwargs)
        determinism = delta(first["outputs"], second["outputs"])
        deterministic = (
            not (
                determinism["changed"] or determinism["added"] or determinism["removed"]
            )
            and first["codes"] == second["codes"]
        )
        results = []
        for successor in catalog["successors"]:
            root = work / "succ" / successor["id"] / prepared.name
            shutil.copytree(prepared, root)
            applied = [
                {
                    "path": edit["path"],
                    **apply_mutation(root, {**edit, "id": successor["id"]}),
                }
                for edit in successor["edits"]
            ]
            compiled = compile_all(root, work / "succ-out" / successor["id"], **kwargs)
            observed = delta(first["outputs"], compiled["outputs"])
            problems = judge(successor["expect"], observed)
            expected_codes = {
                **first["codes"],
                **(successor["expect"].get("codes") or {}),
            }
            if compiled["codes"] != expected_codes:
                problems.append(f"stage_exit_codes_changed:{compiled['codes']}")
            results.append(
                {
                    "id": successor["id"],
                    "rationale": successor["rationale"],
                    "edits": applied,
                    "codes": compiled["codes"],
                    "delta": observed,
                    "regenerated": len(observed["changed"]) + len(observed["added"]),
                    "reused_identical": len(observed["unchanged"]),
                    "suite_cases": _counts(observed, "suite-case/"),
                    "problems": problems,
                    "met": not problems,
                }
            )
    record = {
        "schema": RECORD_SCHEMA,
        "catalog": {
            "path": catalog_path.resolve().relative_to(compiler_root).as_posix(),
            "digest": _sha256(catalog_path.read_bytes()),
        },
        "specimen": catalog["specimen"],
        "authority_revision": revision,
        "claims": {
            "conformance_verdict": "not_claimed",
            "independent": False,
            "stage_reuse": "not_claimed",
            "evidence_class": "compiler_local_evolution_witness",
        },
        "predecessor": {
            "codes": first["codes"],
            "outputs": len(first["outputs"]),
            "suite_cases": sum(k.startswith("suite-case/") for k in first["outputs"]),
            "deterministic": deterministic,
        },
        "successors": results,
        "status": "witness_passed"
        if deterministic and all(r["met"] for r in results)
        else "witness_failed",
    }
    out.mkdir(parents=True, exist_ok=True)
    (out / "evolution_witness.json").write_text(
        json.dumps(record, indent=1, sort_keys=True) + "\n"
    )
    return record


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("catalog", type=Path)
    parser.add_argument(
        "--compiler-root", type=Path, default=Path(__file__).resolve().parents[1]
    )
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        record = witness(
            args.catalog, compiler_root=args.compiler_root.resolve(), out=args.out
        )
    except CatalogRefused as exc:
        print(json.dumps({"status": "refused", "reason": str(exc)}))
        return 2
    print(
        json.dumps(
            {
                "status": record["status"],
                "predecessor": record["predecessor"],
                "successors": {
                    r["id"]: {
                        "met": r["met"],
                        "regenerated": r["regenerated"],
                        "reused_identical": r["reused_identical"],
                        "suite_cases": r["suite_cases"],
                    }
                    for r in record["successors"]
                },
            },
            sort_keys=True,
        )
    )
    return 0 if record["status"] == "witness_passed" else 1


if __name__ == "__main__":
    sys.exit(main())

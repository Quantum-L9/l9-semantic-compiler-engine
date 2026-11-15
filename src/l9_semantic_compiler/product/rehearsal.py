"""Conformance rehearsal (R5 Task 5): Stage 8 / 12 and the pytest/v2 suite for one product, as evidence.

The rehearsal never reports ``realized`` (ADR-0001). Its status is ``rehearsal_passed`` only when no
stage refused and every obligation's verdict is ``pass``; anything else, including an unresolved
obligation, is ``rehearsal_failed``. It stops at the first stage that refuses and records every typed
refusal met on the way: a refusal is evidence, never something patched around.

Stages, in order:

1. product build and the resolved-manifest gate (every failing gate check is a refusal);
2. the product's conformance files: ``conformance.harness_surface_ref`` and the single
   ``fixture_case_refs`` document, resolved through the RepositorySpec on raw bytes;
3. the harness surface (l9.harness-surface/v1, with the product repository and the manifest's interface
   actions as evidence);
4. Stage 8 lowering (ruling L1, law verification (i)), then the fixture-IR rules with evidence;
5. Stage 12 derivation and the conformance-IR rules;
6. the pytest/v2 suite, rendered; an optional ``driver`` (``module:factory``, ruling D2/D3) is checked
   statically by :func:`..passes.driver_factory.resolve_driver_factory` (under a declared conformance
   harness root, raw digest recorded) and never imported here;
7. execution: never here. The compiler does not run product code (tests/test_hardening.py forbids
   subprocess in the compiler package). ``tools/run_conformance_suite.py`` runs the rendered suite in a
   subprocess on a temporary copy (plugins disabled, timeout, no credentials, proxies closed) through a
   named driver, and :func:`apply_outcomes` folds its outcome record into the rehearsal record.

This module never imports product code. The schemas are the caller's test-only pins (candidate, not
admitted).
"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Any

import yaml

from ..engine.canonical import digest, digest_bytes
from ..engine.errors import SemanticCompilerError
from ..passes.closure import closure_digest
from ..passes.conformance_ir import (
    conformance_ir_violations,
    derive_conformance_ir,
    obligation_verdict,
)
from ..passes.driver_factory import resolve_driver_factory
from ..passes.declared_sources import (
    coordinate_contract_index,
    resolve_declared_source,
)
from ..passes.fixture_ir import FixtureEvidence, fixture_ir_violations
from ..passes.fixture_lowering import lower_fixture_ir, refusal_records
from ..passes.harness_surface import harness_surface_violations
from ..passes.pytest_suite import render_pytest_suite
from .compiler import SemanticCompiler, compile_product, target_contract_index

REHEARSAL_PASSED = "rehearsal_passed"
REHEARSAL_FAILED = "rehearsal_failed"
_LOWERED_KEYS = ("actions", "problem_contract_refs", "setup_ports", "forbidden_actions")


def _refusal(stage: str, code: str, field: str, detail: str) -> dict[str, str]:
    return {"stage": stage, "code": code, "field": field, "detail": detail}


def _resolve_conformance_files(
    topology: Mapping[str, Any], repository: Mapping[str, Any], repo_root: Path
) -> tuple[Any, list[Any], list[dict[str, str]], dict[str, str]]:
    conformance = topology.get("conformance") or {}
    refs = [("harness_surface", conformance.get("harness_surface_ref"))] + [
        (f"fixture_case_refs[{i}]", r)
        for i, r in enumerate(conformance.get("fixture_case_refs") or [])
    ]
    surface, cases, refusals, digests = None, [], [], {}
    for label, ref in refs:
        if not isinstance(ref, Mapping):
            refusals.append(
                _refusal(
                    "product_files",
                    "product_file_ref_unresolved",
                    label,
                    "not declared",
                )
            )
            continue
        try:
            source = resolve_declared_source(
                repository,
                repo_root,
                ref.get("ref"),
                expected_digest=ref.get("digest"),
                basis="raw_bytes",
            )
        except SemanticCompilerError as exc:
            code = str(
                (exc.diagnostics or {}).get("refusal", "product_file_ref_unresolved")
            )
            refusals.append(_refusal("product_files", code, label, str(exc)))
            continue
        digests[label] = source.digest
        document = yaml.safe_load(source.content)
        if label == "harness_surface":
            surface = document
        else:
            cases.append(document)
    if not refusals and len(cases) != 1:
        refusals.append(
            _refusal(
                "product_files",
                "fixture_case_documents_not_one",
                "conformance.fixture_case_refs",
                f"{len(cases)} documents; combining several is not defined",
            )
        )
    return surface, cases, refusals, digests


def rehearse(
    *,
    topology_path: Path,
    repository_path: Path,
    workflow_path: Path,
    authority_lock_path: Path,
    authority_revision: str,
    schemas: Mapping[str, Mapping[str, Any]],
    driver: str | None = None,
    **compile_args: Any,
) -> dict[str, Any]:
    """Run the rehearsal; its record holds status, stage results, refusals and artifact digests.

    ``schemas`` maps ``fixture_ir``, ``conformance_ir`` and ``harness_surface`` to the pinned schema
    documents. The returned ``artifacts`` (conformance IR, suite files) exist only for stages reached.
    """
    record: dict[str, Any] = {
        "status": REHEARSAL_FAILED,
        "stages": {},
        "refusals": [],
        "digests": {},
        "artifacts": {},
    }
    refusals: list[dict[str, str]] = record["refusals"]

    product = compile_product(
        topology_path=topology_path,
        repository_path=repository_path,
        workflow_path=workflow_path,
        authority_lock_path=authority_lock_path,
        **compile_args,
    )
    manifest = product.product_manifest
    closure = closure_digest(manifest)
    gate = manifest.get("resolved_manifest_gate") or {}
    refusals.extend(
        _refusal(
            "product_gate", "resolved_manifest_gate_failed", name, "gate check is false"
        )
        for name, passed in sorted(gate.items())
        if not passed
    )
    record["stages"]["product_gate"] = {"resolved": product.resolved}
    record["digests"]["product_manifest_closure"] = closure

    repo_root = Path(repository_path).resolve().parent
    repository = yaml.safe_load(Path(repository_path).read_text())
    # The gate reports only that the target-contract index failed; name each refused coordinate.
    refusals.extend(
        _refusal(
            "product_gate",
            str(r.get("refusal")),
            f"target_contract_index({r.get('coordinate')})",
            str(r.get("detail")),
        )
        for r in coordinate_contract_index(repository, repo_root)[1]
    )
    topology = yaml.safe_load(Path(topology_path).read_text())
    surface, cases, file_refusals, digests = _resolve_conformance_files(
        topology, repository, repo_root
    )
    refusals.extend(file_refusals)
    record["digests"].update(digests)
    if driver is not None:
        # Ruling D2/D3: an explicit input, checked statically; imported only by the suite runner.
        factory, driver_refusals = resolve_driver_factory(driver, repository, repo_root)
        refusals.extend(
            _refusal("driver", r["code"], "driver_factory", r["detail"])
            for r in driver_refusals
        )
        if factory is not None:
            record["driver_factory"] = factory
            record["digests"]["driver_factory"] = factory["digest"]
    if file_refusals or surface is None:
        return record

    actions = [a["id"] for a in (manifest.get("interfaces") or {}).get("actions") or []]
    refusals.extend(
        _refusal("harness_surface", v["rule"], "harness_surface", v["detail"])
        for v in harness_surface_violations(
            surface,
            schemas["harness_surface"],
            repo_root=repo_root,
            interface_actions=actions,
        )
    )

    lowering = lower_fixture_ir(
        cases[0],
        manifest=manifest,
        closure_digest=closure,
        authority_revision=authority_revision,
        harness_surface=surface,
        repository=repository,
        repo_root=repo_root,
        compiler_version=SemanticCompiler.version,
        target_contracts=target_contract_index(repository, repo_root),
    )
    refusals.extend(
        _refusal("fixtures", r["code"], r["field"], r["detail"])
        for r in refusal_records(lowering.refusals)
    )
    record["stages"]["fixtures"] = {
        "status": "refused" if lowering.refused else "lowered",
        "refusals": len(lowering.refusals),
    }
    fixture_ir = lowering.fixture_ir
    if fixture_ir is None or refusals:
        return record

    evidence = FixtureEvidence(
        closure_digest=closure,
        interface_surface={
            k: fixture_ir["interface_surface"][k] for k in _LOWERED_KEYS
        },
        law_closure={
            e["law_ref"]: {"law_kind": e["law_kind"], "source": e["source"]}
            for e in fixture_ir["law_index"]
        },
        harness_surface=surface,
    )
    refusals.extend(
        _refusal("fixtures", v["rule"], "fixture_ir", v["detail"])
        for v in fixture_ir_violations(
            fixture_ir, schemas["fixture_ir"], evidence=evidence
        )
    )
    record["digests"]["fixture_ir"] = digest(fixture_ir)
    if refusals:
        return record
    record["artifacts"]["fixture_ir"] = fixture_ir

    conformance_ir = derive_conformance_ir(
        fixture_ir,
        authority_revision=authority_revision,
        compiler_version=SemanticCompiler.version,
        profile_refs=(topology.get("conformance") or {}).get("profile_refs") or [],
    )
    refusals.extend(
        _refusal("conformance", v["rule"], "conformance_ir", v["detail"])
        for v in conformance_ir_violations(
            conformance_ir, schemas["conformance_ir"], fixture_ir=fixture_ir
        )
    )
    record["digests"]["conformance_ir"] = digest(conformance_ir)
    record["artifacts"]["conformance_ir"] = conformance_ir
    if refusals:
        return record

    suite = render_pytest_suite(fixture_ir, surface)
    record["artifacts"]["suite"] = suite
    record["digests"]["suite"] = {
        name: digest_bytes(content) for name, content in sorted(suite.items())
    }
    record["stages"]["execution"] = {"status": "pending"}
    return record


def apply_outcomes(
    record: dict[str, Any], outcomes: Mapping[str, str] | None, reason: str = ""
) -> dict[str, Any]:
    """Fold the executed suite's per-case outcomes into a rehearsal record (pure; no execution).

    ``outcomes`` is the suite's outcome record, or None when execution did not complete (``reason``).
    The status becomes ``rehearsal_passed`` only when no stage refused and every obligation passes.
    """
    conformance_ir = record["artifacts"].get("conformance_ir")
    if conformance_ir is None or record["refusals"]:
        return record
    if outcomes is None:
        record["refusals"].append(
            _refusal("execution", "suite_did_not_complete", "suite", reason)
        )
        record["stages"]["execution"] = {"status": "not_completed"}
        return record
    verdicts = {
        o["id"]: obligation_verdict(o, outcomes) for o in conformance_ir["obligations"]
    }
    record["stages"]["execution"] = {
        "status": "completed",
        "outcomes": dict(sorted(outcomes.items())),
        "verdicts": verdicts,
    }
    record["digests"]["outcomes"] = digest(dict(outcomes))
    record["status"] = (
        REHEARSAL_PASSED  # an empty verdict set never passes (T5-D)
        if verdicts and all(v == "pass" for v in verdicts.values())
        else REHEARSAL_FAILED
    )
    return record

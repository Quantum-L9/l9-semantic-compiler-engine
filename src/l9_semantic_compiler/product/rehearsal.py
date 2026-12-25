"""Conformance rehearsal (R5 Task 5): Stage 8 / 12 and the pytest/v2 suite for one product, as evidence.

The rehearsal never reports ``realized`` (ADR-0001). Its status is ``rehearsal_passed`` only when no
stage refused and every obligation's verdict is ``pass``; anything else, including an unresolved
obligation, is ``rehearsal_failed``. It stops at the first stage that refuses and records every typed
refusal met on the way: a refusal is evidence, never something patched around.

Stages, in order:

1. product build and the resolved-manifest gate (every failing gate check is a refusal);
2. the product's conformance files: ``conformance.harness_surface_ref`` and either the single
   ``fixture_case_refs`` document or one document per declared conformance class (ADR-0008,
   combined deterministically by :func:`combine_fixture_sets`), resolved through the RepositorySpec
   on raw bytes;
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

from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

import yaml

from ..engine.canonical import digest, digest_bytes
from ..engine.errors import SemanticCompilerError
from ..engine.loader import yaml_repeated_key
from ..passes.closure import closure_digest
from ..passes.conformance import REPOSITORY_STRUCTURE_REALIZED
from ..passes.conformance_ir import (
    conformance_ir_violations,
    derive_conformance_ir,
    obligation_verdict,
)
from ..passes.declared_shapes import require_action_fields
from ..passes.declared_sources import (
    coordinate_contract_index,
    resolve_declared_source,
)
from ..passes.driver_factory import resolve_driver_factory
from ..passes.fixture_ir import FixtureEvidence, fixture_ir_violations
from ..passes.fixture_lowering import (
    FIXTURE_IR_SCHEMA_V1,
    FIXTURE_IR_SCHEMA_V2,
    FIXTURE_IR_V2_KEY,
    lower_fixture_ir,
    refusal_records,
)
from ..passes.harness_surface import (
    HARNESS_SURFACE_SCHEMA_V2,
    harness_surface_violations,
)
from ..passes.pytest_suite import render_pytest_suite
from .compiler import (
    ProductBuild,
    SemanticCompiler,
    compile_product,
    target_contract_index,
)

REHEARSAL_PASSED = "rehearsal_passed"
REHEARSAL_FAILED = "rehearsal_failed"
_LOWERED_KEYS = ("actions", "problem_contract_refs", "setup_ports", "forbidden_actions")


def _refusal(stage: str, code: str, field: str, detail: str) -> dict[str, str]:
    return {"stage": stage, "code": code, "field": field, "detail": detail}


def _resolve_document(
    repository: Mapping[str, Any], repo_root: Path, label: str, ref: Any
) -> tuple[Any, str | None, dict[str, str] | None]:
    """One declared product file on raw bytes: (document, digest, refusal)."""
    if not isinstance(ref, Mapping):
        return (
            None,
            None,
            _refusal(
                "product_files", "product_file_ref_unresolved", label, "not declared"
            ),
        )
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
        return None, None, _refusal("product_files", code, label, str(exc))
    repeated = yaml_repeated_key(source.content)
    if repeated is not None:
        return (
            None,
            None,
            _refusal(
                "product_files",
                "product_file_repeats_a_key",
                label,
                f"line {repeated[1]} states the mapping key {repeated[0]!r} a second time",
            ),
        )
    return yaml.safe_load(source.content), source.digest, None


def _keyed_fixture_sets(
    conformance: Mapping[str, Any],
    profile_classes: Mapping[str, str],
) -> tuple[list[tuple[str, Mapping[str, Any]]], list[dict[str, str]]]:
    """Per-class fixture-case refs (ADR-0008), in the topology's ``required_classes`` order.

    Every entry names its ``conformance_class`` and ``profile_ref``. Refused, fail closed: an entry
    without a class among keyed ones, a class the topology does not declare, a second set for one
    class, a declared class with no set, a profile the topology does not declare or bind to that
    class, and one profile carried by two sets.
    """
    field = "conformance.fixture_case_refs"
    refs = [r for r in conformance.get("fixture_case_refs") or []]
    declared = [
        c for c in conformance.get("required_classes") or [] if isinstance(c, str)
    ]
    profiles = [p for p in conformance.get("profile_refs") or [] if isinstance(p, str)]
    refusals: list[dict[str, str]] = []
    by_class: dict[str, Mapping[str, Any]] = {}
    seen_profiles: set[str] = set()
    for i, ref in enumerate(refs):
        cls = ref.get("conformance_class") if isinstance(ref, Mapping) else None
        if not isinstance(cls, str) or not cls.strip():
            refusals.append(
                _refusal(
                    "product_files",
                    "fixture_case_set_class_missing",
                    f"{field}[{i}]",
                    "keyed fixture-case sets name a conformance_class on every entry",
                )
            )
            continue
        if cls not in declared:
            refusals.append(
                _refusal(
                    "product_files",
                    "fixture_case_set_class_undeclared",
                    f"{field}[{cls}]",
                    f"class {cls} is not in conformance.required_classes",
                )
            )
            continue
        if cls in by_class:
            refusals.append(
                _refusal(
                    "product_files",
                    "fixture_case_set_duplicate",
                    f"{field}[{cls}]",
                    f"class {cls} has more than one fixture-case set",
                )
            )
            continue
        profile = ref.get("profile_ref")
        if not isinstance(profile, str) or profile not in profiles:
            refusals.append(
                _refusal(
                    "product_files",
                    "fixture_case_set_profile_undeclared",
                    f"{field}[{cls}].profile_ref",
                    f"profile {profile!r} is not in conformance.profile_refs",
                )
            )
            continue
        if profile in seen_profiles:
            refusals.append(
                _refusal(
                    "product_files",
                    "fixture_case_set_duplicate",
                    f"{field}[{cls}].profile_ref",
                    f"profile {profile} is carried by more than one fixture-case set",
                )
            )
            continue
        bound = profile_classes.get(profile)
        if bound != cls:
            refusals.append(
                _refusal(
                    "product_files",
                    "fixture_case_set_profile_class_mismatch",
                    f"{field}[{cls}].profile_ref",
                    f"the lock binds {profile} to class {bound!r}, not {cls}",
                )
            )
            continue
        seen_profiles.add(profile)
        by_class[cls] = ref
    refusals.extend(
        _refusal(
            "product_files",
            "fixture_case_set_missing",
            f"{field}[{cls}]",
            f"declared class {cls} has no fixture-case set",
        )
        for cls in declared
        if cls not in by_class
        and not any(r["field"].startswith(f"{field}[{cls}]") for r in refusals)
    )
    return [(cls, by_class[cls]) for cls in declared if cls in by_class], refusals


_COMBINED_LISTS = ("law_index", "fixture_cases", "unresolved")


def combine_fixture_sets(
    sets: list[tuple[str, Mapping[str, Any]]],
) -> tuple[dict[str, Any] | None, list[dict[str, Any]], list[dict[str, str]]]:
    """Combine per-class fixture-case documents into one product fixture document (ADR-0008).

    Deterministic: the sets are taken in the topology's ``required_classes`` order and their
    ``law_index``, ``fixture_cases`` and ``unresolved`` lists are concatenated in that order. Every
    other block a set carries must be identical in every set that carries it, and is carried once.
    Refused, fail closed: a list block that is not a list, a law or case owned by two sets, an
    unresolved entry naming a case of another set, and a non-list block that differs between sets.
    A case may cite laws of any set: a law's obligation is witnessed by every case citing it.

    Returns the combined document, one summary per set (class, case ids, law refs) and refusals.
    """
    refusals: list[dict[str, str]] = []
    combined: dict[str, Any] = {name: [] for name in _COMBINED_LISTS}
    shared: dict[str, tuple[str, Any]] = {}
    schemas: list[tuple[str, Any]] = []
    law_owner: dict[str, str] = {}
    case_owner: dict[str, str] = {}
    summaries: list[dict[str, Any]] = []
    for cls, document in sets:
        field = f"fixture_case_set[{cls}]"
        if not isinstance(document, Mapping):
            refusals.append(
                _refusal(
                    "fixtures", "fixture_case_set_malformed", field, "not a mapping"
                )
            )
            continue
        lists: dict[str, list[Any]] = {}
        bad: list[str] = []
        for name in _COMBINED_LISTS:
            value = document.get(name)
            if isinstance(value, list):
                lists[name] = value
            else:
                bad.append(name)
        if bad:
            refusals.extend(
                _refusal(
                    "fixtures",
                    "fixture_case_set_malformed",
                    f"{field}.{n}",
                    "not a list",
                )
                for n in bad
            )
            continue
        laws = [e.get("law_ref") for e in lists["law_index"] if isinstance(e, Mapping)]
        cases = [c.get("id") for c in lists["fixture_cases"] if isinstance(c, Mapping)]
        for kind, owner, keys in (
            ("law", law_owner, laws),
            ("case", case_owner, cases),
        ):
            for key in keys:
                if not isinstance(key, str):
                    continue
                if key in owner:
                    refusals.append(
                        _refusal(
                            "fixtures",
                            f"fixture_case_set_{kind}_duplicate",
                            f"{field}({key})",
                            f"{kind} {key} is owned by sets {owner[key]} and {cls}",
                        )
                    )
                else:
                    owner[key] = cls
        for entry in lists["unresolved"]:
            case_ref = entry.get("case_ref") if isinstance(entry, Mapping) else None
            if case_ref not in cases:
                refusals.append(
                    _refusal(
                        "fixtures",
                        "fixture_case_set_unresolved_foreign_case",
                        f"{field}.unresolved({case_ref})",
                        "an unresolved entry names a case of its own set only",
                    )
                )
        # A set that declares no fixture-IR schema is a v1 set: compare its effective schema, so one
        # class can never opt another into a successor by being the only one that declares it.
        effective_schema = document.get("schema", FIXTURE_IR_SCHEMA_V1)
        if schemas and schemas[0][1] != effective_schema:
            refusals.append(
                _refusal(
                    "fixtures",
                    "fixture_case_sets_block_differs",
                    f"{field}.schema",
                    f"schema {effective_schema!r} differs from set {schemas[0][0]}'s "
                    f"{schemas[0][1]!r} (an undeclared schema is {FIXTURE_IR_SCHEMA_V1})",
                )
            )
        schemas.append((cls, effective_schema))
        for name, value in document.items():
            if name in _COMBINED_LISTS:
                continue
            if name != "schema" and name in shared and shared[name][1] != value:
                refusals.append(
                    _refusal(
                        "fixtures",
                        "fixture_case_sets_block_differs",
                        f"{field}.{name}",
                        f"{name} differs from set {shared[name][0]}",
                    )
                )
            shared.setdefault(name, (cls, value))
        for name in _COMBINED_LISTS:
            combined[name].extend(lists[name])
        summaries.append(
            {
                "conformance_class": cls,
                "case_ids": [c for c in cases if isinstance(c, str)],
                "law_refs": [law for law in laws if isinstance(law, str)],
            }
        )
    if refusals:
        return None, summaries, refusals
    for name, (_, value) in shared.items():
        combined[name] = value
    return combined, summaries, []


# Rewrites the raw fixture-case documents before they are used; returns them with typed refusals.
PrepareDocuments = Callable[[list[Any]], tuple[list[Any], list[dict[str, str]]]]


def resolve_conformance_files(
    topology: Mapping[str, Any],
    repository: Mapping[str, Any],
    repo_root: Path,
    profile_classes: Mapping[str, str] | None = None,
    *,
    harness_required: bool = True,
    prepare: PrepareDocuments | None = None,
) -> tuple[Any, list[Any], list[dict[str, str]], dict[str, str], list[dict[str, Any]]]:
    """The harness surface and the product fixture document(s).

    With *harness_required* false an undeclared harness surface is ``None``, not a refusal: a suite
    binding without a driver has no harness. *prepare* runs once over the resolved documents, after
    their raw digests are bound and before keyed sets are combined.

    Unkeyed (no entry names a ``conformance_class``): exactly one fixture-case document, unchanged.
    Keyed (ADR-0008): one document per declared class, combined by :func:`combine_fixture_sets`;
    the returned ``sets`` record each class's profile, ref, digest, case ids and law refs.
    """
    conformance = topology.get("conformance") or {}
    entries = conformance.get("fixture_case_refs") or []
    keyed = any(isinstance(r, Mapping) and "conformance_class" in r for r in entries)
    harness_ref = conformance.get("harness_surface_ref")
    surface, digest_, refusal = (
        _resolve_document(repository, repo_root, "harness_surface", harness_ref)
        if harness_required or harness_ref is not None
        else (None, None, None)
    )
    refusals: list[dict[str, str]] = [refusal] if refusal else []
    digests: dict[str, str] = {"harness_surface": digest_} if digest_ else {}
    if not keyed:
        cases = []
        for i, ref in enumerate(entries):
            label = f"fixture_case_refs[{i}]"
            document, digest_, refusal = _resolve_document(
                repository, repo_root, label, ref
            )
            if refusal:
                refusals.append(refusal)
                continue
            digests[label] = str(digest_)
            cases.append(document)
        if not refusals and len(cases) != 1:
            refusals.append(
                _refusal(
                    "product_files",
                    "fixture_case_documents_not_one",
                    "conformance.fixture_case_refs",
                    f"{len(cases)} documents; unkeyed fixture-case refs name exactly one "
                    "(per-class sets name a conformance_class on every entry)",
                )
            )
        if prepare is not None and not refusals:
            cases, prepare_refusals = prepare(cases)
            refusals.extend(prepare_refusals)
        return surface, cases, refusals, digests, []
    keyed_sets, set_refusals = _keyed_fixture_sets(conformance, profile_classes or {})
    refusals.extend(set_refusals)
    documents: list[tuple[str, Mapping[str, Any]]] = []
    sets: list[dict[str, Any]] = []
    for cls, ref in keyed_sets:
        label = f"fixture_case_refs[{cls}]"
        document, digest_, refusal = _resolve_document(
            repository, repo_root, label, ref
        )
        if refusal:
            refusals.append(refusal)
            continue
        digests[label] = str(digest_)
        documents.append((cls, document))
        sets.append(
            {
                "conformance_class": cls,
                "profile_ref": ref["profile_ref"],
                "fixture_case_ref": ref.get("ref"),
                "fixture_case_digest": digest_,
            }
        )
    if prepare is not None and not refusals:
        prepared, prepare_refusals = prepare([document for _, document in documents])
        refusals.extend(prepare_refusals)
        documents = [
            (cls, document)
            for (cls, _), document in zip(documents, prepared, strict=True)
        ]
    if refusals:
        return surface, [], refusals, digests, sets
    combined, summaries, combine_refusals = combine_fixture_sets(documents)
    refusals.extend(combine_refusals)
    for entry, summary in zip(sets, summaries, strict=True):
        entry.update(case_ids=summary["case_ids"], law_refs=summary["law_refs"])
    return surface, [combined] if combined is not None else [], refusals, digests, sets


HARNESS_SURFACE_V2_KEY = "harness_surface_v2"


def _target_contracts(
    product: ProductBuild, repository: Any, repo_root: Path
) -> dict[str, str] | None:
    """The target-contract index for this rehearsal, built at most once per product build.

    SCE-09 P1: ``compile_product`` already builds this index over the same repository document and
    root, so it is reused when the build carries it; otherwise it is built here, as before. A copy
    is handed on, so the build's own index cannot be altered downstream.
    """
    if product.target_contract_index_known:
        index = product.target_contract_index
        return dict(index) if index is not None else None
    return target_contract_index(repository, repo_root)


def product_gate_refusals(
    manifest: Mapping[str, Any], repository: Mapping[str, Any], repo_root: Path
) -> list[dict[str, str]]:
    """Every failing pre-build gate check and every refused target-contract coordinate."""
    gate = manifest.get("resolved_manifest_gate") or {}
    # W2-3: birth realizes the declared roots, so the realization gate is judged after birth
    # (final conformance, admission), never as a precondition of the birth closure itself.
    refusals = [
        _refusal(
            "product_gate", "resolved_manifest_gate_failed", name, "gate check is false"
        )
        for name, passed in sorted(gate.items())
        if not passed and name != REPOSITORY_STRUCTURE_REALIZED
    ]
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
    return refusals


def profile_bindings(manifest: Mapping[str, Any]) -> dict[str, Mapping[str, Any]]:
    """The ProductManifest's resolved conformance profile bindings, by profile ref."""
    return {
        b["semantic_ref"]: b
        for b in (manifest.get("conformance") or {}).get("resolved_profile_bindings")
        or []
        if isinstance(b, Mapping)
    }


def bound_fixture_sets(
    sets: list[dict[str, Any]], bindings: Mapping[str, Mapping[str, Any]]
) -> list[dict[str, Any]]:
    """Each per-class fixture-case set with the coordinate of the profile it is bound to."""
    return [
        {
            **entry,
            "profile_digest": bindings[entry["profile_ref"]]["profile_digest"],
            "profile_owner_repository": bindings[entry["profile_ref"]][
                "owner_repository"
            ],
            "profile_owner_revision": bindings[entry["profile_ref"]]["owner_revision"],
            "authority_status": bindings[entry["profile_ref"]]["authority_status"],
        }
        for entry in sets
    ]


def rehearse(
    *,
    topology_path: Path,
    repository_path: Path,
    workflow_path: Path,
    authority_lock_path: Path,
    authority_revision: str,
    schemas: Mapping[str, Mapping[str, Any]],
    driver: str | None = None,
    product: ProductBuild | None = None,
    **compile_args: Any,
) -> dict[str, Any]:
    """Run the rehearsal; its record holds status, stage results, refusals and artifact digests.

    ``schemas`` maps ``fixture_ir``, ``conformance_ir`` and ``harness_surface`` to the pinned schema
    documents. The returned ``artifacts`` (conformance IR, suite files) exist only for stages reached.

    SCE-09 P1: *product* is the ``compile_product`` result for exactly these inputs when the caller
    already holds it (``compile_birth_closure``); it is then not compiled a second time, and its
    target-contract index is reused rather than rebuilt. Without it the rehearsal compiles the
    product itself, as before.
    """
    record: dict[str, Any] = {
        "status": REHEARSAL_FAILED,
        "stages": {},
        "refusals": [],
        "digests": {},
        "artifacts": {},
    }
    refusals: list[dict[str, str]] = record["refusals"]

    if product is None:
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
    repo_root = Path(repository_path).resolve().parent
    repository = yaml.safe_load(Path(repository_path).read_text())
    refusals.extend(product_gate_refusals(manifest, repository, repo_root))
    # W2-3: ``product.resolved`` remains false while post-build gates are pending.  The
    # rehearsal's product stage reports only the pre-build gate, whose failures above are
    # the ones that actually refuse entry to the conformance stages.
    record["stages"]["product_gate"] = {
        "resolved": all(
            passed
            for name, passed in gate.items()
            if name != REPOSITORY_STRUCTURE_REALIZED
        )
    }
    record["digests"]["product_manifest_closure"] = closure

    topology = yaml.safe_load(Path(topology_path).read_text())
    bindings = profile_bindings(manifest)
    profile_classes = {ref: b["conformance_class"] for ref, b in bindings.items()}
    surface, cases, file_refusals, digests, sets = resolve_conformance_files(
        topology, repository, repo_root, profile_classes
    )
    refusals.extend(file_refusals)
    record["digests"].update(digests)
    if sets:
        # Per-class fixture-case sets, each digest-bound, in required_classes order (ADR-0008).
        record["fixture_case_sets"] = bound_fixture_sets(sets, bindings)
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

    require_action_fields(manifest)
    actions = [a["id"] for a in (manifest.get("interfaces") or {}).get("actions") or []]
    surface_schema: Mapping[str, Any] = schemas["harness_surface"]
    if (
        isinstance(surface, Mapping)
        and surface.get("schema") == HARNESS_SURFACE_SCHEMA_V2
    ):
        # Quantum-L9/.github#306: v2 is read only for a v2 surface (candidate, not admitted).
        record["harness_surface_schema"] = HARNESS_SURFACE_SCHEMA_V2
        v2_schema = schemas.get(HARNESS_SURFACE_V2_KEY)
        if v2_schema is None:
            refusals.append(
                _refusal(
                    "harness_surface",
                    "harness_surface_schema_unbound",
                    "harness_surface",
                    f"no {HARNESS_SURFACE_SCHEMA_V2} schema was bound for this rehearsal",
                )
            )
            return record
        surface_schema = v2_schema
    factory_record = record.get("driver_factory")
    refusals.extend(
        _refusal("harness_surface", v["rule"], "harness_surface", v["detail"])
        for v in harness_surface_violations(
            surface,
            surface_schema,
            repo_root=repo_root,
            interface_actions=actions,
            harness_root=(
                factory_record.get("harness_root")
                if isinstance(factory_record, Mapping)
                else None
            ),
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
        target_contracts=_target_contracts(product, repository, repo_root),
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
    fixture_schema: Mapping[str, Any] = schemas["fixture_ir"]
    if fixture_ir["schema"] == FIXTURE_IR_SCHEMA_V2:
        # Quantum-L9/.github v3.57.0 (admitted at f2e8d0a5): v2 is read only for a v2 fixture document.
        record["fixture_ir_schema"] = FIXTURE_IR_SCHEMA_V2
        v2_fixture_schema = schemas.get(FIXTURE_IR_V2_KEY)
        if v2_fixture_schema is None:
            refusals.append(
                _refusal(
                    "fixtures",
                    "fixture_ir_schema_unbound",
                    "fixture_ir",
                    f"no {FIXTURE_IR_SCHEMA_V2} schema was bound for this rehearsal",
                )
            )
            return record
        fixture_schema = v2_fixture_schema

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
        for v in fixture_ir_violations(fixture_ir, fixture_schema, evidence=evidence)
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

"""Stage 8 lowering (coordinator ruling L1): a fixture IR derived from the product's fixture cases.

The product supplies ``fixture_cases`` and ``unresolved``, and may declare ``schema``: absent or
``l9.fixture-ir/v1`` lowers to v1 exactly as before; ``l9.fixture-ir/v2`` (Quantum-L9/.github#369,
candidate) lowers to v2, whose only difference is the optional context ``idempotency_key``; any schema
this compiler does not bind is refused, never lowered under another const. The compiler derives every
other block:

* ``subject`` -- the product ref and the closure digest of the compiler's own ProductManifest;
* ``authority`` -- the compiler's authority revision for this compilation;
* ``interface_surface`` -- actions and forbidden actions lowered from the manifest ``interfaces``, and
  the harness entries of the product's l9.harness-surface/v1 document without ``implementation_ref``.
  The fixture-IR schema names no derivation source for ``problem_contract_refs`` or ``setup_ports``
  (L1 refinement, coordinator ruling 3d): the product's value is accepted as authored, never
  synthesized and never compared with an invented empty value, but every ref in it must resolve in
  its own declared namespace, or it is a typed refusal: a contract ref in the target-contract index
  (the RepositorySpec's declared sources), a ``setup_ports[].port_ref`` among the product topology's
  declared ports (ruling 3d(b)). Absent from the product document, the field is refused as not
  declared;
* ``law_index`` -- assembled from verified law sources only (ruling (i), interim law input U0, not
  ``l9.law-ir/v1``);
* ``provenance`` -- the closure digest, the law index digest and the compiler version.

A block the product document also carries is checked for equality with the derived one; any difference
is a typed refusal naming the first differing field. Nothing the product restates is trusted.

Law verification (ruling (i)): a ``product_invariant`` source ``{artifact, revision, digest}`` resolves
through the RepositorySpec exactly as a product file ref does (raw bytes). The resolved document must
declare ``revision`` equal to the source revision, and carry an entry whose ``id`` is the law ref with
``statement`` and ``verification_class`` stated verbatim; no other field is read in their place. An
``admitted_*`` source is verified against the admitted ledger in the compiler's authority closure,
which this lowering does not yet carry, so it is refused as unavailable. Every refusal fails closed.
"""

from __future__ import annotations

import copy
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from ..engine.canonical import digest
from ..engine.errors import SemanticCompilerError
from ..engine.loader import yaml_repeated_key
from .declared_sources import resolve_declared_source
from .fixture_ir import FIXTURE_IR_SCHEMA as FIXTURE_IR_SCHEMA_V1

# Semantic Foundation v3.57.0, Quantum-L9/.github#369 (option A, CNV-18; #304 via #346/#356), admitted
# at Quantum-L9/.github f2e8d0a5 (#391, ADR-048): l9.schema/fixture-ir@2 is @1 plus the optional
# invocation-context ``idempotency_key``. Bound by l9.binding/conformance-closure@2
# (resources/conformance/FIXTURE_IR_V2.yaml) and read only when the product's fixture document
# declares it.
FIXTURE_IR_SCHEMA_V2 = "l9.fixture-ir/v2"
FIXTURE_IR_V2_KEY = "fixture_ir_v2"

# The fixture-IR payload schemas this compiler binds and so may emit. The product's fixture document
# selects one by its declared ``schema``; a document that declares none is lowered as v1, as before.
# A successor joins this tuple only together with the binding that pins its schema bytes.
FIXTURE_IR_SCHEMAS: tuple[str, ...] = (FIXTURE_IR_SCHEMA_V1, FIXTURE_IR_SCHEMA_V2)

_DERIVED_BLOCKS = (
    "subject",
    "authority",
    "interface_surface",
    "law_index",
    "provenance",
)
_PRODUCT_BLOCKS = ("fixture_cases", "unresolved")
# interface_surface fields for which the fixture-IR schema names no derivation source (ruling 3d).
_AUTHORED_SURFACE_FIELDS = ("problem_contract_refs", "setup_ports")
_LAW_ENTRY_LISTS = ("invariants", "laws")


@dataclass(frozen=True)
class Refusal:
    code: str
    field: str
    detail: str


@dataclass
class Lowering:
    fixture_ir: dict[str, Any] | None
    refusals: list[Refusal] = field(default_factory=list)

    @property
    def refused(self) -> bool:
        return bool(self.refusals)


def lower_interface_surface(
    manifest: Mapping[str, Any],
    harness_surface: Mapping[str, Any] | None,
    authored: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """The interface surface: derived fields lowered; ``_AUTHORED_SURFACE_FIELDS`` taken from *authored*."""
    interfaces = manifest.get("interfaces") or {}
    surface = harness_surface or {}

    def strip(entries: Any) -> list[Any]:
        return [
            {k: v for k, v in e.items() if k != "implementation_ref"}
            for e in entries or []
        ]

    return {
        "actions": [
            {
                "action_ref": a["id"],
                "request_contract_ref": a["contract_ref"],
                "result_contract_ref": a["result_contract_ref"],
                "effect_class": a["effect_class"],
            }
            for a in interfaces.get("actions") or []
        ],
        "problem_contract_refs": copy.deepcopy(
            (authored or {}).get("problem_contract_refs")
        ),
        "setup_ports": copy.deepcopy((authored or {}).get("setup_ports")),
        "forbidden_actions": list(interfaces.get("forbidden_actions") or []),
        "harness_controls": strip(surface.get("harness_controls")),
        "harness_observations": strip(surface.get("harness_observations")),
    }


def declared_port_refs(manifest: Mapping[str, Any]) -> set[str]:
    """Every ``port_ref`` the ProductManifest's ``ports`` (the product topology's) declares."""
    ports = manifest.get("ports")
    if not isinstance(ports, Mapping):
        return set()
    return {
        entry["port_ref"]
        for group in ports.values()
        if isinstance(group, list)
        for entry in group
        if isinstance(entry, Mapping) and isinstance(entry.get("port_ref"), str)
    }


def _authored_surface_refusals(
    surface: Any,
    target_contracts: Mapping[str, str] | None,
    port_refs: set[str],
) -> list[Refusal]:
    """Ruling 3d: every ref in an authored-only interface_surface field resolves in its own namespace.

    Contract refs (``problem_contract_refs``, ``setup_ports[].contract_refs``) resolve in the
    target-contract index; ``setup_ports[].port_ref`` resolves against the topology's declared ports.
    """
    if not isinstance(surface, Mapping):
        return [
            Refusal(
                "authored_surface_field_not_declared",
                f"interface_surface.{name}",
                "the product document declares no interface_surface",
            )
            for name in _AUTHORED_SURFACE_FIELDS
        ]
    refusals: list[Refusal] = []
    for name in _AUTHORED_SURFACE_FIELDS:
        where = f"interface_surface.{name}"
        value = surface.get(name)
        if not isinstance(value, list):
            refusals.append(
                Refusal(
                    "authored_surface_field_not_declared",
                    where,
                    f"{name} has no derivation source and the product declares no list",
                )
            )
            continue
        refs: list[tuple[str, Any]] = []
        for i, item in enumerate(value):
            if name == "problem_contract_refs":
                refs.append((f"{where}[{i}]", item))
            elif isinstance(item, Mapping):
                port = item.get("port_ref")
                if not isinstance(port, str) or port not in port_refs:
                    refusals.append(
                        Refusal(
                            "authored_ref_unresolved",
                            f"{where}[{i}].port_ref",
                            f"{port!r} is declared by no port of the product topology",
                        )
                    )
                refs.extend(
                    (f"{where}[{i}].contract_refs[{j}]", ref)
                    for j, ref in enumerate(item.get("contract_refs") or [None])
                )
            else:
                refs.append((f"{where}[{i}]", item))
        for field_path, ref in refs:
            if target_contracts is None:
                refusals.append(
                    Refusal(
                        "authored_ref_unresolved",
                        field_path,
                        "the target-contract index failed closed, so no ref resolves",
                    )
                )
            elif not isinstance(ref, str) or ref not in target_contracts:
                refusals.append(
                    Refusal(
                        "authored_ref_unresolved",
                        field_path,
                        f"{ref!r} is declared by no RepositorySpec authoritative source",
                    )
                )
    return refusals


def _first_difference(a: Any, b: Any, path: str) -> str | None:
    if isinstance(a, Mapping) and isinstance(b, Mapping):
        for key in sorted(set(a) | set(b), key=str):
            if key not in a or key not in b:
                return f"{path}.{key}"
            found = _first_difference(a[key], b[key], f"{path}.{key}")
            if found:
                return found
        return None
    if isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            return f"{path}[len {len(a)} != {len(b)}]"
        for i, (x, y) in enumerate(zip(a, b, strict=True)):
            found = _first_difference(x, y, f"{path}[{i}]")
            if found:
                return found
        return None
    return None if a == b else path


def _verify_law(
    entry: Mapping[str, Any], repository: Mapping[str, Any], repo_root: Path
) -> tuple[dict[str, Any] | None, list[Refusal]]:
    ref = entry.get("law_ref")
    where = f"law_index({ref})"
    kind = entry.get("law_kind")
    raw_source = entry.get("source")
    source: Mapping[str, Any] = raw_source if isinstance(raw_source, Mapping) else {}
    if kind != "product_invariant":
        return None, [
            Refusal(
                "admitted_law_verification_unavailable",
                f"{where}.law_kind",
                f"{kind} is verified only against the admitted ledger, which this lowering does not carry",
            )
        ]
    try:
        resolved = resolve_declared_source(
            repository,
            repo_root,
            source.get("artifact"),
            expected_digest=source.get("digest"),
            basis="raw_bytes",
        )
    except SemanticCompilerError as exc:
        code = (exc.diagnostics or {}).get("refusal", "law_source_unresolved")
        return None, [Refusal(str(code), f"{where}.source", str(exc))]
    try:
        document = yaml.safe_load(resolved.content)
    except yaml.YAMLError as exc:
        return None, [
            Refusal(
                "law_source_unparsable",
                f"{where}.source",
                f"{resolved.path} is not parsable YAML: {type(exc).__name__}",
            )
        ]
    repeated = yaml_repeated_key(resolved.content)
    if repeated is not None:
        return None, [
            Refusal(
                "law_source_repeats_a_key",
                f"{where}.source",
                f"line {repeated[1]} of {resolved.path} states the mapping key"
                f" {repeated[0]!r} a second time",
            )
        ]
    refusals: list[Refusal] = []
    revision = source.get("revision")
    if (
        not isinstance(revision, str)
        or not revision
        or not isinstance(document, Mapping)
        or document.get("revision") != revision
    ):
        refusals.append(
            Refusal(
                "law_source_revision_not_declared",
                f"{where}.source.revision",
                f"{resolved.path} declares no revision {source.get('revision')!r}",
            )
        )
    entries = [
        e
        for key in _LAW_ENTRY_LISTS
        for e in (document.get(key) or [] if isinstance(document, Mapping) else [])
        if isinstance(e, Mapping) and e.get("id") == ref
    ]
    if len(entries) != 1:
        refusals.append(
            Refusal(
                "law_source_entry_unresolved",
                where,
                f"{resolved.path} has {len(entries)} entries with id {ref}",
            )
        )
        return None, refusals
    stated = entries[0]
    for name in ("statement", "verification_class"):
        if name not in stated:
            refusals.append(
                Refusal(
                    "law_source_field_not_declared",
                    f"{where}.{name}",
                    f"{resolved.path} entry {ref} declares no {name}",
                )
            )
    if refusals:
        return None, refusals
    return {
        "law_ref": ref,
        "law_kind": kind,
        "statement": stated["statement"],
        "verification_class": stated["verification_class"],
        "source": {
            "artifact": source["artifact"],
            "revision": source["revision"],
            "digest": resolved.digest,
        },
    }, []


def lower_fixture_ir(
    product_document: Mapping[str, Any],
    *,
    manifest: Mapping[str, Any],
    closure_digest: str,
    authority_revision: str,
    harness_surface: Mapping[str, Any] | None,
    repository: Mapping[str, Any],
    repo_root: Path,
    compiler_version: str,
    target_contracts: Mapping[str, str] | None,
    profile_laws: Sequence[Mapping[str, Any]] = (),
) -> Lowering:
    """Derive the fixture IR; refuse every block that differs and every law that does not verify.

    *profile_laws* are the obligations of the bound conformance profiles as law entries
    (:mod:`.profile_obligations`), appended after the product's own laws. A law both state keeps the
    product's verified entry, and is refused when the two verification classes differ.
    """
    refusals: list[Refusal] = []
    for name in _PRODUCT_BLOCKS:
        if not isinstance(product_document.get(name), list):
            refusals.append(
                Refusal("fixture_document_block_missing", name, f"{name} is not a list")
            )
    declared_schema = product_document.get("schema", FIXTURE_IR_SCHEMA_V1)
    if declared_schema not in FIXTURE_IR_SCHEMAS:
        refusals.append(
            Refusal(
                "fixture_document_schema_unknown",
                "schema",
                f"{declared_schema!r} is not a fixture-IR schema this compiler binds "
                f"({', '.join(FIXTURE_IR_SCHEMAS)})",
            )
        )
    if refusals:
        return Lowering(None, refusals)
    law_index: list[dict[str, Any]] = []
    law_refused = False
    declared_laws = product_document.get("law_index")
    if not isinstance(declared_laws, list):
        law_refused = True
        refusals.append(
            Refusal(
                "law_index_source_not_declared",
                "law_index",
                "no law source is declared, so no law entry can be assembled",
            )
        )
    else:
        for position, entry in enumerate(declared_laws):
            if not isinstance(entry, Mapping):
                # T5-F: a malformed entry is a typed refusal, never an AttributeError.
                law_refused = True
                refusals.append(
                    Refusal(
                        "law_index_entry_malformed",
                        f"law_index[{position}]",
                        "a law_index entry is not a mapping",
                    )
                )
                continue
            verified, problems = _verify_law(entry, repository, repo_root)
            law_refused = law_refused or bool(problems)
            refusals.extend(problems)
            if verified is not None:
                law_index.append(verified)
    product_laws = list(law_index)
    own = {law["law_ref"]: law["verification_class"] for law in product_laws}
    for law in profile_laws:
        if law["law_ref"] not in own:
            if law["law_kind"] is None:
                refusals.append(
                    Refusal(
                        "profile_law_kind_undetermined",
                        f"law_index({law['law_ref']}).law_kind",
                        f"{law['source']['artifact']} carries an obligation under a ref that names "
                        "no versioned canonical artifact and that the product's law index does "
                        "not state",
                    )
                )
                continue
            law_index.append(copy.deepcopy(dict(law)))
        elif own[law["law_ref"]] != law["verification_class"]:
            refusals.append(
                Refusal(
                    "profile_obligation_class_differs",
                    f"law_index({law['law_ref']}).verification_class",
                    f"the product states {own[law['law_ref']]}, the bound profile "
                    f"{law['source']['artifact']} {law['verification_class']}",
                )
            )
    authored_surface = product_document.get("interface_surface")
    refusals.extend(
        _authored_surface_refusals(
            authored_surface, target_contracts, declared_port_refs(manifest)
        )
    )
    product_ref = (manifest.get("product") or {}).get("id")
    derived: dict[str, Any] = {
        "schema": declared_schema,
        "subject": {"product_ref": product_ref, "closure_digest": closure_digest},
        "authority": {
            "authority_revision": authority_revision,
            "compilation_profile_ref": "l9.compilation/product-build@1",
            "stage": "fixtures",
        },
        "interface_surface": lower_interface_surface(
            manifest,
            harness_surface,
            authored_surface if isinstance(authored_surface, Mapping) else None,
        ),
        "law_index": law_index,
        "fixture_cases": copy.deepcopy(product_document["fixture_cases"]),
        "unresolved": copy.deepcopy(product_document["unresolved"]),
        "provenance": {
            "closure_digest": closure_digest,
            "law_index_digest": digest(law_index),
            "compiler": {"compiler_version": compiler_version},
        },
    }
    for name in _DERIVED_BLOCKS:
        if name not in product_document:
            continue
        if name == "law_index" and law_refused:
            continue  # its entries are already refused one by one
        # The product restates only its own laws, never those a bound profile adds.
        expected = product_laws if name == "law_index" else derived[name]
        difference = _first_difference(product_document[name], expected, name)
        if difference is not None:
            refusals.append(
                Refusal(
                    "derived_block_differs",
                    difference,
                    f"the product document's {name} differs from the derived {name}",
                )
            )
    return Lowering(None if refusals else derived, refusals)


def refusal_records(refusals: Sequence[Refusal]) -> list[dict[str, str]]:
    return [{"code": r.code, "field": r.field, "detail": r.detail} for r in refusals]


# ─────────────────────────────────────────────────────────────────────────────
# W2-RG08: declared witnesses lowered to fixture cases
# ─────────────────────────────────────────────────────────────────────────────
#
# A declared witness is lowered only from what it declares: its ``input`` (one public operation and
# its request), its ``expected`` result (assertions over that operation's result) and the clauses
# it ``cites``. Nothing is synthesised: a witness that does not declare one of them stays
# UNRESOLVED with a named reason and is never a fixture case. The conformance profile that would
# decide witness sufficiency and the form of a negative outcome is not admitted (l9-conformance#13);
# those decisions are recorded as UNRESOLVED with that owner, never authored here. No digest basis
# is claimed for a lowered case (U-07).

WITNESS_PROFILE_OWNER = "Quantum-L9/l9-conformance#13"
WITNESS_POLARITIES = ("positive", "negative")
_WITNESS_PREDICATES = frozenset(
    {
        "equals",
        "not_equals",
        "includes",
        "excludes",
        "greater_than",
        "less_than",
        "is_null",
        "is_present",
        "is_absent",
    }
)
_OPERAND_FREE = frozenset({"is_null", "is_present", "is_absent"})
# Decisions only the dependency conformance profile can make. Recorded, never decided.
PROFILE_DEPENDENT_DECISIONS = (
    {
        "decision": "witness_set_sufficiency",
        "question": "Whether the declared witnesses suffice for the conformance class of the product.",
    },
    {
        "decision": "negative_witness_outcome_form",
        "question": "Which observable outcome a negative witness must assert (result value, problem contract or raised error).",
    },
    {
        "decision": "local_call_convention",
        "question": "How a declared public programmatic surface is bound to and called in-process.",
    },
)


@dataclass
class WitnessLowering:
    """Fixture cases for the executable witnesses; every other witness is a named UNRESOLVED."""

    cases: list[dict[str, Any]] = field(default_factory=list)
    unresolved: list[dict[str, Any]] = field(default_factory=list)
    refusals: list[Refusal] = field(default_factory=list)
    profile_decisions: list[dict[str, str]] = field(default_factory=list)
    digest_basis: dict[str, str] = field(
        default_factory=lambda: {
            "result": "unknown",
            "unknown_ref": "U-07",
            "reason": "no admitted canonicalization and digest law governs a product-derived artifact",
        }
    )

    @property
    def refused(self) -> bool:
        return bool(self.refusals)


def _has_value_reference(value: Any) -> bool:
    if isinstance(value, Mapping):
        if len(value) == 1 and str(next(iter(value))).startswith("$"):
            return True
        return any(_has_value_reference(v) for v in value.values())
    if isinstance(value, list):
        return any(_has_value_reference(v) for v in value)
    return False


def _witness_assertions(
    witness: Mapping[str, Any], cites: list[str]
) -> tuple[list[dict[str, Any]], list[str]]:
    """The declared expectations as fixture-IR assertions on the when step, or named reasons."""
    expected = witness.get("expected")
    if not isinstance(expected, list) or not expected:
        return [], ["witness_expected_result_not_declared"]
    assertions: list[dict[str, Any]] = []
    reasons: list[str] = []
    for n, entry in enumerate(expected, start=1):
        if not isinstance(entry, Mapping):
            reasons.append("witness_expected_result_malformed")
            continue
        predicate = entry.get("predicate")
        path = entry.get("path", "")
        if (
            not isinstance(predicate, str)
            or predicate not in _WITNESS_PREDICATES
            or not isinstance(path, str)
        ):
            reasons.append("witness_expected_result_malformed")
            continue
        if set(entry) - {"path", "predicate", "operand", "law_ref"}:
            reasons.append("witness_expected_result_malformed")
            continue
        if (predicate in _OPERAND_FREE) == ("operand" in entry):
            reasons.append("witness_expected_result_malformed")
            continue
        if _has_value_reference(entry.get("operand")):
            # An expected value is a declared literal, never a value observed from the subject.
            reasons.append("witness_expected_result_not_literal")
            continue
        law_ref = entry.get("law_ref")
        if not cites:
            continue  # the clause defect is already named; no derived clause reason is added
        if law_ref is None:
            if len(cites) != 1:
                reasons.append("witness_expected_clause_ambiguous")
                continue
            law_ref = cites[0]
        elif law_ref not in cites:
            reasons.append("witness_expected_clause_not_cited")
            continue
        assertion: dict[str, Any] = {
            "id": f"a{n}",
            "law_ref": law_ref,
            "target": {"kind": "step", "ref": "when", "path": path},
            "predicate": predicate,
        }
        if "operand" in entry:
            assertion["operand"] = copy.deepcopy(entry["operand"])
        assertions.append(assertion)
    return assertions, reasons


def _witness_reasons(
    witness: Mapping[str, Any], law_refs: set[str], operations: set[str]
) -> tuple[list[str], list[str]]:
    reasons: list[str] = []
    cites = witness.get("cites")
    if not isinstance(cites, list) or not cites:
        reasons.append("witness_clause_not_cited")
        cites = []
    elif not all(isinstance(c, str) and c for c in cites) or len(set(cites)) != len(
        cites
    ):
        reasons.append("witness_clause_malformed")
        cites = []
    elif any(c not in law_refs for c in cites):
        reasons.append("witness_clause_not_declared")
    step = witness.get("input")
    if (
        not isinstance(step, Mapping)
        or set(step) != {"operation", "request"}
        or not isinstance(step.get("operation"), str)
        or not isinstance(step.get("request"), Mapping)
    ):
        reasons.append("witness_input_not_declared")
    else:
        if step["operation"] not in operations:
            reasons.append("witness_operation_not_declared")
        if _has_value_reference(step["request"]):
            reasons.append("witness_input_not_literal")
    return reasons, list(cites)


def lower_declared_witnesses(
    witnesses: Any, *, law_refs: Sequence[str], operations: Sequence[str]
) -> WitnessLowering:
    """Lower declared witnesses to ``l9.fixture-ir/v1`` fixture cases (one single-``when`` case each).

    *law_refs* are the clause refs a witness may cite (the fixture IR's law_index refs); *operations*
    are the operations a witness input may name (the product's declared public operations). A
    malformed witness list, a witness that is not a mapping, one without a string id, or a duplicate
    id is a refusal. Every other defect leaves that witness UNRESOLVED with its named reasons, in
    declaration order; it is never lowered to a case.
    """
    result = WitnessLowering(
        profile_decisions=[
            {**d, "result": "unresolved", "owner": WITNESS_PROFILE_OWNER}
            for d in PROFILE_DEPENDENT_DECISIONS
        ]
    )
    if not isinstance(witnesses, list):
        result.refusals.append(
            Refusal("witnesses_not_a_list", "witnesses", "witnesses is not a list")
        )
        return result
    known_laws, known_operations = set(law_refs), set(operations)
    seen: set[str] = set()
    for position, witness in enumerate(witnesses):
        where = f"witnesses[{position}]"
        if not isinstance(witness, Mapping):
            result.refusals.append(
                Refusal("witness_malformed", where, "a witness is not a mapping")
            )
            continue
        witness_id = witness.get("id")
        if not isinstance(witness_id, str) or not witness_id:
            result.refusals.append(
                Refusal("witness_id_not_declared", f"{where}.id", "no string id")
            )
            continue
        if witness_id in seen:
            result.refusals.append(
                Refusal("witness_id_duplicate", f"{where}.id", f"{witness_id} repeats")
            )
            continue
        seen.add(witness_id)
        polarity = witness.get("polarity")
        reasons = (
            [] if polarity in WITNESS_POLARITIES else ["witness_polarity_not_declared"]
        )
        clause_reasons, cites = _witness_reasons(witness, known_laws, known_operations)
        reasons.extend(clause_reasons)
        assertions, expected_reasons = _witness_assertions(witness, cites)
        reasons.extend(expected_reasons)
        if reasons:
            result.unresolved.append(
                {
                    "witness_ref": witness_id,
                    "polarity": polarity if polarity in WITNESS_POLARITIES else None,
                    "result": "unresolved",
                    "reasons": reasons,
                }
            )
            continue
        result.cases.append(
            {
                "id": witness_id,
                "disposition": "executable",
                "source_law_refs": list(cites),
                "given": {"steps": []},
                "when": {
                    "mode": "single",
                    "operation": witness["input"]["operation"],
                    "request": copy.deepcopy(witness["input"]["request"]),
                },
                "expect": {"observations": [], "assertions": assertions},
                "provenance": {
                    "derived_from": "owner_authored_case",
                    "derivation_ref": f"witness:{witness_id}",
                },
            }
        )
    return result


# ─────────────────────────────────────────────────────────────────────────────
# TEST-COGEN-R2 (DevPack TASK-006 / TASK-009): derivation identity and law-grounded assertions
# ─────────────────────────────────────────────────────────────────────────────
#
# Nothing here authors an expectation. A law-grounded assertion is one the fixture IR already binds:
# its ``law_ref`` is a law_index entry *and* is cited by its own case's ``source_law_refs``, in an
# executable case. An assertion whose law_ref its case does not cite is reported as ungrounded and
# never counted; an assertion citing a law outside law_index, or a repeated assertion id within one
# case, is refused. The derivation identity binds every derived view to the exact profile and input
# digests; a changed input makes the view stale, and a stale view is refused (L9-PROV-001).

DERIVATION_PROFILE_REF = "l9.compiler/law-grounded-assertions@1"


class LawGroundingRefused(SemanticCompilerError):
    """The fixture IR cannot yield a law-grounded assertion view; ``reason`` names why."""

    code = "INVALID_SPEC"
    outcome = "blocked"

    def __init__(self, reason: str, detail: str) -> None:
        super().__init__(f"{reason}: {detail}")
        self.reason = reason
        self.detail = detail


def derivation_inputs(fixture_ir: Mapping[str, Any]) -> dict[str, str]:
    """The input digests a derived view of *fixture_ir* is bound to (recomputed, never restated)."""
    return {
        "closure_digest": fixture_ir["subject"]["closure_digest"],
        "fixture_cases_digest": digest(list(fixture_ir["fixture_cases"])),
        "law_index_digest": digest(list(fixture_ir["law_index"])),
    }


def derivation_identity(fixture_ir: Mapping[str, Any]) -> dict[str, Any]:
    """``{profile_ref, inputs, digest}``: the exact profile and input digests of a derived view."""
    body = {
        "profile_ref": DERIVATION_PROFILE_REF,
        "inputs": derivation_inputs(fixture_ir),
    }
    return {**body, "digest": digest(body)}


def derivation_staleness(
    identity: Mapping[str, Any], fixture_ir: Mapping[str, Any]
) -> list[str]:
    """Why *identity* no longer binds *fixture_ir*; empty when it is current."""
    reasons: list[str] = []
    if identity.get("profile_ref") != DERIVATION_PROFILE_REF:
        reasons.append(
            f"profile_ref {identity.get('profile_ref')!r} is not {DERIVATION_PROFILE_REF}"
        )
    recorded = identity.get("inputs")
    recorded = recorded if isinstance(recorded, Mapping) else {}
    for name, value in derivation_inputs(fixture_ir).items():
        if recorded.get(name) != value:
            reasons.append(f"input {name} changed")
    body = {"profile_ref": identity.get("profile_ref"), "inputs": dict(recorded)}
    if identity.get("digest") != digest(body):
        reasons.append("identity digest is not the digest of its profile and inputs")
    return reasons


def law_grounded_assertions(fixture_ir: Mapping[str, Any]) -> dict[str, Any]:
    """Per law_index law, the law-grounded assertions the fixture IR binds (deterministic).

    Returns ``{"by_law": {law_ref: [{case_id, assertion_id, predicate}]}, "ungrounded": [...],
    "zero_assertion_executable_cases": [...]}``. Every law_index law has a (possibly empty) entry.
    """
    laws = [entry["law_ref"] for entry in fixture_ir["law_index"]]
    known = set(laws)
    by_law: dict[str, list[dict[str, str]]] = {law: [] for law in laws}
    ungrounded: list[dict[str, str]] = []
    zero: list[str] = []
    for case in fixture_ir["fixture_cases"]:
        cited = set(case.get("source_law_refs") or [])
        assertions = (case.get("expect") or {}).get("assertions") or []
        seen: set[str] = set()
        for assertion in assertions:
            assertion_id = assertion.get("id")
            if assertion_id in seen:
                raise LawGroundingRefused(
                    "duplicate_assertion_id", f"{case['id']}: {assertion_id!r}"
                )
            seen.add(assertion_id)
            law_ref = assertion.get("law_ref")
            if law_ref not in known:
                raise LawGroundingRefused(
                    "assertion_cites_unknown_law",
                    f"{case['id']}/{assertion_id}: {law_ref!r} is not in law_index",
                )
            if case.get("disposition") != "executable":
                continue
            record = {
                "case_id": case["id"],
                "assertion_id": assertion_id,
                "predicate": assertion.get("predicate"),
            }
            if law_ref in cited:
                by_law[law_ref].append(record)
            else:
                ungrounded.append({**record, "law_ref": law_ref})
        if case.get("disposition") == "executable" and not assertions:
            zero.append(case["id"])
    return {
        "by_law": by_law,
        "ungrounded": ungrounded,
        "zero_assertion_executable_cases": zero,
    }

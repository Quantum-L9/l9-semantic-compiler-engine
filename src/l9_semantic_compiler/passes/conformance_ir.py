"""Compilation Stage 12 (``conformance``): ``reference-conformance/v1`` for ``l9.conformance-ir/v1``.

The canonical shape is ``conformance_ir.schema.yaml`` (``l9.schema/conformance-ir@1``). Every
declared semantic rule has one check below, decided against the conformance IR and the fixture IR
it consumes; a declared rule without a check is a violation. :func:`obligation_verdict` aggregates
per-case outcomes so that an unresolved obligation, an errored case or a missing outcome can never
yield ``pass``.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from ..engine.canonical import digest
from .fixture_lowering import (
    derivation_identity,
    derivation_staleness,
    law_grounded_assertions,
)
from .validate import schema_violations

CONFORMANCE_IR_SCHEMA = "l9.conformance-ir/v1"
VERDICTS = frozenset({"pass", "fail", "error", "unresolved"})
_PLAN_KEYS = frozenset({"mode", "cases", "isolation", "verdict_rule"})
_RESULT_KEYS = ("expected", "expected_result", "observed_result", "evidence_result")
FIXTURE_REPLAY = "fixture_replay"


@dataclass(frozen=True)
class _Context:
    doc: Mapping[str, Any]
    fixture_ir: Mapping[str, Any]
    schema_descriptor: Mapping[str, Any]

    def cases(self) -> dict[str, Mapping[str, Any]]:
        return {c["id"]: c for c in self.fixture_ir["fixture_cases"]}

    def obligations(self) -> list[tuple[str, Mapping[str, Any]]]:
        return [
            (f"$.obligations[{i}]({o['id']})", o)
            for i, o in enumerate(self.doc["obligations"])
        ]

    def listed(self) -> dict[str, Mapping[str, Any]]:
        return {u["obligation_ref"]: u for u in self.doc["unresolved"]}

    def laws(self) -> list[Mapping[str, Any]]:
        return list(self.fixture_ir["law_index"])

    def citing(self, law_ref: str) -> list[str]:
        """The fixture cases whose source_law_refs cite *law_ref*, in fixture-IR order."""
        return [
            case["id"]
            for case in self.fixture_ir["fixture_cases"]
            if law_ref in case["source_law_refs"]
        ]

    def absent_unknowns(self) -> list[Mapping[str, Any]]:
        return [
            u for u in self.doc["unknowns"] if u["kind"] == "fixture_profile_absent"
        ]


RuleCheck = Callable[[_Context], Iterable[str]]


def must_be_unresolved(witnesses: Sequence[Mapping[str, Any]]) -> bool:
    """An unresolved witness, or no executable witness, makes the obligation unresolved."""
    return any(w["disposition"] == "unresolved" for w in witnesses) or not any(
        w["disposition"] == "executable" for w in witnesses
    )


def obligation_verdict(
    obligation: Mapping[str, Any], case_outcomes: Mapping[str, str]
) -> str:
    """``pass`` | ``fail`` | ``error`` | ``unresolved`` under the fixed verdict rule.

    A case outcome is ``pass``, ``fail`` or ``error``; a missing or unknown outcome is ``error``.
    """
    if (
        obligation["disposition"] == "unresolved"
        or obligation.get("verification_class") != FIXTURE_REPLAY
    ):
        return "unresolved"
    plan = obligation.get("execution_plan")
    if not isinstance(plan, Mapping):
        return "error"
    outcomes = [case_outcomes.get(c, "error") for c in plan.get("cases") or []]
    if not outcomes or any(o not in ("pass", "fail") for o in outcomes):
        return "error"
    return "fail" if "fail" in outcomes else "pass"


def _rule_profile_absent(c: _Context) -> Iterable[str]:
    profile = c.doc["fixture_profile"]
    if profile["status"] != "absent":
        return
    if profile["profile_refs"] or len(c.absent_unknowns()) != 1:
        yield "$.fixture_profile: an absent profile has no refs and exactly one typed fixture_profile_absent unknown"
    for loc, ob in c.obligations():
        if "profile_hint" in ob:
            yield f"{loc}: profile_hint claims a profile that is not declared"


def _rule_profile_declared(c: _Context) -> Iterable[str]:
    profile = c.doc["fixture_profile"]
    if profile["status"] == "declared" and (
        not profile["profile_refs"] or c.absent_unknowns()
    ):
        yield "$.fixture_profile: a declared profile names refs and records no fixture_profile_absent unknown"


def _rule_executable_regardless_of_profile(c: _Context) -> Iterable[str]:
    cases = c.cases()
    for loc, ob in c.obligations():
        witnesses = ob["witnessed_by"]
        known = [cases[w] for w in witnesses if w in cases]
        if (
            ob["verification_class"] == FIXTURE_REPLAY
            and len(known) == len(witnesses)
            and not must_be_unresolved(known)
            and ob["disposition"] != "executable"
        ):
            yield f"{loc}: every witness is executable, so the obligation is executable"


def _rule_witness_is_case(c: _Context) -> Iterable[str]:
    cases = c.cases()
    for loc, ob in c.obligations():
        for w in ob["witnessed_by"]:
            if w not in cases:
                yield f"{loc}: witness {w} is not a fixture case of the consumed fixture IR"


def _rule_traces(c: _Context) -> Iterable[str]:
    cases = c.cases()
    for loc, ob in c.obligations():
        governing = set(ob["governing_refs"])
        for w in ob["witnessed_by"]:
            case = cases.get(w)
            if case is not None and not governing & set(case["source_law_refs"]):
                yield f"{loc}: witness {w} shares no governing ref with its source_law_refs"


def _rule_unresolved_disposition(c: _Context) -> Iterable[str]:
    cases = c.cases()
    for loc, ob in c.obligations():
        known = [cases[w] for w in ob["witnessed_by"] if w in cases]
        if must_be_unresolved(known) and ob["disposition"] != "unresolved":
            yield f"{loc}: an obligation with an unresolved or no executable witness is unresolved"


def _rule_listed(c: _Context) -> Iterable[str]:
    listed = c.listed()
    ids = {ob["id"] for _, ob in c.obligations()}
    for loc, ob in c.obligations():
        entry = listed.get(ob["id"])
        if ob["disposition"] == "unresolved":
            if entry is None or entry["result"] == "resolved":
                yield f"{loc}: an unresolved obligation is not listed in unresolved"
        elif entry is not None:
            yield f"{loc}: an executable obligation is listed in unresolved"
    for ref in listed:
        if ref not in ids:
            yield f"$.unresolved: {ref} names no obligation"


def _rule_never_pass(c: _Context) -> Iterable[str]:
    # Enforced by obligation_verdict (the only verdict producer); a document cannot violate it
    # except by attaching a verdict, which the result-key check below and the shape refuse.
    for loc, ob in c.obligations():
        if ob["disposition"] == "unresolved" and ob.get("verdict") == "pass":
            yield f"{loc}: an unresolved obligation reports pass"


def _rule_plan_cases(c: _Context) -> Iterable[str]:
    for loc, ob in c.obligations():
        wants_plan = ob["verification_class"] == FIXTURE_REPLAY and bool(
            ob["witnessed_by"]
        )
        plan = ob.get("execution_plan")
        if not wants_plan:
            if plan is not None:
                yield f"{loc}: only a fixture_replay obligation with witnesses has an execution plan"
            continue
        if not isinstance(plan, Mapping):
            yield f"{loc}: a fixture_replay obligation with witnesses has an execution plan"
            continue
        cases = plan.get("cases") or []
        if sorted(cases) != sorted(ob["witnessed_by"]) or len(cases) != len(set(cases)):
            yield f"{loc}.execution_plan: plan cases are not exactly witnessed_by"


def _rule_plan_neutral(c: _Context) -> Iterable[str]:
    for loc, ob in c.obligations():
        plan = ob.get("execution_plan")
        if not isinstance(plan, Mapping):
            continue
        extra = sorted(set(plan) - _PLAN_KEYS)
        if extra:
            yield f"{loc}.execution_plan: plan names {extra}"


def _rule_ids(c: _Context) -> Iterable[str]:
    seen: set[str] = set()
    for loc, ob in c.obligations():
        if ob["id"] in seen:
            yield f"{loc}: duplicate obligation id"
        seen.add(ob["id"])


def _rule_fixture_digest(c: _Context) -> Iterable[str]:
    expected = digest(c.fixture_ir)
    for where in ("subject", "provenance"):
        if c.doc[where]["fixture_ir_digest"] != expected:
            yield f"$.{where}.fixture_ir_digest: is not the digest of the consumed fixture IR"


def _rule_closure_digest(c: _Context) -> Iterable[str]:
    expected = c.fixture_ir["subject"]["closure_digest"]
    for where in ("subject", "provenance"):
        if c.doc[where]["closure_digest"] != expected:
            yield f"$.{where}.closure_digest: differs from the consumed fixture IR closure digest"


def _rule_one_per_law(c: _Context) -> Iterable[str]:
    laws = [e["law_ref"] for e in c.laws()]
    governed: dict[str, int] = {}
    for loc, ob in c.obligations():
        refs = ob["governing_refs"]
        if len(refs) != 1 or refs[0] not in laws:
            yield f"{loc}: governing_refs is not exactly one law_index law_ref"
            continue
        governed[refs[0]] = governed.get(refs[0], 0) + 1
    for law in laws:
        if governed.get(law, 0) != 1:
            yield f"$.obligations: law {law} has {governed.get(law, 0)} obligations, not exactly one"


def _rule_witnessed_by_citing(c: _Context) -> Iterable[str]:
    laws = {e["law_ref"] for e in c.laws()}
    for loc, ob in c.obligations():
        refs = ob["governing_refs"]
        if len(refs) == 1 and refs[0] in laws:
            if list(ob["witnessed_by"]) != c.citing(refs[0]):
                yield f"{loc}: witnessed_by is not exactly the cases citing {refs[0]}, in fixture-IR order"


def _rule_derived_fields(c: _Context) -> Iterable[str]:
    by_ref = {e["law_ref"]: e for e in c.laws()}
    for loc, ob in c.obligations():
        refs = ob["governing_refs"]
        law = by_ref.get(refs[0]) if len(refs) == 1 else None
        if law is None:
            continue
        for field, source in (
            ("subject_class", "law_kind"),
            ("observable_semantics", "statement"),
            ("verification_class", "verification_class"),
        ):
            if ob[field] != law[source]:
                yield f"{loc}.{field}: is not the law's {source}"


def _rule_non_replay_unresolved(c: _Context) -> Iterable[str]:
    for loc, ob in c.obligations():
        if ob["verification_class"] == FIXTURE_REPLAY:
            continue
        if ob["disposition"] != "unresolved" or "execution_plan" in ob:
            yield f"{loc}: a {ob['verification_class']} obligation is unresolved and carries no execution plan"


def _rule_no_sut_result(c: _Context) -> Iterable[str]:
    for loc, ob in c.obligations():
        for key in _RESULT_KEYS:
            if key in ob:
                yield f"{loc}: obligation carries {key}"


def _undeclared(value: Any, descriptor: Any, path: str) -> Iterable[str]:
    if not isinstance(descriptor, Mapping):
        return
    if descriptor.get("type") == "object" and isinstance(value, Mapping):
        fields = descriptor.get("properties")
        if fields is None:
            return
        for key, child in value.items():
            if key not in fields:
                yield f"{path}.{key}: field is not declared by the conformance-IR contract"
            else:
                yield from _undeclared(child, fields[key], f"{path}.{key}")
    elif descriptor.get("type") == "array" and isinstance(value, list):
        for index, item in enumerate(value):
            yield from _undeclared(item, descriptor.get("items"), f"{path}[{index}]")


def _rule_no_law(c: _Context) -> Iterable[str]:
    # Every governing ref is a witness's source law (trace rule); no undeclared field adds meaning.
    yield from (
        d
        for d in _undeclared(c.doc, c.schema_descriptor, "$")
        if not any(f".{k}:" in d for k in _RESULT_KEYS)
    )


RULE_CHECKS: dict[str, RuleCheck] = {
    "an_absent_fixture_profile_is_recorded_as_a_typed_fixture_profile_absent_unknown_never_as_a_satisfied_requirement": _rule_profile_absent,
    "a_declared_fixture_profile_names_at_least_one_profile_ref_and_records_no_fixture_profile_absent_unknown": _rule_profile_declared,
    "there_is_exactly_one_obligation_per_law_index_entry_of_the_consumed_fixture_ir_and_its_governing_refs_are_exactly_that_law_ref": _rule_one_per_law,
    "an_obligation_is_witnessed_by_exactly_the_fixture_cases_whose_source_law_refs_cite_its_law": _rule_witnessed_by_citing,
    "an_obligation_subject_class_observable_semantics_and_verification_class_are_its_law_kind_statement_and_verification_class": _rule_derived_fields,
    "an_obligation_whose_verification_class_is_not_fixture_replay_is_unresolved_and_carries_no_execution_plan": _rule_non_replay_unresolved,
    "a_fixture_replay_obligation_whose_witnesses_are_all_executable_is_executable_whether_or_not_a_fixture_profile_is_declared": _rule_executable_regardless_of_profile,
    "every_obligation_witness_names_a_fixture_case_of_the_consumed_fixture_ir": _rule_witness_is_case,
    "every_obligation_traces_to_governing_semantics_through_a_governing_ref_shared_with_each_witness_case_source_law_refs": _rule_traces,
    "an_obligation_with_an_unresolved_witness_or_no_executable_witness_is_unresolved": _rule_unresolved_disposition,
    "an_unresolved_obligation_is_listed_in_unresolved_with_a_non_resolved_result_and_an_executable_obligation_is_not": _rule_listed,
    "an_unresolved_obligation_never_yields_a_pass_verdict": _rule_never_pass,
    "a_fixture_replay_obligation_with_witnesses_has_an_execution_plan_whose_cases_are_exactly_the_witnessed_by_cases_and_any_other_obligation_has_none": _rule_plan_cases,
    "the_execution_plan_names_no_target_technology_binding_or_runtime": _rule_plan_neutral,
    "obligation_ids_are_unique": _rule_ids,
    "subject_and_provenance_fixture_ir_digest_are_the_semantic_digest_of_the_consumed_fixture_ir": _rule_fixture_digest,
    "subject_and_provenance_closure_digest_equal_the_consumed_fixture_ir_closure_digest": _rule_closure_digest,
    "no_expected_result_is_defined_by_the_system_under_test_or_by_conformance_evidence": _rule_no_sut_result,
    "conformance_ir_adds_no_law_and_is_never_semantic_authority": _rule_no_law,
}


def _descriptor(schema: Mapping[str, Any]) -> dict[str, Any]:
    return {k: schema[k] for k in ("type", "required", "properties") if k in schema}


_PIN_RULE = "schema_pin_malformed"


def _pin_problem(schema: Mapping[str, Any]) -> list[dict[str, str]]:
    """T5-G: a pinned schema without declared semantic_rules is malformed, never shape-only."""
    rules = schema.get("semantic_rules")
    if (
        not isinstance(rules, list)
        or not rules
        or not all(isinstance(r, str) and r for r in rules)
    ):
        return [
            {
                "rule": _PIN_RULE,
                "detail": "the pinned schema declares no semantic_rules list",
            }
        ]
    return []


def conformance_ir_violations(
    doc: Any,
    schema: Mapping[str, Any],
    *,
    fixture_ir: Mapping[str, Any],
) -> list[dict[str, str]]:
    """Shape first, then every rule the schema declares."""
    pin = _pin_problem(schema)
    if pin:
        return pin
    shape = schema_violations(doc, _descriptor(schema))
    if shape:
        return [{"rule": "shape", "detail": shape[0]}]
    context = _Context(doc, fixture_ir, _descriptor(schema))
    violations: list[dict[str, str]] = []
    for rule in schema.get("semantic_rules") or []:
        check = RULE_CHECKS.get(rule)
        if check is None:
            violations.append(
                {"rule": rule, "detail": "rule is not implemented by this validator"}
            )
            continue
        violations.extend({"rule": rule, "detail": d} for d in check(context))
    return violations


def _obligation_id(law_ref: str) -> str:
    return "obl." + "".join(
        ch if ch.isalnum() or ch in "-_." else "-" for ch in law_ref
    )


def derive_conformance_ir(
    fixture_ir: Mapping[str, Any],
    *,
    authority_revision: str,
    compiler_version: str,
    profile_refs: Sequence[str] = (),
    conformance_model_ref: str = "l9.conformance-model/global@1",
) -> dict[str, Any]:
    """Stage 12: derive the conformance IR from a validated fixture IR (obligation_derivation).

    One obligation per law_index entry; nothing is authored. Every reason text names only the rule
    that made the obligation unresolved.
    """
    cases = {c["id"]: c for c in fixture_ir["fixture_cases"]}
    obligations: list[dict[str, Any]] = []
    unresolved: list[dict[str, Any]] = []
    for law in fixture_ir["law_index"]:
        witnesses = [
            c["id"]
            for c in fixture_ir["fixture_cases"]
            if law["law_ref"] in c["source_law_refs"]
        ]
        replay = law["verification_class"] == FIXTURE_REPLAY
        unresolved_why = None
        if not replay:
            unresolved_why = f"verification class {law['verification_class']} is never proven by fixture replay"
        elif must_be_unresolved([cases[w] for w in witnesses]):
            unresolved_why = (
                "no fixture case cites this law"
                if not witnesses
                else "a witness case is unresolved or none is executable"
            )
        obligation: dict[str, Any] = {
            "id": _obligation_id(law["law_ref"]),
            "subject_class": law["law_kind"],
            "governing_refs": [law["law_ref"]],
            "observable_semantics": law["statement"],
            "verification_class": law["verification_class"],
            "witnessed_by": witnesses,
            "disposition": "unresolved" if unresolved_why else "executable",
        }
        if replay and witnesses:
            obligation["execution_plan"] = {
                "mode": FIXTURE_REPLAY,
                "cases": list(witnesses),
                "isolation": "fresh_subject_per_case",
                "verdict_rule": "pass_only_when_every_witness_case_executes_and_every_assertion_holds",
            }
        obligations.append(obligation)
        if unresolved_why:
            unresolved.append(
                {
                    "obligation_ref": obligation["id"],
                    "result": "unresolved",
                    "reason": unresolved_why,
                }
            )
    subject_digest = digest(fixture_ir)
    closure = fixture_ir["subject"]["closure_digest"]
    profile = (
        {"status": "declared", "profile_refs": list(profile_refs)}
        if profile_refs
        else {"status": "absent", "profile_refs": []}
    )
    unknowns = (
        []
        if profile_refs
        else [
            {
                "id": "unk.fixture-profile",
                "kind": "fixture_profile_absent",
                "subject": fixture_ir["subject"]["product_ref"],
                "reason": "The product declares no fixture profile; no profile requirement is claimed satisfied.",
            }
        ]
    )
    return {
        "schema": CONFORMANCE_IR_SCHEMA,
        "subject": {
            "product_ref": fixture_ir["subject"]["product_ref"],
            "closure_digest": closure,
            "fixture_ir_digest": subject_digest,
        },
        "authority": {
            "authority_revision": authority_revision,
            "compilation_profile_ref": "l9.compilation/product-build@1",
            "stage": "conformance",
        },
        "fixture_profile": profile,
        "obligations": obligations,
        "unresolved": unresolved,
        "unknowns": unknowns,
        "provenance": {
            "closure_digest": closure,
            "fixture_ir_digest": subject_digest,
            "conformance_model_ref": conformance_model_ref,
            "compiler": {"compiler_version": compiler_version},
        },
    }


# ─────────────────────────────────────────────────────────────────────────────
# TEST-COGEN-R2 (DevPack TASK-005): the per-law assertion table
# ─────────────────────────────────────────────────────────────────────────────
#
# Coverage is computed from the IR, never by re-reading source documents. Every fixture_replay
# obligation is either ``asserted`` (at least one law-grounded assertion in an executable witness
# case, see :func:`.fixture_lowering.law_grounded_assertions`) or carries one typed disposition that
# names why it is not. D1_accounted counts laws with either; D1_asserted counts ``asserted`` only and
# is reported, never gated. The table is a static, compile-time view: it claims no verdict, no
# conformance pass and no mutant kill, and its class stays candidate_authority_rehearsal.

LAW_TABLE_SCHEMA = "l9.law-assertion-table/v1"
LAW_TABLE_AUTHORITY_CLASS = "candidate_authority_rehearsal"
ASSERTED = "asserted"
NOT_ASSERTED_DISPOSITIONS = frozenset(
    {
        "no_witness_case",
        "no_executable_witness_case",
        "no_law_grounded_assertion",
    }
)


class LawTableRefused(ValueError):
    """The per-law table cannot be derived or verified; ``reason`` names why."""

    def __init__(self, reason: str, detail: str) -> None:
        super().__init__(f"{reason}: {detail}")
        self.reason = reason
        self.detail = detail


def _not_asserted(
    witnesses: Sequence[str], cases: Mapping[str, Mapping[str, Any]]
) -> str:
    if not witnesses:
        return "no_witness_case"
    if not any(cases[w]["disposition"] == "executable" for w in witnesses):
        return "no_executable_witness_case"
    return "no_law_grounded_assertion"


def law_assertion_table(
    conformance_ir: Mapping[str, Any], fixture_ir: Mapping[str, Any]
) -> dict[str, Any]:
    """The per-law assertion table of one conformance IR over its fixture IR (deterministic)."""
    if conformance_ir["subject"]["fixture_ir_digest"] != digest(fixture_ir):
        raise LawTableRefused(
            "fixture_ir_mismatch",
            "the conformance IR does not consume this fixture IR",
        )
    cases = {c["id"]: c for c in fixture_ir["fixture_cases"]}
    grounded = law_grounded_assertions(fixture_ir)
    rows: list[dict[str, Any]] = []
    for obligation in conformance_ir["obligations"]:
        if obligation["verification_class"] != FIXTURE_REPLAY:
            continue
        (law_ref,) = obligation["governing_refs"]
        witnesses = list(obligation["witnessed_by"])
        assertions = [
            a for a in grounded["by_law"][law_ref] if a["case_id"] in witnesses
        ]
        rows.append(
            {
                "law_ref": law_ref,
                "obligation_ref": obligation["id"],
                "obligation_disposition": obligation["disposition"],
                "witness_cases": witnesses,
                "assertions": assertions,
                "disposition": ASSERTED
                if assertions
                else _not_asserted(witnesses, cases),
            }
        )
    total = len(rows)
    accounted = sum(
        1
        for r in rows
        if r["disposition"] == ASSERTED or r["disposition"] in NOT_ASSERTED_DISPOSITIONS
    )
    asserted = sum(1 for r in rows if r["disposition"] == ASSERTED)
    return {
        "schema": LAW_TABLE_SCHEMA,
        "authority_class": LAW_TABLE_AUTHORITY_CLASS,
        "claims": {
            "conformance_verdict": "not_claimed",
            "mutation_kill": "not_claimed",
        },
        "subject": {
            "product_ref": conformance_ir["subject"]["product_ref"],
            "closure_digest": conformance_ir["subject"]["closure_digest"],
            "fixture_ir_digest": conformance_ir["subject"]["fixture_ir_digest"],
            "conformance_ir_digest": digest(conformance_ir),
        },
        "derivation": derivation_identity(fixture_ir),
        "laws": rows,
        "ungrounded_assertions": grounded["ungrounded"],
        "zero_assertion_executable_cases": grounded["zero_assertion_executable_cases"],
        "metrics": {
            "d1_denominator": total,
            "d1_accounted": accounted,
            "d1_asserted": asserted,
            "d1_asserted_gated": False,
        },
    }


def law_assertion_table_bytes(table: Mapping[str, Any]) -> bytes:
    """Canonical bytes of a law assertion table (sorted keys, one trailing newline)."""
    return (json.dumps(table, sort_keys=True, indent=1) + "\n").encode()


def verify_law_assertion_table(
    table: Mapping[str, Any],
    conformance_ir: Mapping[str, Any],
    fixture_ir: Mapping[str, Any],
) -> None:
    """Refuse a table that is stale against, or differs from, its re-derivation."""
    stale = derivation_staleness(table.get("derivation") or {}, fixture_ir)
    if stale:
        raise LawTableRefused("stale_derivation", "; ".join(stale))
    if law_assertion_table_bytes(table) != law_assertion_table_bytes(
        law_assertion_table(conformance_ir, fixture_ir)
    ):
        raise LawTableRefused(
            "table_differs_from_derivation",
            "the table is not the derivation of its inputs",
        )

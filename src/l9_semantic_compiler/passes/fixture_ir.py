"""Compilation Stage 8 (``fixtures``): ``fixture-derivation-validator/v1`` for ``l9.fixture-ir/v1``.

The canonical shape is ``fixture_ir.schema.yaml`` (``l9.schema/fixture-ir@1``), read through the
``l9.schema-definition/v1`` interpreter; every ``semantic_rules`` entry it declares is checked by
exactly one function below. A rule the schema declares that this module does not implement is
itself a violation, so a schema amendment can never pass unchecked.

Rules fall in three groups:

* document rules, decidable from the fixture IR alone;
* correspondence rules, decided against what the consuming compilation supplies: the interface
  surface lowered from the consumed ProductManifest, the law entries of its resolved closure, and
  the product-declared harness surface. Without that evidence they fail closed;
* the runtime rule (a target or ``$observed`` path absent at evaluation is an error), proven by
  :func:`evaluate_assertion`, which the rendered conformance suite uses unchanged.

Nothing here adds law, derives an expected value from the system under test, or decides product
meaning.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from ..engine.canonical import digest
from .validate import schema_violations

FIXTURE_IR_SCHEMA = "l9.fixture-ir/v1"

RELATIONAL = frozenset({"equals", "not_equals", "greater_than", "less_than"})
OPERAND_FREE = frozenset({"is_null", "is_present", "is_absent"})
_FAULT_PHASES = ("before", "after")
_PORT_CONTROL_KINDS = frozenset({"fault_injection", "internal_setup"})


@dataclass(frozen=True)
class FixtureEvidence:
    """What the consuming compilation supplies for the correspondence rules.

    ``interface_surface`` holds ``actions``, ``problem_contract_refs``, ``setup_ports`` and
    ``forbidden_actions`` lowered from the consumed manifest. ``law_closure`` maps every law ref of
    the manifest's resolved closure to its ``{law_kind, source: {artifact, revision, digest}}``.
    ``harness_surface`` holds the product-declared ``harness_controls`` and
    ``harness_observations``; ``None`` means the product declares none.
    """

    manifest_digest: str
    interface_surface: Mapping[str, Any]
    law_closure: Mapping[str, Mapping[str, Any]]
    harness_surface: Mapping[str, Any] | None


@dataclass
class _Context:
    doc: Mapping[str, Any]
    evidence: FixtureEvidence | None
    schema_descriptor: Mapping[str, Any]
    actions: dict[str, Mapping[str, Any]] = field(default_factory=dict)
    problems: set[str] = field(default_factory=set)
    port_contracts: set[str] = field(default_factory=set)
    controls: dict[str, Mapping[str, Any]] = field(default_factory=dict)
    harness_obs: dict[str, Mapping[str, Any]] = field(default_factory=dict)
    forbidden: set[str] = field(default_factory=set)

    def __post_init__(self) -> None:
        surface = self.doc["interface_surface"]
        self.actions = {a["action_ref"]: a for a in surface["actions"]}
        self.problems = set(surface["problem_contract_refs"])
        self.port_contracts = {
            c for p in surface["setup_ports"] for c in p["contract_refs"]
        }
        self.controls = {c["control_ref"]: c for c in surface["harness_controls"]}
        self.harness_obs = {
            o["observation_ref"]: o for o in surface["harness_observations"]
        }
        self.forbidden = set(surface["forbidden_actions"])

    def cases(self) -> list[tuple[str, Mapping[str, Any]]]:
        return [
            (f"$.fixture_cases[{i}]({c['id']})", c)
            for i, c in enumerate(self.doc["fixture_cases"])
        ]

    def unresolved_index(self) -> dict[str, Mapping[str, Any]]:
        index: dict[str, Mapping[str, Any]] = {}
        for entry in self.doc["unresolved"]:
            index.setdefault(entry["case_ref"], entry)
        return index


RuleCheck = Callable[[_Context], Iterable[str]]


# ─────────────────────────────────────────────────────────────────────────────
# Helpers shared by the rules and by the rendered evaluator
# ─────────────────────────────────────────────────────────────────────────────


def value_references(value: Any) -> list[tuple[str, Any]]:
    """Every ``{"$name": ...}`` single-key mapping anywhere inside *value*."""
    found: list[tuple[str, Any]] = []
    if isinstance(value, dict):
        keys = list(value)
        if len(keys) == 1 and isinstance(keys[0], str) and keys[0].startswith("$"):
            found.append((keys[0], value[keys[0]]))
        else:
            for child in value.values():
                found.extend(value_references(child))
    elif isinstance(value, list):
        for child in value:
            found.extend(value_references(child))
    return found


def when_steps(when: Mapping[str, Any]) -> list[Mapping[str, Any]]:
    """The when operations as steps; a single when is the one step ``when``."""
    if when.get("mode") == "single":
        return [
            {
                "id": "when",
                "operation": when.get("operation"),
                "request": when.get("request"),
                **({"context": when["context"]} if "context" in when else {}),
            }
        ]
    return list(when.get("steps") or [])


_MISSING = object()


def resolve_path(value: Any, path: str) -> Any:
    """The value at a dotted *path* (``""`` is the whole value), or a missing sentinel."""
    if path == "":
        return value
    current = value
    for part in path.split("."):
        if isinstance(current, Mapping) and part in current:
            current = current[part]
        elif isinstance(current, list) and part.isdigit() and int(part) < len(current):
            current = current[int(part)]
        else:
            return _MISSING
    return current


def evaluate_assertion(
    assertion: Mapping[str, Any], recorded: Mapping[str, Any]
) -> str:
    """``pass`` | ``fail`` | ``error`` for one scalar or relational assertion over recorded results.

    ``recorded`` maps a step or observation id to its recorded result. A target path or an
    ``$observed`` path absent from the recorded result is ``error``, never ``pass``; an operand-free
    presence predicate is the only predicate that inspects absence itself.
    """
    target = assertion["target"]
    predicate = assertion["predicate"]
    if target.get("ref") not in recorded:
        return "error"
    value = resolve_path(recorded[target["ref"]], target.get("path", ""))
    if predicate == "is_absent":
        return "pass" if value is _MISSING else "fail"
    if predicate == "is_present":
        return "fail" if value is _MISSING else "pass"
    if value is _MISSING:
        return "error"
    if predicate == "is_null":
        return "pass" if value is None else "fail"
    operand = assertion.get("operand")
    refs = value_references(operand)
    if refs:
        name, ref = refs[0]
        if name != "$observed" or not isinstance(ref, Mapping):
            return "error"
        step = ref.get("step")
        source = (
            recorded[step] if isinstance(step, str) and step in recorded else _MISSING
        )
        operand = (
            _MISSING
            if source is _MISSING
            else resolve_path(source, ref.get("path", ""))
        )
        if operand is _MISSING:
            return "error"
    try:
        if predicate == "equals":
            held = value == operand
        elif predicate == "not_equals":
            held = value != operand
        elif predicate == "greater_than":
            held = value > operand
        elif predicate == "less_than":
            held = value < operand
        elif predicate == "includes":
            held = operand in value
        elif predicate == "excludes":
            held = operand not in value
        else:
            return "error"
    except TypeError:
        return "error"
    return "pass" if held else "fail"


# ─────────────────────────────────────────────────────────────────────────────
# Document rules
# ─────────────────────────────────────────────────────────────────────────────


def _rule_law_resolves(c: _Context) -> Iterable[str]:
    indexed = {e["law_ref"] for e in c.doc["law_index"]}
    for loc, case in c.cases():
        for ref in case["source_law_refs"]:
            if ref not in indexed:
                yield f"{loc}.source_law_refs: {ref} resolves to no law_index entry"


def _rule_law_unique(c: _Context) -> Iterable[str]:
    refs = [e["law_ref"] for e in c.doc["law_index"]]
    for ref in sorted({r for r in refs if refs.count(r) > 1}):
        yield f"$.law_index: duplicate law_ref {ref}"


def _rule_law_digest(c: _Context) -> Iterable[str]:
    if c.doc["provenance"]["law_index_digest"] != digest(c.doc["law_index"]):
        yield "$.provenance.law_index_digest: is not the digest of law_index"


def _rule_case_law(c: _Context) -> Iterable[str]:
    for loc, case in c.cases():
        laws = set(case["source_law_refs"])
        for a in case["expect"]["assertions"]:
            if a["law_ref"] not in laws:
                yield f"{loc}.expect.{a['id']}: law_ref {a['law_ref']} is not a source_law_ref of the case"


def _rule_single(c: _Context) -> Iterable[str]:
    for loc, case in c.cases():
        when = case["when"]
        if when["mode"] == "single" and (
            "operation" not in when or "request" not in when or "steps" in when
        ):
            yield f"{loc}.when: a single when needs operation and request and no steps"


def _rule_group(c: _Context) -> Iterable[str]:
    for loc, case in c.cases():
        when = case["when"]
        if when["mode"] == "single":
            continue
        minimum = 2 if when["mode"] == "parallel" else 1
        if (
            "operation" in when
            or "request" in when
            or len(when.get("steps") or []) < minimum
        ):
            yield f"{loc}.when: a {when['mode']} when needs >= {minimum} steps and no top-level operation"


def _rule_when_and_setup_actions(c: _Context) -> Iterable[str]:
    for loc, case in c.cases():
        for s in case["given"]["steps"]:
            if s["kind"] == "interface_action" and s["operation"] not in c.actions:
                yield f"{loc}.given.{s['id']}: {s['operation']} is not an interface action"
        for s in when_steps(case["when"]):
            if s.get("operation") not in c.actions:
                yield f"{loc}.when.{s.get('id')}: {s.get('operation')} is not an interface action"


def _rule_port_fixture(c: _Context) -> Iterable[str]:
    for loc, case in c.cases():
        for s in case["given"]["steps"]:
            if s["kind"] == "port_fixture" and s["operation"] not in c.port_contracts:
                yield f"{loc}.given.{s['id']}: {s['operation']} is not a setup-port contract"


def _rule_read_observation(c: _Context) -> Iterable[str]:
    for loc, case in c.cases():
        for o in case["expect"]["observations"]:
            if o["kind"] != "interface_action":
                continue
            action = c.actions.get(o["operation"])
            if action is None or action["effect_class"] != "read_observation":
                yield f"{loc}.expect.{o['id']}: {o['operation']} is not a read_observation action"


def _rule_harness_observation(c: _Context) -> Iterable[str]:
    for loc, case in c.cases():
        for o in case["expect"]["observations"]:
            if (
                o["kind"] == "harness_observation"
                and o["operation"] not in c.harness_obs
            ):
                yield f"{loc}.expect.{o['id']}: {o['operation']} is not a declared harness observation"


def _rule_harness_control(c: _Context) -> Iterable[str]:
    for loc, case in c.cases():
        for s in case["given"]["steps"]:
            if s["kind"] == "harness_control" and s["operation"] not in c.controls:
                yield f"{loc}.given.{s['id']}: {s['operation']} is not a declared harness control"


def _rule_fault(c: _Context) -> Iterable[str]:
    for ref, control in c.controls.items():
        if control["kind"] == "fault_injection" and not control.get("target_port_ref"):
            yield f"$.interface_surface.harness_controls({ref}): fault injection names no target_port_ref"
    for loc, case in c.cases():
        for s in case["given"]["steps"]:
            step_control = (
                c.controls.get(s["operation"])
                if s["kind"] == "harness_control"
                else None
            )
            if step_control is None or step_control["kind"] != "fault_injection":
                continue
            req = s["request"]
            if not (
                set(req) == {"port_method", "code", "after_effect"}
                and isinstance(req.get("port_method"), str)
                and isinstance(req.get("code"), str)
                and req.get("after_effect") in _FAULT_PHASES
            ):
                yield f"{loc}.given.{s['id']}: a fault request is {{port_method, code, after_effect: before | after}}"


def _rule_port_controls(c: _Context) -> Iterable[str]:
    for ref, control in c.controls.items():
        if (
            control.get("target_port_ref")
            and control["kind"] not in _PORT_CONTROL_KINDS
        ):
            yield f"$.interface_surface.harness_controls({ref}): a {control['kind']} control names a target port"


def _rule_context(c: _Context) -> Iterable[str]:
    for loc, case in c.cases():
        when = case["when"]
        holders = (
            [
                (f"given.{s['id']}", s, s["kind"] == "interface_action")
                for s in case["given"]["steps"]
            ]
            + [("when", when, True)]
            + [(f"when.{w.get('id')}", w, True) for w in when.get("steps") or []]
        )
        for where, holder, gate_action in holders:
            if "context" not in holder:
                continue
            ctx = holder["context"]
            if not gate_action:
                yield f"{loc}.{where}: context on a step that is not a Gate action"
            if value_references(ctx):
                yield f"{loc}.{where}.context: a context value is a reference, not a literal"
            budget = ctx.get("budget_ms")
            if "budget_ms" in ctx and not (
                isinstance(budget, int) and not isinstance(budget, bool) and budget >= 0
            ):
                yield f"{loc}.{where}.context.budget_ms: {budget!r} is not a non-negative integer"


def _rule_forbidden(c: _Context) -> Iterable[str]:
    for ref in sorted(c.forbidden & set(c.actions)):
        yield f"$.interface_surface: forbidden action {ref} is an interface action"
    for loc, case in c.cases():
        used = (
            [s["operation"] for s in case["given"]["steps"]]
            + [w.get("operation") for w in when_steps(case["when"])]
            + [o["operation"] for o in case["expect"]["observations"]]
        )
        for op in used:
            if op in c.forbidden:
                yield f"{loc}: forbidden action {op} names an operation"


def _rule_targets(c: _Context) -> Iterable[str]:
    for loc, case in c.cases():
        wsteps = when_steps(case["when"])
        when_ids = {s.get("id") for s in wsteps}
        given_ids = {s["id"] for s in case["given"]["steps"]}
        obs_ids = {o["id"] for o in case["expect"]["observations"]}
        for a in case["expect"]["assertions"]:
            kind, ref = a["target"]["kind"], a["target"].get("ref")
            if kind == "step" and ref not in when_ids:
                note = " (a given step)" if ref in given_ids else ""
                yield f"{loc}.expect.{a['id']}: step target {ref!r} is not a when step{note}"
            elif kind == "observation" and ref not in obs_ids:
                yield f"{loc}.expect.{a['id']}: observation target {ref!r} is not declared"
            elif kind == "group" and case["when"]["mode"] == "single":
                yield f"{loc}.expect.{a['id']}: a group target in a single when"


def _rule_group_predicates(c: _Context) -> Iterable[str]:
    for loc, case in c.cases():
        for a in case["expect"]["assertions"]:
            kind, pred = a["target"]["kind"], a["predicate"]
            if (pred == "count_where") != (kind == "group"):
                yield f"{loc}.expect.{a['id']}: predicate {pred} on a {kind} target"
            operand = a.get("operand")
            if pred == "count_where" and not (
                isinstance(operand, dict)
                and set(operand) == {"path", "equals", "count"}
                and isinstance(operand.get("count"), int)
                and not isinstance(operand.get("count"), bool)
            ):
                yield f"{loc}.expect.{a['id']}: a count_where operand is {{path, equals, count}}"


def _rule_result_contract(c: _Context) -> Iterable[str]:
    for loc, case in c.cases():
        wsteps = when_steps(case["when"])
        observations = case["expect"]["observations"]
        for a in case["expect"]["assertions"]:
            if a["predicate"] != "result_contract_is":
                continue
            kind, ref = a["target"]["kind"], a["target"].get("ref")
            allowed = set(c.problems)
            if kind == "step":
                op = next(
                    (s.get("operation") for s in wsteps if s.get("id") == ref), None
                )
                if op in c.actions:
                    allowed.add(c.actions[op]["result_contract_ref"])
            elif kind == "observation":
                op = next(
                    (o["operation"] for o in observations if o["id"] == ref), None
                )
                if op in c.actions:
                    allowed.add(c.actions[op]["result_contract_ref"])
                if op in c.harness_obs:
                    allowed.add(c.harness_obs[op]["result_contract_ref"])
            if a.get("operand") not in allowed:
                yield f"{loc}.expect.{a['id']}: {a.get('operand')!r} is not the target's result or a problem contract"


def _rule_no_sut_expectation(c: _Context) -> Iterable[str]:
    for loc, case in c.cases():
        for a in case["expect"]["assertions"]:
            if a["predicate"] in OPERAND_FREE and "operand" in a:
                yield f"{loc}.expect.{a['id']}: {a['predicate']} takes no operand"
            for name, _ in value_references(a.get("operand")):
                if name != "$observed":
                    yield f"{loc}.expect.{a['id']}: operand uses {name}; expected values are literals or $observed"


def _rule_observed(c: _Context) -> Iterable[str]:
    for loc, case in c.cases():
        wsteps = when_steps(case["when"])
        known = (
            {s["id"] for s in case["given"]["steps"]}
            | {s.get("id") for s in wsteps}
            | {o["id"] for o in case["expect"]["observations"]}
        )
        for a in case["expect"]["assertions"]:
            target = a["target"]
            for name, ref in value_references(a.get("operand")):
                if name != "$observed":
                    continue
                if a["predicate"] not in RELATIONAL or target["kind"] == "group":
                    yield f"{loc}.expect.{a['id']}: $observed in a non-relational predicate {a['predicate']}"
                elif not isinstance(ref, dict) or ref.get("step") not in known:
                    yield f"{loc}.expect.{a['id']}: $observed {ref!r} names no step or observation"
                elif ref.get("step") == target.get("ref") and ref.get(
                    "path", ""
                ) == target.get("path", ""):
                    yield f"{loc}.expect.{a['id']}: $observed names the assertion's own target value"


def _from_refs(holder: Mapping[str, Any]) -> list[Any]:
    return [
        ref for name, ref in value_references(holder.get("request")) if name == "$from"
    ]


def _rule_from_order(c: _Context) -> Iterable[str]:
    for loc, case in c.cases():
        when = case["when"]
        visible: set[Any] = set()
        for s in case["given"]["steps"]:
            for ref in _from_refs(s):
                if not isinstance(ref, dict) or ref.get("step") not in visible:
                    yield f"{loc}.given.{s['id']}: $from {ref!r} is not an earlier step"
            visible.add(s["id"])
        before_group = set(visible)
        wsteps = when_steps(when)
        for s in wsteps:
            allowed = before_group if when["mode"] == "parallel" else visible
            for ref in _from_refs(s):
                if not isinstance(ref, dict) or ref.get("step") not in allowed:
                    yield f"{loc}.when.{s.get('id')}: $from {ref!r} is not an earlier step"
            if when["mode"] != "parallel":
                visible.add(s.get("id"))
        after = visible | {s.get("id") for s in wsteps}
        for o in case["expect"]["observations"]:
            for ref in _from_refs(o):
                if not isinstance(ref, dict) or ref.get("step") not in after:
                    yield f"{loc}.expect.{o['id']}: $from {ref!r} is not an earlier step"


def _rule_from_controls(c: _Context) -> Iterable[str]:
    for loc, case in c.cases():
        opaque = {
            s["id"]
            for s in case["given"]["steps"]
            if s["kind"] == "harness_control"
            and not (c.controls.get(s["operation"]) or {}).get("result_contract_ref")
        }
        opaque |= {
            o["id"]
            for o in case["expect"]["observations"]
            if o["kind"] == "harness_observation"
        }
        holders = (
            list(case["given"]["steps"])
            + when_steps(case["when"])
            + list(case["expect"]["observations"])
        )
        for holder in holders:
            for ref in _from_refs(holder):
                if isinstance(ref, dict) and ref.get("step") in opaque:
                    yield f"{loc}.{holder.get('id')}: $from names {ref.get('step')}, which has no contract-typed result"


def _rule_ids(c: _Context) -> Iterable[str]:
    seen: set[str] = set()
    for loc, case in c.cases():
        if case["id"] in seen:
            yield f"{loc}: duplicate case id"
        seen.add(case["id"])
        ids = (
            [s["id"] for s in case["given"]["steps"]]
            + [s.get("id") for s in when_steps(case["when"])]
            + [o["id"] for o in case["expect"]["observations"]]
        )
        if len(ids) != len(set(ids)):
            yield f"{loc}: duplicate step or observation id"
        assertion_ids = [a["id"] for a in case["expect"]["assertions"]]
        if len(assertion_ids) != len(set(assertion_ids)):
            yield f"{loc}: duplicate assertion id"


def _rule_unresolved(c: _Context) -> Iterable[str]:
    index = c.unresolved_index()
    case_ids = {case["id"] for _, case in c.cases()}
    for loc, case in c.cases():
        if case["disposition"] != "unresolved":
            continue
        entry = index.get(case["id"])
        if entry is None or entry["result"] == "resolved" or not case.get("blocked_by"):
            yield f"{loc}: an unresolved case must be listed in unresolved and name blocked_by"
    for ref in index:
        if ref not in case_ids:
            yield f"$.unresolved: case_ref {ref} names no fixture case"


def _rule_executable(c: _Context) -> Iterable[str]:
    index = c.unresolved_index()
    for loc, case in c.cases():
        if case["disposition"] == "executable" and (
            case.get("blocked_by") or case["id"] in index
        ):
            yield f"{loc}: an executable case has blocked_by or is listed in unresolved"


def _rule_manifest_digest_equal(c: _Context) -> Iterable[str]:
    if c.doc["subject"]["manifest_digest"] != c.doc["provenance"]["manifest_digest"]:
        yield "$.provenance.manifest_digest: differs from subject.manifest_digest"


def _rule_evaluated(c: _Context) -> Iterable[str]:
    # Proven by evaluate_assertion, which the rendered suite applies; nothing in the document
    # can violate it, and the shape already requires every assertion's target.
    return ()


# ─────────────────────────────────────────────────────────────────────────────
# Correspondence rules (decided against the consuming compilation's evidence)
# ─────────────────────────────────────────────────────────────────────────────


def _no_evidence(c: _Context, what: str) -> Iterable[str]:
    yield f"{what} cannot be decided: no consumed-manifest evidence was supplied"


def _rule_law_closure(c: _Context) -> Iterable[str]:
    if c.evidence is None:
        yield from _no_evidence(c, "law_index closure")
        return
    for entry in c.doc["law_index"]:
        known = c.evidence.law_closure.get(entry["law_ref"])
        if known is None:
            yield f"$.law_index({entry['law_ref']}): not in the consumed manifest's resolved closure"
        elif (
            known.get("law_kind") != entry["law_kind"]
            or known.get("source") != entry["source"]
        ):
            yield f"$.law_index({entry['law_ref']}): kind, revision or digest differs from the resolved closure"


_LOWERED_SURFACE_KEYS = (
    "actions",
    "problem_contract_refs",
    "setup_ports",
    "forbidden_actions",
)


def _rule_surface_lowered(c: _Context) -> Iterable[str]:
    if c.evidence is None:
        yield from _no_evidence(c, "interface surface")
        return
    surface = c.doc["interface_surface"]
    for key in _LOWERED_SURFACE_KEYS:
        if surface.get(key) != c.evidence.interface_surface.get(key):
            yield f"$.interface_surface.{key}: is not exactly lowered from the consumed manifest"
    if c.doc["subject"]["manifest_digest"] != c.evidence.manifest_digest:
        yield "$.subject.manifest_digest: is not the consumed manifest's digest"


def _rule_harness_surface(c: _Context) -> Iterable[str]:
    if c.evidence is None:
        yield from _no_evidence(c, "harness surface")
        return
    declared = c.evidence.harness_surface or {}
    surface = c.doc["interface_surface"]
    for key in ("harness_controls", "harness_observations"):
        if surface.get(key) != list(declared.get(key) or []):
            yield f"$.interface_surface.{key}: is not exactly the product-declared harness surface"


def _undeclared(value: Any, descriptor: Any, path: str) -> Iterable[str]:
    if not isinstance(descriptor, Mapping):
        return
    if descriptor.get("type") == "object" and isinstance(value, Mapping):
        fields = descriptor.get("properties")
        if fields is None:
            return  # an open object (a request, a precondition) carries data, not IR fields
        for key, child in value.items():
            if key not in fields:
                yield f"{path}.{key}: field is not declared by the fixture-IR contract"
            else:
                yield from _undeclared(child, fields[key], f"{path}.{key}")
    elif descriptor.get("type") == "array" and isinstance(value, list):
        for index, item in enumerate(value):
            yield from _undeclared(item, descriptor.get("items"), f"{path}[{index}]")


def _rule_no_law(c: _Context) -> Iterable[str]:
    # Adds no law: every law it cites is a closure entry (law rules above) and it carries no
    # field the contract does not declare.
    yield from _undeclared(c.doc, c.schema_descriptor, "$")


RULE_CHECKS: dict[str, RuleCheck] = {
    "every_source_law_ref_resolves_to_exactly_one_law_index_entry_with_source_provenance": _rule_law_resolves,
    "law_index_refs_are_unique": _rule_law_unique,
    "provenance_law_index_digest_is_the_semantic_digest_of_law_index": _rule_law_digest,
    "every_law_index_entry_resolves_in_the_consumed_manifest_resolved_closure_at_its_recorded_revision_and_digest": _rule_law_closure,
    "every_fixture_case_cites_at_least_one_source_law_and_every_assertion_law_ref_is_one_of_the_case_source_law_refs": _rule_case_law,
    "a_single_when_names_exactly_one_operation_and_request_and_no_steps": _rule_single,
    "a_sequence_when_names_at_least_one_step_and_a_parallel_when_names_at_least_two_steps_and_neither_names_a_top_level_operation": _rule_group,
    "every_when_operation_and_every_interface_action_setup_operation_is_an_interface_surface_action": _rule_when_and_setup_actions,
    "every_port_fixture_setup_operation_is_a_contract_ref_of_a_declared_setup_port": _rule_port_fixture,
    "every_interface_action_observation_is_an_interface_surface_action_whose_effect_class_is_read_observation": _rule_read_observation,
    "every_harness_observation_names_a_declared_harness_observation": _rule_harness_observation,
    "every_harness_control_step_names_a_declared_harness_control": _rule_harness_control,
    "a_fault_injection_control_declares_a_target_port_ref_and_its_step_request_names_port_method_code_and_after_effect_before_or_after": _rule_fault,
    "only_fault_injection_and_internal_setup_controls_name_a_target_port_and_no_harness_control_writes_system_under_test_state_otherwise": _rule_port_controls,
    "invocation_context_values_are_fixture_literals_never_results_and_budget_ms_is_a_non_negative_integer": _rule_context,
    "no_forbidden_action_is_an_interface_surface_action_or_names_any_step_or_observation_operation": _rule_forbidden,
    "every_assertion_targets_a_when_step_the_when_group_or_a_declared_observation_and_never_a_given_step": _rule_targets,
    "count_where_targets_only_a_when_group_and_scalar_predicates_never_target_a_group": _rule_group_predicates,
    "result_contract_is_names_the_target_action_result_contract_or_a_declared_problem_contract": _rule_result_contract,
    "no_expected_value_derives_from_the_system_under_test": _rule_no_sut_expectation,
    "an_observed_operand_appears_only_in_a_relational_predicate_and_never_names_its_own_target_value": _rule_observed,
    "a_from_reference_names_only_an_earlier_step_of_the_same_case_and_never_a_step_of_its_own_parallel_group": _rule_from_order,
    "a_from_reference_names_a_harness_control_step_only_when_that_control_declares_a_result_contract_and_never_names_a_harness_observation": _rule_from_controls,
    "an_observed_operand_or_target_path_absent_at_evaluation_makes_the_assertion_an_error_never_a_pass": _rule_evaluated,
    "step_observation_assertion_and_case_ids_are_unique_within_their_scope": _rule_ids,
    "an_unresolved_case_is_listed_in_unresolved_with_a_non_resolved_result_and_names_what_blocks_it": _rule_unresolved,
    "an_executable_case_has_no_blocked_by_and_is_not_listed_in_unresolved": _rule_executable,
    "subject_and_provenance_manifest_digest_are_equal": _rule_manifest_digest_equal,
    "interface_surface_actions_problem_contracts_and_setup_ports_are_exactly_lowered_from_the_consumed_manifest": _rule_surface_lowered,
    "harness_controls_and_harness_observations_are_exactly_the_product_declared_harness_surface_named_by_the_topology_harness_surface_ref": _rule_harness_surface,
    "fixture_ir_adds_no_law_and_is_never_semantic_authority": _rule_no_law,
}

CORRESPONDENCE_RULES = frozenset(
    {
        "every_law_index_entry_resolves_in_the_consumed_manifest_resolved_closure_at_its_recorded_revision_and_digest",
        "interface_surface_actions_problem_contracts_and_setup_ports_are_exactly_lowered_from_the_consumed_manifest",
        "harness_controls_and_harness_observations_are_exactly_the_product_declared_harness_surface_named_by_the_topology_harness_surface_ref",
    }
)


def _descriptor(schema: Mapping[str, Any]) -> dict[str, Any]:
    return {k: schema[k] for k in ("type", "required", "properties") if k in schema}


def fixture_ir_violations(
    doc: Any,
    schema: Mapping[str, Any],
    *,
    evidence: FixtureEvidence | None,
    rules: Sequence[str] | None = None,
) -> list[dict[str, str]]:
    """Shape first (rules presuppose it), then every declared rule (or the given subset)."""
    shape = schema_violations(doc, _descriptor(schema))
    if shape:
        return [{"rule": "shape", "detail": shape[0]}]
    context = _Context(doc, evidence, _descriptor(schema))
    declared = list(schema.get("semantic_rules") or [])
    violations: list[dict[str, str]] = []
    for rule in declared if rules is None else rules:
        check = RULE_CHECKS.get(rule)
        if check is None or rule not in declared:
            violations.append(
                {"rule": rule, "detail": "rule is not implemented by this validator"}
            )
            continue
        violations.extend({"rule": rule, "detail": d} for d in check(context))
    return violations

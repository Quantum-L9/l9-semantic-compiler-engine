"""Workflow lowering: an admitted WorkflowSpec -> a compiler-internal pass-pipeline / state IR.

Status of the result. ``l9.semantic-compiler.internal/workflow-lowering/v1`` is a
COMPILER-INTERNAL intermediate. It is not a Foundation artifact, has no admitted schema and is
never semantic authority. :func:`publish_lowered_workflow` therefore always refuses
(``UnlicensedWorkflowProjection``): emitting the lowered form into a published artifact needs a
Foundation-admitted schema that does not exist. The function exists so that a caller cannot
publish this form by accident.

What the admitted authority fixes, and what it does not. ``l9.schema/workflow-spec@1`` requires
the sections and ``state_machine.{initial_state, terminal_states, states}``; it gives ``passes``
only the type ``array`` and ``transitions`` only the type ``object``. ``l9.workflow-calculus/
global@1`` fixes the primitives: a step has ``id, operation, preconditions, inputs, outputs``, a
transition has ``from, to, guard``, a result is ``success | failed | blocked | unknown``, and under
ordered composition a successor may consume only admitted predecessor outputs. Neither defines the
pass item fields. This pass reads the field spellings that the Foundation's own WorkflowSpec
witness and the in-repository specs use (``ordinal``, ``id``, ``from_state``, ``to_state``,
``success_transition``, ``consumes``, ``produces``, ``failure_conditions``, ``block_conditions``,
``conditions[{when, transition}]``, transition entries ``{from, to, guard | when}``, the
``any_nonterminal_state`` source selector, ``failure_semantics.outcomes``) as STRUCTURE only. It
attaches no meaning beyond the calculus primitives, and what it cannot read structurally it
records as a residual obligation rather than interpreting.

What is lowered (derivable from structure):

* the declared states, the initial state and the terminal classes;
* passes in strict ordinal order, each with its declared input and output names, the binding of
  every input (an earlier pass output, a declared workflow input, or unbound), its state edge, its
  success target and its declared non-success signals;
* the legal transition set: pass edges, pass completion edges, branch edges and every declared
  ``{from, to, guard}`` transition, with selectors expanded over the declared states, and the
  declared states that this set does not reach from the initial state (reported, not refused:
  a state may be reachable only through a rule that is prose);
* the terminal outcome classes and the declared outcome set as a closed enumeration.

What is residual (never fabricated). Each is one entry of ``residual_obligations``:

* ``pass_body`` - one typed seam per pass: declared inputs, outputs and signals. No behavior
  contract is admitted, so no body is produced; every pass field this pass does not lower is bound
  to the seam by digest so that nothing is dropped silently.
* ``guard_predicate`` - a declared guard is a name or prose; its truth is not derivable. Every
  other key of its transition is bound to it by digest. ``passes/decided_guard.py`` discharges the
  ones whose transition names the behavior that decides them.
* ``signal_routing`` - a declared failure or block signal that no declared transition carries out of
  the state its pass runs in. A pass that declares no states keeps the obligation.
* ``input_binding`` - a consumed name that is neither a predecessor output nor a declared input.
* ``pass_state_binding`` - a pass that declares no ``from_state`` / ``to_state``.
* ``transition_rule`` - a ``transitions`` entry that is prose or otherwise not ``{from, to, guard}``.
* ``outcome_classifier`` - which declared outcome a run yields.

Everything else the document states is named, not interpreted: ``sections_not_covered`` lists the
path of every declaration outside passes and transitions that this pass does not read, so the
residual obligations never read as an account of the whole WorkflowSpec.

Refusals are typed compiler errors. A spec that declares an unknown state, an edge out of a
terminal state, an unresolvable or state-inconsistent ``success_transition``, a duplicate pass or
a non-increasing ordinal is refused (``WorkflowLoweringRefused``); nothing is repaired or
defaulted. A declaration this pass must bind by digest but that has no canonical JSON form (an
unquoted YAML date, a set) is refused as well, naming the field: a digest over a spelling chosen
here would bind bytes the document does not state. The same value in a section that is not covered
is never digested and changes nothing.

:func:`advance` and :func:`drive` are the reference semantics of the control-flow skeleton that an
emitter may later produce from this IR: sequence the passes, admit only lowered transitions, refuse
every other one, carry the declared outcome, and call each body only through its seam. They emit
nothing and contain no pass logic.

The pass is generic: it names no product, workflow, state or pass.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator, Mapping, Sequence
from typing import Any, NoReturn

from ..engine.canonical import canonical_json, digest
from ..engine.errors import (
    AmbiguousSemantics,
    InvalidSpec,
    LoweringUnavailable,
    UnsatisfiedPrecondition,
)
from .implementation import UNRESOLVED_RESULTS
from .parse import require_canonical_values
from .validate import WORKFLOW_SPEC_SCHEMA_REF, validate_seed

WORKFLOW_SPEC_SCHEMA = "l9.workflow-spec/v1"
WORKFLOW_LOWERING_SCHEMA = "l9.semantic-compiler.internal/workflow-lowering/v1"
WORKFLOW_LOWERING_STATUS = "compiler_internal_not_admitted"
STAGE = "workflow_lowering"
# l9.workflow-calculus/global@1 ``result.values``: the one success value.
SUCCESS = "success"
# Source selector used by the Foundation's WorkflowSpec witness for global transitions.
ANY_NONTERMINAL_STATE = "any_nonterminal_state"
# Transition field and lowered guard kind of a guard a behavior decides (``passes/decided_guard.py``).
DECIDED_BY = "decided_by"
DECIDED_GUARD = "decided_by_behavior"
# l9.resolution-model/global@1 ``result_domain``; a declared outcome set that cites this model
# may not name a value outside it.
RESOLUTION_MODEL_REF = "l9.resolution-model/global@1"
RESOLUTION_RESULT_DOMAIN = ("resolved", *UNRESOLVED_RESULTS)
RESIDUAL_KINDS = (
    "guard_predicate",
    "input_binding",
    "outcome_classifier",
    "pass_body",
    "pass_state_binding",
    "signal_routing",
    "transition_rule",
)
UNLICENSED_PROJECTION = "unlicensed_projection"
FOUNDATION_OBLIGATION = (
    "no Foundation-admitted schema or behavior contract licenses a published lowered "
    "WorkflowSpec (state-transition / pass-pipeline IR); l9.schema/workflow-spec@1 does not "
    "define pass or transition item structure"
)

# Pass fields this pass reads structurally. Every other pass field is bound to the body seam by
# digest and stays the body's residual obligation.
_LOWERED_PASS_KEYS = frozenset(
    {
        "ordinal",
        "id",
        "name",
        "operation",
        "from_state",
        "to_state",
        "consumes",
        "produces",
        "success_transition",
        "failure_conditions",
        "block_conditions",
        "conditions",
    }
)

# What is read outside passes and transitions; every other declaration is named as not covered.
_READ_SECTIONS = frozenset(
    {
        "schema",
        "workflow",
        "inputs",
        "state_machine",
        "passes",
        "transitions",
        "failure_semantics",
    }
)
_READ_WORKFLOW_KEYS = frozenset({"id", "version", "calculus_ref"})
_READ_MACHINE_KEYS = frozenset({"initial_state", "terminal_states", "states"})
_READ_FAILURE_KEYS = frozenset({"outcomes", "resolution_model_ref"})

PassBody = Callable[[Mapping[str, Any]], tuple[str, Mapping[str, Any]]]
OutcomeClassifier = Callable[[Mapping[str, Any]], str]


class WorkflowLoweringRefused(InvalidSpec):
    """The WorkflowSpec declares structure that cannot be lowered without inventing meaning."""


class IllegalWorkflowTransition(UnsatisfiedPrecondition):
    """A transition, signal or outcome that the lowered workflow does not declare."""


class ResidualSeamUnsatisfied(LoweringUnavailable):
    """A residual seam was needed and nothing was bound to it."""


class UnlicensedWorkflowProjection(LoweringUnavailable):
    """Publication of the internal lowered form was requested; no admitted schema licenses it."""


def _refuse(rule: str, message: str, **diagnostics: Any) -> NoReturn:
    raise WorkflowLoweringRefused(
        f"WorkflowSpec cannot be lowered: {message}",
        diagnostics={
            "rule": rule,
            "schema_ref": WORKFLOW_SPEC_SCHEMA_REF,
            **diagnostics,
        },
        pass_ref=STAGE,
    )


def _illegal(rule: str, message: str, **diagnostics: Any) -> NoReturn:
    raise IllegalWorkflowTransition(
        message, diagnostics={"rule": rule, **diagnostics}, pass_ref=STAGE
    )


def _canonical(value: Any, field: str) -> Any:
    """*value* unchanged, or a typed refusal naming *field* when it has no canonical JSON form."""
    try:
        require_canonical_values({field: value} if field else value)
        canonical_json(value)
    # A self-referential alias or a lone surrogate.
    except (RecursionError, ValueError) as exc:
        _refuse(
            "no_canonical_form",
            f"{field or 'the document'} has no canonical JSON form ({type(exc).__name__})",
            field=field,
        )
    return value


def _name(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        _refuse("name_shape", f"{field} is not a non-blank string", field=field)
    return _canonical(value, field)


def _names(value: Any, field: str) -> list[str]:
    if value is None:
        return []
    if not isinstance(value, list):
        _refuse("list_shape", f"{field} is not a list of names", field=field)
    names = [_name(item, f"{field}[{i}]") for i, item in enumerate(value)]
    if len(set(names)) != len(names):
        _refuse("duplicate_name", f"{field} repeats a name", field=field)
    return names


def _states(machine: Mapping[str, Any]) -> tuple[list[dict[str, Any]], dict[str, str]]:
    """The declared states in declaration order, and each terminal state's declared class."""
    declared = machine["states"]
    if not isinstance(declared, Mapping) or not declared:
        _refuse(
            "states_shape",
            "state_machine.states is not a non-empty mapping of state id to declaration",
            field="state_machine.states",
        )
    ids = [_name(key, "state_machine.states key") for key in declared]
    terminal = machine["terminal_states"]
    if not isinstance(terminal, Mapping):
        _refuse(
            "terminal_states_shape",
            "state_machine.terminal_states is not a mapping of class to states",
            field="state_machine.terminal_states",
        )
    terminal_class: dict[str, str] = {}
    for cls in terminal:
        field = f"state_machine.terminal_states.{cls}"
        for state in _names(terminal[cls], field):
            if state not in declared:
                _refuse(
                    "unknown_state",
                    f"{field} names undeclared state {state!r}",
                    field=field,
                    state=state,
                )
            if state in terminal_class:
                _refuse(
                    "terminal_class_conflict",
                    f"state {state!r} is declared terminal in two classes",
                    field=field,
                    state=state,
                )
            terminal_class[state] = str(cls)
    initial = _name(machine["initial_state"], "state_machine.initial_state")
    if initial not in declared:
        _refuse(
            "unknown_state",
            f"state_machine.initial_state names undeclared state {initial!r}",
            field="state_machine.initial_state",
            state=initial,
        )
    states = []
    for state in ids:
        entry = declared[state]
        states.append(
            {
                "id": state,
                "class": _canonical(
                    entry.get("class"), f"state_machine.states.{state}.class"
                )
                if isinstance(entry, Mapping)
                else None,
                "initial": state == initial,
                "terminal_class": terminal_class.get(state),
            }
        )
    return states, terminal_class


def _is_name_list(value: Any) -> bool:
    return isinstance(value, list) and all(isinstance(item, str) for item in value)


def _workflow_inputs(document: Mapping[str, Any]) -> list[dict[str, str]]:
    """Declared workflow input names with their section, in declaration order."""
    found: list[dict[str, str]] = []
    seen: set[str] = set()
    for section, body in document["inputs"].items():
        if isinstance(body, Mapping):
            names = [str(key) for key in body]
        elif _is_name_list(body):
            names = list(body)
        else:
            continue
        for name in names:
            if name in seen:
                _refuse(
                    "duplicate_name",
                    f"workflow input {name!r} is declared in two sections",
                    field=f"inputs.{section}",
                )
            seen.add(name)
            found.append({"name": name, "section": str(section)})
    return found


def _sections_not_covered(document: Mapping[str, Any]) -> list[str]:
    """The path of every declaration outside passes and transitions that is not read here.

    A pass or transition key that is not read is bound by digest to its residual obligation instead.
    """
    found: list[str] = []

    def unread(body: Any, prefix: str, read: frozenset[str]) -> None:
        if isinstance(body, Mapping):
            found.extend(f"{prefix}.{key}" for key in body if key not in read)
        elif body is not None:
            found.append(prefix)

    found.extend(str(key) for key in document if key not in _READ_SECTIONS)
    machine = document["state_machine"]
    unread(document["workflow"], "workflow", _READ_WORKFLOW_KEYS)
    unread(machine, "state_machine", _READ_MACHINE_KEYS)
    for state, entry in machine["states"].items():
        unread(entry, f"state_machine.states.{state}", frozenset({"class"}))
    unread(document["failure_semantics"], "failure_semantics", _READ_FAILURE_KEYS)
    for section, body in document["inputs"].items():
        if isinstance(body, Mapping):
            found.extend(
                f"inputs.{section}.{name}"
                for name in body
                if body[name] not in (None, {})
            )
        elif body is not None and not _is_name_list(body):
            found.append(f"inputs.{section}")
    return sorted(found)


def _pass_ids(declared: Any) -> list[str]:
    """The pass ids in declared order; refuses a malformed pass, a repeated id or ordinal disorder.

    Runs before Stage 1 validation as well, so that a malformed ordinal is refused with this pass's
    own diagnostics. Stage 1 refuses it too.
    """
    ids: list[str] = []
    previous: float | None = None
    for index, item in enumerate(declared):
        field = f"passes[{index}]"
        if not isinstance(item, Mapping):
            _refuse("pass_shape", f"{field} is not a mapping", field=field)
        pass_id = _name(item.get("id"), f"{field}.id")
        if pass_id in ids:
            _refuse(
                "duplicate_pass_id",
                f"{field}.id repeats pass id {pass_id!r}",
                field=f"{field}.id",
            )
        ordinal = item.get("ordinal")
        if (
            isinstance(ordinal, bool)
            or not isinstance(ordinal, (int, float))
            or ordinal != ordinal  # NaN orders against nothing
        ):
            _refuse(
                "ordinal_shape",
                f"{field}.ordinal is not a number",
                field=f"{field}.ordinal",
            )
        if previous is not None and ordinal <= previous:
            _refuse(
                "ordinal_order",
                f"{field}.ordinal {ordinal!r} does not strictly follow {previous!r}",
                field=f"{field}.ordinal",
            )
        previous = ordinal
        ids.append(pass_id)
    return ids


def _is_branch_list(value: Any) -> bool:
    """True when *value* is a non-empty list whose every entry is exactly ``{when, transition}``.

    Only that shape declares control flow. Any other ``conditions`` value stays an unlowered
    declaration bound to the pass-body seam by digest.
    """
    return (
        isinstance(value, list)
        and bool(value)
        and all(
            isinstance(entry, Mapping) and set(entry) == {"when", "transition"}
            for entry in value
        )
    )


def declared_transition_entries(
    document: Mapping[str, Any],
) -> Iterator[tuple[str, Any]]:
    """``(field, entry)`` of everything under ``transitions``, in the order it is lowered."""
    groups = document["transitions"]
    for group in sorted(groups, key=str):
        body = groups[group]
        if isinstance(body, list):
            for index, entry in enumerate(body):
                yield f"transitions.{group}[{index}]", entry
        else:
            yield f"transitions.{group}", body


class _Lowering:
    def __init__(self, document: Mapping[str, Any]) -> None:
        self.document = document
        self.workflow_id = _name(document["workflow"]["id"], "workflow.id")
        self.states, self.terminal_class = _states(document["state_machine"])
        self.state_ids = [s["id"] for s in self.states]
        self.inputs = _workflow_inputs(document)
        self.transitions: list[dict[str, Any]] = []
        self.residuals: list[dict[str, Any]] = []

    def residual(self, kind: str, subject: str, **detail: Any) -> str:
        ref = f"{kind}:{subject}"
        self.residuals.append(
            {"id": ref, "kind": kind, "subject_ref": subject, **detail}
        )
        return ref

    def state(self, value: Any, field: str) -> str:
        if value not in self.state_ids:
            _refuse(
                "unknown_state",
                f"{field} names undeclared state {value!r}",
                field=field,
                state=value,
            )
        return str(value)

    def unlowered(
        self, item: Mapping[str, Any], field: str, lowered: frozenset[str]
    ) -> dict[str, str]:
        """The digest of every key of *item* that is not lowered, so none is dropped silently."""
        return {
            str(key): digest(_canonical(item[key], f"{field}.{key}"))
            for key in sorted(item, key=str)
            if key not in lowered
        }

    def edge(
        self, source: str, target: str, origin: Mapping[str, Any], guard: Mapping
    ) -> str:
        if source in self.terminal_class:
            _refuse(
                "transition_from_terminal_state",
                f"{origin['field']} declares a transition out of terminal state {source!r}",
                field=origin["field"],
                state=source,
            )
        ref = f"T{len(self.transitions)}"
        self.transitions.append(
            {
                "id": ref,
                "from": source,
                "to": target,
                "origin": dict(origin),
                "guard": dict(guard),
            }
        )
        return ref

    def target(
        self, value: Any, field: str, pass_ids: Sequence[str], rule: str
    ) -> dict:
        is_pass, is_state = value in pass_ids, value in self.state_ids
        if is_pass and is_state:
            raise AmbiguousSemantics(
                f"WorkflowSpec {field}: {value!r} names both a pass and a state",
                diagnostics={"rule": "ambiguous_transition_target", "field": field},
                pass_ref=STAGE,
            )
        if not (is_pass or is_state):
            _refuse(
                rule,
                f"{field} names {value!r}, which is neither a declared pass nor a declared state",
                field=field,
                target=value,
            )
        return {"kind": "pass" if is_pass else "state", "ref": value}

    # -- passes -------------------------------------------------------------------------------

    def passes(self) -> list[dict[str, Any]]:
        declared = self.document["passes"]
        ids = _pass_ids(declared)
        lowered = [self._pass(i, item, ids) for i, item in enumerate(declared)]
        by_id = {p["id"]: p for p in lowered}
        for index, entry in enumerate(lowered):
            success = entry["success"]
            if success["kind"] != "pass" or entry["to_state"] is None:
                continue
            expected = by_id[success["ref"]]["from_state"]
            if expected is not None and expected != entry["to_state"]:
                _refuse(
                    "success_transition_state_mismatch",
                    f"passes[{index}].success_transition enters pass {success['ref']!r} from "
                    f"{entry['to_state']!r}, but that pass declares from_state {expected!r}",
                    field=f"passes[{index}].success_transition",
                    pass_ref_declared=entry["id"],
                )
        self._bind_inputs(lowered)
        return lowered

    def _pass(
        self, index: int, item: Mapping[str, Any], ids: Sequence[str]
    ) -> dict[str, Any]:
        field = f"passes[{index}]"
        pass_id = item["id"]
        bound = [key for key in ("from_state", "to_state") if key in item]
        if len(bound) == 1:
            _refuse(
                "incomplete_state_binding",
                f"{field} declares {bound[0]} without its counterpart",
                field=field,
            )
        source = target = None
        if bound:
            source = self.state(item["from_state"], f"{field}.from_state")
            target = self.state(item["to_state"], f"{field}.to_state")
            self.edge(
                source,
                target,
                {"kind": "pass_edge", "pass_ref": pass_id, "field": field},
                {"kind": "pass_success", "pass_ref": pass_id},
            )
        else:
            self.residual("pass_state_binding", pass_id, field=field)
        success: dict[str, Any] = {"kind": "undeclared", "ref": None}
        if "success_transition" in item:
            where = f"{field}.success_transition"
            success = self.target(
                item["success_transition"], where, ids, "unresolved_success_transition"
            )
            if (
                success["kind"] == "state"
                and target is not None
                and success["ref"] != target
            ):
                self.edge(
                    target,
                    success["ref"],
                    {"kind": "pass_completion", "pass_ref": pass_id, "field": where},
                    {"kind": "pass_success", "pass_ref": pass_id},
                )
        operation = item.get("operation")
        operations = (
            [_name(operation, f"{field}.operation")]
            if isinstance(operation, str)
            else _names(operation, f"{field}.operation")
        )
        failure = _names(item.get("failure_conditions"), f"{field}.failure_conditions")
        block = _names(item.get("block_conditions"), f"{field}.block_conditions")
        branches = self._branches(item, field, pass_id, ids)
        signals = [SUCCESS, *failure, *block, *(b["when"] for b in branches)]
        if len(set(signals)) != len(signals):
            _refuse(
                "ambiguous_signal",
                f"{field} declares one signal name in two roles",
                field=field,
            )
        unlowered = self.unlowered(
            item,
            field,
            _LOWERED_PASS_KEYS if branches else _LOWERED_PASS_KEYS - {"conditions"},
        )
        outputs = _names(item.get("produces"), f"{field}.produces")
        consumes = _names(item.get("consumes"), f"{field}.consumes")
        seam = self.residual(
            "pass_body",
            pass_id,
            field=field,
            operations=operations,
            inputs=consumes,
            outputs=outputs,
            signals=signals,
            unlowered_declarations=unlowered,
            reason="no admitted behavior contract determines this pass body",
        )
        return {
            "ordinal": item["ordinal"],
            "id": pass_id,
            "name": _canonical(item.get("name"), f"{field}.name"),
            "operations": operations,
            "from_state": source,
            "to_state": target,
            "inputs": [{"name": name} for name in consumes],
            "outputs": [{"name": name} for name in outputs],
            "success": success,
            "signals": {"failure": failure, "block": block},
            "branches": branches,
            "seam_ref": seam,
        }

    def _branches(
        self, item: Mapping[str, Any], field: str, pass_id: str, ids: Sequence[str]
    ) -> list[dict[str, Any]]:
        declared = item.get("conditions")
        if not isinstance(declared, list) or not _is_branch_list(declared):
            return []
        branches = []
        for i, entry in enumerate(declared):
            where = f"{field}.conditions[{i}]"
            when = _name(entry["when"], f"{where}.when")
            target = self.target(
                entry["transition"],
                f"{where}.transition",
                ids,
                "unresolved_branch_transition",
            )
            guard = self.residual("guard_predicate", f"{pass_id}#{when}", field=where)
            transition_ref = None
            if target["kind"] == "state" and "to_state" in item:
                source = self.state(item["to_state"], f"{field}.to_state")
                if source != target["ref"]:
                    transition_ref = self.edge(
                        source,
                        target["ref"],
                        {"kind": "pass_branch", "pass_ref": pass_id, "field": where},
                        {
                            "kind": "declared_predicate",
                            "text": when,
                            "obligation_ref": guard,
                        },
                    )
            branches.append(
                {
                    "when": when,
                    "target": target,
                    "guard_ref": guard,
                    "transition_ref": transition_ref,
                }
            )
        return branches

    def _bind_inputs(self, lowered: Sequence[dict[str, Any]]) -> None:
        """Classify every consumed name under the calculus's ordered-composition rule."""
        sections = {entry["name"]: entry["section"] for entry in self.inputs}
        producers: dict[str, list[str]] = {}
        for entry in lowered:
            for port in entry["inputs"]:
                name = port["name"]
                if name in producers:
                    port["binding"] = {
                        "kind": "pass_output",
                        "pass_refs": list(producers[name]),
                    }
                elif name in sections:
                    port["binding"] = {
                        "kind": "workflow_input",
                        "section": sections[name],
                    }
                else:
                    port["binding"] = {
                        "kind": "unbound",
                        "obligation_ref": self.residual(
                            "input_binding", f"{entry['id']}#{name}", name=name
                        ),
                    }
            for port in entry["outputs"]:
                producers.setdefault(port["name"], []).append(entry["id"])

    # -- declared transitions -----------------------------------------------------------------

    def declared_transitions(self) -> None:
        for field, entry in declared_transition_entries(self.document):
            if isinstance(entry, Mapping) and ("from" in entry or "to" in entry):
                self._declared_transition(entry, field)
            else:
                self.residual(
                    "transition_rule",
                    field,
                    field=field,
                    declaration_digest=digest(_canonical(entry, field)),
                    reason="not a {from, to, guard} transition; not structurally lowerable",
                )

    def _declared_transition(self, entry: Mapping[str, Any], field: str) -> None:
        if "from" not in entry or "to" not in entry:
            _refuse(
                "transition_shape",
                f"{field} does not declare both from and to",
                field=field,
            )
        guards = [key for key in ("guard", "when") if key in entry]
        if len(guards) != 1:
            _refuse(
                "transition_guard",
                f"{field} must declare exactly one of guard / when "
                "(l9.workflow-calculus/global@1 transition requires from, to, guard)",
                field=field,
            )
        text = _name(entry[guards[0]], f"{field}.{guards[0]}")
        target = self.state(entry["to"], f"{field}.to")
        selector = entry["from"]
        if selector == ANY_NONTERMINAL_STATE and selector not in self.state_ids:
            sources = [s for s in self.state_ids if s not in self.terminal_class]
        else:
            sources = [self.state(selector, f"{field}.from")]
        guard = self.residual(
            "guard_predicate",
            field,
            field=field,
            text=text,
            unlowered_declarations=self.unlowered(
                entry, field, frozenset({"from", "to", guards[0]})
            ),
        )
        for source in sources:
            self.edge(
                source,
                target,
                {"kind": "declared", "field": field, "from_selector": selector},
                {"kind": "declared_predicate", "text": text, "obligation_ref": guard},
            )

    # -- signals and outcomes -----------------------------------------------------------------

    def route_signals(self, lowered: Sequence[dict[str, Any]]) -> None:
        """Bind each declared non-success signal to the declared transitions that carry it.

        A pass runs in its ``from_state``, so only a transition leaving that state can carry its
        signal (:func:`advance` takes no other). A pass that declares no states names none, so its
        signals stay residual.
        """
        for entry in lowered:
            routing = {}
            for signal in (*entry["signals"]["failure"], *entry["signals"]["block"]):
                routes = [
                    t["id"]
                    for t in self.transitions
                    if t["guard"].get("text") == signal
                    and t["origin"]["kind"] == "declared"
                    and t["from"] == entry["from_state"]
                ]
                if routes:
                    routing[signal] = {"kind": "declared", "transition_refs": routes}
                else:
                    routing[signal] = {
                        "kind": "unrouted",
                        "obligation_ref": self.residual(
                            "signal_routing", f"{entry['id']}#{signal}", signal=signal
                        ),
                    }
            entry["signal_routing"] = routing

    def outcomes(self) -> dict[str, Any]:
        semantics = self.document["failure_semantics"]
        declared = semantics.get("outcomes") if isinstance(semantics, Mapping) else None
        domain_ref = (
            _canonical(
                semantics.get("resolution_model_ref"),
                "failure_semantics.resolution_model_ref",
            )
            if isinstance(semantics, Mapping)
            else None
        )
        entries: list[dict[str, Any]] = []
        classifier = None
        if declared is not None:
            if not isinstance(declared, Mapping) or not declared:
                _refuse(
                    "outcomes_shape",
                    "failure_semantics.outcomes is not a non-empty mapping of outcome id to "
                    "definition",
                    field="failure_semantics.outcomes",
                )
            for key in declared:
                outcome = _name(key, "failure_semantics.outcomes key")
                if (
                    domain_ref == RESOLUTION_MODEL_REF
                    and outcome not in RESOLUTION_RESULT_DOMAIN
                ):
                    _refuse(
                        "outcome_outside_result_domain",
                        f"declared outcome {outcome!r} is not in the result domain of "
                        f"{RESOLUTION_MODEL_REF}",
                        field=f"failure_semantics.outcomes.{outcome}",
                    )
                definition = _canonical(
                    declared[key], f"failure_semantics.outcomes.{outcome}"
                )
                entries.append({"id": outcome, "definition_digest": digest(definition)})
            classifier = self.residual(
                "outcome_classifier",
                self.workflow_id,
                field="failure_semantics.outcomes",
                outcomes=[e["id"] for e in entries],
                reason="outcome definitions are prose; classification is not derivable",
            )
        return {
            "terminal": [
                {"state": s, "class": self.terminal_class[s]}
                for s in self.state_ids
                if s in self.terminal_class
            ],
            "declared": entries,
            "domain_ref": domain_ref,
            "domain_verified": bool(entries) and domain_ref == RESOLUTION_MODEL_REF,
            "classifier_ref": classifier,
        }


def _unreachable(
    states: Sequence[str], initial: str, transitions: Sequence[Mapping[str, Any]]
) -> list[str]:
    """Declared states that no lowered transition chain reaches from the initial state."""
    reached = {initial}
    frontier = [initial]
    while frontier:
        source = frontier.pop()
        for transition in transitions:
            if transition["from"] == source and transition["to"] not in reached:
                reached.add(transition["to"])
                frontier.append(transition["to"])
    return [state for state in states if state not in reached]


def lower_workflow(
    document: Mapping[str, Any], *, source_digest: str | None = None
) -> dict[str, Any]:
    """Lower an admitted WorkflowSpec into the compiler-internal workflow-lowering IR.

    *document* is first validated against ``l9.schema/workflow-spec@1`` exactly as Stage 1 does
    (``validate_seed``). *source_digest* binds the result to the source root; when omitted it is
    the canonical digest of *document*. The result is deterministic and carries its own digest.
    """
    if not isinstance(document, Mapping) or (
        document.get("schema") != WORKFLOW_SPEC_SCHEMA
    ):
        _refuse(
            "not_a_workflow_spec",
            f"root schema is not {WORKFLOW_SPEC_SCHEMA}",
            field="schema",
        )
    if isinstance(document.get("passes"), list):
        _pass_ids(document["passes"])
    validate_seed(dict(document))
    lowering = _Lowering(document)
    passes = lowering.passes()
    lowering.declared_transitions()
    lowering.route_signals(passes)
    outcomes = lowering.outcomes()
    workflow = document["workflow"]
    lowered: dict[str, Any] = {
        "schema": WORKFLOW_LOWERING_SCHEMA,
        "status": WORKFLOW_LOWERING_STATUS,
        "source": {
            "schema": WORKFLOW_SPEC_SCHEMA,
            "schema_ref": WORKFLOW_SPEC_SCHEMA_REF,
            "workflow_id": lowering.workflow_id,
            "workflow_version": _canonical(workflow.get("version"), "workflow.version"),
            "calculus_ref": workflow.get("calculus_ref"),
            "digest": source_digest
            if source_digest is not None
            else digest(_canonical(dict(document), "")),
        },
        "initial_state": document["state_machine"]["initial_state"],
        "states": lowering.states,
        "inputs": lowering.inputs,
        "passes": passes,
        "transitions": lowering.transitions,
        "unreachable_states": _unreachable(
            lowering.state_ids,
            document["state_machine"]["initial_state"],
            lowering.transitions,
        ),
        "outcomes": outcomes,
        "residual_obligations": sorted(lowering.residuals, key=lambda r: r["id"]),
        "sections_not_covered": _sections_not_covered(document),
    }
    refs = [r["id"] for r in lowered["residual_obligations"]]
    if len(set(refs)) != len(refs):
        _refuse("duplicate_residual", "two residual obligations share one identity")
    # Every value above was checked where it was read; this catches a key that has no canonical form.
    lowered["digest"] = digest(_canonical(lowered, ""))
    return lowered


def verify_lowered_workflow(lowered: Mapping[str, Any]) -> None:
    """Refuse a lowered workflow whose bytes no longer match the digest it carries."""
    body = {key: value for key, value in lowered.items() if key != "digest"}
    if lowered.get("schema") != WORKFLOW_LOWERING_SCHEMA or (
        lowered.get("digest") != digest(body)
    ):
        raise WorkflowLoweringRefused(
            "lowered workflow does not match its digest binding",
            diagnostics={"rule": "lowered_digest_mismatch"},
            pass_ref=STAGE,
        )


def publish_lowered_workflow(lowered: Mapping[str, Any]) -> NoReturn:
    """Always refuses: the lowered form is compiler-internal and no admitted schema licenses it."""
    raise UnlicensedWorkflowProjection(
        f"{WORKFLOW_LOWERING_SCHEMA} is compiler-internal and cannot be published: "
        f"{FOUNDATION_OBLIGATION}",
        diagnostics={
            "refusal": UNLICENSED_PROJECTION,
            "schema": WORKFLOW_LOWERING_SCHEMA,
            "workflow_id": lowered.get("source", {}).get("workflow_id"),
            "foundation_obligation": FOUNDATION_OBLIGATION,
        },
        pass_ref=STAGE,
    )


def residual_seams(lowered: Mapping[str, Any]) -> list[dict[str, Any]]:
    """The pass-body seams, in pass order: the bodies a realization must supply."""
    by_ref = {r["id"]: r for r in lowered["residual_obligations"]}
    return [by_ref[p["seam_ref"]] for p in lowered["passes"]]


def legal_transitions(lowered: Mapping[str, Any]) -> frozenset[tuple[str, str]]:
    """Every ``(from, to)`` state pair the lowered workflow admits."""
    return frozenset((t["from"], t["to"]) for t in lowered["transitions"])


def check_transition(lowered: Mapping[str, Any], source: str, target: str) -> list[str]:
    """The ids of the lowered transitions admitting ``source -> target``; refuses when none does."""
    states = {s["id"]: s for s in lowered["states"]}
    for state in (source, target):
        if state not in states:
            _illegal("unknown_state", f"{state!r} is not a declared state", state=state)
    if states[source]["terminal_class"] is not None:
        _illegal(
            "transition_from_terminal_state",
            f"{source!r} is terminal; no transition leaves it",
            state=source,
        )
    refs = [
        t["id"]
        for t in lowered["transitions"]
        if t["from"] == source and t["to"] == target
    ]
    if not refs:
        _illegal(
            "undeclared_transition",
            f"no declared transition {source!r} -> {target!r}",
            **{"from": source, "to": target},
        )
    return refs


def terminal_class(lowered: Mapping[str, Any], state: str) -> str | None:
    """The declared terminal class of *state*, or None when it is not terminal."""
    for entry in lowered["states"]:
        if entry["id"] == state:
            return entry["terminal_class"]
    _illegal("unknown_state", f"{state!r} is not a declared state", state=state)


def advance(
    lowered: Mapping[str, Any], state: str, pass_id: str, signal: str = SUCCESS
) -> dict[str, Any]:
    """One driver step: the state and next pass after *pass_id* reports *signal* in *state*.

    Only lowered transitions are taken. A signal the pass does not declare, a pass entered from a
    state other than its ``from_state``, and a declared signal that no declared transition routes
    from *state* are all refused; nothing is routed by convention. Success and a declared branch
    both complete the pass, so each takes its state edge first and leaves from its ``to_state``,
    exactly where the lowering starts the branch transition.
    """
    entry = next((p for p in lowered["passes"] if p["id"] == pass_id), None)
    if entry is None:
        _illegal("unknown_pass", f"{pass_id!r} is not a declared pass", pass_id=pass_id)
    terminal_class(lowered, state)
    taken: list[str] = []
    next_pass: str | None = None

    def move(target: str) -> str:
        taken.extend(check_transition(lowered, state_now, target)[:1])
        return target

    def complete() -> str:
        if entry["from_state"] is None:
            return state
        if state != entry["from_state"]:
            _illegal(
                "pass_entered_from_wrong_state",
                f"pass {pass_id!r} runs from {entry['from_state']!r}, not {state!r}",
                pass_id=pass_id,
                state=state,
            )
        return state if entry["to_state"] == state else move(entry["to_state"])

    state_now = state
    if signal == SUCCESS:
        state_now = complete()
        target = entry["success"]
        if target["kind"] == "pass":
            next_pass = target["ref"]
        elif target["kind"] == "state" and target["ref"] != state_now:
            state_now = move(target["ref"])
    elif signal in entry["signal_routing"]:
        routing = entry["signal_routing"][signal]
        by_id = {t["id"]: t for t in lowered["transitions"]}
        routes = [
            by_id[ref]
            for ref in routing.get("transition_refs", [])
            if by_id[ref]["from"] == state_now
        ]
        targets = sorted({t["to"] for t in routes})
        if not targets:
            _illegal(
                "unrouted_signal",
                f"no declared transition routes signal {signal!r} of pass {pass_id!r} from "
                f"{state_now!r}",
                pass_id=pass_id,
                signal=signal,
                state=state_now,
            )
        if len(targets) > 1:
            raise AmbiguousSemantics(
                f"signal {signal!r} of pass {pass_id!r} routes to {targets} from {state_now!r}",
                diagnostics={"rule": "ambiguous_signal_routing", "signal": signal},
                pass_ref=STAGE,
            )
        chosen = next(t for t in routes if t["to"] == targets[0])
        if chosen["guard"]["kind"] == DECIDED_GUARD:
            _illegal(
                "decision_required",
                f"signal {signal!r} of pass {pass_id!r} names an event a behavior decides; "
                "the event alone moves nothing",
                pass_id=pass_id,
                signal=signal,
                behavior_contract_ref=chosen["guard"]["behavior_contract_ref"],
            )
        taken.append(chosen["id"])
        state_now = targets[0]
    else:
        branch = next((b for b in entry["branches"] if b["when"] == signal), None)
        if branch is None:
            _illegal(
                "undeclared_signal",
                f"pass {pass_id!r} does not declare signal {signal!r}",
                pass_id=pass_id,
                signal=signal,
            )
        state_now = complete()
        if branch["target"]["kind"] == "pass":
            next_pass = branch["target"]["ref"]
        elif branch["target"]["ref"] != state_now:
            state_now = move(branch["target"]["ref"])
    return {
        "state": state_now,
        "next_pass": next_pass,
        "transition_refs": taken,
        "terminal_class": terminal_class(lowered, state_now),
    }


def drive(
    lowered: Mapping[str, Any],
    inputs: Mapping[str, Any],
    bodies: Mapping[str, PassBody],
    *,
    classify: OutcomeClassifier | None = None,
) -> dict[str, Any]:
    """Reference semantics of the control-flow skeleton; contains no pass logic.

    *bodies* maps a pass-body seam ref to a callable taking the pass's declared inputs and
    returning ``(signal, outputs)``. The driver starts at the initial state with the first pass,
    hands each body exactly its declared inputs, requires a successful body to return exactly its
    declared outputs, and moves only through :func:`advance`. A declared outcome is taken from
    *classify* (the ``outcome_classifier`` seam) and must be a member of the declared set; without
    a classifier the outcome stays unclassified rather than being assumed.
    """
    verify_lowered_workflow(lowered)
    passes = {p["id"]: p for p in lowered["passes"]}
    values: dict[str, Any] = dict(inputs)
    state = lowered["initial_state"]
    current: str | None = lowered["passes"][0]["id"] if lowered["passes"] else None
    trace: list[dict[str, Any]] = []
    while current is not None and terminal_class(lowered, state) is None:
        entry = passes[current]
        body = bodies.get(entry["seam_ref"])
        if body is None:
            raise ResidualSeamUnsatisfied(
                f"no body is bound to residual seam {entry['seam_ref']!r}",
                diagnostics={"rule": "seam_unbound", "seam_ref": entry["seam_ref"]},
                pass_ref=STAGE,
            )
        arguments: dict[str, Any] = {}
        for port in entry["inputs"]:
            name, binding = port["name"], port["binding"]
            if name in values:
                arguments[name] = values[name]
            elif binding["kind"] == "pass_output" or (
                binding.get("section") == "required"
            ):
                _illegal(
                    "seam_input_missing",
                    f"pass {current!r} input {name!r} is not available",
                    pass_id=current,
                    name=name,
                )
        signal, outputs = body(arguments)
        declared = [port["name"] for port in entry["outputs"]]
        if signal == SUCCESS:
            if sorted(outputs) != sorted(declared):
                _illegal(
                    "seam_output_mismatch",
                    f"pass {current!r} body returned {sorted(outputs)}, declared {sorted(declared)}",
                    pass_id=current,
                )
            values.update(outputs)
        step = advance(lowered, state, current, signal)
        trace.append({"pass": current, "signal": signal, "from": state, **step})
        state, current = step["state"], step["next_pass"]
    final = terminal_class(lowered, state)
    if final is None:
        _illegal(
            "ended_in_nonterminal_state",
            f"the pass sequence ended in non-terminal state {state!r}",
            state=state,
        )
    outcome = None
    declared_outcomes = [o["id"] for o in lowered["outcomes"]["declared"]]
    if declared_outcomes and classify is not None:
        outcome = classify(values)
        if outcome not in declared_outcomes:
            _illegal(
                "undeclared_outcome",
                f"outcome {outcome!r} is not in the declared outcome set",
                outcome=outcome,
            )
    return {
        "state": state,
        "terminal_class": final,
        "outcome": outcome,
        "outcome_status": "classified"
        if outcome is not None
        else ("unclassified" if declared_outcomes else "none_declared"),
        "values": values,
        "trace": trace,
    }

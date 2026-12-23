"""Lowering of ``l9.law-ir/v1`` queries to solver input, exactly as ``#query_kinds`` states them.

The admitted binding places this lowering in the compiler: it "produces provider input only, and
never rewrites the law IR" (``binding_catalog.yaml`` ``encoding.lowering``). It decides nothing. What
SAT and UNSAT mean belongs to ``law_ir.schema.yaml#result_mapping`` (:mod:`.local_sat`).

Preconditions: the document was accepted by :func:`.law_ir.law_ir_violations`, and the caller has
compared :meth:`LawEncoder.cost` with its limit. The document is encoded from its normal form, so two
law IRs with one digest give the solver one input. Each query gets its own solver context: its answer
and model never depend on a query decided before it.

Enumerations are integers ``0..n-1`` in declared value order, bounded wherever the schema bounds a
variable (state at pre and post, and inputs). An observation carries no bound of its own: the schema
bounds state and input only, and the transition fixes every observation to its value.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from .law_ir import (
    BOUNDED_REACHABILITY,
    CONSISTENCY,
    INDUCTIVE_PRESERVATION,
    INITIAL_CONSISTENCY,
    INITIAL_INVARIANT,
    REFINEMENT,
    node_count,
    normalize,
    state_targets,
    writable_digits,
)

Terms = Mapping[str, Any]


@dataclass(frozen=True)
class Scope:
    """The variables an expression reads. In a single-state context ``pre`` is that state."""

    pre: Terms
    inputs: Terms = field(default_factory=dict)
    post: Terms = field(default_factory=dict)
    observations: Terms = field(default_factory=dict)


@dataclass(frozen=True)
class EncodedQuery:
    """The query as one conjunction, and how to read a witness out of a model of it."""

    context: Any
    assertions: tuple[Any, ...]
    witness: Callable[[Any], dict[str, Any]]


class LawEncoder:
    """Encodes the queries of one accepted law IR for the given ``z3`` module."""

    def __init__(self, z3: Any, document: Mapping[str, Any]) -> None:
        self.z3 = z3
        self.context: Any = None
        self.document = normalize(document)
        self.values = {s["id"]: list(s["values"]) for s in self.document["sorts"]}
        self.variables = {v["name"]: v for v in self.document["variables"]}
        self.invariants = {i["id"]: i for i in self.document["invariants"]}
        self.transitions = {t["id"]: t for t in self.document["transitions"]}

    # --- entry points ------------------------------------------------------------------------

    def cost(self, query: Mapping[str, Any]) -> int:
        """Terms the encoding builds, from above; only ``k`` can make it exceed the document."""
        nodes = node_count(self.document)
        if query["kind"] != BOUNDED_REACHABILITY:
            return nodes
        k = query["k"]
        return (k + 1) * nodes + k * (k + 1) // 2

    def encode(self, query: Mapping[str, Any]) -> EncodedQuery:
        self.context = self.z3.Context()
        kind = query["kind"]
        if kind in (INITIAL_CONSISTENCY, INITIAL_INVARIANT):
            return self._initial(query)
        if kind == BOUNDED_REACHABILITY:
            return self._reachability(query)
        return self._single_step(query)

    def guards(self) -> Iterator[tuple[str, EncodedQuery]]:
        """Each branch guard over one bounded pre-state and input, by its element reference."""
        for name, transition in self.transitions.items():
            for branch in transition["branches"]:
                self.context = self.z3.Context()
                pre, post = self.declare("state", "s0"), self.declare("state", "s1")
                step = self.step(0, pre, post)
                assertions = (
                    self.bounds(pre),
                    self.bounds(step.inputs),
                    self.expression(branch["guard"], step),
                )
                yield (
                    f"transition:{name}/branch:{branch['id']}",
                    EncodedQuery(self.context, assertions, lambda model: {}),
                )

    # --- query kinds -------------------------------------------------------------------------

    def _initial(self, query: Mapping[str, Any]) -> EncodedQuery:
        state = self.declare("state", "s0")
        targets = query.get("invariants") or []
        assertions = [self.bounds(state), self.initial(state)]
        if query["kind"] == INITIAL_INVARIANT:
            assertions.append(self.z3.Not(self.hold(targets, Scope(state))))

        def witness(model: Any) -> dict[str, Any]:
            return {
                "state": self.read(model, state),
                "violated": self.violated(model, targets, Scope(state)),
            }

        return EncodedQuery(self.context, tuple(assertions), witness)

    def _single_step(self, query: Mapping[str, Any]) -> EncodedQuery:
        kind = query["kind"]
        pre, post = self.declare("state", "s0"), self.declare("state", "s1")
        step = self.step(0, pre, post)
        targets = query.get("invariants") or []
        assume = list(query.get("assume") or [])
        name = query["concrete"] if kind == REFINEMENT else query["transition"]
        if kind == INDUCTIVE_PRESERVATION:
            assume += self.assumed_targets(query)
        assertions = [
            self.bounds(pre),
            self.bounds(step.inputs),
            self.bounds(post),
            self.hold(assume, Scope(pre)),
            self.transition(name, step),
        ]
        if kind == INDUCTIVE_PRESERVATION:
            assertions.append(self.z3.Not(self.targets_hold(targets, step)))
        elif kind == REFINEMENT:
            assertions.append(self.z3.Not(self.transition(query["abstract"], step)))
        elif kind != CONSISTENCY:  # accepted documents name no other kind
            raise AssertionError(kind)

        def witness(model: Any) -> dict[str, Any]:
            return {
                "pre": self.read(model, pre),
                "input": self.read(model, step.inputs),
                "post": self.read(model, post),
                "observations": self.read(model, step.observations),
                "violated": self.violated(model, targets, step),
            }

        return EncodedQuery(self.context, tuple(assertions), witness)

    def _reachability(self, query: Mapping[str, Any]) -> EncodedQuery:
        targets, k = query["invariants"], query["k"]
        states = [self.declare("state", f"s{i}") for i in range(k + 1)]
        steps = [self.step(i, states[i], states[i + 1]) for i in range(k)]
        start = self.conjunction([self.initial(states[0]), self.bounds(states[0])])
        moves = [
            self.conjunction(
                [
                    self.transition(query["transition"], s),
                    self.bounds(s.inputs),
                    self.bounds(s.post),
                ]
            )
            for s in steps
        ]
        # Every length is its own disjunct, so a violating trace that then dead-ends is found.
        disjuncts = [
            self.conjunction(
                [start, *moves[:n], self.violating_end(targets, states, steps, n)]
            )
            for n in range(k + 1)
        ]

        def witness(model: Any) -> dict[str, Any]:
            length = next(
                n for n, term in enumerate(disjuncts) if self.true_in(model, term)
            )
            violated = self.violated(
                model, self._of_kind(targets, "state"), Scope(states[length])
            )
            if length:
                violated += self.violated(
                    model, self._of_kind(targets, "step"), steps[length - 1]
                )
            return {
                "length": length,
                "states": [self.read(model, s) for s in states[: length + 1]],
                "steps": [
                    {
                        "input": self.read(model, s.inputs),
                        "observations": self.read(model, s.observations),
                    }
                    for s in steps[:length]
                ],
                "violated": sorted(violated),
            }

        return EncodedQuery(self.context, (self.disjunction(disjuncts),), witness)

    def violating_end(
        self,
        targets: Sequence[str],
        states: Sequence[Terms],
        steps: Sequence[Scope],
        length: int,
    ) -> Any:
        """Some state target fails at s_j, or j >= 1 and some step target fails at step j-1."""
        good = [self.hold(self._of_kind(targets, "state"), Scope(states[length]))]
        if length:
            good.append(self.hold(self._of_kind(targets, "step"), steps[length - 1]))
        return self.z3.Not(self.conjunction(good))

    # --- the model ---------------------------------------------------------------------------

    def declare(self, role: str, prefix: str) -> dict[str, Any]:
        make = {"bool": self.z3.Bool}
        return {
            name: make.get(variable["sort"], self.z3.Int)(
                f"{prefix}.{name}", self.context
            )
            for name, variable in self.variables.items()
            if variable["role"] == role
        }

    def step(self, index: int, pre: Terms, post: Terms) -> Scope:
        return Scope(
            pre=pre,
            inputs=self.declare("input", f"i{index}"),
            post=post,
            observations=self.declare("observation", f"o{index}"),
        )

    def bounds(self, terms: Terms) -> Any:
        return self.conjunction(
            [self.in_domain(self.variables[name], term) for name, term in terms.items()]
        )

    def in_domain(self, variable: Mapping[str, Any], term: Any) -> Any:
        if variable["sort"] == "bool":
            return self.constant(True)
        if variable["sort"] == "int":
            low, high = variable["bounds"]["min"], variable["bounds"]["max"]
        else:
            low, high = 0, len(self.values[variable["sort"]]) - 1
        return self.z3.And(term >= low, term <= high)

    def initial(self, state: Terms) -> Any:
        return self.expression(self.document["initial"], Scope(state))

    def hold(self, invariants: Sequence[str], scope: Scope) -> Any:
        return self.conjunction(
            [self.expression(self.invariants[i]["expr"], scope) for i in invariants]
        )

    def targets_hold(self, targets: Sequence[str], step: Scope) -> Any:
        """A state target is evaluated at post, a step target over the step."""
        return self.conjunction(
            [
                self.hold(self._of_kind(targets, "state"), Scope(step.post)),
                self.hold(self._of_kind(targets, "step"), step),
            ]
        )

    def assumed_targets(self, query: Mapping[str, Any]) -> list[str]:
        """A state target of inductive preservation is also assumed at pre."""
        return state_targets(self.document, query)

    def transition(self, name: str, step: Scope) -> Any:
        """T(pre, input, post, obs): exactly one branch, or otherwise, applies."""
        transition = self.transitions[name]
        branches = transition["branches"]
        applies = self.applies([self.expression(b["guard"], step) for b in branches])
        effects = [self.effect(b, step) for b in [*branches, transition["otherwise"]]]
        return self.disjunction(
            [self.z3.And(a, e) for a, e in zip(applies, effects, strict=True)]
        )

    def applies(self, guards: Sequence[Any]) -> list[Any]:
        """Branch i iff its guard holds and no earlier one does; last, otherwise iff none does."""
        conditions = []
        none_earlier = self.constant(True)
        for guard in guards:
            conditions.append(self.z3.And(none_earlier, guard))
            none_earlier = self.z3.And(none_earlier, self.z3.Not(guard))
        return [*conditions, none_earlier]

    def effect(self, branch: Mapping[str, Any], step: Scope) -> Any:
        """Simultaneous updates, frames and observations, each reading pre and input only."""
        terms = [
            step.post[u["target"]] == self.expression(u["value"], step)
            for u in branch["updates"]
        ]
        terms += [self.framed(name, step) for name in branch["frame"]]
        terms += [
            step.observations[o["target"]] == self.expression(o["value"], step)
            for o in branch["observations"]
        ]
        return self.conjunction(terms)

    def framed(self, name: str, step: Scope) -> Any:
        return step.post[name] == step.pre[name]

    # --- expressions -------------------------------------------------------------------------

    def expression(self, node: Mapping[str, Any], scope: Scope) -> Any:
        if "const" in node:
            return self.constant(node["const"])
        if "sym" in node:
            return self.constant(self.values[node["sort"]].index(node["sym"]))
        if "var" in node:
            return self.variable(node, scope)
        args = [self.expression(a, scope) for a in node["args"]]
        if node["op"] == "scale":
            return self.constant(node["k"]) * args[0]
        return self._operators[node["op"]](self, args)

    def variable(self, node: Mapping[str, Any], scope: Scope) -> Any:
        name = node["var"]
        role = self.variables[name]["role"]
        if role == "input":
            return scope.inputs[name]
        if role == "observation":
            return scope.observations[name]
        return (scope.post if node.get("at") == "post" else scope.pre)[name]

    # The schema's operator table; ``scale`` is above because it carries its coefficient.
    _operators: dict[str, Callable[[LawEncoder, list[Any]], Any]] = {
        "and": lambda self, a: self.z3.And(a),
        "or": lambda self, a: self.z3.Or(a),
        "not": lambda self, a: self.z3.Not(a[0]),
        "implies": lambda self, a: self.z3.Implies(a[0], a[1]),
        "iff": lambda self, a: a[0] == a[1],
        "eq": lambda self, a: a[0] == a[1],
        "ne": lambda self, a: a[0] != a[1],
        "lt": lambda self, a: a[0] < a[1],
        "le": lambda self, a: a[0] <= a[1],
        "gt": lambda self, a: a[0] > a[1],
        "ge": lambda self, a: a[0] >= a[1],
        "add": lambda self, a: self.z3.Sum(a),
        "sub": lambda self, a: a[0] - a[1],
        "neg": lambda self, a: -a[0],
        "ite": lambda self, a: self.z3.If(a[0], a[1], a[2]),
    }

    def constant(self, value: bool | int) -> Any:
        make = self.z3.BoolVal if isinstance(value, bool) else self.z3.IntVal
        return make(value, self.context)

    def conjunction(self, terms: Sequence[Any]) -> Any:
        return self.z3.And(list(terms)) if terms else self.constant(True)

    def disjunction(self, terms: Sequence[Any]) -> Any:
        return self.z3.Or(list(terms)) if terms else self.constant(False)

    # --- reading a model ---------------------------------------------------------------------

    def _of_kind(self, targets: Sequence[str], kind: str) -> list[str]:
        return [t for t in targets if self.invariants[t]["kind"] == kind]

    def true_in(self, model: Any, term: Any) -> bool:
        return bool(self.z3.is_true(model.eval(term, model_completion=True)))

    def read(self, model: Any, terms: Terms) -> dict[str, Any]:
        """Each variable's value. An observation has no bound, so its integer may be longer than
        the interpreter converts; that one is kept as its decimal text."""
        out: dict[str, Any] = {}
        for name, term in terms.items():
            sort = self.variables[name]["sort"]
            if sort == "bool":
                out[name] = self.true_in(model, term)
                continue
            text = model.eval(term, model_completion=True).as_string()
            if len(text.lstrip("-")) > writable_digits():
                out[name] = text
                continue
            number = int(text)
            out[name] = number if sort == "int" else self.values[sort][number]
        return out

    def violated(self, model: Any, targets: Sequence[str], step: Scope) -> list[str]:
        """The targets the model breaks; a state target is read at post when there is one."""
        state = Scope(step.post or step.pre)
        return sorted(
            t
            for t in targets
            if not self.true_in(
                model,
                self.hold([t], step if self.invariants[t]["kind"] == "step" else state),
            )
        )

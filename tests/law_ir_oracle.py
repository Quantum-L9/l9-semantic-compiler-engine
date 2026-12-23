"""Brute-force meaning of small bounded ``l9.law-ir/v1`` documents, and a generator of them.

The independent side of the solver comparison. It enumerates every pre-state and input and every
reachable state up to ``k`` directly from the schema's prose (``law_ir.schema.yaml`` operators,
transition_semantics and query_kinds). It imports no solver and nothing from
``engine.law_encoding``: an error shared with the encoder would have to be made twice.
"""

from __future__ import annotations

import hashlib
import itertools
import json
import random
from collections.abc import Callable, Iterator
from typing import Any

from l9_semantic_compiler.engine.law_ir import law_ir_digest, law_ir_violations

State = dict[str, Any]
Step = tuple[State, State, State, State]  # pre, input, post, observations

_APPLY: dict[str, Callable[..., Any]] = {
    "and": lambda *a: all(a),
    "or": lambda *a: any(a),
    "not": lambda a: not a,
    "implies": lambda a, b: b if a else True,
    "iff": lambda a, b: a is b,
    "eq": lambda a, b: a == b,
    "ne": lambda a, b: a != b,
    "lt": lambda a, b: a < b,
    "le": lambda a, b: a <= b,
    "gt": lambda a, b: a > b,
    "ge": lambda a, b: a >= b,
    "add": lambda *a: sum(a),
    "sub": lambda a, b: a - b,
    "neg": lambda a: -a,
    "ite": lambda c, a, b: a if c else b,
}


def value_of(node: dict, read: Callable[[dict], Any]) -> Any:
    if "const" in node:
        return node["const"]
    if "sym" in node:
        return node["sym"]
    if "var" in node:
        return read(node)
    args = [value_of(a, read) for a in node["args"]]
    if node["op"] == "scale":
        return node["k"] * args[0]
    return _APPLY[node["op"]](*args)


def _key(state: State) -> tuple:
    return tuple(sorted(state.items()))


class Oracle:
    """Every step of every transition, enumerated once per document."""

    def __init__(self, document: dict) -> None:
        self.doc = document
        self.enums = {s["id"]: s["values"] for s in document["sorts"]}
        self.variables = {v["name"]: v for v in document["variables"]}
        self.invariants = {i["id"]: i for i in document["invariants"]}
        self.transitions = {t["id"]: t for t in document["transitions"]}
        self.states = list(self._assignments("state"))
        self.inputs = list(self._assignments("input"))
        self._steps: dict[str, list[Step]] = {}

    def _domain(self, variable: dict) -> list[Any]:
        if variable["sort"] == "bool":
            return [False, True]
        if variable["sort"] == "int":
            bounds = variable["bounds"]
            return list(range(bounds["min"], bounds["max"] + 1))
        return list(self.enums[variable["sort"]])

    def _assignments(self, role: str) -> Iterator[State]:
        names = [n for n, v in self.variables.items() if v["role"] == role]
        for values in itertools.product(
            *(self._domain(self.variables[n]) for n in names)
        ):
            yield dict(zip(names, values, strict=True))

    def run(self, name: str, pre: State, given: State) -> tuple[State, State]:
        """The first branch whose guard holds, else otherwise; all values read pre and input."""

        def read(node: dict) -> Any:
            assert node.get("at") in (None, "pre")
            return {**pre, **given}[node["var"]]

        transition = self.transitions[name]
        taken = transition["otherwise"]
        for branch in transition["branches"]:
            if value_of(branch["guard"], read):
                taken = branch
                break
        post = {n: pre[n] for n in taken["frame"]}
        for update in taken["updates"]:
            post[update["target"]] = value_of(update["value"], read)
        seen = {o["target"]: value_of(o["value"], read) for o in taken["observations"]}
        return post, seen

    def within(self, state: State) -> bool:
        return all(v in self._domain(self.variables[n]) for n, v in state.items())

    def steps(self, name: str) -> list[Step]:
        """A step whose updates leave the bounds is not a step of the bounded model."""
        if name not in self._steps:
            found = []
            for pre, given in itertools.product(self.states, self.inputs):
                post, seen = self.run(name, pre, given)
                if self.within(post):
                    found.append((pre, given, post, seen))
            self._steps[name] = found
        return self._steps[name]

    def initial(self, state: State) -> bool:
        return value_of(self.doc["initial"], lambda n: state[n["var"]])

    def holds_at(self, invariant: str, state: State) -> bool:
        return value_of(self.invariants[invariant]["expr"], lambda n: state[n["var"]])

    def holds_over(self, invariant: str, step: Step) -> bool:
        pre, given, post, seen = step

        def read(node: dict) -> Any:
            if node.get("at") == "post":
                return post[node["var"]]
            if node.get("at") == "pre":
                return pre[node["var"]]
            return {**given, **seen}[node["var"]]

        return value_of(self.invariants[invariant]["expr"], read)

    def kind(self, invariant: str) -> str:
        return self.invariants[invariant]["kind"]

    def broken(self, targets: list[str], step: Step) -> list[str]:
        """State targets at post, step targets over the step."""
        return sorted(
            t
            for t in targets
            if not (
                self.holds_over(t, step)
                if self.kind(t) == "step"
                else self.holds_at(t, step[2])
            )
        )

    # --- what each query kind asks -----------------------------------------------------------

    def satisfiable(self, query: dict) -> bool:
        kind = query["kind"]
        targets = query.get("invariants", [])
        assume = query.get("assume", [])
        if kind == "initial_consistency":
            return any(self.initial(s) for s in self.states)
        if kind == "initial_invariant":
            return any(
                self.initial(s) and not all(self.holds_at(t, s) for t in targets)
                for s in self.states
            )
        if kind == "bounded_reachability":
            return self._reaches_violation(query)
        if kind == "refinement":
            return any(
                self.run(query["abstract"], step[0], step[1]) != (step[2], step[3])
                for step in self.steps(query["concrete"])
                if all(self.holds_at(a, step[0]) for a in assume)
            )
        if kind == "inductive_preservation":
            assume = [*assume, *(t for t in targets if self.kind(t) == "state")]
        steps = [
            step
            for step in self.steps(query["transition"])
            if all(self.holds_at(a, step[0]) for a in assume)
        ]
        if kind == "consistency":
            return bool(steps)
        assert kind == "inductive_preservation"
        return any(self.broken(targets, step) for step in steps)

    def _reaches_violation(self, query: dict) -> bool:
        states = [t for t in query["invariants"] if self.kind(t) == "state"]
        reached = {_key(s) for s in self.states if self.initial(s)}
        if any(
            not self.holds_at(t, s)
            for t in states
            for s in self.states
            if _key(s) in reached
        ):
            return True
        for _ in range(query["k"]):
            following = [
                step
                for step in self.steps(query["transition"])
                if _key(step[0]) in reached
            ]
            if any(self.broken(query["invariants"], step) for step in following):
                return True
            reached = {_key(step[2]) for step in following}
        return False

    # --- whether a reported model really witnesses the SAT answer ------------------------------

    def witnesses(self, query: dict, model: dict) -> bool:
        kind = query["kind"]
        targets = query.get("invariants", [])
        if kind in ("initial_consistency", "initial_invariant"):
            state = model["state"]
            broken = sorted(t for t in targets if not self.holds_at(t, state))
            return (
                state in self.states
                and self.initial(state)
                and model["violated"] == broken
                and (kind == "initial_consistency" or bool(broken))
            )
        if kind == "bounded_reachability":
            return self._traces(query, model)
        step = (model["pre"], model["input"], model["post"], model["observations"])
        name = query["concrete"] if kind == "refinement" else query["transition"]
        assume = list(query.get("assume", []))
        if kind == "inductive_preservation":
            assume += [t for t in targets if self.kind(t) == "state"]
        if step not in self.steps(name) or not all(
            self.holds_at(a, step[0]) for a in assume
        ):
            return False
        if kind == "refinement":
            return self.run(query["abstract"], step[0], step[1]) != (step[2], step[3])
        broken = self.broken(targets, step)
        return model["violated"] == broken and (kind == "consistency" or bool(broken))

    def _traces(self, query: dict, model: dict) -> bool:
        states, moves = model["states"], model["steps"]
        length = model["length"]
        if not (length <= query["k"] and len(states) == length + 1):
            return False
        if len(moves) != length or not self.initial(states[0]):
            return False
        steps = [
            (states[i], m["input"], states[i + 1], m["observations"])
            for i, m in enumerate(moves)
        ]
        if states[0] not in self.states or not all(
            s in self.steps(query["transition"]) for s in steps
        ):
            return False
        if length:
            broken = self.broken(query["invariants"], steps[-1])
        else:
            broken = sorted(
                t
                for t in query["invariants"]
                if self.kind(t) == "state" and not self.holds_at(t, states[0])
            )
        return bool(broken) and model["violated"] == broken


# --- generated documents ------------------------------------------------------------------------

_STATE = [
    {"name": "a", "sort": "int", "role": "state", "bounds": {"min": 0, "max": 2}},
    {"name": "b", "sort": "int", "role": "state", "bounds": {"min": -1, "max": 1}},
    {"name": "p", "sort": "bool", "role": "state"},
    {"name": "m", "sort": "mode_t", "role": "state"},
]
_INPUT = [
    {"name": "go", "sort": "bool", "role": "input"},
    {"name": "n", "sort": "int", "role": "input", "bounds": {"min": 0, "max": 2}},
]
_OBSERVATION = [
    {"name": "said", "sort": "word_t", "role": "observation"},
    {
        "name": "seen",
        "sort": "int",
        "role": "observation",
        "bounds": {"min": 0, "max": 1},
    },
]
_SORTS = [
    {"id": "mode_t", "kind": "enum", "values": ["low", "mid", "high"]},
    {"id": "word_t", "kind": "enum", "values": ["yes", "no"]},
]
_ENUMS = {s["id"]: s["values"] for s in _SORTS}


class _Generator:
    def __init__(self, seed: int, *, closed: bool) -> None:
        self.random = random.Random(seed)
        # A closed document has only bounds-safe updates, so it records no unbounded_domain.
        self.closed = closed
        self.state = [_STATE[0], *self.random.sample(_STATE[1:], 2)]
        self.variables = [*self.state, *_INPUT, *_OBSERVATION]

    def reads(self, *, step: bool, post: bool, inputs: bool, obs: bool) -> list:
        ats: list[str | None] = [None]
        if step:
            ats = ["pre", "post"] if post else ["pre"]
        found = [
            ({"var": v["name"], **({"at": at} if at else {})}, v)
            for v in self.state
            for at in ats
        ]
        extra = [*(_INPUT if inputs else ()), *(_OBSERVATION if obs else ())]
        return found + [({"var": v["name"]}, v) for v in extra]

    def expression(self, sort: str, reads: list, depth: int) -> dict:
        r = self.random
        leaves = [node for node, v in reads if v["sort"] == sort]
        if depth == 0 or r.random() < 0.2:
            if leaves and r.random() < 0.75:
                return r.choice(leaves)
            if sort == "bool":
                return self.comparison(reads, 0)
            if sort == "int":
                return {"const": r.randint(-1, 3)}
            return {"sym": r.choice(_ENUMS[sort]), "sort": sort}

        def sub(of: str) -> dict:
            return self.expression(of, reads, depth - 1)

        if sort == "int":
            op = r.choice(["add", "sub", "neg", "scale", "ite"])
            if op == "neg":
                return {"op": op, "args": [sub("int")]}
            if op == "scale":
                return {"op": op, "k": r.randint(-2, 2), "args": [sub("int")]}
            if op == "ite":
                return {"op": op, "args": [sub("bool"), sub("int"), sub("int")]}
            return {"op": op, "args": [sub("int"), sub("int")]}
        if sort != "bool":
            return {"op": "ite", "args": [sub("bool"), sub(sort), sub(sort)]}
        op = r.choice(["and", "or", "not", "implies", "iff", "cmp", "cmp", "ite"])
        if op == "cmp":
            return self.comparison(reads, depth - 1)
        count = {"not": 1, "ite": 3}.get(op, 2)
        return {"op": op, "args": [sub("bool") for _ in range(count)]}

    def comparison(self, reads: list, depth: int) -> dict:
        enums = sorted({v["sort"] for _, v in reads} & set(_ENUMS))
        if enums and self.random.random() < 0.3:
            sort, ops = self.random.choice(enums), ["eq", "ne"]
        else:
            sort, ops = "int", ["eq", "ne", "lt", "le", "gt", "ge"]
        return {
            "op": self.random.choice(ops),
            "args": [self.expression(sort, reads, depth) for _ in range(2)],
        }

    def safe_value(self, variable: dict, reads: list) -> dict:
        r, low, high = (
            self.random,
            variable["bounds"]["min"],
            variable["bounds"]["max"],
        )
        inside = [
            node
            for node, v in reads
            if v["sort"] == "int"
            and low <= v["bounds"]["min"]
            and v["bounds"]["max"] <= high
        ]
        arms = [r.choice([*inside, {"const": r.randint(low, high)}]) for _ in range(2)]
        if r.random() < 0.5:
            return arms[0]
        return {"op": "ite", "args": [self.expression("bool", reads, 1), *arms]}

    def effect(self) -> dict:
        reads = self.reads(step=True, post=False, inputs=True, obs=False)
        updates, frame = [], []
        for v in self.state:
            if self.random.random() < 0.4:
                frame.append(v["name"])
            elif v["sort"] == "int" and self.closed:
                updates.append(
                    {"target": v["name"], "value": self.safe_value(v, reads)}
                )
            else:
                value = self.expression(v["sort"], reads, 1)
                updates.append({"target": v["name"], "value": value})
        observations = [
            {
                "order": i,
                "target": v["name"],
                "value": self.expression(v["sort"], reads, 1),
            }
            for i, v in enumerate(_OBSERVATION, 1)
        ]
        return {"updates": updates, "frame": frame, "observations": observations}

    def transition(self, name: str) -> dict:
        reads = self.reads(step=True, post=False, inputs=True, obs=False)
        return {
            "id": name,
            "branches": [
                {
                    "id": f"b{i}",
                    "guard": self.expression("bool", reads, 2),
                    **self.effect(),
                }
                for i in range(self.random.randint(2, 3))
            ],
            "otherwise": self.effect(),
        }

    def invariant(self, name: str, kind: str) -> dict:
        step = kind == "step"
        reads = self.reads(step=step, post=step, inputs=step, obs=step)
        expression = self.expression("bool", reads, 2)
        if self.random.random() < 0.5:  # weak enough to be satisfied often
            weaker = [self.expression("bool", reads, 1) for _ in range(3)]
            expression = {"op": "or", "args": [expression, *weaker]}
        return {"id": name, "kind": kind, "expr": expression}

    def initial(self) -> dict:
        reads = self.reads(step=False, post=False, inputs=False, obs=False)
        if self.random.random() < 0.2:
            return _nowhere()
        return {
            "op": "and",
            "args": [
                {
                    "op": "le",
                    "args": [{"var": "a"}, {"const": self.random.randint(0, 1)}],
                },
                self.expression("bool", reads, 1),
            ],
        }

    def document(self) -> dict:
        r = self.random
        first = self.transition("t1")
        second = self.transition("t2")
        if r.random() < 0.5:  # the same relation, so a refinement can hold
            second = {
                **first,
                "id": "t2",
                "branches": [
                    {**b, "guard": {"op": "not", "args": [_not(b["guard"])]}}
                    for b in first["branches"]
                ],
            }
        invariants = [
            self.invariant("s1", "state"),
            self.invariant("s2", "state"),
            self.invariant("d1", "step"),
            self.invariant("d2", "step"),
            {"id": "nowhere", "kind": "state", "expr": _nowhere()},
        ]
        assume = r.choice([[], ["s1"], ["s1", "s2"], ["nowhere"]])
        targets = r.sample(["s1", "s2", "d1", "d2"], r.randint(1, 3))
        queries = [
            {
                "id": "q_cons",
                "kind": "consistency",
                "transition": "t1",
                "assume": assume,
            },
            {"id": "q_init", "kind": "initial_consistency"},
            {
                "id": "q_start",
                "kind": "initial_invariant",
                "invariants": r.choice([["s1"], ["s1", "s2"]]),
            },
            {
                "id": "q_keep",
                "kind": "inductive_preservation",
                "transition": "t1",
                "invariants": targets,
                "assume": assume,
            },
            {
                "id": "q_keep_state",
                "kind": "inductive_preservation",
                "transition": "t2",
                "invariants": ["s2"],
            },
            {
                "id": "q_reach",
                "kind": "bounded_reachability",
                "transition": "t1",
                "invariants": r.sample(["s1", "s2", "d1", "d2"], 2),
                "k": r.randint(1, 3),
            },
            {
                "id": "q_refine",
                "kind": "refinement",
                "concrete": "t1",
                "abstract": "t2",
                "assume": assume,
            },
        ]
        unresolved = (
            []
            if self.closed
            else [
                {
                    "id": "u_bounds",
                    "reason": "unbounded_domain",
                    "locator": "generated",
                    "statement": "Updates may leave the declared bounds.",
                }
            ]
        )
        return with_digest(
            {
                "schema": "l9.law-ir/v1",
                "law": {
                    "ref": "GENERATED-LAW",
                    "owner": "example/owner",
                    "statement": "A generated law.",
                    "source": {
                        "artifact": "generated.yaml",
                        "locator": "laws[0]",
                        "revision": "0" * 40,
                        "digest": "sha256:" + "0" * 64,
                    },
                    "obligations": [
                        {
                            "id": "o1",
                            "text": "It holds.",
                            "realized_by": ["query:q_keep"],
                        }
                    ],
                },
                "authority": {
                    "authority_revision": "example/owner@" + "0" * 40,
                    "compilation_profile_ref": "l9.compilation/product-build@1",
                    "stage": "laws",
                },
                "sorts": _SORTS,
                "variables": self.variables,
                "initial": self.initial(),
                "invariants": invariants,
                "transitions": [first, second],
                "queries": queries,
                "unresolved": unresolved,
                "provenance": {
                    "ir_transition": {
                        "from": "l9.contract-ir/v1",
                        "to": "l9.law-ir/v1",
                    },
                    "operations": ["derivation", "formalization"],
                    "authoring": "candidate_formalization",
                },
            }
        )


def _not(node: dict) -> dict:
    return {"op": "not", "args": [node]}


def _nowhere() -> dict:
    """Unsatisfiable within bounds, without folding to a constant."""
    return {
        "op": "and",
        "args": [
            {"op": "lt", "args": [{"var": "a"}, {"const": 1}]},
            {"op": "gt", "args": [{"var": "a"}, {"const": 0}]},
        ],
    }


def with_digest(document: dict) -> dict:
    return {**document, "law_ir_digest": law_ir_digest(document)}


def generated(schema: dict, count: int, *, closed: bool, seed: int = 0) -> list[dict]:
    """The first *count* seeds whose document the schema accepts, in seed order."""
    found: list[dict] = []
    while len(found) < count:
        document = _Generator(seed, closed=closed).document()
        if not law_ir_violations(document, schema):
            found.append(document)
        seed += 1
    return found


# --- one hand-written law with known answers ------------------------------------------------------


# The owner record the law below formalizes, as its owner publishes it.
DOOR_ARTIFACT = b"""laws:
- id: door
  statement: A door opens at most once, and an open door ignores a request.
- id: window
  statement: Not the law under test.
"""
_DOOR_RECORD = {
    "id": "door",
    "statement": "A door opens at most once, and an open door ignores a request.",
}
_DOOR_SOURCE = {
    "artifact": "laws.yaml",
    "locator": "laws[id=door]",
    "revision": "0" * 40,
    "digest": "sha256:"
    + hashlib.sha256(
        json.dumps(_DOOR_RECORD, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest(),
}


def door_artifacts(raw: bytes | None = DOOR_ARTIFACT) -> dict:
    """What the owner has at the revision the law below names."""
    return {("example/owner", _DOOR_SOURCE["artifact"], _DOOR_SOURCE["revision"]): raw}


def door_law() -> dict:
    """A small law whose every query passes, and whose answers depend on each encoding rule.

    A door opens once (``count`` 0 to 1). Branch order (an open door ignores ``go``), frames,
    observations, bounds and the reading of pre and post each decide at least one query.
    """

    def var(name: str, at: str | None = None) -> dict:
        return {"var": name, **({"at": at} if at else {})}

    def op(name: str, *args: dict) -> dict:
        return {"op": name, "args": list(args)}

    def said(word: str) -> list[dict]:
        return [
            {"order": 1, "target": "said", "value": {"sym": word, "sort": "word_t"}}
        ]

    still = {"updates": [], "frame": ["count", "open"], "observations": said("no")}
    opens = {
        "updates": [
            {
                "target": "count",
                "value": op(
                    "ite",
                    op("eq", var("count", "pre"), {"const": 0}),
                    {"const": 1},
                    {"const": 2},
                ),
            },
            {"target": "open", "value": {"const": True}},
        ],
        "frame": [],
        "observations": said("yes"),
    }
    is_open, go = var("open", "pre"), var("go")
    yes = op("eq", var("said"), {"sym": "yes", "sort": "word_t"})
    document = _Generator(0, closed=True).document()
    document |= {
        "sorts": [_SORTS[1]],
        "variables": [
            {
                "name": "count",
                "sort": "int",
                "role": "state",
                "bounds": {"min": 0, "max": 2},
            },
            {"name": "open", "sort": "bool", "role": "state"},
            *_INPUT,
            _OBSERVATION[0],
        ],
        "initial": op(
            "and", op("eq", var("count"), {"const": 0}), op("not", var("open"))
        ),
        "invariants": [
            {
                "id": "open_iff_counted",
                "kind": "state",
                "expr": op("iff", var("open"), op("ge", var("count"), {"const": 1})),
            },
            {
                "id": "opened_once",
                "kind": "state",
                "expr": op("le", var("count"), {"const": 1}),
            },
            {
                "id": "yes_means_it_opened",
                "kind": "step",
                "expr": op(
                    "implies", yes, op("and", op("not", is_open), var("open", "post"))
                ),
            },
            {
                "id": "no_go_no_change",
                "kind": "step",
                "expr": op(
                    "or", go, op("eq", var("count", "post"), var("count", "pre"))
                ),
            },
            {
                "id": "request_in_range",
                "kind": "step",
                "expr": op("le", var("n"), {"const": 2}),
            },
        ],
        "transitions": [
            {
                "id": "door",
                "branches": [
                    {"id": "already", "guard": is_open, **still},
                    {"id": "opens", "guard": go, **opens},
                ],
                "otherwise": still,
            },
            {
                "id": "door.reordered",
                "branches": [
                    {
                        "id": "opens",
                        "guard": op("and", go, op("not", is_open)),
                        **opens,
                    },
                ],
                "otherwise": still,
            },
        ],
        "queries": [
            {"id": "q_init", "kind": "initial_consistency"},
            {
                "id": "q_start",
                "kind": "initial_invariant",
                "invariants": ["open_iff_counted", "opened_once"],
            },
            {
                "id": "q_cons",
                "kind": "consistency",
                "transition": "door",
                "assume": ["open_iff_counted", "opened_once"],
            },
            {
                "id": "q_keep",
                "kind": "inductive_preservation",
                "transition": "door",
                "invariants": [
                    "open_iff_counted",
                    "opened_once",
                    "yes_means_it_opened",
                    "no_go_no_change",
                    "request_in_range",
                ],
            },
            {
                "id": "q_refine",
                "kind": "refinement",
                "concrete": "door",
                "abstract": "door.reordered",
                "assume": ["open_iff_counted", "opened_once"],
            },
        ],
    }
    document["law"]["source"] = dict(_DOOR_SOURCE)
    document["law"]["obligations"] = [
        {
            "id": "o_once",
            "text": "A door opens at most once.",
            "realized_by": ["query:q_keep", "query:q_start"],
        },
        {
            "id": "o_order",
            "text": "An open door ignores a request.",
            "realized_by": ["query:q_refine"],
        },
    ]
    return with_digest(document)

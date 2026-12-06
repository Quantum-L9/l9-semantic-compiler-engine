# PHASE-AUDIT — lifecycle boundary: specification

Campaign `scu-2026-12`, lane PHASE-AUDIT, docs (read-only analysis). The deliverable is
[`PHASE-AUDIT-lifecycle-boundary.md`](PHASE-AUDIT-lifecycle-boundary.md). This spec restates the CTO's
brief as acceptance criteria and records the enumeration method so that the inventory can be
reproduced.

## Inputs

| Input | Coordinate |
|---|---|
| Compiler | `Quantum-L9/l9-semantic-compiler-engine` `main` @ `064cbf9` |
| Authority (read-only) | `Quantum-L9/.github` `main` @ `62055483679ba84c9dc94a375a351f70e01a5939` |
| Principle | operator, 2026-12-06: (1) selection, only what must be declared to choose; (2) lawful compilation and realization from admitted or candidate-only inputs; (3) independent verification by someone other than the producer; (4) acceptance requires the phase-3 proof |

## Acceptance criteria

1. Every gate, refusal, validator and claim-emitting path in the compiler at the recorded main SHA
   appears exactly once, with a file:line citation. The enumeration method below makes the inventory
   reproducible.
2. Each row records the current phase, the correct phase, the witness (or MISSING), the verdict
   (OK, F1 or F2) and the owner.
3. Each F1 and F2 has a reproducing command or test and a minimal proposed fix at its owner.
4. Each Foundation-owned finding names the exact `.github` record id and its evidence, and is marked
   for CTO routing. This audit found none.

Failure modes:
- **F1, "proof gate too early":** a check refuses compilation or realization because phase-3 evidence
  is missing. Admission-only gates placed in phase 2 are reported as F1 as well (F1-2).
- **F2, "declaration as proof":** a closure, admission, "realized", "PASS", "conformant" or
  satisfaction claim rests only on a declaration or a successful structural compile, with no
  independent phase-3 witness.

## Enumeration method

The inventory has two parts, and no site appears in both.

1. **Mechanical (950 rows).** This is an AST walk of every module under `src/l9_semantic_compiler/`,
   by `inventory.py` below. It records:
   - every `raise <Name>(...)` whose `Name` is not a Python builtin exception (refusal, 769);
   - every function whose name starts with `validate`, `verify`, `_validate`, `_verify`, `_rule_`,
     `check_` or `_check_` (validator, 144);
   - every integer `return`, conditional `return`, and `raise SystemExit` in `cli.py` and
     `candidate_synthesis_cli.py` (CLI exit, 37).

   `table.py` renders the rows with the classification rules stated in the report.
2. **Hand-reviewed (72 rows: G1–G34, C1–C30, O1–O8).** These are the gate keys and claim emitters, which are not raise sites:
   - **Gate keys:** every key of `required_checks` in `compile_product`
     (`product/compiler.py:2554-2700`), plus the Stage 8/12 gate checks (`passes/conformance.py:129`).
   - **Claim emitters:** every string literal among `"resolved"`, `"realizable"`, `"realized"`,
     `"birth_ready"`, `"closure_compiled"`, `"pass"`, `"PASS"`, `"admitted"`, `"qualified"`,
     `"complete"`, `"conformant"`, `"rehearsal_passed"` and `SATISFIED` in `src/`.
     - The grep matches exactly those 13 literals:
       `git grep -nE '"(resolved|realizable|realized|birth_ready|closure_compiled|pass|PASS|admitted|qualified|complete|conformant|rehearsal_passed)"|\bSATISFIED\b' 064cbf9 -- src/`.
     - At `064cbf9` it returns 99 hits. The earlier 9-literal grep returned 82.
     - The report's "Claim-emitter grep disposition" maps every hit to a row (C, G or O), a
       consumer, or a non-emitter (comment, docstring, constant or label).
     - A hit is a consumer when it compares or reads the literal, rather than emitting it as
       the result of a check.
   - **Named lanes:** the pending-admission and selection gates named in the brief (A3
     `pattern-to-port-obligations`, A4 satisfaction, `reference_closure`, and `selection_const`, now
     the `selected` block).
3. **Wording screen.** The refusals whose message or context names `receipt`, `conformance`,
   `outcome`, `verdict`, `executed`, `qualif`, `admitted`/`admission`, `realiz`, `evidence`, `attest`
   or `verified` (95 sites) were read by hand for F1. None refuses because phase-3 evidence is
   missing; F1-1 and F1-2 are gate and opt-in paths.

To reproduce, run from the compiler checkout:

```bash
python3 -I inventory.py src/l9_semantic_compiler > rows.json   # 950 rows
python3 -I table.py rows.json > table.md                       # the report's mechanical table
```

`inventory.py`:

```python
"""PHASE-AUDIT inventory: every typed refusal, validator/verifier and CLI exit in the compiler.

argv: <compiler src package dir>. Prints JSON rows: kind, file, line, symbol, detail.
Enumeration (reproducible):
  refusal   : every `raise <Name>(...)` whose Name is not a Python builtin exception
  validator : every function whose name starts with validate/verify/_validate/_verify/_rule_/check_/_check_
  cli_exit  : every `return <int>` and `raise SystemExit` inside cli.py / candidate_synthesis_cli.py
"""

import ast, builtins, json, sys
from pathlib import Path

root = Path(sys.argv[1])
BUILTIN = {
    n
    for n in dir(builtins)
    if isinstance(getattr(builtins, n), type)
    and issubclass(getattr(builtins, n), BaseException)
}
PREFIXES = ("validate", "verify", "_validate", "_verify", "_rule_", "check_", "_check_")
CLI = {"cli.py", "candidate_synthesis_cli.py"}
rows = []
for path in sorted(root.rglob("*.py")):
    rel = path.relative_to(root.parent.parent).as_posix()
    tree = ast.parse(path.read_text())
    stack = []

    class V(ast.NodeVisitor):
        def visit_FunctionDef(self, node):
            if node.name.startswith(PREFIXES):
                rows.append(
                    {
                        "kind": "validator",
                        "file": rel,
                        "line": node.lineno,
                        "symbol": ".".join(stack + [node.name]),
                        "detail": "",
                    }
                )
            stack.append(node.name)
            self.generic_visit(node)
            stack.pop()

        visit_AsyncFunctionDef = visit_FunctionDef

        def visit_ClassDef(self, node):
            stack.append(node.name)
            self.generic_visit(node)
            stack.pop()

        def visit_Raise(self, node):
            exc = node.exc
            name = None
            if isinstance(exc, ast.Call):
                f = exc.func
                name = (
                    f.id
                    if isinstance(f, ast.Name)
                    else (f.attr if isinstance(f, ast.Attribute) else None)
                )
            if name and name not in BUILTIN:
                rows.append(
                    {
                        "kind": "refusal",
                        "file": rel,
                        "line": node.lineno,
                        "symbol": ".".join(stack) or "<module>",
                        "detail": name,
                    }
                )
            if name == "SystemExit" and path.name in CLI:
                rows.append(
                    {
                        "kind": "cli_exit",
                        "file": rel,
                        "line": node.lineno,
                        "symbol": ".".join(stack) or "<module>",
                        "detail": "SystemExit",
                    }
                )
            self.generic_visit(node)

        def visit_Return(self, node):
            if (
                path.name in CLI
                and isinstance(node.value, ast.Constant)
                and isinstance(node.value.value, int)
                and not isinstance(node.value.value, bool)
            ):
                rows.append(
                    {
                        "kind": "cli_exit",
                        "file": rel,
                        "line": node.lineno,
                        "symbol": ".".join(stack) or "<module>",
                        "detail": f"return {node.value.value}",
                    }
                )
            elif path.name in CLI and isinstance(node.value, ast.IfExp):
                rows.append(
                    {
                        "kind": "cli_exit",
                        "file": rel,
                        "line": node.lineno,
                        "symbol": ".".join(stack) or "<module>",
                        "detail": "return " + ast.unparse(node.value),
                    }
                )
            self.generic_visit(node)

    V().visit(tree)
json.dump(rows, sys.stdout)
```

`table.py`:

```python
"""Render the PHASE-AUDIT mechanical inventory (rows.json) as a markdown table with the stated rules."""

import json, sys

rows = json.load(open(sys.argv[1]))
PFX = "src/l9_semantic_compiler/"
APPARATUS = (
    "passes/conformance",
    "passes/fixture_",
    "passes/pytest_suite",
    "passes/harness_",
    "product/rehearsal",
    "product/birth_closure",
    "passes/birth_",
    "passes/driver_factory",
)
SELFCHECK = ("passes/equivalence", "passes/observe", "passes/reference")
SELECTION = ("passes/pattern_port_obligations.py:_validated_selection",)
# Findings override (file:line -> verdict text); kept in sync with the report's findings section.
OVERRIDE = {
    "src/l9_semantic_compiler/passes/projection.py:1107": (
        "2",
        "2 (candidate-only, labelled)",
        "MISSING (no non-test opt-in)",
        "F1-2",
    ),
}
CLI_PHASE = {}


def phase(r):
    f = r["file"][len(PFX) :]
    key = f"{f}:{r['symbol']}"
    if any(key.startswith(s) for s in SELECTION):
        return "1", "1"
    if f.startswith(APPARATUS):
        return "2 (compiles phase-3 apparatus)", "2"
    if f.startswith(SELFCHECK):
        return "2 (producer self-check)", "2"
    if r["kind"] == "validator" and r["symbol"].split(".")[-1].startswith(
        (
            "verify",
            "_verify",
        )
    ):
        return "2/3 (re-verification of a recorded artifact)", "2/3"
    return "2", "2"


print(
    "| # | kind | check (file:line) | symbol | detail | current | correct | witness | verdict | owner |"
)
print("|---|---|---|---|---|---|---|---|---|---|")
for i, r in enumerate(sorted(rows, key=lambda x: (x["file"], x["line"], x["kind"])), 1):
    loc = f"{r['file']}:{r['line']}"
    cur, cor = phase(r)
    if r["kind"] == "refusal":
        wit, ver = (
            "n/a (refusal of an unresolved, malformed or unsupported input; makes no claim)",
            "OK",
        )
    elif r["kind"] == "validator":
        wit, ver = (
            "n/a (structural rule over a compiled or supplied document; emits no acceptance claim)",
            "OK",
        )
    else:
        wit, ver = (
            "n/a (exit code of the command's own result; see the claim table for claims)",
            "OK",
        )
    if loc in OVERRIDE:
        cur, cor, wit, ver = OVERRIDE[loc]
    d = r["detail"].replace("|", "\\|")
    print(
        f"| {i} | {r['kind']} | `{loc[len(PFX) :]}` | `{r['symbol']}` | `{d}` | {cur} | {cor} | {wit} | {ver} | compiler |"
    )
```

## Constraints

- No code change in this lane. The writes are the two files under `docs/campaigns/scu-2026-12/`.
  Fixes become separate lanes the CTO assigns.
- `Quantum-L9/.github` is read only, through the authority checkout. No Foundation-owned check was
  found to be F1 or F2, so no `.github` candidate is proposed.
- The F2-4 fix (reuse only a prior receipt that passed) changes no receipt bytes for a prior
  receipt that passed.
- F2-1 and F2-2 fixes change receipt bytes, so their lanes must regenerate the affected receipts and
  goldens.
- Verification: the reproducing tests named in the report were run on `064cbf9` and pass:
  `tests/test_conformance_stages.py`, `tests/test_scu_p2_computed_closure.py` and
  `tests/test_scu_a4_obligation_binding_satisfaction.py` and
  `tests/test_acceptance_l9_state.py::test_l9_state_consumer_path_is_proven_end_to_end_through_the_cli`.
  The F2-4 reproduction printed in the report runs on `064cbf9` and prints
  `second: no_change validation pass` for a prior receipt that records `result: fail`.
  The `inventory.py` embedded above reproduces exactly 950 rows. The claim-emitter grep returns 99
  hits, and each has a disposition. Full suite: NOT RUN.

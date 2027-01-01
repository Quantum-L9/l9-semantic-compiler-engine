# CORE-DATES: a date without quotes in a declaration

Ordered by SCEF-M219 (lane A) and SCEF-M223. Found by the audit of #296.

## The defect

YAML reads `2020-01-01` as a date and not as a text. An unquoted date was put at every place of every declaration of four synthetic
products (dependency, service, a service with declared stores, node), one build each. 309 places ended in a traceback, for two reasons:

- a compiled document was to hold the date, and JSON has no form for one;
- a list or a mapping was read there.

## What changed

1. **A date that a compiled document would hold is refused** with `INVALID_SPEC`, its place in the declaration and what to write:
   `product-topology: admission.subject: 2020-01-01 is read as a date; write '2020-01-01'`. The refusal is at the one function that every
   digest goes through (`engine/canonical.py`), so every command has it. The product and the node manifest name the place in the declaration.
2. **A date in the place of a list** is refused like a number there, in `require_readable_declarations`.
3. **A declared port realization** holds no date, and `source_surfaces` of a product with one is judged before it is read. A text or a
   number there ended in a traceback too.
4. **The steps of a conformance case** in another shape are refused by the schema check. A date or a number there ended `birth-closure` in a
   traceback.
   A date in a witness is named at the case that is made from it, such as `fixture_cases[1]`, and not at `witnesses[0]`.

## What stays allowed

**A date that no compiled document holds.** The product l9-state dates three decisions in its RepositorySpec that way, and its builds read
past them. Refusing every date would have refused that product. So this lane refuses only where a build ended in a traceback before.

## Evidence

- The same places after the change: all 309 end in a named refusal. The 109 places in the topology, the RepositorySpec and the lock
  where a build passed before still pass. The places in the WorkflowSpec that passed before were not built again.
- The same places with `implementation-build`, `repo-contracts`, `port-realize`, `product-lock` and `birth-closure`: no traceback.
- A dependency that closes completely, with a date at 892 places of its topology, RepositorySpec and conformance cases, each locked and
  closed: one traceback, point 4.
- `tests/test_unquoted_dates.py`.

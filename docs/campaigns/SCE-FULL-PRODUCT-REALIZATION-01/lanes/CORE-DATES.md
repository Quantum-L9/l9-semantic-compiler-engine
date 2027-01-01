# CORE-DATES: a date without quotes in a declaration

Ordered by SCEF-M219 (lane A) and SCEF-M223. Found by the audit of #296.

## The defect

YAML reads `2020-01-01` as a date and not as a text. An unquoted date was put at every place of every declaration of four synthetic
products (dependency, service, a service with declared stores, node), one build each. 309 places ended in a traceback, for two reasons:

- a digest was to be taken over the date, and JSON has no form for one;
- a list or a mapping was read there.

## What changed

1. **A date that a digest is taken over is refused** with `INVALID_SPEC`, its place in the declaration and what to write:
   `product-topology: admission.subject: 2020-01-01 is read as a date; write '2020-01-01'`. The refusal is at the one function that every
   digest goes through (`engine/canonical.py`), so every command has it. The product and the node manifest name the place in the declaration.
2. **A date in the place of a list** is refused like a number there, in `require_readable_declarations`.
3. **A declared port realization** holds no date, and `source_surfaces` of a product with one is judged before it is read. A text or a
   number there ended in a traceback too.
4. **The steps of a conformance case** in another shape are refused by the schema check. A date or a number there ended `birth-closure` in a
   traceback.
   A date in a witness is named at the case that is made from it, such as `fixture_cases[1]`, and not at `witnesses[0]`.

## What stays allowed

**A date that no digest is taken over, and that stands where neither a list nor a mapping is read.** It stands in the compiled declaration,
as before: `ownership.decided` of the RepositorySpec in `repository-spec.ir.yaml`, `decided` of the WorkflowSpec in
`workflow-spec.ir.yaml`. The product l9-state dates three decisions in its RepositorySpec that way. Refusing every date would have refused
that product.

## What built before and is refused now

**A date in a store document** (`port_realizations`), at any place. Most places there ended in a named refusal or a traceback before. These
built, and the date was read as another value:

- `in_shared_scope` of an operation, `shared` of a row, `exclusive` of a record: read as `false`;
- `optional` of a row: read as `true`;
- `with` of a joined text: read as the text `2020-01-01`;
- `reason` of a port without a provider: read as that text too, but only by `port-realize` and `implementation-build`. `package-build` ended
  in a traceback.

The refusal is right: a store must not be generated from a value that was not declared. In the other declarations no place was found
that built before and is refused now (see the evidence for what was built).

## Evidence

- The same places after the change: all 309 end in a named refusal. The 109 places in the topology, the RepositorySpec and the lock
  where a build passed before still pass. The places in the WorkflowSpec that passed before were not built again.
- The same places with `implementation-build`, `repo-contracts`, `port-realize`, `product-lock` and `birth-closure`: no traceback.
- A dependency that closes completely, with a date at 892 places of its topology, RepositorySpec and conformance cases, each locked and
  closed: one traceback, point 4.
- A store document with a date at each of its places, in the three store documents of the synthetic register: on main 9 of 264 places built
  and 42 ended in a traceback; now all 264 are refused by name.
- `tests/test_unquoted_dates.py`.

## Changelog

The entry for the release after 0.27.0 is in `CONSUMER-CHANGES.md` of this campaign. `tests/test_release_identity.py` refuses a section in
`CHANGELOG.md` for a release that is not prepared yet.

## Correction

The message of commit `3c4ec70d` and the first form of this document said that a date stays allowed where no compiled document holds it, and
that only tracebacks became refusals. Both were wrong (audit finding F297-1). The sections above hold the rule.

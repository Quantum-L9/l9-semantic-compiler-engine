# ADR-0018: JSON Schemas that enforce their contract

## Status

Proposed. Source: campaign SCE-BEHAVIORAL-REALIZATION-01, lane C4, 2026-12-23. The binding and the
IR schema it uses are Foundation candidates (Quantum-L9/.github v3.65.0, ADR-055), not admitted.

## Context

`l9.binding/json-schema-2020-12@1` renders `{"type": "object", "x-l9-source": …}`. That schema
accepts every object. The observer returned `x-l9-source` as what the schema means, so P15 compared
the source with its own copy and passed, also after the constraints were removed. `compile` cannot
reach this today: P9 refuses @1 because its source IR is never produced.

## Decision

### 1. @1 is never reported as equivalent

- An @1 artifact is observed as `json_schema_constraints_not_enforced`. A report that holds one is
  `UNRESOLVED`, alone or beside artifacts that pass.
- P15 ends a compilation whose report is not `PASS` with `MATERIAL_SEMANTIC_UNKNOWN`.
- The @1 id, its bytes and its refusal at P9 are unchanged.

### 2. @2 compiles a structural contract, behind a gate

- `compile` with `--pending-admission-gate
  l9.semantic-compiler.gate/json-schema-2-pending-foundation-admission@1`,
  `--candidate-authority-root` and `--candidate-authority-revision` compiles one
  `l9.structural-requirements-ir/v1` document. No other document, and no other binding, compiles
  under the gate.
- Two files are read from git objects at the exact revision: the IR schema and the binding catalog.
  Any other difference at that revision is not read. No revision is named in `src/`.
- The compiler accepts a candidate by its meaning. Every section of the grammar and every field of
  the binding entry that it consumes is pinned by semantic digest in the module that implements it.
  Another text, a missing part and an unknown part are refused by name. The meanings are prose, so
  comparing names would accept a grammar that turns `const` around. Sections that only name, place or
  explain the schema are listed and may change. A pin moves together with the code for the new text.
- The grammar digest and the binding entry are inputs of every stage, of the incremental snapshot and
  of the receipt. The snapshot of a gated compile also holds the validator version, because a no-change
  compile inherits the verdict that validator produced.
- The keyword of each construct comes from the catalog entry. The code holds only how a value is
  rendered.
- The receipt and the provenance of every result under the gate carry the label `admitted: false`, a
  no-change result and the receipt of each stage included. A stage recorded for another candidate
  revision is not reused. The schema file itself carries only the digest reference the binding defines.

### 3. A schema weaker than its contract is never emitted

A document with `unresolved` entries is refused at P9 with `LOWERING_UNAVAILABLE`, and every entry
is named. It is not rendered with a label. @2 states the same rule since Quantum-L9/.github
`79a3a85`.

### 4. Two checks run before the first write

- **Keywords.** The planned bytes are parsed, checked against the 2020-12 meta-schema and reduced to
  their enforcing keywords. The result must equal a second rendering made from the source. Annotations
  are ignored, `$comment` included. An unmapped keyword diverges. A repeated keyword is refused.
- **Producer self-check.** For each construct the compiler derives an instance whose verdict changes
  when that construct alone is taken out, and one with the opposite verdict. `jsonschema` must agree
  with the source on both. The source's verdicts come from an evaluator of the grammar that shares no
  code with the renderer, applied to the document itself and not only to its normal form.

The second check exists because both renderings use the same code and the same catalog maps. A fault
they share passes the first check; the self-check finds it.

A construct is judged in the whole document, else at its own shape, else alone with its type. One
without a pair of instances is listed in `not_witnessed` with a reason and the self-check is
`INCOMPLETE`. That does not fail the compilation: the keywords are still equal. It is a self-check by
the producer and is not conformance evidence.

### 5. The self-check has a stated budget

A valid document may state any bound, up to 50,000 nodes and any pattern of the dialect, so the work of
the self-check must not depend on them.

- The whole check has 6,000,000 steps: half for the whole document, and at most 250,000 for one attempt
  at one construct. A step is one shape judged against one value. The keywords `jsonschema` evaluates,
  copies and pattern matching are charged in the same unit.
- No instance has more than 12,000 values and no derived text more than 12,000 characters.
- `re` is asked about a text only after a counted walk over the same search tree ended within 20,000
  steps. The walk gives no verdict.
- The steps are counted and not timed, so one document has one report on every machine. The report
  states the budget and what was spent.
- **The self-check may cover only part of a contract.** A closed object of 300 text
  fields and a contract of 20 definitions with 12 bounded fields each are covered whole. An object of
  2,000 bounded fields leaves about a third of its constructs open. Each report states its
  `coverage`: how many constructs there are, how many are witnessed, and whether that is the whole
  contract. An open construct is still covered by the keyword check, but a fault there that both
  renderings share would not be found.
- The reasons are `no_deciding_instance`, `instance_over_size_bound`, `work_budget_spent`,
  `pattern_work_unbounded` and `nesting_over_stack_depth`.

### 6. The bounds of a document are those of its schema

- The IR schema allows 256 levels and 50,000 nodes, and an alias counts at each use. The source is read
  with these limits and not with those of a candidate catalog (96 levels, 25,000 aliases). They are
  checked at P0, before anything digests or walks the document.
- An observed schema is parsed strictly, without catalog limits. Its validity is judged in layers,
  because `jsonschema` needs many frames for one level.
- A gated compile runs on a thread of its own, so the depth of the caller does not count. The recursion
  limit is not raised.
- One input limit is the compiler's own: a source text has at most 4 MiB.

### 7. Two older defects of the default route are fixed beside it

Neither belongs to the candidate. Both were there before it and concern every compile.

- **Stale reuse.** A no-change compile inherits the verdict of the prior receipt. The compiler version,
  the equivalence mode, the inputs and the content digests that receipt states must be the current ones.
  Otherwise the outputs are judged again and the incremental record gives the reason. A receipt that
  does not state the version or the mode is not current. An unknown mode is refused at P0. When only the
  judgement changed, a missing output is written. The values are compared with the receipt and are not
  added to the snapshot, so a compile without a prior receipt keeps its bytes. Stage reuse already held
  the version and the mode in its key.
- **Alias expansion.** The loader refuses a YAML document whose aliases add more than 200,000 values or
  4 MiB of text to it, or that contains itself. Before, the first digest wrote every alias out. The
  limits are those of the candidate preflight. A document without aliases is never refused by them.

## Consequences

- The output, receipt and provenance of a default compile without a prior receipt do not change. With one,
  a no-change receipt now also states the equivalence mode of the verdict it inherits.
- The self-check takes less than 1 s for a contract of the size of the published ones, about 2 s for
  an object of 200 bounded fields, and less than 10 s for the largest documents measured.
- A Foundation candidate with any other text for a consumed part needs a compiler change first.
- An exclusive choice between alternatives that already exclude each other stays `not_witnessed`,
  because no value satisfies two of them.
- After admission the gate is retired by a pin move, like ADR-0012 did for ImplementationIR v2.

## Alternatives

- **Keep @1 and add keywords to it.** Rejected: the meaning of a published binding revision does not
  change.
- **Emit an unresolved contract with a label.** Rejected: the label is not in the schema, so a consumer
  would enforce less than the contract without knowing.
- **Test the enforcement only in this repository's tests.** Rejected: that proves the specimens, not the
  contract being compiled.
- **Compare the names of the grammar.** Rejected: that was the first version, and it accepted an
  inverted meaning.
- **Stop the self-check by a clock.** Rejected: two machines would report differently.
- **Estimate the work of a pattern from its text.** Rejected: a sound estimate also refuses ordinary
  patterns such as a repeated `[a-z]+:` prefix.
- **Read the source back from the keywords.** Rejected: two IR forms can render to the same keywords.

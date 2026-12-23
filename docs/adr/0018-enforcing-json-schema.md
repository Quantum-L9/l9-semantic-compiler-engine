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
- The compiler refuses a candidate whose grammar is not exactly the one it implements.
- The keyword of each construct comes from the catalog entry. The code holds only how a value is
  rendered.
- The receipt and the provenance carry the label `admitted: false`. The schema file itself carries
  only the digest reference the binding defines.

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
without a pair of instances is listed in `not_witnessed` and the self-check is `INCOMPLETE`. That does
not fail the compilation: the keywords are still equal. It is a self-check by the producer and is not
conformance evidence.

## Consequences

- Default output does not change.
- The self-check takes up to about 1.2 s for a contract of the size of the published ones.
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
- **Read the source back from the keywords.** Rejected: two IR forms can render to the same keywords.

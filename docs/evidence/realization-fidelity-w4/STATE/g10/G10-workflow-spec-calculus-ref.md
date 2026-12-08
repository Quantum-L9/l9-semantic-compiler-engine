# G10 — l9-state 354a177 WorkflowSpec omits `workflow.calculus_ref` (admitted schema), and Stage 1 did not enforce it

Lane W4-STATE-G10. This is a compiler defect, now fixed in this PR, plus a product declaration gap that is
routed to l9-state.

## Claim verification (from the authority)

- **Which schema is admitted.** The compiler's lock names it: `semantics.lock.yaml:85`
  `workflow_spec_schema: l9.schema/workflow-spec@1`. That schema is
  `authority/admitted/semantic-compiler-foundation/semantics/workflow_spec.schema.yaml`, `artifact_id:
  l9.schema/workflow-spec@1`, owner `Quantum-L9/.github`. Its sha256 is
  `547e6e3bc1438c46da6dc57848c8c6d111989148b83721f16fb9aa22f941b644`.
- **What it requires.**
  - Top level, lines 9-25: fifteen sections (`schema`, `workflow`, `purpose`, `authority`, `inputs`,
    `preconditions`, `state_machine`, `passes`, `transitions`, `failure_semantics`, `recovery`, `outputs`,
    `receipts`, `validation`, `provenance`, `unknowns`).
  - `workflow`, lines 31-37: `id`, `name`, `version`, `status`, `semantic_owner`, `calculus_ref`.
  - `state_machine`, lines 56-59, and `unknowns`, lines 80-82, have nested required fields of their own.
  - Semantic rules, lines 83-89, include `calculus_ref_must_resolve` (line 85) and
    `blank_or_omitted_values_must_not_be_silently_defaulted` (line 87).
- **Where it is not.** The schema is not in `Quantum-L9/.github` at the pinned revision `95015fcb` (git grep finds
  no `l9.schema/workflow-spec@1`). There, `calculus_ref` appears only as `calculus_ref: null` in
  `templates/semantic-authoring/workflow-spec.yaml:12`. The compiler's admitted foundation bundle is the authority
  that carries it (lock mode `assumed_admitted_bundle`).
- **The defect.** Before this PR, Stage 1 (`src/l9_semantic_compiler/passes/validate.py`, `validate_seed`,
  workflow branch) checked six keys: `workflow`, `inputs`, `preconditions`, `passes`, `outputs`, `receipts`. A
  WorkflowSpec without `workflow.calculus_ref` passed. **Confirmed.**
- **The specimen.** `tests/specimens/l9-state-354a177/workflow-spec.yaml`, byte-identical to
  `Quantum-L9/l9-state@354a177e:workflow-spec.yaml`, declares `workflow.id/name/version/status/semantic_owner` but
  no `calculus_ref`. **Confirmed.** The specimens `l9-state-202a630`, `-281712e`, `-711da68`, `-ae0c3f8`,
  `-ec92985` and `content-to-record` also omit it. `tests/specimens/l9-state` and the compiler's own
  `workflow-spec.yaml` declare `calculus_ref: l9.workflow-calculus/global@1` and pass.

## The fix (this PR)

- **Stage 1 uses the admitted schema.** `validate_seed` validates every `l9.workflow-spec/v1` against a
  byte-exact packaged copy, `src/l9_semantic_compiler/resources/workflow_spec.schema.yaml`. The copy is
  sha256-bound in code, and its byte identity with the admitted bundle is asserted by a test. It replaces the
  hard-coded key list.
- **What is refused.** Any omitted required field, at any declared depth, is refused. So is any required field
  that is present but null or blank, under the `blank_or_omitted_values_must_not_be_silently_defaulted` rule.
  Type and const violations are refused too, through the existing `schema_violations` interpreter.
- **The error.** Refusals are typed: `InvalidSpec` (`l9.semantic-compiler.error/INVALID_SPEC`), with message
  `WorkflowSpec <field>: <problem> (l9.schema/workflow-spec@1)` and diagnostics `schema_ref`, `field` and `rule`.
- **The tests.** `tests/test_workflow_spec_seed_schema.py` is registered in `Repo.mk` `repo-test-fast`. It was 12
  red / 2 green at the red commit and is 14 green at the fix.
- **Out of scope.** `calculus_ref_must_resolve`, i.e. resolving the ref against the calculus registry, is not
  enforced at Stage 1. Stage 1 now guarantees presence and non-blankness. Resolution stays with the stages that
  hold the registry.

## Re-run of the l9-state 354a177 rehearsal with the fixed compiler

`l9-semantic-compiler birth-closure --source-root <prepared specimen copy> --source-revision
354a177e0fa7e3e50d7954df00ea9b5f796fccf7` now exits **2**, `status: refused`, `typed_failure:
l9.semantic-compiler.error/INVALID_SPEC`, field `workflow.calculus_ref`
([`birth-closure-after-fix.log`](birth-closure-after-fix.log)). The run of record before the fix exited 0 with
`closure_compiled`.

**The denominator changes.** Under the fixed compiler no closure is built, so neither the independent runner nor
the compiler's rehearsal executes anything:

| | Before the fix (run of record, `rehearsal-354a177/`) | After the fix |
|---|---|---|
| birth-closure | exit 0, `closure_compiled` | exit 2, refused at Stage 1 (`workflow.calculus_ref`) |
| Independent runner: cases | 0 pass, 70 error, 4 not executed | 0 executed; all 74 unresolved |
| Independent runner: obligations | 24 error, 7 unresolved | all 31 unresolved |
| Owner of the blocking refusal | Quantum-L9/l9-conformance + closure contract (G1) | Quantum-L9/l9-state (G10-P) |

The recorded `rehearsal-354a177/` evidence is left as run. It predates this fix, and its closure compiled only
because Stage 1 did not enforce the admitted schema.

## Gap

| # | Gap | Taxonomy class | Owner repository | Evidence |
|---|---|---|---|---|
| G10-P | l9-state 354a177's `workflow-spec.yaml` omits `workflow.calculus_ref`, which the admitted `l9.schema/workflow-spec@1` requires (rules `calculus_ref_must_resolve`, `blank_or_omitted_values_must_not_be_silently_defaulted`). With Stage 1 enforcing the schema, the product refuses before any later stage runs. | missing product declaration | Quantum-L9/l9-state | `tests/specimens/l9-state-354a177/workflow-spec.yaml:2-9`; `authority/admitted/semantic-compiler-foundation/semantics/workflow_spec.schema.yaml:31-37,85,87`; `g10/birth-closure-after-fix.log` |

## Routing issue draft (for Quantum-L9/l9-state; the CTO files it)

**Title:** `workflow-spec.yaml` omits `workflow.calculus_ref`, required by the admitted `l9.schema/workflow-spec@1`

**Body:**

> At `354a177e0fa7e3e50d7954df00ea9b5f796fccf7`, `workflow-spec.yaml` declares `workflow.id`, `name`, `version`,
> `status` and `semantic_owner`, but no `workflow.calculus_ref`. The admitted WorkflowSpec schema
> `l9.schema/workflow-spec@1`, which the semantic compiler pins (`semantics.lock.yaml`
> `workflow_spec_schema`), requires `workflow.calculus_ref`. It does so under the semantic rules
> `calculus_ref_must_resolve` and `blank_or_omitted_values_must_not_be_silently_defaulted`.
>
> Until l9-semantic-compiler-engine W4-STATE-G10, the compiler's Stage 1 did not enforce this, so the omission
> was invisible. With Stage 1 enforcing the admitted schema, `birth-closure` refuses this repository at Stage 1:
> `INVALID_SPEC`, `WorkflowSpec workflow.calculus_ref: required field missing (l9.schema/workflow-spec@1)`.
> No closure is built and no conformance case runs.
>
> **Requested:** declare `workflow.calculus_ref` with the workflow calculus this workflow is written in. The
> compiler's own WorkflowSpec and the earlier `tests/specimens/l9-state` declare
> `l9.workflow-calculus/global@1`, but choosing the value is l9-state's decision. Then re-derive anything bound to
> the WorkflowSpec digest. The compiler will not default or invent this value.
>
> Evidence: `Quantum-L9/l9-semantic-compiler-engine` `docs/evidence/realization-fidelity-w4/STATE/g10/`.

## How the existing tests are carried (CTO ruling A)

Enforcing the admitted schema made 72 existing tests in 13 modules refuse at Stage 1, with one message:
`WorkflowSpec workflow.calculus_ref: required field missing`. All 72 pass at the base validator. The CTO ruled
this a **fixture defect**: the immutable specimens lack a field that the admitted schema requires.

- **One shared overlay.** `tests/workflow_calculus_overlay.py` adds `workflow.calculus_ref` to **temporary
  copies only**, and refuses a path under `tests/specimens`.
- **The overlay value is not chosen.** It is the compiler's own admitted self-host declaration
  (`workflow-spec.yaml:10`), read at import and checked against the admitted foundation's
  `semantic_compiler.yaml:137` `workflow_semantics.workflow_calculus_ref`. Both are `l9.workflow-calculus/global@1`.
- **Where it applies.** At each module's existing copy point. The `repo-contracts` helpers get an overlaid
  whole-tree temporary copy, so root-relative paths are unchanged.
- **Negative tests.** `tests/test_workflow_spec_seed_schema.py` pins the set of committed specimens lacking
  `calculus_ref` (`content-to-record`, `l9-state-202a630`, `-281712e`, `-354a177`, `-711da68`, `-ae0c3f8`,
  `-ec92985`). Each raw specimen refuses at Stage 1 with `INVALID_SPEC` naming `workflow.calculus_ref`, and its
  bytes are unchanged.
- **Two assertions that move, both explained in the tests:**
  - `test_content_to_record_specimen.py`: the committed `compiled/` evidence was compiled from the raw specimen,
    and the fresh compile is overlaid. Everything still matches except `provenance.workflow_spec_digest` (shown
    to equal the raw vs the overlaid document digest) and the `manifest_digest` that binds it. The committed
    evidence is not regenerated.
  - `test_rehearse_product.py`: the pinned 711da68 conformance-IR digest moved. Only the subject/provenance
    closure and fixture-IR digests differ; obligations and cases are equal.
- **Result.** The 35 modules that touch specimens, WorkflowSpecs or the compile path: 1058 passed, 4 skipped
  (the 4 skips are unchanged from base).

**No overlaid run is presented as a real specimen's result.** The real l9-state @354a177 refuses at Stage 1
(G10-P).

# Semantic Compiler global semantic enrichment pack

Authority baseline: `Quantum-L9/.github@e24c0c2dddb04fb924ff88f8f8962080b51b94ec`

This pack adds only reusable semantics introduced by `l9-semantic-compiler` and extends existing global compiler law rather than duplicating it.

## New canonical files

- `semantics/semantic_compiler.yaml`
- `semantics/compiler_stage_receipt.schema.yaml`
- `semantics/target_observation.schema.yaml`
- `semantics/compiler_projection_metadata.schema.yaml`
- `semantics/workflow_calculus.yaml`
- `semantics/workflow_spec.schema.yaml`

## Existing files to patch

- `semantics/canonical_sources.yaml`
- `semantics/contracts.yaml`
- `semantics/receipt_catalog.yaml`
- `semantics/error_taxonomy.yaml`
- `semantics/semantic_dependency_model.yaml`
- `semantics/binding_catalog.yaml`

Exact additions are in `patches/` and are bound to the baseline revision above.

## Unknowns retired by this pack

1. exact admitted WorkflowSpec schema coordinate -> `l9.schema/workflow-spec@1`
2. exact admitted Workflow Calculus coordinate -> `l9.workflow-calculus/global@1`
3. exact typed compiler failure coordinates -> `l9.error/compiler/*` additions
4. exact target-observation contract -> `l9.contract/semantic-compiler-target-observation@1`
5. exact resumable-stage receipt contract -> `l9.contract/semantic-compiler-resumable-stage@1`
6. exact resumable-stage receipt family/schema -> `l9.receipt/compiler-stage@1` / `l9.schema/compiler-stage-receipt@1`
7. exact workflow projection binding coordinates -> two canonical binding coordinates
8. exact compiler projection metadata schema -> `l9.schema/compiler-projection-metadata@1`
9. compiler-owned reusable target-binding ownership rule -> defined in `semantic_compiler.yaml`
10. compiler-domain contract coordinate family -> rooted at `l9.contract/semantic-compiler-domain@1`

## Intentionally still unresolved

- executable Semantic Compiler conformance profile coordinate: owned by `l9-conformance`
- exact State-backed compilation boundary: owned by `l9-state`
- exact repository-local filesystem paths for compiler-domain ledgers: owned by the `l9-semantic-compiler` RepositorySpec

Those three should not be invented in global `.github` semantics.

## v0.5 effect

Once this pack is admitted and the compiler rebinds to the new `.github` revision, v0.5 may validate `l9.receipt/compiler-stage@1` and enable selective cross-attempt stage reuse when all currentness predicates pass.

## Operator ruling (2026-12-08): `workflow.calculus_ref` is optional

Basis: the operator's ruling on witness finding W1, "Compiler over-reaches", revived as SCE-REL
lane C-W1 by master ruling MR13 and decision SCEREL-D4 (2026-12-09). No admitted
`Quantum-L9/.github` revision carries a WorkflowSpec schema; the requirement existed only in this
vendored pack, so the compiler refused WorkflowSpecs (l9-state@354a177) that global law accepts.

Change: `semantics/workflow_spec.schema.yaml` drops `calculus_ref` from `properties.workflow.required`;
no other byte changes (sha256 `16c7e59d6230ce29660c2c4974fa2f1fe9f47bfc62ce3ccccd72b18f1d67f1dd`, the
same bytes as the packaged `src/l9_semantic_compiler/resources/workflow_spec.schema.yaml`). The
semantic rule `calculus_ref_must_resolve` is kept: an absent `calculus_ref` passes Stage 1 and is
reported as not declared, never filled in; a declared one must be non-blank and must name
`l9.workflow-calculus/global@1`, the `artifact_id` of `semantics/workflow_calculus.yaml`, which the
compiler ships byte-exact as package data.

## SCE-REPIN (2026-12-10): the admitted bytes supersede the C-W1 ruling above

Quantum-L9/.github admitted v3.55.0 at `88f6f96c2c1d7b61d7be3ede05df603f2174110b` (#349, ADR-046).
Its `semantics/workflow_spec.schema.yaml` (blob `de85ebad`, sha256
`547e6e3bc1438c46da6dc57848c8c6d111989148b83721f16fb9aa22f941b644`) keeps `calculus_ref` in
`properties.workflow.required`. ADR-046:81 requires the compiler copy to be reconciled to those
admitted bytes, and operator ruling SCEREL-D1 states "an admitted .github schema outranks a
compiler-side relaxation". `semantics/workflow_spec.schema.yaml` here and the packaged copy are now
byte-exact to the admitted blob: an absent `calculus_ref` is refused at Stage 1 naming the field;
a declared one must still resolve under `calculus_ref_must_resolve`.

`semantics/workflow_calculus.yaml` is byte-identical to the admitted blob (`4c1f695a`). The other
four files under `semantics/` and the six patches are not carried by admitted v3.55.0 (no
`l9.semantic-compiler-domain`, compiler-stage-receipt, target-observation or
projection-metadata artifact, and neither workflow projection binding, Quantum-L9/.github#323),
so they stay assumed through this bundle: typed Unknowns owned by Quantum-L9/.github, never
claimed admitted. Evidence: `docs/evidence/state-first/SCE-REPIN.md`.

`ADMISSION_STATE.yaml` lists, per coordinate, what `1a98aa83` (v3.63.0) carries and what stays assumed.

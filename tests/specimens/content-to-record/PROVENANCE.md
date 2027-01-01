# content-to-record specimen — provenance

Source pack: `L9_Content_to_Record_Semantic_Spec_v1.1.zip`
SHA256: `b2febc30b0fb3dc0ebfc2cc60afee8458dce44d644679bd522b3d675290b03c9`

Candidate semantic source for `l9.content-to-record` v1.1 — a provider-neutral node that turns one
content item into one target record. It is a **candidate**: six material unknowns are declared across
`product-topology.yaml` (three), `repository-spec.yaml` (two) and `workflow-spec.yaml` (one), and
none of them are resolved here.

## What was taken

`product-topology.yaml`, `repository-spec.yaml`, `workflow-spec.yaml`, and the domain contract
`contracts/content_to_record.yaml`, plus a copy of this repository's `contracts/compiler-core.yaml`
so the specimen compiles without reaching outside itself. `capture.yaml`, `profiles/`, `sources/`
and `evidence/` are not included: they are authoring artefacts of the candidate, not compiler
inputs, and the compiler does not read them.

## Two edits were required to compile it

Both are corrections to the candidate, not to the compiler, and both are visible in the diff:

1. **`repository-spec.yaml` had no `projection_compilation`.** `l9.repository-semantics/v1`
   requires the block and `passes/validate.py` refuses the document without it. The added block
   declares the authored-README projection from `repository_spec` + `product_topology`. No pass
   consumes it yet, so it adds no domain meaning — it makes an existing requirement explicit.
2. **`product-topology.yaml` had no `provenance.source_revision`.** The pinned
   `product_topology.schema.yaml` requires it. The value is `Unknown` because the product
   repository does not exist yet, which is what the pack already says elsewhere
   (`source_repository: candidate_not_created`). Editing the topology changes its bytes, so
   `provenance.current_revision` moves to `product-topology@0.2.1` and the repository spec's
   `product_binding.topology.digest` is recomputed — the pack's own
   `stale_topology_binding_policy: fail_closed` makes that mandatory, and
   `test_the_exact_topology_binding_is_current` holds it.

Before these edits `product-lock` refused the pack twice: `RepositorySpec missing
projection_compilation`, then `derived lock inputs and outputs must stay inside the target root`
(the lock is a file in the product repository, so it is written inside the source root). The second
is a usage fact, not a defect, and the test writes it there.

## Two further corrections (review of #57)

Neither changes domain meaning; both make the specimen's remaining blockers the product's own.

3. **The five domain contracts were not resolvable.** `contracts/content_to_record.yaml` is a
   custom document (`l9.content-to-record.domain-contracts/v1`) the compiler indexes no identity
   from, so `capability_closure_resolved`, `required_ports_resolved` and
   `required_adapters_resolved` were false and contract edits left the build unchanged. Each of
   the five declarations is now its own file under `contracts/content_to_record/`, carrying the
   original header and the declaration's lines byte-for-byte, and the repository spec declares
   each as a `coordinate` with its raw-bytes `digest`. One file binds exactly one identity, so
   the file digest proves that identity's declaration, and any material change fails the closure
   closed until it is re-declared. The domain-wide `invariants` stay in
   `contracts/content_to_record.yaml` (now `semantic_role: domain_invariants`).
4. **The inherited architecture obligation was missing.** `l9.node-archetype/worker@1` inherits
   `l9.pattern/authority-candidate-admission@1` from `semantic-capability@1`; the topology now
   declares it. The revision moves to `product-topology@0.2.2` and the digest binding is
   recomputed.

After both, the only false gates are `repository_structure_realized` (no implementation source:
the declared `src/` root does not exist) and `unresolved_hard_semantic_gaps_empty` (the six
declared unknowns).

## `compiled/` is evidence, not input

`compiled/` holds the output of one real run against `Quantum-L9/.github@88f6f96c2c1d7b61d7be3ede05df603f2174110b`
(SCE-REPIN, v3.55.0). The raw `workflow-spec.yaml` omits `workflow.calculus_ref` and refuses at
Stage 1 (G10), so the run compiled a temporary copy of these inputs with the one shared overlay
(`tests/workflow_calculus_overlay.py`, adding `calculus_ref: l9.workflow-calculus/global@1`); the
committed inputs are unchanged. The exact command is in `docs/evidence/state-first/SCE-REPIN.md` §7:

```
product-lock  → semantics.lock.yaml (written at .l9/authority-lock/ in the product root)
product-build → product-manifest.yaml, product-topology.ir.yaml,
                repository-spec.ir.yaml, workflow-spec.ir.yaml
```

`product-build` exits **2** for this pack, which is its "compiled, not resolved" code: the manifest
and the three IR documents are written and the unresolved set is reported. That is the correct
outcome — a candidate with six declared unknowns cannot compile resolved, and the test asserts the
unresolved ids are exactly the declared ones rather than a subset that happened to pass.

SCE-BEHAVIORAL-REALIZATION-01 C1 (2026-12-23, `docs/adr/0015`) re-recorded `semantics.lock.yaml` alone,
at `Quantum-L9/.github@218057b0`: `product-lock` now also writes the two stage-profile catalogs. The
other four documents are byte-identical to the previous record. Lane C3 (`docs/adr/0017`) re-recorded
the same file again, for the three files of the pattern-derivation group, with the same result.

The v3.63.0 pin (`docs/adr/0021`) re-recorded `semantics.lock.yaml` and `product-manifest.yaml` at
`Quantum-L9/.github@1a98aa83`: only revision fields, re-vendored catalog digests and digests derived from them.
The three IR documents are byte-identical. The v3.64.0 pin (`docs/adr/0022`) re-recorded the same two at `bd9cf664`
with the same result, and so did the v3.66.0 pin (`docs/adr/0026`) at
`6f4ab2cf`, the v3.67.0 pin (`docs/adr/0028`) at `4926bd02` and the v3.67.1 pin (`docs/adr/0033`) at `d0078430`.

Lane CORE-COMPILATION re-recorded `product-manifest.yaml`: it has no `conformance.compilation` while nothing is compiled, and so a new
`manifest_digest`. What stood there is in the new `conformance-stages.yaml`. The other documents are byte-identical.

The test regenerates everything from the source files; it does not read `compiled/`. The directory
is kept so the compiled node can be inspected without running the compiler.

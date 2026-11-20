# content-to-record specimen — provenance

Source pack: `L9_Content_to_Record_Semantic_Spec_v1.1.zip`
SHA256: `b2febc30b0fb3dc0ebfc2cc60afee8458dce44d644679bd522b3d675290b03c9`

Candidate semantic source for `l9.content-to-record` v1.1 — a provider-neutral node that turns one
content item into one target record. It is a **candidate**: six material unknowns are declared in
`product-topology.yaml` and none of them are resolved here.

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

## `compiled/` is evidence, not input

`compiled/` holds the output of one real run against `Quantum-L9/.github@dcd9d009`:

```
product-lock  → semantics.lock.yaml
product-build → product-manifest.yaml, product-topology.ir.yaml,
                repository-spec.ir.yaml, workflow-spec.ir.yaml
```

`product-build` exits **2** for this pack, which is its "compiled, not resolved" code: the manifest
and the three IR documents are written and the unresolved set is reported. That is the correct
outcome — a candidate with six declared unknowns cannot compile resolved, and the test asserts the
unresolved ids are exactly the declared ones rather than a subset that happened to pass.

The test regenerates everything from the source files; it does not read `compiled/`. The directory
is kept so the compiled node can be inspected without running the compiler.

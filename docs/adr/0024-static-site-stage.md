# ADR-0024: A website compiles to its complete static site source

## Status

Proposed. Source: campaign WB-SCE-CANONICAL-REALIZATION-01, 2026-12-27. The binding it implements,
`l9.binding/astro-static-website@2`, is a Foundation candidate (`Quantum-L9/.github` ADR-062) and is
not admitted. It is read only under the ImplementationIR v2 pending-admission gate.

Since 2026-12-29 the binding is admitted (Semantic Foundation v3.67.0) and a website needs no gate
([ADR-0028](0028-authority-pin-v3.67.0.md)). The text below is as it was written.

## Context

- A `website` product resolved to a ProductManifest and an ImplementationIR v2, and then stopped. No
  stage turned that into files.
- The files were made on another path. `compile` read a hand-kept request that named two bindings only
  this compiler defines, `templated-text@1` and `opaque-asset@1`. Nothing tied a site to its topology,
  its manifest or an admitted binding.

## Decision

1. **`package-build` takes a website too.** A binding that declares both output forms and a site
   realization contract is lowered by `passes/static_site.py`. Everything around the emitter is the
   code of ADR-0013: re-verification of Stage 14, artifact manifest, receipt, transactional write,
   `verify_package_build`.
2. **No second renderer.** An output is lowered and rendered by `passes/templated_text.py` and planned
   by `passes/plan.py`, unchanged. The two names above stay valid for `compile`. On this path they are
   internal forms and never appear as a binding.
3. **One contract, found and not guessed.** It is the document a provided capability names, bound by a
   RepositorySpec source with a coordinate and digest. The digest comes from the index the
   ProductManifest closed over. None, or more than one, is refused.
4. **Inputs are exact.** Each semantic input, template and asset is read inside the product root at its
   declared digest. An input names its owner and revision. A semantic spec that states another id or
   revision than the contract names is refused. So a content package of another product that changed is
   a refusal until the contract names the new one.
5. **Routes and served pages are one set.** Astro serves a file under `src/pages`, and an HTML document
   under `public`, at a path its name decides. A route whose file is served elsewhere is refused, and
   so is a page or endpoint no route declares. A dynamic segment names no exact path and is refused.
   A font, picture or stylesheet is not a route. It is an output the contract lists at its digest.
6. **The record says what each file was read from**: its template or asset, and the semantic inputs its
   values select. A changed input reaches the files that name it and no others.
7. **`package-build` accepts the ImplementationIR v2 gate**, as `implementation-build` does. A lock, a
   manifest or an IR is never admitted by it, and the output is labelled `pending_admission`.

## Consequences

- A website is `built_unrealized`. The binding reserves realization for independent conformance.
- The compiler builds the site source and not the site. Installing Astro and running its build stay
  with the consumer, inside its own isolation.
- `birth-closure` has no form for a website yet, so its conformance evidence is bound by the consumer.
- After admission the authority pin moves and the gate is not needed. The emitter does not change.

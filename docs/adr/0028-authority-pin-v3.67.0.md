# ADR-0028: Authority pin at Semantic Foundation v3.67.0

## Status

Proposed. Source: campaign SCE-FULL-PRODUCT-REALIZATION-01, 2026-12-29.

## Context

- `.github` #479 (v3.67.0) carries the owner's decision, and the Foundation's own verifier on its main `14c9e34` reads it
  ADMITTED.
- It changes one catalog this compiler consumes: `binding_catalog.yaml` gains `l9.binding/astro-static-website@2`, the
  binding [ADR-0024](0024-static-site-stage.md) implements. The admitted entry is, byte for byte, the candidate the
  emitter was written and tested against.

## Decision

1. **The pin moves to `4926bd02f15716e07e472630a59b0eded081c198`.** `6f4ab2cf` becomes a historical replay with its own
   binding catalog. Evidence: [PIN-MOVE.md](../evidence/authority-pin-v3.67.0/PIN-MOVE.md).
2. **A website builds without a gate.** `package-build` reads the binding from the pinned catalog and reports
   `binding_admission: admitted`. The emitter does not change. The binding is chosen only when the product names it.
3. **A replay is judged on its provider inputs when its topology schema is the pinned one.** The check compared the
   lock's revision with the pin, so a v3.66.0 lock would have lost its provider verdicts, a refusal included, only
   because the pin moved. It now compares the schema.
4. **`authority_status: admitted` names v3.67.0.** l9-conformance refuses the claim until it records that release.

## Limits

- A lock of v3.64.0 or v3.63.0 with provider inputs has no provider verdict in a replay. Their schema text differs from
  the one implemented here (`provider_prohibited`). The stage reads `unknown`, never `pass`. This holds since ADR-0026.
- The rules v3.66.0 admits and this compiler does not lower are unchanged ([ADR-0026](0026-authority-pin-v3.66.0.md)),
  without the stage result, which ADR-0027 adds.
- No real client site was built here.

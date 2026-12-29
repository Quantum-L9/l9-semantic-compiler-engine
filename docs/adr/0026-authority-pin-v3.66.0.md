# ADR-0026: Authority pin at Semantic Foundation v3.66.0

## Status

Proposed. Source: campaign SCE-FULL-PRODUCT-REALIZATION-01, 2026-12-29.

## Context

- `.github` #488 (v3.65.0) and #492 (v3.66.0) carry the owner's decisions. The Foundation's own verifier, run on its
  main `8dcd7a7b`, reads both ADMITTED.
- v3.65.0 changes no catalog this compiler consumes. v3.66.0 (its ADR-061) changes four and adds ImplementationIR v4.
- Its topology schema states two rules this compiler did not have: a prohibited provider refuses the product, and an
  outbound adapter may be a composition of a consumed product. A build with provider inputs refuses a schema whose
  text it does not implement, so the pin could not move without an answer to both.

## Decision

1. **The pin moves to `6f4ab2cfd6956353335612ba3ede6789233ff58d`, straight from v3.64.0.** `bd9cf664` becomes a
   historical replay with its own bytes of the four catalogs. Evidence:
   [PIN-MOVE.md](../evidence/authority-pin-v3.66.0/PIN-MOVE.md).
2. **A prohibited provider refuses the product.** `provider_prohibited` names each input that gives it. It was
   `provider_not_permitted`, an open question. This holds in a build with provider inputs, by the provider's name, its
   technology or its binding.
3. **An adapter composition is refused by name, not ignored.** Its three texts are bound by digest like the implemented
   ones, in a separate table (`REFUSED_PARTS`). A lock of an earlier revision keeps the field as it was, descriptive.
4. **ImplementationIR v4 is pinned and nothing emits it.**
5. **`authority_status: admitted` names v3.66.0.** l9-conformance refuses the claim until it records that release.

## Admitted, and not implemented here yet

| Rule of v3.66.0 | What this compiler does today |
| --- | --- |
| `l9.binding/python-http-service@1` | not chosen for a service; `package-build` refuses as before |
| Adapter compositions | refused, `LOWERING_UNAVAILABLE` |
| `decided_by` on a workflow transition | not read; the guard stays an unresolved obligation |
| Stage result `not_applicable` | a stage with nothing to judge still reads `pass` and states that it judged 0 entries |

## Consequences

- A product built at v3.64.0 replays byte-identically. A new lock changes the revision and the digests derived from it.
- A command given `--authority-root` verifies a lock against the current pin only, so it needs a new lock.
- A dependency closure compiled at this pin gets no receipt from l9-conformance v0.4.0, which records v3.64.0 only.

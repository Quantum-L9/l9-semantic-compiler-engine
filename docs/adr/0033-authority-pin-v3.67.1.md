# ADR-0033: Authority pin at Semantic Foundation v3.67.1

## Status

Proposed. Source: campaign SCE-FULL-PRODUCT-REALIZATION-01, 2026-12-29.

## Context

- `.github` #498 (v3.67.1) carries the owner's decision, and the Foundation's own verifier on its main `3ce382a` reads it
  ADMITTED.
- It changes one file, `projection_profiles.yaml`: the ledger of admitted conformance profiles gains
  `l9.fixture-profile/core@2`. This compiler does not read that file.
- A closure states the revision it was compiled at, and l9-conformance grades it by what that release admits. Below
  v3.67.1 a dependency bound to `core@2` stays a rehearsal, whatever it proves.

## Decision

1. **The pin moves to `d00784301547a2e3fd97ff2fbb36b22093d7deff`.** `4926bd02` becomes a historical replay without a catalog
   of its own. Evidence: [PIN-MOVE.md](../evidence/authority-pin-v3.67.1/PIN-MOVE.md).
2. **A pin moves for what a closure is graded by**, not only for what the compiler reads.
3. **A v3.67.0 replay keeps its decided workflow guards.** The compiler began to lower them when `4926bd02` was the pin.
4. **`authority_status: admitted` names v3.67.1.** l9-conformance main (#52) records it. No release of l9-conformance does
   yet.

## Consequences

- No output changes but the revision and the digests that contain it. Every product is compiled again to state it.

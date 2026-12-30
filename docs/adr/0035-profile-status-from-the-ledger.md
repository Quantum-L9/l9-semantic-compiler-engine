# ADR-0035: The status of a conformance profile comes from the ledger

## Status

Proposed. Source: campaign SCE-FULL-PRODUCT-REALIZATION-01, 2026-12-30. The compiler's part of SCE-FPR-B09, and item 4 of
the handoff of l9-conformance.

## Context

- `product-lock` wrote `candidate_not_admitted` for every conformance profile, from a constant. It was true when ADR-0008
  was written.
- Semantic Foundation v3.67.1 holds seven admitted profiles in `projection_profiles.yaml`, each by the digest of its file.
  `l9.fixture-profile/core@2` is one of them.

## Decision

1. **`product-lock` reads the ledger at the pinned revision.** It writes `admitted` for a profile the ledger holds under
   exactly the digest of the bytes it binds, and `candidate_not_admitted` for every other one. The same id with other bytes
   is a candidate.
2. **The claim is checked, not believed.** A build has no authority store at hand, so the compiler records the ledger's
   entries in `ADMITTED_RELEASE.yaml`, beside the release they belong to. A lock that claims more fails its coordinate.
   `product-lock` refuses a ledger that is not the recorded one.
3. **Only a lock of the pinned revision can claim it.** A replay keeps what it could state.
4. **A lock that says less stays valid**, so no existing lock has to be derived again.
5. **The status is information about the authority.** It gives no verdict. l9-conformance does not read it: it grades by
   its own record of the release.

## Consequences

- A lock derived again with a profile of the ledger changes in that one field, and so do the manifest and the digests that
  contain it.
- A move of the authority pin has to move the recorded entries. `tests/test_profile_ledger.py` fails until it does.
- A product without a declared profile reads no ledger and does not change.

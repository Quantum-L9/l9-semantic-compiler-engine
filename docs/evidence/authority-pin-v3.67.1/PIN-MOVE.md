# Pin move evidence: 4926bd02 (v3.67.0) to d0078430 (v3.67.1)

Decision record: [ADR-0033](../../adr/0033-authority-pin-v3.67.1.md).

## 1. The target revision

- `.github` #498, merged as `d00784301547a2e3fd97ff2fbb36b22093d7deff`; captured evidence in #501.
- `docs/semantic-foundation/v3.67.1/admission-decision.json` there: `decision: admit`, candidate `a537a58b`, owner record
  issue comment 8200024933.
- `git rev-parse d0078430:semantics` gives `157fdbe7b1499778da233dba745182ac0c471e69`.
- `admission_runtime.evaluate_release` of `.github` main `3ce382a`, offline: v3.67.1 ADMITTED, no reasons.

## 2. Catalog census

None of the twenty-two pinned catalogs changes. The release changes `projection_profiles.yaml` alone (5 lines added).
`tests/test_authority_pin_move_v3_67_1.py` checks this against the real git objects.

## 3. Re-baselined digests and their proof

Every leaf compared, on the Node birth closure, the State specimen and the rehearsal specimen `711da68`. Only the revision
and digests derived from it differ:

| File | Leaves | Differ |
| --- | --- | --- |
| closure.json | 44 | 5 digests |
| conformance-ir.json | 610 | 4 digests |
| fixture-ir.json | 7109 | 2 digests |
| suite cases | 6813 | 1 digest |
| State ImplementationIR | 186 | the revision, 2 digests |
| State receipt | 31 | the revision, 6 digests or identities |
| State ProductManifest | 346 | 3 revision fields, 2 digests |

The birth requirements and the other suite files are identical. The content-to-record specimen was compiled again by its
test's own path.

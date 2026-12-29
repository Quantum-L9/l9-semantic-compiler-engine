# Pin move evidence: 6f4ab2cf (v3.66.0) to 4926bd02 (v3.67.0)

Decision record: [ADR-0028](../../adr/0028-authority-pin-v3.67.0.md).

## 1. The target revision

- `.github` #479, merged as `4926bd02f15716e07e472630a59b0eded081c198`; captured evidence in #497.
- `docs/semantic-foundation/v3.67.0/admission-decision.json` there: `decision: admit`, candidate `2ee81a30`, owner record
  issue comment 8124590243.
- `git rev-parse 4926bd02:semantics` gives `d443c1237fae240aac17e71d1c213134e01c1fc8`.
- `admission_runtime.evaluate_release` of `.github` main `14c9e34`, offline: v3.67.0 ADMITTED, no reasons.

## 2. Catalog census

| Catalog | Blob at `6f4ab2cf` | Blob at `4926bd02` | Change |
| --- | --- | --- | --- |
| binding_catalog.yaml | f102de4f | aaf3167a | `astro-static-website@2` added, none changed |

The other twenty-one pinned catalogs keep their bytes. `tests/test_authority_pin_move_v3_67.py` checks this against the
real git objects.

## 3. The website stage

`tests/test_static_site.py`, run without the pending-admission gate and with the pinned catalog alone: 59 passed. The
candidate fixture it used is removed. The admitted entry has the same bytes (`diff`, no output).

## 4. Replays and rebuilds

Advertising-Bot, core and service, built by the previous code (#260, `3efb7fa2`) and by this change.

| Lock | Files | Differ |
| --- | --- | --- |
| v3.66.0, core and service | 22 | 0 |
| v3.67.0, core | 18 | 7: manifest, IR, residuals, artifact manifest, two receipts, and the package docstring that names a digest |
| v3.67.0, service | 4 | 1: the manifest |

## 5. Re-baselined digests and their proof

Every leaf compared, on the Node birth closure, the State specimen and the rehearsal specimen `711da68`. Only the
revision and digests derived from it differ, in the fields named in the evidence of the move to v3.66.0 (one receipt of
the State specimen has 8 of them, where that move had 9). The closure requirements are identical, and so are the generated
suite files except the cases' `closure_digest`. The content-to-record specimen was compiled again by its test's own path.

## 6. The conformance runner

l9-conformance main `ebe1777` (#51) records v3.67.0. Its runner, unchanged, passes all 12 runner tests with
`L9_CONFORMANCE_REQUIRED=1`. Its latest release, v0.4.0, records v3.64.0 only and refuses a closure that claims this pin.
With such a runner the tests skip and name the release they need.

## 7. What was run

- The test modules that read the pin, a pinned catalog, a build digest or a provider input. The pull request names the
  result.
- `mypy src/l9_semantic_compiler`, `ruff check`, `ruff format`: clean.
- The full suite: NOT RUN (gate). It is refused in a chat turn; CI runs it.

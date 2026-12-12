# ADMISSION-SWAP — #186 (SCE-R1 v0.22.0 wrapper) — STN-L3, HELD

Published as a HELD PR stacked on #186 (CTO ANSWER STN-L3-Q3; M-DIR-ALL-159). Besides this list it
adds the v3.57.0 candidate-subject line to `CHANGELOG.md` and `docs/release/v0.22.0/RELEASE-NOTES.md`.
Do not merge before `.github` admits v3.57.0. At GATE the swaps below land on #186 and this file is removed.

## Re-pin made in this scratch commit

The wrapper named no v3.57.0 subject. It now names the candidate release subject
`sha256:6ffc2344b5af2bf1bf4a49f346949b6b646f24e59a026ac15e9f38bbb95b9c90` at `.github` #369 head
`d8ad1454894df20046941ca3c7f4dc93a0ca067a` (verified 2026-12-11, read-only bare fetch):
`CHANGELOG.md:13-15`, `docs/release/v0.22.0/RELEASE-NOTES.md:16-19`. The `Authority revision` claims
stay `88f6f96c` because `tests/test_release_identity.py:162` requires a draft's claim to equal
`_CANONICAL_AUTHORITY_REVISION` (`src/l9_semantic_compiler/product/compiler.py:157`), which this PR does
not own (the SCE re-pin / authority lane does).

## Bytes that change at admission

`<ADM_SHA>` = the `.github` main commit admitting v3.57.0, once the re-pin has moved
`_CANONICAL_AUTHORITY_REVISION` to it. `<REL_DATE>` = release date (YYYY-MM-DD).

| file:line | current | at admission |
|---|---|---|
| `CHANGELOG.md:3` | `## 0.22.0 - DATE-AT-TAG` | `## 0.22.0 - <REL_DATE>` (before merge) |
| `CHANGELOG.md:7` | `Quantum-L9/.github@88f6f96c2c1d7b61d7be3ede05df603f2174110b` | `@<ADM_SHA>` (must equal compiler.py:157 after re-pin) |
| `CHANGELOG.md:9-15` | "HELD … not coherent before v3.57.0 is admitted … Admission subject (candidate, not admitted) … head d8ad1454…" | admitted v3.57.0 subject `6ffc2344…` at `<ADM_SHA>`; HELD text removed |
| `docs/release/v0.22.0/RELEASE-NOTES.md:1` | `Status: HELD — …` | status line for the dated release |
| `docs/release/v0.22.0/RELEASE-NOTES.md:11` | `@88f6f96c…` | `@<ADM_SHA>` |
| `docs/release/v0.22.0/RELEASE-NOTES.md:13-14` | "today (admitted v3.55.0). At v3.57.0 admission the pin moves" | admitted v3.57.0 at `<ADM_SHA>` |
| `docs/release/v0.22.0/RELEASE-NOTES.md:16-19` | candidate subject at #369 `d8ad1454…` | admitted subject at `<ADM_SHA>` |
| `tests/specimens/content-to-record/compiled/product-manifest.yaml:47,48,183` | `88f6f96c…` | re-recorded by the re-pin's tool output, not by hand |
| `tests/test_dependency_realization_seam.py:49`, `tests/test_sce_gdr_01_baseline.py:44`, `tests/test_scu_impl_ir_v2_candidate.py:51` | `88f6f96c…` | moved by the re-pin, then this wrapper re-records the version-only digests on top |

Ordering: #171 and #175 merge first, the re-pin moves `_CANONICAL_AUTHORITY_REVISION`, then this
wrapper merges the base, re-records every version-only digest by tool output
(`VERSION-RESTAMP.md` method), swaps the rows above, and dates the section.

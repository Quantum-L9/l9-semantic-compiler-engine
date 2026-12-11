# ADMISSION-SWAP — #171 (SCE-FIXIR2, C2) — STN-L3 scratch, local only

Not published. Removed from the commit before `PR_REMEDIATE=0 make pr` at CTO GATE.

## Bound candidate (verified 2026-12-11, read-only bare fetch of `.github` refs/pull/369/head)

- `.github` #369 head `d8ad1454894df20046941ca3c7f4dc93a0ca067a` (unmoved since the PR was bound).
- Release subject `sha256:6ffc2344b5af2bf1bf4a49f346949b6b646f24e59a026ac15e9f38bbb95b9c90`
  (`docs/semantic-foundation/v3.57.0/RELEASE_VALIDATION.md:15`).
- `HASHES.sha256` blob `a4ae18d6…`, sha256 `aaf70286…` (re-measured: equal).
- `semantics/fixture_ir_v2.schema.yaml` blob `dd42f11e…`, sha256 `e513d699…` (re-measured: equal).
- `semantics/` tree `436f9c6a9930bed519c2e9633514e2b4166cc8ed` (equal to RELEASE_VALIDATION.md:16).

Result: every pin byte in the PR already equals the current candidate. Re-pin = no byte change.

## Bytes that change at admission

`<ADM_SHA>` = the `.github` main commit that admits v3.57.0. `<ADM_DATE>` = its date. `<ADR>` = the
decision record. The admitted value of `authority_status` is not settled anywhere in this repo
(precedent `HARNESS_SURFACE_V2.yaml:12-15` kept `candidate_not_admitted` after v3.51.0 was admitted);
it is the CTO's relay (CTO-QUESTION STN-L3-Q1).

| file:line | current | at admission |
|---|---|---|
| `src/l9_semantic_compiler/resources/conformance/FIXTURE_IR_V2.yaml:24` | `authority_status: candidate_not_admitted` | relayed admitted status (Q1) |
| `…/FIXTURE_IR_V2.yaml:28` | `revision: d8ad1454894df20046941ca3c7f4dc93a0ca067a` | `revision: <ADM_SHA>` |
| `…/FIXTURE_IR_V2.yaml:27` | `pull_request: '369'` | unchanged, or the finalize PR if the relay names it |
| `…/FIXTURE_IR_V2.yaml:30` | `release_status: ADDITIVE SUCCESSOR CANDIDATE` | admitted release status per relay |
| `…/FIXTURE_IR_V2.yaml:31-34` | `release_hashes` blob `a4ae18d6…` / sha256 `aaf70286…` | re-measure at `<ADM_SHA>`; change only if the finalize rewrote HASHES.sha256 |
| `…/FIXTURE_IR_V2.yaml:3-11,19` | comment: "release candidate … (head d8ad145) … NOT admitted" | admitted at `<ADM_SHA>`, `<ADR>`, `<ADM_DATE>` |
| `tests/test_fixture_ir_v2.py:56` | comment "#369 head d8ad145" | `<ADM_SHA>` |
| `tests/test_fixture_ir_v2.py:143` | `== "candidate_not_admitted"` | relayed status |
| `tests/test_fixture_ir_v2.py:317` | `== "candidate_not_admitted"` | relayed status |
| `tests/test_fixture_ir_v2.py:461` | `== "candidate_not_admitted"` (closure) | relayed status |
| `src/l9_semantic_compiler/passes/fixture_lowering.py:52` | "text, not admitted" | admitted at `<ADM_SHA>` |
| `src/l9_semantic_compiler/product/rehearsal.py:578` | "(candidate, not admitted)" | admitted |
| `docs/campaigns/CONV-STATE-12-10/C2-FIXIR2.md:3,31,35,36,54` | HELD / candidate / head `d8ad145` | admitted, `<ADM_SHA>`, `<ADM_DATE>` |

Unchanged at admission: schema bytes and digest `e513d699…`, `subject_digest 16ca9937…`,
`release_subject_digest 6ffc2344…` (unless the admitted subject differs, which voids this swap).

Derived moves: any closure digest pinned by a test that embeds `source.revision` or
`authority_status` (`birth_closure._schema_bindings`) re-records by tool output after the swap.

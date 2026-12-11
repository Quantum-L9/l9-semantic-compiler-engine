# ADMISSION-SWAP — #175 (SCE-PROVENANCE, C1, CNV-17) — STN-L3 scratch, local only

Not published. Removed from the commit before `PR_REMEDIATE=0 make pr` at CTO GATE.

## Bound candidate (verified 2026-12-11, read-only bare fetch of `.github` refs/pull/369/head)

- `.github` #369 head `d8ad1454894df20046941ca3c7f4dc93a0ca067a` (unmoved).
- Release subject `sha256:6ffc2344b5af2bf1bf4a49f346949b6b646f24e59a026ac15e9f38bbb95b9c90`;
  subject 2 digest `sha256:28c9e9df…` (`RELEASE_VALIDATION.md:13,15`).
- Ledgers re-measured at the head: `semantics/artifact_model.yaml` blob `8fc7018f…` sha256
  `01a0bfaf…`; `semantics/vocabulary.yaml` blob `768cb353…` sha256 `4c9ffb3e…` — equal to the record.

Result: every pin byte in the PR already equals the current candidate. Re-pin = no byte change.

## Bytes that change at admission

`<ADM_SHA>` = the `.github` main commit that admits v3.57.0; `<ADM_DATE>` its date; `<ADR>` its
decision record. The record's own contract (`product_authored_source.py:53-56`) fixes the shape:
`status` becomes `admitted`, `admitted_subject` records exact coordinates. The key set of
`admitted_subject` is not yet defined (CTO-QUESTION STN-L3-Q1).

| file:line | current | at admission |
|---|---|---|
| `src/l9_semantic_compiler/passes/product_authored_source.py:60` | `"status": PENDING` | `"status": ADMITTED` |
| `…/product_authored_source.py:96` | `"admitted_subject": None` | `{repository: Quantum-L9/.github, revision: <ADM_SHA>, release: v3.57.0, release_subject_digest: sha256:6ffc2344…, subject_digest: sha256:28c9e9df…, decision: <ADR>, date: <ADM_DATE>}` (shape per Q1) |
| `…/product_authored_source.py:67` | `candidate.revision d8ad1454…` | unchanged (candidate provenance stays) |
| `…/product_authored_source.py:5,26` | docstring "candidate … not admitted" | admitted at `<ADM_SHA>` |
| `tests/test_product_authored_source.py:120` | `record["status"] == PENDING` | `== ADMITTED` |
| `tests/test_product_authored_source.py:121` | `admitted_subject is None` | assert the `<ADM_SHA>` coordinates |
| `docs/campaigns/CONV-STATE-12-10/C1-PROVENANCE.md:3,12,15-16,91` | HELD / pending / `d8ad145` | admitted, `<ADM_SHA>`, `<ADM_DATE>` |

Behavior move: with `status == admitted`, `declared_root_failures` applies the class without the gate
(`product/compiler.py`), so `repository_structure_realized` changes for products whose roots carry
product-authored files. Any pinned digest over that result re-records by tool output; tests that
assert the gate-less path decides nothing must be re-read against the admitted branch.

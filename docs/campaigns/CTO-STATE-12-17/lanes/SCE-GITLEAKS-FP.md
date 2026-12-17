# SCE-GITLEAKS-FP — record the known CURSOR_VECTORS gitleaks false positives in SCE

Campaign: CTO-STATE-12-17. Approved by the master (MASTER (a), 2026-12-17T13:14Z).
Narrowed by CTO ANSWER (2026-12-17T14:14Z) after the proof-first step; see "Narrowing" below.

## SPEC

Core's nightly scan of l9-semantic-compiler-engine (issue #190) counts 7 open gitleaks
`generic-api-key` alerts, code-scanning #77–#83:

- tests/specimens/l9-state-{202a630,281712e,711da68}/contracts/STATE_HARNESS_CONTRACTS.yaml
- tests/specimens/l9-state-{202a630,281712e,711da68}/fixtures/CURSOR_VECTORS.json
- tests/test_state_runtime_acceptance.py

l9-state#86 ruled the CURSOR_VECTORS test vector a reviewed false positive and recorded it as one
fingerprint line in l9-state's `.gitleaksignore`.

- Acceptance: run gitleaks with the new `.gitleaksignore`. It reports 0 of the CURSOR_VECTORS
  findings this lane ignores, and its output is otherwise identical to the run before the change.
- Acceptance: before ignoring any hit, prove by sha256 that it is byte-identical to the
  l9-state#86 vector.

1. PROOF FIRST. Run gitleaks over SCE main with the Core-owned `.gitleaks.toml`, the way the
   nightly does. For each finding, prove that the matched secret value is byte-identical to the
   value l9-state#86 ruled a false positive (l9-state `fixtures/CURSOR_VECTORS.json:4` at commit
   b60fc2a7). If any value differs, or the count is not 7, stop and write CTO-QUESTION.
2. Add the exact gitleaks fingerprints to SCE's `.gitleaksignore`, with a comment citing
   l9-state#86. No path globs, no rule-wide ignore, no allowlist, no `.gitleaks.toml` change.
3. The specimens and the test file stay byte-exact. Touch no file except `.gitleaksignore` and
   this evidence note.
4. Re-run gitleaks with the ignore file. Record both runs in the PR body.
5. Acceptance (as amended by the CTO ANSWERs below): on the next nightly scan, SCE's gitleaks count
   goes **7 → 1** (6 fingerprints) and nothing else changes.

## WRITE PATHS

- `.gitleaksignore`
- `docs/campaigns/CTO-STATE-12-17/lanes/SCE-GITLEAKS-FP.md`

## MANDATE

Architecture frozen. A known false positive with a reviewed precedent is not a waiver of a valid
finding. If the precedent does not cover a hit byte-for-byte, it is not a false positive under this
lane: report it instead. Never weaken the gitleaks config. Never paste the secret-looking value into
chat or the PR; refer to it by file:line and sha256 only.

## Proof (step 1)

gitleaks 8.24.3, `gitleaks dir --config <Core .gitleaks.toml> --gitleaks-ignore-path .gitleaksignore .`
over SCE origin/main a275c188 (the commit the 2026-12-17 nightly scanned). Core config copied from
l9-state@b60fc2a7 `.gitleaks.toml` (`[extend] useDefault = true`). Exactly 7 findings.

Reference: l9-state@b60fc2a7 `fixtures/CURSOR_VECTORS.json:4` `secret_utf8`,
sha256 `a25e4665f40dd1fe6e0915e7aefc8531ca7cd1dae551111193158fa4d4ddf709` (from the JSON value
and from gitleaks' own match on that file, identical).

| Finding (file:line) | sha256 of matched value | Byte-identical to #86 vector |
|---|---|---|
| tests/specimens/l9-state-202a630/fixtures/CURSOR_VECTORS.json:4 | a25e4665…df709 | yes |
| tests/specimens/l9-state-281712e/fixtures/CURSOR_VECTORS.json:4 | a25e4665…df709 | yes |
| tests/specimens/l9-state-711da68/fixtures/CURSOR_VECTORS.json:4 | a25e4665…df709 | yes |
| tests/specimens/l9-state-202a630/contracts/STATE_HARNESS_CONTRACTS.yaml:142 | 6a853e0f…01209 | no |
| tests/specimens/l9-state-281712e/contracts/STATE_HARNESS_CONTRACTS.yaml:142 | 6a853e0f…01209 | no |
| tests/specimens/l9-state-711da68/contracts/STATE_HARNESS_CONTRACTS.yaml:142 | 6a853e0f…01209 | no |
| tests/test_state_runtime_acceptance.py:270 | dc38f5ab…48eb9 | no |

Full hashes: `6a853e0f951400973ed38f0af7fddea3e354a0804f9f4b46120b893db5201209`,
`dc38f5ab366ec1c57d830c432e446b7ada039665db07911250a90c2e6df48eb9`.

## Narrowing (CTO ANSWER, 2026-12-17)

The proof failed for 4 of 7, so the lane stopped and asked. The CTO answered:

- (a) Proceed with exactly the 3 `fixtures/CURSOR_VECTORS.json:4` fingerprints, proven
  byte-identical to the #86 vector. Acceptance item 5 is narrowed to 7 → 4.
- (b) The 3 `contracts/STATE_HARNESS_CONTRACTS.yaml:142` hits are on hold. Their value equals
  l9-state@b60fc2a7 `contracts/STATE_HARNESS_CONTRACTS.yaml:143` (an earlier l9-state ruling) and
  matches SCE's existing W4-STATE-A1/D7 entry, but that precedent is outside the master's #86
  approval. They are added only if a CTO ANSWER extends this lane; otherwise they are a follow-up.
- (c) `tests/test_state_runtime_acceptance.py:270` (key `L9_STATE_CURSOR_SECRET`) has no reviewed
  precedent. It is not ignored; it is out of this lane's scope and sent to the master for triage.

## Extension (CTO ANSWER, master ruling 2026-12-17T14:16Z)

(b) approved: the lane is extended to the 3 exact
`tests/specimens/l9-state-{202a630,281712e,711da68}/contracts/STATE_HARNESS_CONTRACTS.yaml:142`
fingerprints. Precedent, proven by sha256 before adding them:

| Precedent value | sha256 |
|---|---|
| l9-state@b60fc2a7 `contracts/STATE_HARNESS_CONTRACTS.yaml:143` (l9-state's recorded false positive) | 6a853e0f…01209 |
| SCE `tests/specimens/l9-state-354a177/contracts/STATE_HARNESS_CONTRACTS.yaml:142` (already ignored, W4-STATE-A1 / D7) | 6a853e0f…01209 |
| the 3 SCE hits at `contracts/STATE_HARNESS_CONTRACTS.yaml:142` | 6a853e0f…01209 |

Acceptance is 6 fingerprints and gitleaks 7 → 1. (c) stays out of this PR; it becomes the separate
lane SCE-TEST-SECRET-FIX.

## Result (step 4)

Same command after the change: 1 finding, exactly the before set minus the 6 ignored fingerprints.

```
before (7): 202a630 contracts:142, 202a630 CURSOR_VECTORS:4, 281712e contracts:142,
            281712e CURSOR_VECTORS:4, 711da68 contracts:142, 711da68 CURSOR_VECTORS:4,
            tests/test_state_runtime_acceptance.py:270
after  (1): tests/test_state_runtime_acceptance.py:270
```

# W4-REC — reconciliation of the adopted realization-gap PRs #89, #90 and #91

The W4-REC lane adopted three open PRs from campaign `sce-realization-gap-w3`. Their previous owners
cannot be reached from this account. For each PR this record gives the live head, every acceptance
obligation in that PR's evidence doc, and a verdict per obligation. Each verdict is **MET**, **NOT
MET** or **NOT RUN**, and names the command that produced it and a digest of its output.

All runs were made from this session and none copies another session's output. The inputs were:

- the compiler repository at the stated revision, exported with `git archive` so that no working
  tree state leaks in;
- the read-only `Quantum-L9/.github` authority checkout at `7ed3ac561c24443b4d687511beab8be940ef527f`
  (`origin/main`, non-shallow), which contains `95015fcb19fa5125073d38b1f706088676853598`;
- Python 3.13.18, PyYAML 6.0.4, jsonschema 4.26.0.

Output digests are sha256 values. Where a run prints wall-clock time, the digest is taken over the
output with the timing stripped and says so; otherwise it is over the raw bytes.

## Summary

| PR | Lane | Head when adopted | Live head after this lane | Defect fixed on the PR's branch | Obligations |
|---|---|---|---|---|---|
| #89 | B03a | `30fb216aeb31d8830c32d09506546ec7766323d1` | `1cc1a9eb13ea20971aadff6b0344e994e482aba4` | yes: stale test counts in the evidence doc | 9 MET, 1 NOT RUN |
| #90 | F02 | `ff8ede3336d71a82a68b92d7c8cd54d57a523946` | `bebf946037be898fbb3e2c2922163a4c16716893` | yes: the two audit findings (§2.3) | 3 MET |
| #91 | A04c AC-03 | `16c7b8c5e0068dc6d413aee55a793e3a21f8b00a` | unchanged | none | 1 MET; byte identity diverges on one timing field (§3) |

CI at each adopted head: every check run is `success` or `skipped`, except `SonarCloud Code
Analysis`, which is `cancelled` on all three. Operator decision D1 says SonarCloud is not a
required check. Unresolved review threads at adoption: none on any of the three. #89 had one
thread, already resolved and outdated.

## Disposition after this reconciliation

| PR | Outcome | Merge commit on `main` | Audited head |
|---|---|---|---|
| #89 | merged on auditor PASS | `d75106f9a1fb065dbe747a415e9faeb8b4998797` | `1cc1a9e` |
| #90 | merged on auditor PASS | `11fb69d33ba9ac8e88edb2251694bf6c0238fd64` | `bebf946` |
| #91 | merged on auditor PASS | `e3a7e4a527a749a667b21200c34c6057b8d2a9ba` | `16c7b8c` |

#89's `B03-runtime-qualification.md`, now on `main`, cites this file
(`docs/evidence/realization-fidelity-w4/REC/RECONCILIATION.md`) for its 114-pass re-run. That citation
resolves once this PR lands; until then this PR's branch is its only location. Under operator decision
D5, this PR is reconciliation and campaign documentation only. No other PR depends on it.

## 1. #89 — B03a runtime qualification as separate evidence

**Source of the obligations:** `docs/evidence/realization-gap-2026-12/B03-runtime-qualification.md`
§Acceptance, at the PR head.

**Command, at `30fb216` and again at the live head `1cc1a9e`:**

```
git archive <head> | tar -x -C <scratch>
cd <scratch> && python -m pytest tests/test_provider_compatibility.py -q -p no:cacheprovider
```

The PR's own package was installed editable at `30fb216`; at `1cc1a9e` it was imported with
`PYTHONPATH=src` from the export.

**Result:** `114 passed` at both heads, exit 0. The output digest, timing stripped, is
`sha256:df49050b5d3ee56a39b43e9390c97654ddfcf5bceaf7968cb2183afc86cf3f4e` at both heads.
The per-test pass counts come from the same run with `-rA`.

| # | Obligation (B03 §Acceptance) | Evidence test(s), from the `-rA` pass lines | Verdict |
|---|---|---|---|
| 1 | "semantically compatible" and "runtime qualified" are distinguishable | `test_runtime_evidence_is_separate_and_agrees_with_the_result`: 32 of 32 fixtures passed | MET |
| 2 | Fake, wrong-version, wrong-digest, wrong-deployment and absent receipts are rejected | `test_the_proof_gap_names_why_a_token_is_not_runtime_qualified`: 11 of 11 cases passed (n10, n21, n22, n09, n11, p01, n23, n24, n25 and others) | MET |
| 3 | Stale receipts are rejected (binding-identity form only; no time-based expiry) | `test_currentness_is_binding_identity_only_and_no_expiry_is_invented` passed | MET, within the scope the doc claims. Fixture-closure staleness is BLK-4: not checkable, and not claimed |
| 4 | A later qualifying failure supersedes an older pass | `test_a_newer_qualifying_failure_does_supersede_an_older_pass` passed | MET |
| 5 | A newer non-qualifying receipt is distinguished from a newer qualifying negative verdict | `test_a_newer_nonqualifying_receipt_does_not_supersede_an_older_pass` passed | MET |
| 6 | The exact external proof gap is retained | `test_a_token_decided_before_d2_eval_08_considers_no_receipt` passed. Obligation 2's cases assert the per-token `gap` and `rejected` reasons | MET |
| 7 | Exact family, token, probe, binding digest, deployment, server version, time and executor are bound | `test_the_qualifying_receipt_is_bound_by_every_coordinate` passed | MET |
| 8 | Phase B is not a pre-build requirement | `test_no_receipt_never_blocks_the_build` passed | MET |
| 9a | No result changes: the B02a parity suite is unchanged and green | `test_every_canonical_fixture_holds`: 32 of 32 passed. The test module's diff against main is append-only: `git diff fcc5ddb 30fb216 -- tests/test_provider_compatibility.py` is empty, and the #89 audit at `30fb216` ran main's unmodified module against this head (64 passed) | MET |
| 9b | No result changes: every existing test is unchanged and green | `make test-fast` was **not run** in this session, because a full-suite run in a chat turn is refused by the execution gate. The record for the full suite is CI at the head | NOT RUN |

**Defect found and fixed on #89's branch (`1cc1a9e`).** The doc's "Checks run" said 113 passed.
That was the count at `8472fbb`. `fcc5ddb` added `test_a_repeated_required_token_is_reported_once`,
so the count at `fcc5ddb` and at `30fb216` is 114. The fix rewrites the block in
`B03-runtime-qualification.md`, which is already in the PR, so that each count names the revision
it was taken at. The doc no longer claims a `make test-fast` count at the merge head. No code or
test changed. The targeted module gives the same 114 passes, with the same output digest, at
`1cc1a9e`.

## 2. #90 — F02 shadow compile and outcome classes

**Source of the obligations:** `docs/evidence/realization-gap-2026-12/F02-shadow-compile.md` §7, at
the PR head.

### 2.1 Commands

These are the doc's §1 method, re-run as written:

```
git archive 11bc428681a0abe1200ce1e0d85389b4a0d20e90 | tar -x -C <scratch>/src
<venv>/bin/pip wheel --no-deps -w <scratch>/whl <scratch>/src     # l9_semantic_compiler-0.18.0
<venv>/bin/pip install <scratch>/whl/*.whl                        # a fresh venv
# per comparator, twice, each time in a fresh root copied from <scratch>/src/tests/specimens/<name>,
# with cwd=/ and PYTHONPATH unset:
l9-semantic-compiler product-lock  --topology T --repository-spec R --workflow-spec W \
    --authority-root <.github> --authority-revision 95015fcb19fa5125073d38b1f706088676853598 \
    --output <root>/.l9/authority-lock/semantics.lock.yaml
l9-semantic-compiler product-build --topology T --repository-spec R --workflow-spec W \
    --authority-lock <root>/.l9/authority-lock/semantics.lock.yaml \
    --contract-catalog <root>/contracts/compiler-core.yaml --authority-root <.github> --output-dir <out>
```

Every input was available. The wheel's `RECORD` sha256 is
`sha256:1622124ad77b7c21740b05d8b78f49c83c48a7bb1963d9103b7fd7617dcebd38`, equal to the doc's,
so this run used the same installed package content. The digest over the eight run directories'
`sha256sum *` listings is `sha256:fff07d7acdfda5d5620fff93959d54a9a8341155760006b5e8ad068937bcc97f`
(both runs of l9-state, 711da68, 711da68 with source extracted, and content-to-record).

### 2.2 Results against the doc

| Comparator | lock / build exit | Manifest digest | Gates / false / unresolved / declared unknowns | Frozen repeat | Matches F02 §3 |
|---|---|---|---|---|---|
| `l9-state` (original, `ce0c4973`) | 0 / 0 | `sha256:448995bd…a1fd2` | 25 / 0 / 0 / 0; the four output sha256s equal §3.1 exactly | identical | yes |
| `l9-state-711da68`, as committed | 0 / 2 | `sha256:0a675d4a…d545d22a` | 25 / 1 (`repository_structure_realized`) / 1 / 0 | identical | yes |
| `l9-state-711da68`, source extracted | 0 / 0 | `sha256:86691d50…105f44a1c` | 25 / 0 / 0 / 0; the three IR digests equal the as-committed run's | identical | yes |
| `l9-state-ec92985` | 2 / not run | — | `UNRESOLVED_REFERENCE`, "target-declared authoritative input is missing or escapes the target root", the same seven missing paths as §3.2 | identical | yes |
| `content-to-record` | 0 / 2 | `sha256:9634da1e…dc4be2` | 25 / 2 (`repository_structure_realized`, `unresolved_hard_semantic_gaps_empty`) / 8 / 6 | identical | yes; the four outputs and the derived lock are byte-identical (`cmp`) to the committed `tests/specimens/content-to-record/compiled/` |

All three successful locks have digest
`sha256:652d2783c5e58114b45210e8160541ebb4ad8199f922886d9c0622587c02d829`, as the doc says.

| # | Obligation (F02 §7) | Verdict |
|---|---|---|
| 1 | Original and current State each have revision-bound results: `ce0c4973` resolved; `711da68` compiled-not-resolved as committed and resolved with source extracted; `ec92985` refused at lock. Each is bound to sce `11bc428`, authority `95015fcb` and its own source revision | MET: every outcome class reproduces (§2.2), and every manifest records `Quantum-L9/.github@95015fcb…`. The cited `Quantum-L9/l9-wip` source revisions are not readable from this session; the binding to them is the specimens' `SPECIMEN.yaml`, as in F01 |
| 2 | Content-to-Record baseline: candidate manifest and IR, exit 2, exactly the six declared unknowns and exactly the historical two false gates | MET |
| 3 | Cross-domain executable realization is not claimed | MET: the doc claims none, and nothing in this run executes product code |

### 2.3 Defect found and fixed on #90's branch (`157dc7a`, then `bebf946`)

At `ff8ede3`, #90 carried an AUDIT FAIL with two findings (the posted verdict is issue comment
7412177266). Both are real; this lane reproduced them.

1. **§4 source-hash rows.** The rows for `l9-state-711da68` (52 files, `sha256:07497f47…`) and
   `content-to-record` (`sha256:dca73205…`) are not the hash of the committed tree. The doc's own
   construction is sha256 over the sorted lines `<path> sha256:<file sha256>`, joined by newlines,
   applied to a `git archive 11bc428` export. It reproduces the other four rows exactly. For these
   two it gives 50 files, `sha256:78866a41436cf248820e86ae464a263923de22cefa6d69c6c339420f02b401ad`,
   and 16 files, `sha256:5209367cbd004612a6407bb7cc03b5236cb0c834a78c31cb5b22b97193e781fb`.
2. **Installed `RECORD` digest.** `0d4a4538…` is the digest of the committed copy
   `F02/installed-RECORD`, not of an installed file. The copy's `bin/l9-semantic-compiler` and
   `direct_url.json` entries depend on the install location. This lane's install differs from the
   copy in exactly those two lines.

**Fix.** It touches only files #90 already changes: `F02-shadow-compile.md` and `F02/results.json`.

- The two §4 rows are corrected, and a new §4.1 explains the correction.
- `results.json` gains `source_hashes_committed_at_sce_revision`, which holds the per-file lines
  behind all six digests. Each digest was re-verified from those lines.
- `results.json` keeps the original measurement as recorded and adds `source_hashes_correction`.
- The `RECORD` row now states the scope of its digest.

None of the §3 compile results depends on these hashes, and §2.2 reproduces every one of them.
**Follow-up commit (`bebf946`).** `bebf946` followed `157dc7a` on #90's branch, touching
`F02-shadow-compile.md` only. It replaces this lane's **Unknown**
cause with two named causes:

- the `711da68` row also hashed a gitignored `.ruff_cache/` (2 files);
- the `content-to-record` row hashed the committed bytes ordered by path component rather than by
  line.

This lane checked the second cause. Applied to the `git archive 11bc428` export, path-component
order gives `sha256:dca73205a2f1da4e0d98456ee0c031ab38b144b84ae8b35580c0b600541e78ba`, the original
value, exactly. The first cause is consistent with the file count (52 = 50 + 2) but was not
reproduced here. The cache is not in the export, and the first run's working tree is not available.

The PR needs a fresh audit at its live head `bebf946`.

## 3. #91 — A04c AC-03 downstream admission receipt

**Source of the obligation:** `docs/evidence/realization-gap-2026-12/A04c-pin-move.md` AC-03:
`check_admission_closure --require downstream` for subject `l9.projection/stage-provider-bindings@2`.
#91's `A04c-admission-closure.md` names the command and the inputs.

**Inputs, reproduced:**

- sce: a fresh `git clone --depth 50` of `main`, at `11bc428681a0abe1200ce1e0d85389b4a0d20e90`.
- `.github`: the checkout at `7ed3ac561c24443b4d687511beab8be940ef527f`, the same revision the
  receipt names.
- Subject file: the exact bytes printed in the doc, sha256
  `30a93a9d96e0b30461e846712bb3dc373eb31e87e852af10a6a2a3b3fa4319c5`, which equals the doc's.
- Scratch root: the same absolute path the committed receipt embeds,
  `/tmp/claude-0/-home-user-Cursor-Governance/9bc7f065-8ebe-5cba-b733-5ecfcc9dca7a/scratchpad/ac03`.
  The receipt records the output root's absolute path, so a byte comparison is meaningful only at
  that path.

**Command:**

```
python3 <.github>/.claude/skills/l9-projection-admission/scripts/check_admission_closure.py \
  --checkout <.github> --subject <scratch>/subject.json --require downstream \
  --compiler-src <scratch>/sce --output-root <scratch>/out > <scratch>/receipt.json
```

**Result:** rc = 0, verdict `DOWNSTREAM_USABLE`. Section statuses: `admission` pass, `downstream`
pass, `registration` pass, `validator` pass, `make` pass, `release` pass.

| Comparison | Value |
|---|---|
| Committed receipt `A04c-admission-closure.json` | `sha256:1742d3176d26cab4e27ab56457acabe43cc5db58da0a72a3721bdcdd9a0fc745` |
| This run's stdout | `sha256:7a4985faeeff37664a7d7eb23f4b2bcdbbd3afacc38ae070691183b0e6b10cd0` |
| `diff` | exactly one line, line 311: `"Ran 32 tests in 1.464s"` here and `"Ran 32 tests in 1.500s"` committed |
| Both with that duration replaced by a placeholder (`sed -E 's/"Ran 32 tests in [0-9.]+s"/"Ran 32 tests in <t>s"/'`) | both `sha256:36947cbde21b826d5c9149c9d09eec77a9bc708044a7be72c72d372459cd2451` |

| # | Obligation | Verdict |
|---|---|---|
| AC-03 | `check_admission_closure --require downstream` for `l9.projection/stage-provider-bindings@2` gives `DOWNSTREAM_USABLE` against the v3.47.0 admission | MET. The stdout sha256 does **not** equal `1742d317…`. The exact divergence is the `make` section's unittest wall-clock duration, one line. Every other byte is identical |

**No defect in #91.** The doc says the committed receipt is byte-identical to *its own run's*
stdout. That claim stands. It does not claim that the receipt reproduces byte for byte, and it
cannot: the receipt carries the output root's absolute path and a test-run duration. A future
reproduction should compare the verdict and section statuses, or the normalized digest above, and
not the raw sha256.

## 4. What this reconciliation does not establish

- **Level.** None of the three PRs reaches product realization. #89 is semantic consumption; #91
  is downstream admission for one projection subject only; #90 is compile-time outcome classes.
  See `../LADDER.md`.
- **Readiness.** Merge readiness is not decided here. Under D1 each PR merges only with required CI
  green and an auditor PASS at the same live head. #89 and #90 moved heads in this lane. Both were
  re-audited at their new heads and merged (see the disposition above).

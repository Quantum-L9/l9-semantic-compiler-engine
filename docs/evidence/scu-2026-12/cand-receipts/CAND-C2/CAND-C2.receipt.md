# CAND-C2 receipt — identity-assurance, candidate-only re-run

**A candidate pass is not qualification.** This receipt records observations only. It promotes, admits and registers nothing. The run was read-only and is unpublished. The admitted pin did not move: the baseline stays v3.47.0 at `95015fcb`. There was no render and no scratch registration; every result comes from an unmodified tree. Produced 2026-12-07 by a swarm coding-agent child of CTO session_01FYrDGWqhjEWLQJ6VRnx46H.

## CC-1, CC-2 and CC-3: source of the findings

The findings were not found in any readable source; the searches are below. The CTO later relayed the text (CC-1: a count is undefined; CC-2: the receipt cannot be verified; CC-3: the baseline @2 result is missing). The point-by-point answers are in the final section, "Answers to the auditor's CAND-C findings".

### Searches made before the relay

**The auditor's verdict text and findings CC-1 to CC-3 could not be located.** They are not restated or guessed here. The searches were:

| Searched | Result |
|---|---|
| `git grep -E '\bCC-[0-9]+\b'` over .github `origin/main` (`aa103864`) and every open PR head (`refs/pull/*/head`, fetched read-only) | **0 hits** |
| `git grep 'CAND-C'` over the same refs | #325 `docs/adr/ADR-045-admission-of-v3.48.0-chatgpt-actor-and-chatgpt-web-surface.md:7,40,51,57`. Also `docs/semantic-foundation/v3.53.0/README.md` and `RELEASE_VALIDATION.md:9` in #321, #324 and #326–#329. These cite the CAND-C receipt (sha256 `b07e0c05b192cdcec33331e42b3971b04cf83a98bf5c3bf58a313faeab21c5f3`, tarball `7aa1f160…278b`, compiler `09d1c372`, .github `aa103864`) and state that its verification is PENDING. None contains CC-n. |
| GitHub search `"CC-1" org:Quantum-L9 is:pull-request` | 4 unrelated dependency-bump PRs (golden-repo#65, l9-ci-debt-lsp#11, l9-ci-debt-intelligence#10, l9-deploy#43) |
| GitHub search `"CC-2" org:Quantum-L9 is:pull-request` | The same 4, plus .github #324, #321, #328, #326, #322, #327, #325, #310, #318 and #315. The match is probably in PR comments, but **.github comments are unreadable here**: REST returns HTTP 403 for `repos/Quantum-L9/.github/issues/<n>/comments`, and `add_repo` cannot attach dot-named repositories. |
| GitHub search `"CC-3" org:Quantum-L9 is:pull-request` | 0 |
| GitHub search `"CC-1"`, `"CAND-C"` with `is:issue` | 0 and 0 |
| Compiler repo: `git grep` at `origin/main` `9ce57a23`; PR #130 body, issue comments and review comments | no CC-n |
| Canonical memory: `ops.memory.cli search "CAND-C CC-1 identity-assurance receipt auditor"`, namespace `l9-semantic-compiler-engine` | 0 hits |
| This session's own prior receipts (CAND-A to CAND-A5) | no CAND-C; this session never ran CAND-C |

The auditor's original comment was not read directly. The answers below rely on the CTO's relay of it.

## Pins

| Item | Value |
|---|---|
| Compiler | `Quantum-L9/l9-semantic-compiler-engine` origin/main `9ce57a2358093005c1e7990bacf6aae9a32006ef`. The local branch `cand/gh315-ad53cb10` was fast-forwarded to it: no local commits, clean tree, unpublished. Executable digest `sha256:2716927ba0f97253371e6b1581b55d39f92b6bc4f189ff9b0222d01020c3cbee` (`git archive 9ce57a23 src \| sha256sum`). |
| .github admitted baseline | `95015fcb19fa5125073d38b1f706088676853598` (v3.47.0, ADR-044) |
| .github main (candidate content beyond the baseline) | `aa10386465ed4945be11b1ce4c37678c8219fd39`. Live before and after both passes. |
| .github candidate head | #324 `2755b8097e580c0b792e440c8165498d6d41cc86` (v3.53.0 candidate, RC-045 identity-assurance surface statuses). Live before and after both passes. |

Input digests. Each is `git -C $AUTH show <rev>:<path> | sha256sum`. Status is from the closure check against `95015fcb`.

| Input | 95015fcb | aa103864 (main) | 2755b809 (#324) |
|---|---|---|---|
| `semantics/identity_assurance_projection.schema.yaml` | `8817ada1…e5a4` admitted | `103c66ae…0aa8` **candidate** | `9fa43e5a…be5` **candidate** |
| `semantics/identity_assurance_composition.schema.yaml` | `1d720fbc…2db` admitted | `6f884174…f530` **candidate** | `bcad9ca5…464b` **candidate** |
| `semantics/identity_assurance_projection_v2.schema.yaml` | `10ce8fb4…6688` admitted | same, admitted | same, admitted |
| `semantics/identity_assurance_composition_v2.schema.yaml` | `49a4892a…f553` admitted | same, admitted | same, admitted |
| `semantics/surface_registry.yaml` | `761b6cb7…2245` admitted | `117cf95d…43f9` **candidate** | `117cf95d…43f9` **candidate** |
| `semantics/actor_registry.yaml` | `942f9274…5ddf` admitted | `0cda6b34…b557` **candidate** | `0cda6b34…b557` **candidate** |

The full 64-hex digests are in `run/result.json` → `trees.<label>.inputs`.

Authority dependency closure against `95015fcb` (the manifest, its `requires`, and every `canonical_sources` path):

| Tree | admitted | candidate_changed | candidate_new |
|---|---|---|---|
| baseline | 121 | 0 | 0 |
| main | 112 | 9 | 2 |
| #324 | 110 | 11 | 5 |

## Observations (real producer, bare trees)

| Profile | 95015fcb (all inputs admitted) | aa103864 main (candidate inputs) | #324 2755b809 (candidate) |
|---|---|---|---|
| `l9.projection/identity-assurance@1` | **refused**: `STRUCTURAL_VALIDATION_FAILED` `{criterion: payload_schema, schema: l9.projection.identity-assurance/v1, violations: ["$.surfaces[1].status: expected const 'current'"]}` | **refused**, identical diagnostic | **pass** |
| `l9.compose/identity-assurance@1` | not produced (`no_component_projection`) | not produced | **pass** |
| `l9.projection/identity-assurance@2` | **pass** | **pass** | **pass** |
| `l9.compose/identity-assurance@2` | **pass** | **pass** | **pass** |

- **Cause of the @1 refusal at the baseline** (`95015fcb`): `identity_assurance_projection.schema.yaml:691-693` (`surfaces` at :667) pins every surface `status` to the const `current`; the composition does the same at `:863-865` (`surfaces` at :839). But `surface_registry.yaml:51-52` records `claude-code-desktop` as `retired`, so `surfaces[1]` fails. Other surfaces are also not `current`: `claude-code-ide` (:60-61) is retired and `claude-code-mobile` (:68-69) is superseded.
- **At #324:** the const is gone from the `surfaces` items. The status at projection `:716` and composition `:888` is now governed by the registry-declared enum. The requalification record is at projection `:56-78`, citing `fa77b5d` (RC-045). Both @1 profiles pass.
- **@2 passes at the baseline with every input admitted.** That is an observation on admitted inputs, still not qualification. At main and at #324 it passes on candidate inputs, because the surface and actor registries are candidate there.

## Determinism and digests

- **Two passes:** `out-A` and `out-B`, at different scratch paths, are byte-identical (`diff -r`). No output contains a path.
- **The 60-file count:** every regular file under `CAND-C2/` except `SHA256SUMS`, `LISTING.txt` and this receipt.
  - The files: 3 driver files, 1 `result.json`, and 56 producer payload and receipt files.
  - Listing, run in `CAND-C2/`: `find . -type f ! -name SHA256SUMS ! -name LISTING.txt ! -name CAND-C2.receipt.md | LC_ALL=C sort > LISTING.txt`
  - Digests: `xargs -a LISTING.txt sha256sum > SHA256SUMS`, checked with `sha256sum -c SHA256SUMS`.
- **Key digests:**
  - `driver/cand_c2.py`: `82672b831122f8708d05dde5c8a542d55b10736eb61a3a9efe1db68e49ed6f89`
  - `run/result.json`: `2ab0e5dc61099cbf52c2ed5bba0a20a824a24ef00b0362d6b132b44c2987143e`

## Reproduction

```bash
AUTH=$HOME/.l9/authority/.github; ENG=<compiler checkout at 9ce57a2358093005c1e7990bacf6aae9a32006ef>; S=<scratch>
python3 -m venv $S/venv && $S/venv/bin/pip install -q -e $ENG
git -C $AUTH fetch -q origin +refs/heads/main:refs/remotes/origin/main +refs/pull/324/head:refs/l9-scratch/pr324
for p in A B; do $S/venv/bin/python -I driver/cand_c2.py $AUTH 95015fcb19fa5125073d38b1f706088676853598 $ENG $S/work-$p $S/out-$p \
  baseline=refs/remotes/origin/main=95015fcb19fa5125073d38b1f706088676853598 \
  main=refs/remotes/origin/main=aa10386465ed4945be11b1ce4c37678c8219fd39 \
  pr324=refs/l9-scratch/pr324=2755b8097e580c0b792e440c8165498d6d41cc86; done
diff -r $S/out-A $S/out-B
```

## Answers to the auditor's CAND-C findings (relayed by the CTO)

### CC-1 — "a count is undefined": every count, its source and how it is computed

| Count in this receipt | Value | Source and computation |
|---|---|---|
| Closure counts per tree (admitted / candidate_changed / candidate_new) | baseline 121/0/0; main 112/9/2; #324 110/11/5 | `driver/cand_a2.py:44-95` `dependency_closure`. The file set (:63-79) is `semantics/generic_compiler_manifest.yaml` (its `requires:` block, `:8` at 95015fcb), every file named under `requires` (:75), `semantics/canonical_sources.yaml`, and every `sources[].path` it declares (`sources:` `:8`, collected at :77). For each file, `git rev-parse <head>:<path>` is compared with `<95015fcb>:<path>` (:84-90): equal → `admitted`; absent at the baseline → `candidate_new`; different → `candidate_changed`. Counts are tallied at :94-95 and recorded in `run/result.json` → `trees.<label>.closure_counts`. Per-file statuses are in `trees.<label>.closure_files`. |
| Producer results (4 profiles × 3 trees) | see the Observations table | `driver/cand_c2.py:35-36` (`PROJ`, `COMP`) through `cand_a.compile_selected` (:68). Each result is the compiler's own `result` or typed failure, recorded in `run/result.json` → `trees.<label>.producer`. |
| `surfaces[1]` in the @1 diagnostic | index 1 = `claude-code-desktop` | The compiler's violation path. The selection follows registry order at 95015fcb: `surface_registry.yaml:48` `cursor-ide` (index 0), `:51` `claude-code-desktop` (index 1, `status: retired` at `:52`). |
| File count | **60** = 3 driver + 1 `result.json` + 56 payload/receipt files | `wc -l < LISTING.txt`; `LISTING.txt` comes from the command in "Determinism and digests". By tree, `grep -c "^./run/<tree>/payloads/" LISTING.txt` gives baseline 14 (IA@2 12 + compose@2 2), main 14 (the same) and #324 28 (IA@1 12, IA@2 12, compose@1 2, compose@2 2). IA@1 at baseline and main emits 0 files because it is refused. Each projection source emits 2 files, an artifact and its receipt: 6 sources × 2 = 12. |
| Input-digest table | 6 files × 3 revisions | `driver/cand_c2.py:37-43` (`FILES`): `sha256` of the bytes at each tree's HEAD (:61-63), in `run/result.json` → `trees.<label>.inputs`. |

### CC-2 — "the receipt cannot be verified": verification material

- **Bundle:** `CAND-C2.tar.gz`, sha256 given in the transcript line that delivers it. Built from the bundle parent with `tar --sort=name --mtime=@0 --owner=0 --group=0 --numeric-owner -cf - CAND-C2 | gzip -n > CAND-C2.tar.gz`.
- **`SHA256SUMS`:** sha256 `99bcf08e2ce5fd6698afd83c909626dd45c911adddb113f7dd24246361679212`, covering all 60 listed files. `LISTING.txt`: sha256 `ff7e7676cc83627edc39e6f34ad0726194962b7d23ca964519af854ae52c6ea7`. Verify by running `sha256sum -c SHA256SUMS` in `CAND-C2/`.
- **Exact pins:**
  - compiler `9ce57a2358093005c1e7990bacf6aae9a32006ef` (executable `sha256:2716927ba0f97253371e6b1581b55d39f92b6bc4f189ff9b0222d01020c3cbee`)
  - .github baseline `95015fcb19fa5125073d38b1f706088676853598`
  - main `aa10386465ed4945be11b1ce4c37678c8219fd39`
  - #324 `2755b8097e580c0b792e440c8165498d6d41cc86`
  - the input digests in the Pins table
- **Reproduction:** the command in "Reproduction". Two runs at different scratch paths compared with `diff -r` are byte-identical, so an independent rerun should reproduce every digest in `SHA256SUMS` under `run/`.

### CC-3 — "the baseline @2 result is missing": IA@2 at the admitted baseline 95015fcb

At `95015fcb` every closure input is admitted (121/0/0).

| Profile | Result at 95015fcb | Emitted digests (`run/result.json` → `trees.baseline.producer`) |
|---|---|---|
| `l9.projection/identity-assurance@2` | **pass** | actor-registry `sha256:2f4757d4…8eee`; authority-model `sha256:4f266441…04e0`; contracts `sha256:9b436d50…95bf`; identity-model `sha256:a8ad7afa…8264`; invariants `sha256:afa36f42…4d62`; surface-registry `sha256:3005f2fa…1965` |
| `l9.compose/identity-assurance@2` | **pass** | `sha256:9a5482de…40da` |

The 14 baseline files are listed with full sha256 under `run/baseline/payloads/` in `SHA256SUMS`. This is a pass on admitted inputs, but it is still a candidate-only observation and not qualification.

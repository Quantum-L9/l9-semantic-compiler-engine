# CAND-F02 receipt — real State harness data_files realization and path identity (F02)

**This is evidence, not qualification.** The run was candidate-only, read-only and unpublished. It promotes, admits and registers nothing. The admitted pin was not moved. No branch or push was made to .github or l9-state. Every input not in the admitted baseline (v3.47.0 `95015fcb`) is labelled **candidate**. Produced 2026-12-07 by a swarm coding-agent child of CTO session_01FYrDGWqhjEWLQJ6VRnx46H.

## Pins

| Item | Value |
|---|---|
| .github #317 (**candidate**) | `40c80b4b9ed7100698084902705c9af8bf85638f`, fetched as scratch ref `refs/l9-scratch/pr317`. Live before and after both runs. |
| .github main (comparison baseline; candidate content beyond `95015fcb`) | `aa10386465ed4945be11b1ce4c37678c8219fd39` |
| .github #329 (**candidate**, for item 5) | `9bb95cb4070ecd8ec8867801390faa8332fd4ec7`. #317 is not an ancestor of #329; their merge-base is `58a0088`. |
| l9-state | `354a177e0fa7e3e50d7954df00ea9b5f796fccf7`, read-only (the same as `origin/HEAD` at run time). No other revision was needed. |
| Compiler | origin/main `a162e9e8a1090c8baccef8a19a1d6d72068f68b1`; executable digest `sha256:15e0df6baba188a6cafe08db16c5e28e5efe62f553bf1ec017253dd840bfba38` (`git archive HEAD src \| sha256sum`). The local branch was fast-forwarded to it: no commits, unpublished. |

Input digests. .github files are `git show <rev>:<path> | sha256sum`; State files are `git -C l9-state show 354a177:<path> | sha256sum`.

| Input | sha256 | Label |
|---|---|---|
| #317 `semantics/harness_surface_v2.schema.yaml` | `7d9cf953db203507eac51fd4af47baae570ba89727f56a9de37e7e2e3b3b5750` | **candidate**; absent at `aa103864` |
| `semantics/harness_surface.schema.yaml` (v1) at `aa103864` and at `40c80b4` | `e7182acefd2d28b25bf057b70a3c034c3be5bff22c86bc0ca919d5737a0efe7b` | unchanged |
| `scripts/fixture_conformance_ir.py` @ `aa103864` | `04ef462ae81e1178147a8858f36a89862249d63c0d8d609dd99c28db5580ac0b` | main |
| `scripts/fixture_conformance_ir.py` @ `40c80b4` | `4bc1c616278cb63d1f7ea781a8ff8c8461d57de471597dbd2f56378bd17209cf` | **candidate** |
| `scripts/fixture_conformance_ir.py` @ `9bb95cb` | `68d2e9abc7def350e82d7b6958b1990dd06fd4e701cea50b293ef6f3ff20d981` | **candidate** |
| State `product-topology.yaml` | `32ce439de69f64fbaf21e2c2ccc9f9986cfc9a2c6ec98e6578a79bea0ccb3a32` | product input |
| State `repository-spec.yaml` | `fbadf64dd7f0d0377e94722944a426d40926a812150318f7374f42064e5bcc4d` | product input |
| State `contracts/STATE_HARNESS_SURFACE.yaml` | `138ac82ae125359633769a81dea6f65cc683ac7f49feba6f020bbb40af045630` | product input; declares `schema: l9.harness-surface/v1`, so no `data_files` |
| State `src/l9_state_conformance_harness/driver.py` | `efa18eeb555631c0b5dc3fe793dd01c8eb5ef1ae1200ed4bac69329c7bb4662c` | product input |

## 1. Real State harness data_files realized through the engine

- **Engine function:** `resolve_driver_factory` followed by `declared_harness_data_files` (`src/l9_semantic_compiler/passes/driver_factory.py:154-212`, with `_DECLARED_DATA_FILE_FIELDS = ("harness_surface_ref",)` at `:45`). It ran on the State tree extracted at `354a177`.
  - Driver: `l9_state_conformance_harness.driver:create_driver`, harness root `src/l9_state_conformance_harness`, refusals `[]`.
  - Emitted `driver_factory.data_files`: **1 entry**, `{path: contracts/STATE_HARNESS_SURFACE.yaml, sha256: sha256:138ac82a…5630}`. It comes from State `product-topology.yaml:480-482` (`harness_surface_ref`) through the repository-spec source surface at `repository-spec.yaml:101-103`.
  - Unknown: `harness_data_files_undeclared` (declared: the same single file).
- **What State's driver really reads:** read from source by AST, never imported. `ROOT = Path(__file__).parents[2]` (`driver.py:56`), then:
  - `TOPOLOGY_PATH = ROOT / "product-topology.yaml"` (`:57`)
  - `SURFACE_PATH = ROOT / "contracts/STATE_HARNESS_SURFACE.yaml"` (`:58`)
  - `CONTRACTS_PATH = ROOT / "contracts/STATE_HARNESS_CONTRACTS.yaml"` (`:59`)
  - The reads themselves are at `:170-172`. Two of the three are **not** emitted by the engine: `product-topology.yaml` and `contracts/STATE_HARNESS_CONTRACTS.yaml`. That is the bounding `harness_data_files_undeclared` unknown.
- **The engine realization does not depend on the .github revision.** `declared_harness_data_files(topology, repository, repo_root, harness_root)` takes no .github input, so it is the same at `aa10386` and at `40c80b4` by construction. The .github side at each revision is item 4.

## 2. Every entry under canonical path identity (`posixpath.normpath`)

**Entry set and count:** the union of the engine's emitted `data_files` and the three `driver.py:57-59` reads, which gives **3 entries**.

**Resolution check**, made against `git ls-tree -r 354a177`:
- exactly one tree path equals the normalised path;
- it is a regular blob (mode 100644 or 100755), not a symlink;
- there is no case-insensitive collision.

| Entry (declared at) | Normalised | Resolves | File | sha256 | Bytes |
|---|---|---|---|---|---|
| `contracts/STATE_HARNESS_SURFACE.yaml` (engine; `driver.py:58`) | same | exactly one file, 100644 | `contracts/STATE_HARNESS_SURFACE.yaml` | `138ac82ae125359633769a81dea6f65cc683ac7f49feba6f020bbb40af045630` | 2946 |
| `product-topology.yaml` (`driver.py:57`) | same | exactly one file, 100644 | `product-topology.yaml` | `32ce439de69f64fbaf21e2c2ccc9f9986cfc9a2c6ec98e6578a79bea0ccb3a32` | 22500 |
| `contracts/STATE_HARNESS_CONTRACTS.yaml` (`driver.py:59`) | same | exactly one file, 100644 | `contracts/STATE_HARNESS_CONTRACTS.yaml` | `479614a01e2414f3359da8a5a3d8e4ee4ffe287eb834b8adc3727f48e5caab5c` | 4941 |

All three resolve to exactly one file, with no case-insensitive collisions.

## 3. Non-canonical spellings in State entries

- **The 3 data-file entries:** none. No leading `./`, `//`, trailing `/`, `..` or `/./` segment, and no case mismatch (`driver.py:57-59`).
- **State path declarations**, from `repository-spec.yaml` and `product-topology.yaml`: every `path`/`source_path` value and every path-like list item was scanned. **10 values with a trailing `/` were found, all in `repository-spec.yaml`:**
  - `contracts/schemas/` `:86`
  - `contracts/` `:117`
  - `src/` `:119`
  - `tests/` `:121`
  - `src/l9_state_conformance_harness/` `:123`
  - `fixtures/` `:129`
  - `docs/` `:152`
  - `src/l9_state/bindings/` `:158`
  - `src/l9_state/adapters/` `:160`
  - `build_state/` `:164`

  These are directory and root declarations, not data_files entries. Under `normpath` each changes spelling, because the trailing `/` is dropped. None uses `./`, `//`, `..` or a case mismatch.

## 4. Realization: aa10386 vs #317

| Check | aa10386 (main) | 40c80b4 (#317, candidate) | Same? |
|---|---|---|---|
| Engine `data_files` | `[contracts/STATE_HARNESS_SURFACE.yaml sha256:138ac82a…]` | same; the function takes no .github input | **identical**; per-file diff: none |
| .github `resolve_product_file(harness_surface_ref)` (main `:1129-1151`; #317 `:1173-1195`) | `[resolved, contracts/STATE_HARNESS_SURFACE.yaml]` | `[resolved, contracts/STATE_HARNESS_SURFACE.yaml]` | **identical** |
| `harness_surface_v2.schema.yaml` / `data_file_problem` | **absent / not defined**: v2 data_files cannot be judged at main | present / defined | differs, by design |
| Probe v2 document: State's committed v1 surface with schema set to v2 and `data_files` = the 3 entries. **Derived probe, not a State declaration.** | not evaluable | `harness_surface_violations`: `[]` | — |

## 5. The F02 path-identity defect site (`scripts/fixture_conformance_ir.py`)

**main `aa103864`:** there is no `data_files` handling at all; `harness_surface_violations` is at `:1001-1026`. `resolve_product_file` normalises with `posixpath.normpath` (`:1146`).

**#317 `40c80b4`:** the fix is present.
- `:1034-1053`: de-duplication is "over the file a path names, not its spelling", using `canonical.setdefault(posixpath.normpath(path), …)` at `:1044`.
- `:1057-1069` (`data_file_problem`): a path ending in `/` (`:1061`), a final `.` or `..` segment, or a spelling whose normalisation changes the final segment (`:1066-1068`) is refused as naming a directory.

**#329 `9bb95cb`:** the defect **survives**.
- `:1034-1041`: duplicates are found by raw spelling only (`paths.count(p) > 1`, `:1036`).
- `:1045-1049`: `data_file_problem` checks only `::` and then `implementation_ref_problem`.

The spelling-variant probe ran the same 8 spellings through each revision's own functions (`result.json` → `github.<rev>.variant_probe`):

| Spelling | #317 `data_file_problem` | #329 `data_file_problem` |
|---|---|---|
| `contracts/STATE_HARNESS_CONTRACTS.yaml` | ok | ok |
| `./contracts/STATE_HARNESS_CONTRACTS.yaml` | ok | ok |
| `contracts//STATE_HARNESS_CONTRACTS.yaml` | ok | ok |
| `contracts/x/../STATE_HARNESS_CONTRACTS.yaml` | ok | ok |
| `contracts/STATE_HARNESS_CONTRACTS.yaml/` | **refused** (directory) | **accepted** |
| `contracts/.` | **refused** (directory) | **accepted** |
| `contracts/..` | refused (directory) | refused ("names no file") |
| `Contracts/STATE_HARNESS_CONTRACTS.yaml` | ok | ok |

`harness_surface_violations` was then run on the first five spellings together:
- **#317:** 2 violations. The trailing-`/` spelling names a directory. And `'contracts/STATE_HARNESS_CONTRACTS.yaml' is declared more than once (as [4 spellings])`.
- **#329:** **0 violations**. Four spellings of one file, plus a directory spelling, all pass.

The case-variant `Contracts/…` passes `data_file_problem` at both revisions. Neither checks existence; that is left to the runner at realization (`harness_surface_v2.schema.yaml` witness `phases`). In the State tree it names no file (item 2's resolver).

## Counts: definitions and sources

| Count | Value | Source |
|---|---|---|
| Engine data_files | 1 | `result.json` → `engine.data_files`; computed by `declared_harness_data_files` (`driver_factory.py:154-212`) |
| Driver reads | 3 | AST over `driver.py` module-level `ROOT / "<const>"` assignments (`:57-59`); `cand_f02.py` `main` |
| Entries | 3 | the union of the two above, de-duplicated by spelling (`cand_f02.py` `entries = sorted(...)`) |
| Non-canonical State declarations | 10 | `spelling_issues` over `path_strings` of both specs; `result.json` → `noncanonical_spellings` |
| Variant spellings | 8 | `VARIANTS` in `cand_f02.py`; the violation run uses the first 5 |
| #317 / #329 violations on variants | 2 / 0 | `result.json` → `github.<rev>.variant_probe.harness_surface_violations_on_variants` |
| Bundle files | 2 (`driver/cand_f02.py`, `result.json`) | `LISTING.txt` (`find . -type f ! -name SHA256SUMS ! -name LISTING.txt ! -name CAND-F02.receipt.md \| LC_ALL=C sort`) |

## Verification

- **`SHA256SUMS`:** `284e66bb949b14e104e671f7f2205292c69f7f35f0e7ee1c0164517b7ba414c7`. It covers `result.json` (`ce8d27681383bc38f7bc7ee612daf08eb2c15f6214c0b436ae26873188773649`) and `driver/cand_f02.py` (`bf853b2d320ae25091d4a0950bcc794512f0fbb0bc07e2aefbb1e87069334f2e`). Check it with `sha256sum -c SHA256SUMS`.
- **`LISTING.txt`:** `27bf4a6257607a20ca667484435be49bcb80bce09cf182b216e952ff4736181b`.
- **Two runs:** `out-A` and `out-B`, written to different output paths, are byte-identical (`diff -r`). No output contains a path.
- **Tarball:** `tar --sort=name --mtime=@0 --owner=0 --group=0 --numeric-owner -cf - CAND-F02 | gzip -n`; its sha256 is given with the delivery line.

## Reproduction

```bash
STATE=<l9-state clone with 354a177 fetched>; AUTH=$HOME/.l9/authority/.github; ENG=<compiler at a162e9e8a1090c8baccef8a19a1d6d72068f68b1>; S=<scratch>
python3 -m venv $S/venv && $S/venv/bin/pip install -q -e $ENG
git -C $AUTH fetch -q origin +refs/pull/317/head:refs/l9-scratch/pr317 +refs/pull/329/head:refs/l9-scratch/pr329 +refs/heads/main:refs/remotes/origin/main
for p in A B; do $S/venv/bin/python -I driver/cand_f02.py $STATE 354a177e0fa7e3e50d7954df00ea9b5f796fccf7 $AUTH $ENG $S/out-$p \
  main=aa10386465ed4945be11b1ce4c37678c8219fd39 pr317=40c80b4b9ed7100698084902705c9af8bf85638f pr329=9bb95cb4070ecd8ec8867801390faa8332fd4ec7; done
diff -r $S/out-A $S/out-B
```

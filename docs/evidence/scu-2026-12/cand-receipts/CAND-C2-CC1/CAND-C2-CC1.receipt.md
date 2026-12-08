# CAND-C2 addendum — CC-1: units, reconciliation, and the auditor's rule

**This is a candidate-only observation, not qualification.** This addendum answers the auditor's CC-1 discrepancy on CAND-C2 (`../CAND-C2/`), as the CTO relayed it.

The CAND-C2 bundle is **not modified**: its `SHA256SUMS` and tarball (`3cc5f1c1…6fad`) still verify. The pins are the same as CAND-C2:

| Pin | Value |
|---|---|
| Compiler | `9ce57a2358093005c1e7990bacf6aae9a32006ef`; code loaded from `git archive 9ce57a23 src`, whose sha256 is `2716927ba0f97253371e6b1581b55d39f92b6bc4f189ff9b0222d01020c3cbee` |
| .github admitted baseline | `95015fcb19fa5125073d38b1f706088676853598` |
| .github main | `aa10386465ed4945be11b1ce4c37678c8219fd39` |
| .github #324 | `2755b8097e580c0b792e440c8165498d6d41cc86` |

`refs/pull/324/head` has since moved to `2cce853bd92f418c479904d3b9c7944ac0ceaf42`. This addendum deliberately stays on the CAND-C2 pin, because it reconciles that receipt.

## 1. The unit of the CAND-C2 counts

The CAND-C2 counts **baseline 121/0/0, main 112/9/2, #324 110/11/5** are **admitted / candidate_changed / candidate_new** over a **declared manifest closure**. They do not count paths the compiler actually reads.

The declared closure is computed by `CAND-C2/driver/cand_a2.py:44-95` (`dependency_closure`):
- the set is `semantics/generic_compiler_manifest.yaml`, every file named under its `requires` (`:75`), `semantics/canonical_sources.yaml`, and every `sources[].path` it declares (`:77`);
- each file's git blob at the head is compared with the blob at `95015fcb` (`:84-90`), giving `admitted` (equal), `candidate_new` (absent at the baseline) or `candidate_changed` (different).

The auditor's rule counts something else: the distinct paths the compiler actually reads through `_GitObjectStore.blob_at` (`src/l9_semantic_compiler/engine/registry.py:556` at `9ce57a23`).

**Correction.** CAND-C2 described this unit correctly ("the manifest, its `requires`, and every `canonical_sources` path"). But the earlier CAND-A2, CAND-A3, CAND-A4 and CAND-A5 receipts called the same unit "the set of files the compiler's authority registry loads". That phrase was **wrong**: the declared closure is a strict superset of what is loaded (see 3). The counts in those receipts are correct for the declared closure. Only the description was wrong. No past count is changed here.

## 2. Why the CAND-C2 numbers appear to fall

The first number is the **admitted** column, not a total. The totals **grow**:

| Tree | admitted | candidate_changed | candidate_new | **total declared** |
|---|---|---|---|---|
| baseline | 121 | 0 | 0 | **121** |
| main | 112 | 9 | 2 | **123** |
| #324 | 110 | 11 | 5 | **126** |

The bytes show why:
- **main** adds 2 files to the closure that do not exist at `95015fcb`: `port_obligation_ir.schema.yaml` and `selector_model_v2.yaml`. That makes 123. It also changes 9 files, so admitted falls by 9 to 112.
- **#324** adds 3 more new files: `harness_surface_v2.schema.yaml`, `implementation_ir_v2.schema.yaml` and `repository_spec.schema.yaml`. That makes 126. It changes 2 more files, `binding_catalog.yaml` and `canonical_sources.yaml`, so admitted is 110.

The admitted count falls because more files become candidate, while the closure grows. This is the same direction as the auditor's traced closure (82 → 84 → 86).

## 3. The auditor's rule, under an instrumented `blob_at`

`driver/cand_c2_cc1.py` wraps `_GitObjectStore.blob_at` and records every `(path, found)`. It then runs the same producer calls as CAND-C2 at each revision: IA@1, IA@2, compose@1 and compose@2, under the pending-admission switch.

| Revision | (a) distinct paths read | `blob_at` misses | (b) read paths differing from 95015fcb | (c) of the 6 `projection_coordinates` sources, differing | Auditor a/b/c |
|---|---|---|---|---|---|
| baseline | **82** | 0 | **0** | **0** | 82/0/0 ✔ |
| main | **84** | 0 | **10** | **2** | 84/10/2 ✔ |
| #324 | **86** | 0 | **13** | **2** | 86/13/2 ✔ |

All three rows reproduce the auditor's numbers.
- **(b) at main:** actor_registry, compiler_contract, composition_profiles, generic_compiler_manifest, identity_assurance_composition.schema, identity_assurance_projection.schema, port_obligation_ir.schema, projection_profiles, selector_model_v2 and surface_registry.
- **(b) at #324:** the same 10, plus canonical_sources, harness_surface_v2.schema and implementation_ir_v2.schema.
- **(c):** the six coordinate sources are actor-registry, surface-registry, contracts, authority-model, invariants and identity-model. Each `ref` maps to its path through `canonical_sources.yaml` at the head. At main and at #324, only `actor_registry.yaml` and `surface_registry.yaml` differ.

How the declared closure relates to the read set:
- At every revision the read set is a strict subset of the declared closure: read-but-not-declared is ∅ at all three trees.
- Declared but never read: 39 at the baseline, 39 at main, 40 at #324.
- Declared and differing, but not read: at main only `ir_catalog.yaml` (11 − 10 = 1). At #324 `binding_catalog.yaml`, `ir_catalog.yaml` and `repository_spec.schema.yaml` (16 − 13 = 3).

## 4. Reconciling "5 vs 2" at #324

They are different quantities:
- **The receipt's 5** is **candidate_new**: the declared closure files absent at `95015fcb`. They are `harness_surface_v2.schema.yaml`, `implementation_ir_v2.schema.yaml`, `port_obligation_ir.schema.yaml`, `repository_spec.schema.yaml` and `selector_model_v2.yaml`. **None of them is one of the six coordinate sources.**
- **The auditor's 2** is the number of the six coordinate sources whose blob differs: actor_registry and surface_registry. Under the auditor's rule this addendum also measures **2**.

In the CAND-C2 counts, those two files appear inside `candidate_changed` (11 at #324), not inside `candidate_new`.

## Verification

- **`SHA256SUMS`:** `b2ca5994f86d7864b72269f13e54ed2b1c9f220f3c4daabd5b46bb6205f82c0a` (2 files). Check it with `sha256sum -c SHA256SUMS` in `CAND-C2-CC1/`.
- **`LISTING.txt`:** `64bee967d1e5e95eac8bf0df499343ed89c1ab0565e2c638714c8710c891c03b`.
- **Covered files:** `result.json` `25ce2c6990f53eaf6060ebf0ce3cc01db22b5220e907673d27c6a264ab20e56e`; `driver/cand_c2_cc1.py` `7661cc5b8ed3b0b8c6ba2a9c6b8bb329ede331e5dd5ad7ad526a4e1438e1ebf8`.
- **Two runs:** two runs to different output paths are byte-identical (`diff -r`). No output contains a path. `result.json` lists every read path, miss path, differing path and coordinate source per tree.
- **Superseded run:** an earlier run of this driver measured (c) as 0 at every tree, because it compared coordinate source records, which carry no path. That driver version was fixed to resolve each `ref` through `canonical_sources.yaml` before any result was published. Only the fixed driver and its output are committed.

## Reproduce

```bash
AUTH=<non-shallow Quantum-L9/.github checkout>; ENG=<this repository>; S=<scratch>
mkdir -p $S/src && git -C $ENG archive 9ce57a2358093005c1e7990bacf6aae9a32006ef src | tar -x -C $S/src
git -C $AUTH fetch -q origin +refs/heads/main:refs/remotes/origin/main +refs/pull/324/head:refs/l9-scratch/pr324   # 2755b809 must still be fetchable
for p in A B; do python3 -I CAND-C2-CC1/driver/cand_c2_cc1.py $AUTH 95015fcb19fa5125073d38b1f706088676853598 $S/src \
  9ce57a2358093005c1e7990bacf6aae9a32006ef $S/out-$p \
  baseline=refs/remotes/origin/main=95015fcb19fa5125073d38b1f706088676853598 \
  main=refs/remotes/origin/main=aa10386465ed4945be11b1ce4c37678c8219fd39 \
  pr324=refs/l9-scratch/pr324=2755b8097e580c0b792e440c8165498d6d41cc86; done
diff -r $S/out-A $S/out-B
```

The Python used needs PyYAML and the compiler's runtime dependencies, for example the venv from CAND-C2. #324 has moved since, so `2755b809` must be fetched by SHA or still be reachable from a ref.

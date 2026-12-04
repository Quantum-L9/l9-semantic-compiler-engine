# F02 — Shadow compile of each comparator, with its outcome class

Lane `sce-realization-gap-w3` F02, evidence only. Every result below is bound to:

- **Compiler (sce):** `11bc428681a0abe1200ce1e0d85389b4a0d20e90` (main after A04c, #88). The
  compiler ran as an **installed artifact**, never from the source tree.
- **Authority:** `Quantum-L9/.github@95015fcb19fa5125073d38b1f706088676853598` (admitted v3.47.0),
  read from a read-only clone of `https://github.com/Quantum-L9/.github`.
- **Each comparator's source revision:** as recorded by its specimen (table in §3).

The comparator definitions and the historical baseline are F01
(`F01-comparison-baseline.md`, citation revision `4816abd138f38e8aa0d4a7364096e7464a030217`). No
`src/` or `tests/` file is changed. Machine-readable results: `F02/results.json`,
`F02/current-state-711da68-source-extracted.json`, `F02/installed-RECORD`, `F02/logs/`.

## 1. Method

1. **Isolated output.** Each comparator is copied from `tests/specimens/<name>` into a fresh root
   outside the repository, and every output is written there. A run refuses to reuse an existing
   root.
2. **Installed artifact.** The compiler wheel is built with `pip wheel --no-deps` from a
   `git archive 11bc428` export, not the working tree, so it is bound to the exact revision. It is
   installed into a fresh venv, and `<venv>/bin/l9-semantic-compiler` runs from outside the
   repository with `PYTHONPATH` unset.
3. **One authority and input mode for every comparator**, the mode the repository's own acceptance
   tests use (`tests/test_acceptance_l9_state.py::_derived_lock_cli_build`,
   `tests/test_content_to_record_specimen.py::_compile`):

   ```
   l9-semantic-compiler product-lock --topology T --repository-spec R --workflow-spec W \
       --authority-root <clone> --authority-revision 95015fcb… --output <root>/.l9/authority-lock/semantics.lock.yaml
   l9-semantic-compiler product-build --topology T --repository-spec R --workflow-spec W \
       --authority-lock <root>/.l9/authority-lock/semantics.lock.yaml \
       --contract-catalog <root>/contracts/compiler-core.yaml --authority-root <clone> --output-dir <out>
   ```

   The specimen is used as committed. Its own carried lock, if any (`l9-state-ec92985` carries
   one), is not used, so every comparator gets the same derived authority.
4. **Frozen repeat.** Every comparator is compiled twice, in two fresh roots. The two runs are
   compared on the `product-lock` and `product-build` exit codes, the derived lock digest and the
   sha256 of every build output.
5. **Benchmark source hashes** are taken before and after all runs (§4).

## 2. Installed-artifact identity

| Item | Value |
|---|---|
| Wheel | `l9_semantic_compiler-0.18.0-py3-none-any.whl` |
| Wheel sha256 (build 1) | `sha256:2c2bf13a615692a736efc6b465f8737b3882387b8e09b23dcb5c6a14f921a061` |
| Wheel sha256 (rebuild) | `sha256:27963f88dbe06d8bd8c5b8eedd869b86f17fb2614bd62517a7baa8897086ee0e` |
| Wheel `RECORD` sha256 (both builds) | `sha256:1622124ad77b7c21740b05d8b78f49c83c48a7bb1963d9103b7fd7617dcebd38` |
| Installed `RECORD` copy sha256 | `sha256:0d4a4538b7b75243d87baf52759ab23f444317299ff9918eb25f25434885475c`: the digest of the committed copy `F02/installed-RECORD` (LF line endings), not of the as-installed file. Its 91 package entries are install-independent; the `bin/l9-semantic-compiler` and `direct_url.json` entries embed the venv and wheel paths, so the as-installed digest differs per install |
| Installed `RECORD` verification | 100 entries; 99 hashed entries verify against the installed bytes, 0 mismatch (the 100th is `RECORD` itself, unhashed by design) |
| Installed package vs source at `11bc428` | 91 installed `l9_semantic_compiler/` files, 0 differ from `src/` in the `git archive 11bc428` export |
| Runtime | PyYAML 6.0.4, jsonschema 4.26.0, Python 3.13.18 |

The wheel's zip bytes are **not** reproducible across rebuilds (the two sha256s differ, consistent
with zip entry timestamps). Its content is: the wheel `RECORD`, the per-file sha256 table, is
identical across the rebuild. Identity is therefore asserted by `RECORD`, not by the wheel file
digest.

## 3. Results per comparator

Counting rules. "Gates" counts the keys of the manifest's `resolved_manifest_gate`; "false gates"
counts those whose value is false. "Unresolved" counts the entries of the manifest's `unresolved`
list. That list holds one entry per declared material unknown and one
`resolved_manifest_gate:<name>` entry per false gate. "Declared unknowns" counts
`unresolved_unknowns`.

| Comparator | Specimen (tree at `11bc428`) | Source revision | `product-lock` | `product-build` | Outcome class |
|---|---|---|---|---|---|
| Original State (first carried) | `tests/specimens/l9-state` (`254e0f6f…`) | `Quantum-L9/l9-wip@ce0c4973af31aa68741014febef1364ba58f3e3f` (#27) | 0 | **0** | **resolved**: 25 gates, 0 false, 0 unresolved |
| Current State, operation semantics + source | `tests/specimens/l9-state-711da68` (`3c483be1…`) | `Quantum-L9/l9-wip@711da6842378eea88d5dace26ffa48bedd632a7b` (#39) | 0 | **2** | **compiled, not resolved**: 25 gates, 1 false (`repository_structure_realized`), 1 unresolved (that gate), 0 declared unknowns |
| Current State, declared compiler inputs | `tests/specimens/l9-state-ec92985` (`92dc7fcc…`) | `Quantum-L9/l9-wip@ec92985b697954fd1e376938bbd9758b6c765e22` (#40) | **2** | not run | **refused at lock**: `UNRESOLVED_REFERENCE`, target-declared authoritative input missing |
| Content-to-Record (negative control) | `tests/specimens/content-to-record` (`eddab600…`) | candidate pack `L9_Content_to_Record_Semantic_Spec_v1.1.zip` sha256 `b2febc30…`; `source_revision: Unknown`, `source_repository: candidate_not_created` | 0 | **2** | **compiled, not resolved** (candidate): 25 gates, 2 false, 8 unresolved = 6 declared unknowns + 2 false gates |

Every manifest records `authority_revision: Quantum-L9/.github@95015fcb…`. All three successful
locks have the same digest, `sha256:652d2783c5e58114b45210e8160541ebb4ad8199f922886d9c0622587c02d829`:
the derived lock depends only on the applicable authority, which is the same for all three.
**Frozen repeat:** for all four comparators, run 2 equals run 1 exactly (exit codes, lock digest,
every output digest).

### 3.1 Original State (first carried specimen, `ce0c4973`)

The original State tree itself is not present in this repository (F01 §3.1: **Unknown**, owner
`Quantum-L9/l9-wip`). Its carried subset, `tests/specimens/l9-state`, is the measurable original.
It compiles **resolved**, exit 0: manifest digest
`sha256:448995bd2f96f48dc2d931d24e0b50a46a72ac1955e3bb69a3fe4dfc344a1fd2`, 25 gates all true, and
`unresolved: []`. Output digests:

| File | sha256 |
|---|---|
| product-manifest.yaml | `836a7e74693386ff2505e4b3479a16beb239a4f877f4b06d0f097ea91c240e65` |
| product-topology.ir.yaml | `c97035a5ad0b07230a2af3844726a526b9f9c2ccae26980767ab358cace06c39` |
| repository-spec.ir.yaml | `0ca5a76e7f1cb6fcced8a4f8b1861def9770a9d3c1b4500ac4f826c53aa0af96` |
| workflow-spec.ir.yaml | `b22bfb94551405fdbaa001a73acff354c490878c794c250471129e4bebe8b300` |

The specimen carries no `contracts/compiler-core.yaml`. The build passes that path as the tests do,
and resolves without it.

**Against F01 §3.2** (resolved, `build.unresolved == ()`): same outcome class. The manifest's
authority revision now reads `95015fcb`; that is the A04b/A04c pin move (a **product change**), not
a difference in outcome.

### 3.2 Current State

F01 §2a defines "current State" by three rows, 2b–2d. This lane compiles the two that carry
compiler inputs:

- **2b, `l9-state-711da68`, as committed: exit 2**, manifest digest
  `sha256:0a675d4a42eabc8573466109546a22f77df623d1d398455443eb7811d545d22a`. The only false gate
  and only unresolved entry is `repository_structure_realized`. The specimen carries its source
  inside `source.tar.gz` (F01 §3.3), and the declared source roots do not exist until it is
  extracted.

  **Supplementary mode, source extracted.** The same build was run with only the extraction step
  of `tools/rehearse_product.py::_product_copy` added (tar `data` filter, plus an empty `tests/`
  root). It compiles **resolved**, exit 0: manifest digest
  `sha256:86691d507a85521ac741b236774137bd7390dd9847b68ef72b4d572105f44a1c`, 25 gates all true,
  `unresolved: []`, and the two runs are identical (`F02/current-state-711da68-source-extracted.json`).
  The three IR digests equal the as-committed run's. Only the manifest differs. The false gate is
  therefore an **input-mode** effect (source carried archived), not a product defect.

  **Against F01 §3.3**, which measured this specimen only through the rehearsal tool (31
  obligations, 0 refusals, execution pending): F01 has no `product-build` baseline for it, so
  this is a new measurement, not a changed one.

- **2c, `l9-state-ec92985`: refused at `product-lock`, exit 2.** The refusal is
  `l9.semantic-compiler.error/UNRESOLVED_REFERENCE`, "target-declared authoritative input is
  missing or escapes the target root". It lists seven missing paths: `contracts/schemas/`,
  `contracts/ERRORS_AND_REASON_CODES.yaml`, `invariants.yaml`,
  `contracts/STATE_OPERATION_SEMANTICS.yaml`, `fixtures/conformance/STATE_FIXTURE_CASES.yaml`,
  `contracts/STATE_HARNESS_SURFACE.yaml` and `contracts/STATE_HARNESS_CONTRACTS.yaml`
  (`F02/logs/current-state-ec92985.product-lock.log`).

  **Against F01 §2a:** F01 recorded this specimen as carrying the declared compiler inputs and no
  source, with `repo-contracts` reproducing the goldens and `node-build` refusing on the inbound
  adapter `implementation_ref`. It recorded no `product-lock`/`product-build` result. The refusal
  here is consistent with what the specimen carries. It is an **input-mode** limit of the carried
  subset (the declared authoritative inputs are not carried), not a product change and not a
  compiler defect.

- **2d, `l9-state-9c97188`**, carries `repository-spec.yaml` only, so it is not compilable by
  `product-build`. It is not run; its source hashes are recorded in §4.

### 3.3 Content-to-Record (negative control)

Exit **2** ("compiled, not resolved"). It emits a candidate manifest and the three IR documents.
`unresolved_unknowns` is exactly the six declared unknowns: `CTR_IMPLEMENTATION_BINDINGS`,
`CTR_FINAL_CONFORMANCE`, `CTR_CONTENT_AND_DESTINATION_CAPABILITY`, `CTR_CANDIDATE_REPO`,
`CTR_PROFILE_STATUS` and `CTR_OPERATIONAL_IDEMPOTENCY`. The false gates are exactly the historical
two, `repository_structure_realized` and `unresolved_hard_semantic_gaps_empty`.

Cross-check: all five outputs are **byte-identical** to the committed
`tests/specimens/content-to-record/compiled/` regenerated in A04c (manifest digest
`sha256:9634da1e30a1fb321d4e95882f361c998aa4153d26030b9d76053ed309dc4be2`, plus the three IRs and
the derived lock). A04c produced those through the tests' embedded `.github` object store; here
they come from the installed artifact against a real `.github` clone. The two authority paths
agree.

**Against F01 §3.4:** same outcome class. The specimen tree id differs from F01 (`6d7b9364…` at
`4816abd` → `eddab600…` at `11bc428`) because A04b and A04c regenerated its `compiled/` evidence at
the new pins. That is a **product change** to evidence files, not to the candidate's inputs.

## 4. Benchmark source hashes, before and after

The content-manifest digest is the sha256 over the sorted lines `<relative path> sha256:<file
sha256>` for every file under the specimen. `git status` is `--porcelain` for that path (empty =
clean).

| Benchmark | Git tree at `11bc428` | Files | Content-manifest digest | Before = after | `git status` |
|---|---|---|---|---|---|
| `l9-state` | `254e0f6f2b009e64c65446563528f1715ecfb13f` | 35 | `sha256:1ec8e9dae960be296ff83365caa4a780d460180b6aceab4f20312226c85a38c6` | yes | clean |
| `l9-state-711da68` | `3c483be104a3acd2ca0c219bbd3d1c06cc8adbdd` | 50 | `sha256:78866a41436cf248820e86ae464a263923de22cefa6d69c6c339420f02b401ad` | committed tree (corrected, §4.1) | clean |
| `l9-state-ec92985` | `92dc7fcc2dcc02c5044df1b658f720f9fe936273` | 12 | `sha256:e44bd91af8ff6f748dbae9325386b118a30f04561812bfa50e902805c758bc97` | yes | clean |
| `l9-state-9c97188` | `291c6ba6ea28a3de5808e1097a813ea4e5ceb532` | 2 | `sha256:91c251cf6e5f6f4adcb44b65dd35a228b99ac7cf709b385ff96042defe73b4ab` | yes | clean |
| `content-to-record` | `eddab600ef47f701ae54d28f4bdf90719e817044` | 16 | `sha256:5209367cbd004612a6407bb7cc03b5236cb0c834a78c31cb5b22b97193e781fb` | committed tree (corrected, §4.1) | clean |
| `github-semantics-f1-v3.40.0` | `fff38b0dd93974800eae216751ae6bcf4b9c1f98` | 125 | `sha256:be252c0f835adc368ac6fb3e4cc7629ba4de2a6101bbb0fb1c26f5b4c26f3f7e` | yes | clean |

All six are identical before and after, and the git tree ids at `11bc428` match F01 §2/§2a for
every specimen except `content-to-record`, explained in §3.3.

### 4.1 Correction of two rows

Under the construction stated above (sha256 over the sorted lines), the first measurement of
`l9-state-711da68` (52 files, `sha256:07497f47…`) and `content-to-record` (16 files,
`sha256:dca73205…`) does not reproduce from the committed tree (audit finding 1 on #90 at
`ff8ede3`). The two rows differ for two different reasons, both since identified by recomputing
from a `git archive 11bc428` export:

- **`l9-state-711da68`: two files outside the committed tree.** The working tree hashed in the
  first run held `.ruff_cache/.gitignore` and `.ruff_cache/CACHEDIR.TAG`, a gitignored ruff cache
  left in that specimen by earlier lint runs in the same checkout. The specimen has its own
  `pyproject.toml`, so ruff places a cache there. The other 50 files are byte-identical to the
  committed tree.
- **`content-to-record`: the committed bytes, in a different order.** All 16 files are
  byte-identical to the committed tree. The first run's driver ordered files by path component (a
  sorted list of `pathlib.Path`), not by line, as the stated rule says. This specimen is the only one
  where the two orders differ: path-component order puts `contracts/content_to_record/…` before
  `contracts/content_to_record.yaml`, and line order reverses them (`.` sorts before `/`).
  Recomputed from the export, path-component order gives `sha256:dca73205…`, the original value,
  and line order gives `sha256:5209367c…`.

So the `711da68` row hashed two extra cache files, and the `content-to-record` row hashed the
committed tree under a different line order. The first run's before = after result shows that the
hashed content did not change during the runs. The two original values are kept in
`F02/results.json` under `source_hashes_before`/`source_hashes_after` as measured.

Both rows are recomputed from a `git archive 11bc428` export, so they hash the committed tree by
construction. The same construction reproduces the other four rows exactly. The per-file lines
behind every digest are in `F02/results.json` `source_hashes_committed_at_sce_revision`, so each
digest can be recomputed. The compile results in §3 do not depend on these hashes: each comparator
was re-run from the same export with the installed wheel (RECORD `1622124a…`) and gave the same exit
codes, manifest digests, lock digest and output digests.

## 5. What the B02b block affects (BLK-1)

B02a (the provider-compatibility evaluator) is merged. B02b, which binds its result into the
ProductManifest and Stage 14, is blocked (`B02-provider-compatibility.md`, BLK-1): no admitted
source exists for a product's `required_capabilities`, `deployment_profile` and `server_version`.

Affected and **not run** as if unblocked:

- Any claim that a manifest carries a provider-compatibility verdict, for example State's
  `StateStore` port bound to `MongoDB` (F01 §3.2) judged against required datastore capabilities.
  The manifests above carry `provider_bindings_admissible` with its unchanged meaning (provider
  independence and allowed-name membership only); no comparison here treats it as a compatibility
  result.

Unaffected and run: the `product-lock`/`product-build` comparisons in §3, which do not depend on a
compatibility verdict. C05 (`tests/test_realization_closure.py`) is merged and blocks nothing here.

## 6. Cross-domain executable realization

**Not claimed.** No eligible, independently executed non-State runtime control exists here.
Content-to-Record has no implementation (`CTR_IMPLEMENTATION_BINDINGS`, no `src/`), and the F1
positive control (`github-semantics-f1-v3.40.0`) is validator input that generates no runtime
artifact (F01 §3.5). Nothing in this lane executes product code. All results are compile-time
outcome classes.

## 7. Acceptance

- **Original and current State each have revision-bound results:** §3.1 (`ce0c4973`, resolved) and
  §3.2 (`711da68`, compiled-not-resolved as committed and resolved with source extracted;
  `ec92985`, refused at lock). Each is bound to sce `11bc428`, authority `95015fcb` and its own
  source revision.
- **Content-to-Record baseline:** candidate manifest and IR, exit 2, exactly the six declared
  unknowns and exactly the historical two false gates (§3.3).
- **Cross-domain executable realization:** not claimed (§6).

## 8. Unknowns and external owners

- The original State tree (not the carried subset): **Unknown**, owner `Quantum-L9/l9-wip` (F01
  §3.1).
- Whether `l9-state-ec92985` compiles with its declared authoritative inputs: **Unknown** here;
  the specimen does not carry them. Owner `Quantum-L9/l9-state` / `Quantum-L9/l9-wip`.
- Runtime behaviour of any comparator: not measured (§6).
